from mutagen.id3 import COMM, ID3, ID3NoHeaderError, TDRC, USLT

from app.models.file_info import TagData, ID3Version
from app.models.responses import TagDiffField
from app.services import tag_reader
from app.services import backup_service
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
    version: ID3Version,
    dry_run: bool,
    backup: bool,
) -> list[TagDiffField]:
    """
    Write tags to an MP3 file.

    - None fields are skipped (null-means-skip)
    - Empty strings remove the tag
    - Unchanged fields are not touched
    - dry_run=True returns diff without saving
    - backup=True creates .bak before writing
    """
    # 1. Read current tags for diff
    current, _ = tag_reader.read_tags(path)
    diff = compute_diff(current, tag_data)
    _check_year(diff)

    if dry_run:
        return diff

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

    # Always pass path explicitly so newly-created ID3() knows where to save
    if version == ID3Version.V1_1:
        # v1.1 is too limited to stand alone, so it is written next to a v2.3 tag
        tags.update_to_v23()
        tags.save(path, v1=2, v2_version=3)
    elif version == ID3Version.V2_3:
        tags.update_to_v23()
        tags.save(path, v2_version=3)
    else:
        tags.save(path, v2_version=4)

    return diff
