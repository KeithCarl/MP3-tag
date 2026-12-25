"""Read tags from file names, using the same {tokens} as renaming."""
import re
from functools import cache

from app.models.file_info import TagData

# Name in a pattern -> TagData field
TOKENS = {
    "artist": "artist",
    "title": "title",
    "album": "album",
    "album_artist": "album_artist",
    "track": "track_number",
    "disc": "disc_number",
    "year": "year",
    "genre": "genre",
    "composer": "composer",
}
SKIP = "skip"

# These only match numbers, so "{track} {title}" splits in the right place
_NUMERIC = {
    "track": re.compile(r"\d{1,3}"),
    "disc": re.compile(r"\d{1,2}"),
    "year": re.compile(r"\d{4}"),
}


class FilenamePattern:
    """A pattern such as "{track} - {artist} - {title}". Raises ValueError if invalid."""

    def __init__(self, pattern: str) -> None:
        pattern = re.sub(r"\.mp3$", "", pattern.strip(), flags=re.IGNORECASE)
        # Odd positions are token names, even positions the text between them
        pieces = re.split(r"\{(\w*)\}", pattern)
        self._parts: list[tuple[str | None, re.Pattern | None]] = []
        tokens = pieces[1::2]
        for i, piece in enumerate(pieces):
            if i % 2:
                self._parts.append((piece, _NUMERIC.get(piece)))
            elif piece:
                # Any amount of space in the pattern matches any amount in the name
                literal = r"\s+".join(re.escape(p) for p in re.split(r"\s+", piece))
                self._parts.append((None, re.compile(literal)))
        self._check(tokens)

    def _check(self, tokens: list[str]) -> None:
        for token in tokens:
            if token not in TOKENS and token != SKIP:
                raise ValueError(f"Unknown token {{{token}}}")
            if token != SKIP and tokens.count(token) > 1:
                raise ValueError(f"{{{token}}} is used more than once")
        if not any(t != SKIP for t in tokens):
            raise ValueError("Use at least one token, such as {title}")
        for (a, a_re), (b, b_re) in zip(self._parts, self._parts[1:]):
            if a and b and not a_re and not b_re:
                raise ValueError(f"Put some text between {{{a}}} and {{{b}}}")

    def parse(self, stem: str) -> TagData | None:
        """Tags found in a file name without extension, or None if it does not match."""

        # Remembering failed positions keeps this fast for any pattern, unlike one
        # big regex, which could take forever on a name with many separators.
        @cache
        def match(part: int, pos: int) -> tuple[str, ...] | None:
            if part == len(self._parts):
                return () if pos == len(stem) else None
            token, regex = self._parts[part]
            if token is None:
                found = regex.match(stem, pos)
                return match(part + 1, found.end()) if found else None
            ends = range(pos + 1, len(stem) + 1)
            # Text takes as little as possible, numbers as many digits as possible
            for end in reversed(ends) if regex else ends:
                if regex and not regex.fullmatch(stem, pos, end):
                    continue
                rest = match(part + 1, end)
                if rest is not None:
                    return (stem[pos:end], *rest)
            return None

        values = match(0, 0)
        if values is None:
            return None
        names = [token for token, _ in self._parts if token]
        return TagData(
            **{
                TOKENS[name]: value.strip() or None
                for name, value in zip(names, values)
                if name != SKIP
            }
        )
