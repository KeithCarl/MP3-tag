from mutagen.id3 import (
    ID3,
    ID3NoHeaderError,
    TIT2,
    TPE1,
    TALB,
    TDRC,
    TCON,
    TRCK,
    COMM,
    USLT,
)

from app.models.file_info import TagData, ID3Version
from app.models.responses import TagDiffField
from app.services import tag_reader
from app.services import backup_service

_FRAMES = {
    "title": TIT2,
    "artist": TPE1,
    "album": TALB,
    "year": TDRC,
    "genre": TCON,
    "track_number": TRCK,
    "comment": COMM,
    "lyrics": USLT,
}


def compute_diff(current: TagData, new: TagData) -> list[TagDiffField]:
    """
    Compute a diff between current and new tags, only for non-None new fields.
    An empty string means the tag is removed, shown as new_value=None.
    """
    fields = [
        "title",
        "artist",
        "album",
        "year",
        "genre",
        "track_number",
        "comment",
        "lyrics",
    ]
    diff = []
    for field in fields:
        new_val = getattr(new, field)
        if new_val is None:
            # Skip: null means keep existing
            continue
        new_val = new_val or None
        old_val = getattr(current, field)
        if old_val != new_val:
            diff.append(TagDiffField(field=field, old_value=old_val, new_value=new_val))
    return diff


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

    if dry_run:
        return diff

    if backup:
        backup_service.create_backup(path)

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()

    for change in diff:
        frame_class = _FRAMES[change.field]
        frame_id = frame_class.__name__
        tags.delall(frame_id)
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
