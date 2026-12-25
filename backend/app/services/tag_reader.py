from mutagen.mp3 import MP3
from mutagen.id3 import COMM, ID3, ID3NoHeaderError

from app.models.file_info import TagData, ID3Version
from app.services.tag_frames import TAG_FRAMES, is_user_comment


def load_id3(path: str) -> ID3 | None:
    """Load the raw ID3 tags, or None if there are none or they are unreadable."""
    try:
        return ID3(path)
    except Exception:
        return None


def read_tags(path: str, loaded: ID3 | None = None) -> tuple[TagData, ID3Version]:
    """
    Read ID3 tags from an MP3 file. Returns (TagData, ID3Version).
    Pass already loaded tags to avoid reading the file again.
    """
    try:
        tags = loaded if loaded is not None else ID3(path)
        version_tuple = tags.version  # e.g. (2, 3, 0) or (2, 4, 0)
        if version_tuple[0] == 1:
            id3_ver = ID3Version.V1_1
        elif version_tuple[1] == 3:
            id3_ver = ID3Version.V2_3
        elif version_tuple[1] == 4:
            id3_ver = ID3Version.V2_4
        else:
            id3_ver = ID3Version.V2_3  # fallback

        values = {field: _read_frame(tags, cls) for field, cls in TAG_FRAMES.items()}
        return TagData(**values), id3_ver

    except ID3NoHeaderError:
        # Try ID3v1 via mutagen MP3
        try:
            audio = MP3(path)
            # Check if ID3v1 tags exist via mutagen's tag attribute
            if audio.tags is not None:
                # ID3v1 tags may be accessible
                return TagData(), ID3Version.V1_1
        except Exception:
            pass
        return TagData(), ID3Version.NONE


def read_audio_info(path: str) -> tuple[float, int]:
    """Return (duration_seconds, bitrate_kbps). Returns (0.0, 0) for files with no audio frame."""
    try:
        audio = MP3(path)
        duration = audio.info.length if audio.info else 0.0
        bitrate = (audio.info.bitrate // 1000) if audio.info else 0
        return duration, bitrate
    except Exception:
        return 0.0, 0


def _read_frame(tags: ID3, frame_class: type) -> str | None:
    frames = tags.getall(frame_class.__name__)
    if frame_class is COMM:
        frames = [f for f in frames if is_user_comment(f)]
        # The plain comment, without a description, is the one players show
        frames.sort(key=lambda f: bool(f.desc))
    return (str(frames[0]) or None) if frames else None
