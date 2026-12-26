import re
import os
from pathlib import Path
from string import Formatter
from typing import Any

from app.models.file_info import TagData
from app.models.responses import RenamePreviewItem, RenameApplyResult
from app.services import backup_service
from app.services.filename_parser import TOKENS

# Characters illegal in filenames
_ILLEGAL_CHARS = re.compile(r'[/\\:*?"<>|]')

# Stand-ins used while building a name, so cleanup never touches the tag text itself
_VALUE = "\x01"
_EMPTY = "\x00"
_SEPARATORS = r"[\s\-\u2013\u2014_.,;&+~]*"
_EMPTY_BRACKETS = re.compile(rf"\(\s*{_EMPTY}\s*\)|\[\s*{_EMPTY}\s*\]|\{{\s*{_EMPTY}\s*\}}")
_EMPTY_RUN = re.compile(
    rf"(?P<left>{_SEPARATORS}){_EMPTY}(?:{_SEPARATORS}{_EMPTY})*(?P<right>{_SEPARATORS})"
)


class _SafeMapping(dict):
    """dict subclass that returns '' for missing keys (for str.format_map)."""

    def __missing__(self, key: str) -> str:
        return ""


def _sanitize(name: str) -> str:
    """Replace illegal filename characters with underscores."""
    return _ILLEGAL_CHARS.sub("_", name)


def _join_around_gap(match: re.Match[str]) -> str:
    """Pick the one separator to keep where a tag is missing."""
    before = match.string[: match.start()]
    after = match.string[match.end() :]
    if not before or before[-1] in "([{" or not after or after[0] in ")]}":
        return ""
    left, right = match["left"], match["right"]
    return left if left.strip() else right or left


def _build_new_name_from_template(template: str, tags: TagData) -> str:
    """
    Apply template tokens to produce a new base filename (without .mp3).
    A missing tag takes its separator or brackets with it, so
    "{artist} - {track}. {title}" without a track gives "Artist - Title".
    """
    mapping = _SafeMapping(
        {token: getattr(tags, field) or "" for token, field in TOKENS.items()}
    )
    values: list[str] = []
    layout = ""
    for literal, field, spec, conversion in Formatter().parse(template):
        layout += literal.replace(_VALUE, "").replace(_EMPTY, "")
        if field is None:
            continue
        token = field + (f"!{conversion}" if conversion else "") + (f":{spec}" if spec else "")
        value = f"{{{token}}}".format_map(mapping)
        if value.strip():
            values.append(value)
            layout += _VALUE
        else:
            layout += _EMPTY

    layout = _EMPTY_BRACKETS.sub(_EMPTY, layout)
    layout = _EMPTY_RUN.sub(_join_around_gap, layout)
    remaining = iter(values)
    raw = re.sub(_VALUE, lambda _: next(remaining), layout)
    sanitized = _sanitize(raw)
    return sanitized.strip()


def _build_new_name_from_regex(
    regex_match: str, regex_replace: str, basename: str
) -> str:
    """Apply regex substitution to the basename (without extension)."""
    stem = Path(basename).stem
    try:
        new_stem = re.sub(regex_match, regex_replace, stem)
    except (re.error, IndexError) as e:
        raise ValueError(f"Invalid regex: {e}") from e
    sanitized = _sanitize(new_stem)
    return sanitized.strip()


def _ensure_mp3_extension(name: str) -> str:
    if not name.lower().endswith(".mp3"):
        return name + ".mp3"
    return name


def _find_disk_conflict(abs_path: str, new_name: str) -> str | None:
    """Return why renaming would overwrite something on disk, or None if it is safe."""
    old_name = os.path.basename(abs_path)
    if new_name == old_name:
        return None
    new_path = str(Path(abs_path).parent / new_name)
    case_change_only = new_name.lower() == old_name.lower()

    def taken(target: str, source: str) -> bool:
        if not os.path.lexists(target):
            return False
        # On case-insensitive drives "song.mp3" and "Song.mp3" are the same file
        return not (
            case_change_only
            and os.path.exists(source)
            and os.path.exists(target)
            and os.path.samefile(target, source)
        )

    if taken(new_path, abs_path):
        return "A file with this name already exists"
    if taken(
        backup_service.get_backup_path(new_path),
        backup_service.get_backup_path(abs_path),
    ):
        return "A backup of another file with this name already exists"
    return None


