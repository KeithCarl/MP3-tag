"""Work out new tags for a file. Nothing here touches the disk."""
import re
from collections.abc import Callable
from pathlib import Path

from app.models.file_info import TagData
from app.models.transform import (
    Action,
    CaseAction,
    FilenameAction,
    NumberAction,
    ReplaceAction,
    TrimAction,
)
from app.services.filename_parser import FilenamePattern

# (file name, current tags, position in the list) -> changes. None = leave unchanged
Transform = Callable[[str, TagData, int], TagData]

# First letter of a word. An apostrophe does not start one, so "don't" is safe,
# but may come before the first letter, as in "'til".
_WORD_START = re.compile(r"(?:^|[\s\-_/.&+(\[{\"“])['‘’]?\w")


def change_case(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    text = text.lower()
    if mode == "title":
        return _WORD_START.sub(lambda m: m.group().upper(), text)
    if mode == "sentence":
        return re.sub(r"\w", lambda m: m.group().upper(), text, count=1)
    return text


def trim(text: str) -> str:
    """Remove extra spaces but keep line breaks, which comments may have."""
    return re.sub(r"[^\S\n]+", " ", text).strip()


def build_transform(action: Action, file_count: int) -> Transform:
    """Prepare an action. Raises ValueError if its settings are invalid."""
    if isinstance(action, FilenameAction):
        pattern = FilenamePattern(action.pattern)

        def from_filename(filename: str, _tags: TagData, _index: int) -> TagData:
            found = pattern.parse(Path(filename).stem)
            if found is None:
                raise ValueError("The filename does not match the pattern")
            return found

        return from_filename

    if isinstance(action, NumberAction):
        last = action.start + file_count - 1
        width = max(2, len(str(last))) if action.pad else 1

        def number(_filename: str, _tags: TagData, index: int) -> TagData:
            track = str(action.start + index).zfill(width)
            if action.total:
                track += "/" + str(last).zfill(width)
            return TagData(track_number=track)

        return number

    change = _text_change(action)

    def change_fields(_filename: str, tags: TagData, _index: int) -> TagData:
        current = {f: getattr(tags, f) for f in action.fields}
        return TagData(**{f: change(v) for f, v in current.items() if v})

    return change_fields


def _text_change(
    action: CaseAction | ReplaceAction | TrimAction,
) -> Callable[[str], str]:
    if isinstance(action, CaseAction):
        return lambda text: change_case(text, action.mode)
    if isinstance(action, ReplaceAction):
        flags = 0 if action.match_case else re.IGNORECASE
        find = re.compile(re.escape(action.find), flags)
        # A function, so that "\1" and the like in the new text are taken literally
        return lambda text: find.sub(lambda _: action.replace, text)
    return trim
