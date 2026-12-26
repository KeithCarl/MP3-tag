from mutagen.id3 import COMM, ID3, ID3NoHeaderError, TDRC, USLT

from app.models.file_info import TagData
from app.models.responses import TagDiffField
from app.services import tag_reader
from app.services import backup_service
from app.services import frame_service
from app.services.tag_frames import TAG_FRAMES, is_user_comment


def compute_diff(current: TagData, new: TagData) -> list[TagDiffField]:
    """
    Compute a diff between current and new tags, only for non-None new fields.
    An empty string means the tag is removed, shown as new_value=None.
    """
    diff = []
    for field in TAG_FRAMES:
        new_val = getattr(new, field)
        if new_val is None:
            # Skip: null means keep existing
            continue
        new_val = new_val or None
        old_val = getattr(current, field)
        if old_val != new_val:
            diff.append(TagDiffField(field=field, old_value=old_val, new_value=new_val))
    return diff


def _check_year(diff: list[TagDiffField]) -> None:
    """Refuse a year that ID3 can't store; it would remove the year instead."""
    for change in diff:
        year = change.new_value
        if change.field == "year" and year and str(TDRC(text=year)) != year:
            raise ValueError("Year must look like 2024 or 2024-05-31")


def write_tags(
    path: str,
    tag_data: TagData,
    dry_run: bool,
    backup: bool,
    frames: dict[str, str] | None = None,
) -> list[TagDiffField]:
    """
    Write tags to an MP3 file, always as ID3v2.4.

    - None fields are skipped (null-means-skip)
    - Empty strings remove the tag
    - `frames` are native frames by key, see frame_service
    - Unchanged fields are not touched
    - dry_run=True returns diff without saving
    - backup=True creates .bak before writing
    """
    # 1. Read current tags for diff
    current, _ = tag_reader.read_tags(path)
    diff = compute_diff(current, tag_data)
    _check_year(diff)
    frame_diff, new_frames = frame_service.plan_changes(
        tag_reader.load_id3(path) if frames else None, frames or {}
    )

    if dry_run:
        return diff + frame_diff

    if backup:
        backup_service.create_backup(path)

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()

    for change in diff:
        frame_class = TAG_FRAMES[change.field]
        frame_id = frame_class.__name__
        keep = [
            f
            for f in tags.getall(frame_id)
            if frame_class is COMM and not is_user_comment(f)
        ]
        tags.setall(frame_id, keep)
        if change.new_value is None:
            continue
        if frame_class in (COMM, USLT):
            frame = frame_class(encoding=3, lang="eng", desc="", text=change.new_value)
        else:
            frame = frame_class(encoding=3, text=change.new_value)
        tags.add(frame)
    frame_service.apply_changes(tags, new_frames)

    # Always pass path explicitly so newly-created ID3() knows where to save
    tags.save(path, v2_version=4)

    return diff + frame_diff
