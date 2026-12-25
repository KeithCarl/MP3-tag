from mutagen.id3 import (
    COMM,
    TALB,
    TCOM,
    TCON,
    TDRC,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
    USLT,
)

# The one place that links TagData fields to ID3 frames. Reading, writing and
# diffing all use it, so a new field only has to be added here and to TagData.
TAG_FRAMES = {
    "title": TIT2,
    "artist": TPE1,
    "album_artist": TPE2,
    "album": TALB,
    "year": TDRC,
    "genre": TCON,
    "track_number": TRCK,
    "disc_number": TPOS,
    "composer": TCOM,
    "comment": COMM,
    "lyrics": USLT,
}


def is_user_comment(frame) -> bool:
    """iTunes stores technical data (volume, gapless info) as comments; skip those."""
    return not frame.desc.startswith("iTun")