def _rename_with_backup(abs_path: str, new_path: str) -> None:
    """Rename a file and its backup, if any, so the two stay together."""
    old_backup = backup_service.get_backup_path(abs_path)
    os.rename(abs_path, new_path)
    if os.path.exists(old_backup):
        try:
            os.rename(old_backup, backup_service.get_backup_path(new_path))
        except OSError:
            os.rename(new_path, abs_path)
            raise


def preview_renames(
    file_paths: list[tuple[str, str, TagData]],  # (file_id, abs_path, tags)
    template: str | None,
    regex_match: str | None,
    regex_replace: str | None,
) -> list[RenamePreviewItem]:
    """
    Preview renames for a list of files.
    Detects conflicts when two files resolve to the same new name in the same directory,
    or when the new name is already taken on disk.
    """
    items: list[RenamePreviewItem] = []

    # Track new names per directory to detect conflicts
    # dir -> {new_name: [index_in_items]}
    dir_name_map: dict[str, dict[str, list[int]]] = {}

    for file_id, abs_path, tags in file_paths:
        old_name = os.path.basename(abs_path)
        parent_dir = str(Path(abs_path).parent)

        try:
            new_stem = _compute_new_stem(old_name, tags, template, regex_match, regex_replace)
            new_name = _ensure_mp3_extension(new_stem) if new_stem else old_name
        except Exception as e:
            items.append(
                RenamePreviewItem(
                    file_id=file_id,
                    old_name=old_name,
                    new_name=old_name,
                    conflict=False,
                    error=str(e),
                )
            )
            continue

        idx = len(items)
        disk_conflict = _find_disk_conflict(abs_path, new_name)
        items.append(
            RenamePreviewItem(
                file_id=file_id,
                old_name=old_name,
                new_name=new_name,
                conflict=disk_conflict is not None,
                error=disk_conflict,
            )
        )

        if parent_dir not in dir_name_map:
            dir_name_map[parent_dir] = {}
        dir_map = dir_name_map[parent_dir]

        if new_name not in dir_map:
            dir_map[new_name] = [idx]
        else:
            dir_map[new_name].append(idx)

    # Mark conflicts
    for dir_map in dir_name_map.values():
        for name, indices in dir_map.items():
            if len(indices) > 1:
                for idx in indices:
                    items[idx] = items[idx].model_copy(
                        update={
                            "conflict": True,
                            "error": "Another selected file would get the same name",
                        }
                    )

    return items


def _compute_new_stem(
    old_name: str,
    tags: TagData,
    template: str | None,
    regex_match: str | None,
    regex_replace: str | None,
) -> str:
    """Compute new stem (without .mp3) for a file."""
    if template is not None:
        return _build_new_name_from_template(template, tags)
    elif regex_match is not None and regex_replace is not None:
        return _build_new_name_from_regex(regex_match, regex_replace, old_name)
    else:
        return Path(old_name).stem


def apply_renames(
    file_paths: list[tuple[str, str, TagData]],  # (file_id, abs_path, tags)
    template: str | None,
    regex_match: str | None,
    regex_replace: str | None,
) -> list[RenameApplyResult]:
    """Apply renames. Never overwrites a file; an existing backup is renamed too."""
    # First get preview to detect conflicts
    preview = preview_renames(file_paths, template, regex_match, regex_replace)
    results: list[RenameApplyResult] = []

    for i, (file_id, abs_path, tags) in enumerate(file_paths):
        item = preview[i]

        if item.error:
            results.append(
                RenameApplyResult(
                    file_id=file_id,
                    old_name=item.old_name,
                    new_name=item.old_name,
                    success=False,
                    error=item.error,
                )
            )
            continue

        if item.old_name == item.new_name:
            results.append(
                RenameApplyResult(
                    file_id=file_id,
                    old_name=item.old_name,
                    new_name=item.new_name,
                    success=True,
                )
            )
            continue

        try:
            # Check again: an earlier rename in this batch may have taken the name
            disk_conflict = _find_disk_conflict(abs_path, item.new_name)
            if disk_conflict:
                raise FileExistsError(disk_conflict)
            _rename_with_backup(abs_path, str(Path(abs_path).parent / item.new_name))

            results.append(
                RenameApplyResult(
                    file_id=file_id,
                    old_name=item.old_name,
                    new_name=item.new_name,
                    success=True,
                )
            )
        except Exception as e:
            results.append(
                RenameApplyResult(
                    file_id=file_id,
                    old_name=item.old_name,
                    new_name=item.new_name,
                    success=False,
                    error=str(e),
                )
            )

    return results
