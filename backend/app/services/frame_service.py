"""All ID3 frames that have no field of their own in TagData ("native frames")."""

from mutagen.id3 import (
    COMM,
    ID3,
    TXXX,
    USLT,
    Frames,
    PairedTextFrame,
    TextFrame,
    TimeStampTextFrame,
    UrlFrame,
)

from app.models.file_info import FrameInfo, FrameKind
from app.models.responses import TagDiffField
from app.services.tag_frames import TAG_FRAMES, is_user_comment, main_frame

# Some programs store long data as text. The song list only needs the start of it.
MAX_LIST_TEXT = 300

FIELD_IDS = {cls.__name__ for cls in TAG_FRAMES.values()}


def frame_key(frame) -> str:
    """
    Name of a frame, such as TBPM, TXXX:MOOD or COMM:note:eng. Frames with the
    same key are treated as one. Unlike mutagen's HashKey it never holds the value.
    """
    parts = [frame.FrameID]
    for name in ("desc", "owner", "email"):
        if hasattr(frame, name):
            parts.append(getattr(frame, name))
            break
    if isinstance(frame, (COMM, USLT)):
        parts.append(frame.lang)
    return "APIC" if frame.FrameID == "APIC" else ":".join(parts)


def _group(tags: ID3 | None) -> dict[str, list]:
    groups: dict[str, list] = {}
    for frame in tags.values() if tags else []:
        groups.setdefault(frame_key(frame), []).append(frame)
    return groups


def _values(frame) -> list[str]:
    if isinstance(frame, UrlFrame):
        return [frame.url]
    if isinstance(frame, USLT):
        return [frame.text]
    return [str(value) for value in frame.text]


def _kind(frames: list) -> FrameKind:
    first = frames[0]
    if first.FrameID == "APIC":
        return FrameKind.PICTURE
    if isinstance(first, UrlFrame):
        return FrameKind.TEXT
    if isinstance(first, COMM) and not is_user_comment(first):
        return FrameKind.DATA
    if isinstance(first, (TextFrame, USLT)) and not isinstance(first, PairedTextFrame):
        values = _values(first)
        # Values are shown one per line, so a line break inside one is ambiguous
        if len(values) < 2 or not any("\n" in v for v in values):
            return FrameKind.TEXT
    return FrameKind.DATA


def _describe(frame) -> str:
    """Short text for a frame that can't be edited."""
    if isinstance(frame, PairedTextFrame):
        return ", ".join(": ".join(pair) for pair in frame.people)
    if isinstance(frame, TextFrame):
        return "\n".join(_values(frame))
    if frame.FrameID == "POPM":
        return f"rating {frame.rating} of 255"
    if frame.FrameID == "PCNT":
        return str(frame.count)
    if frame.FrameID == "RVA2":
        return f"{frame.gain:+.1f} dB"
    if frame.FrameID == "UFID" and frame.data.isascii():
        text = frame.data.decode("ascii")
        if text.isprintable():
            return text
    data = getattr(frame, "data", None)
    if isinstance(data, bytes):
        kind = getattr(frame, "mime", "")
        return f"{kind + ', ' if kind else ''}{len(data):,} bytes"
    text = frame.pprint().partition("=")[2]
    return "(data)" if text in ("", "[unrepresentable data]") else text


def _text(frames: list) -> str:
    if _kind(frames) == FrameKind.TEXT:
        return "\n".join(value for frame in frames for value in _values(frame))
    return "\n".join(_describe(frame) for frame in frames)


def read_frames(tags: ID3 | None, full: bool = False) -> dict[str, FrameInfo]:
    """The frames that TagData does not show. Long texts are cut unless `full`."""
    result = {}
    shown = [main_frame(tags, cls) for cls in TAG_FRAMES.values()] if tags else []
    for key, frames in sorted(_group(tags).items()):
        if any(frame is main for frame in frames for main in shown):
            continue
        text = _text(frames)
        cut = not full and len(text) > MAX_LIST_TEXT
        result[key] = FrameInfo(
            text=text[:MAX_LIST_TEXT] if cut else text, kind=_kind(frames), cut=cut
        )
    return result


def _build(key: str, text: str, current: list) -> list:
    """The frames that store this text under this key."""
    frame_id, _, rest = key.partition(":")
    cls = Frames.get(frame_id)
    single = len(current) == 1 and len(_values(current[0])) < 2
    lines = [line for line in text.split("\n") if line.strip()]
    # A line break that was inside a value stays there
    if single and "\n" in "".join(_values(current[0])):
        lines = [text]

    if cls in (COMM, USLT):
        desc, _, lang = rest.rpartition(":")
        if len(lang) != 3:
            raise ValueError(f"{key} is not a tag that can be edited")
        return [cls(encoding=3, lang=lang, desc=desc, text=text)]
    if cls is None or frame_id in FIELD_IDS or issubclass(cls, PairedTextFrame):
        raise ValueError(f"{key} is not a tag that can be edited")
    if issubclass(cls, UrlFrame):
        if frame_id == "WXXX":
            return [cls(encoding=3, desc=rest, url=text)]
        return [cls(url=line) for line in lines]
    if not issubclass(cls, TextFrame):
        raise ValueError(f"{key} is not a tag that can be edited")
    if issubclass(cls, TimeStampTextFrame):
        for line in lines:
            if str(cls(encoding=3, text=line)) != line:
                raise ValueError(f"{key} must be a date like 2024 or 2024-05-31")
    if cls is TXXX:
        return [cls(encoding=3, desc=rest, text=lines)]
    return [cls(encoding=3, text=lines)]


def plan_changes(
    tags: ID3 | None, changes: dict[str, str]
) -> tuple[list[TagDiffField], dict[str, list]]:
    """
    Check the changes and work out the new frames for each key that differs.
    An empty text removes the frame. Raises ValueError if a change is impossible.
    """
    diff, new_frames = [], {}
    groups = _group(tags)
    for key, text in changes.items():
        current = groups.get(key, [])
        old = _text(current) if current else None
        new = text.replace("\r\n", "\n").strip("\n") or None
        if old == new:
            continue
        if key.partition(":")[0] == "APIC" or key in FIELD_IDS:
            raise ValueError(f"{key} can't be changed here")
        frames = []
        if new is not None:
            if current and _kind(current) != FrameKind.TEXT:
                raise ValueError(f"{key} holds technical data and can't be edited")
            frames = _build(key, new, current)
        diff.append(TagDiffField(field=key, old_value=old, new_value=new))
        new_frames[key] = frames
    return diff, new_frames


def apply_changes(tags: ID3, new_frames: dict[str, list]) -> None:
    for key, frames in new_frames.items():
        for hash_key in [k for k, f in tags.items() if frame_key(f) == key]:
            del tags[hash_key]
        for frame in frames:
            tags.add(frame)
