"""Compare songs by name, to recognise a song in an online database."""
import re
import unicodedata

# "Song (Remastered 2011)", "Song - Live": the same song, but filed under "Song"
_VERSION = r"(?:\d{4} )?(?:digital )?(?:re-?master(?:ed)?|live|mono|stereo|deluxe|bonus|single|album|radio|original|explicit)"
_SUFFIX = re.compile(rf"\s*(?:[(\[]{_VERSION}\b[^)\]]*[)\]]|\s-\s{_VERSION}\b.*)\s*$", re.IGNORECASE)
_FEATURING = re.compile(r"\s*[(\[]?\b(?:feat|ft|featuring)\b\.?\s.*$", re.IGNORECASE)


def plain_title(title: str) -> str:
    """Title without guests and version, such as "(feat. X)" and "- 2011 Remaster"."""
    short = _SUFFIX.sub("", _FEATURING.sub("", title)).strip()
    return short or title


def without_guests(artist: str) -> str:
    """Artist without "feat. X"; keeps names such as "AC/DC" whole."""
    return _FEATURING.sub("", artist).strip() or artist


def plain_artist(artist: str) -> str:
    """Only the main artist."""
    short = re.split(r"\s*[;/\x00\n]\s*", _FEATURING.sub("", artist))[0].strip()
    return short or artist


def _letters(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("&", " and "))
    return "".join(c for c in re.sub(r"^\s*the\s+", "", text) if c.isalnum())


def same(a: str, b: str) -> bool:
    """Equal, apart from case, accents, punctuation and a leading "The"."""
    if a.strip().casefold() == b.strip().casefold():
        return True
    # Names without any letters, such as "!!!", are only equal if written the same
    return bool(_letters(a)) and _letters(a) == _letters(b)


def same_title(a: str, b: str) -> bool:
    return same(a, b) or same(plain_title(a), plain_title(b))


def same_artist(a: str, b: str) -> bool:
    return same(a, b) or same(plain_artist(a), plain_artist(b))


_DISC = re.compile(r"[\s,-]*[(\[]?\b(?:disc|disk|cd)\s*\d+\b[)\]]?\s*$", re.IGNORECASE)

# "8 Mile (Music From The Motion Picture)", "Top Gun - Original Soundtrack"
_SOUNDTRACK = re.compile(
    r"\s*(?:[(\[]|\s-\s|:\s)[^()\[\]]*\b(?:soundtrack|motion picture|music from)\b.*$", re.IGNORECASE
)


def plain_album(album: str) -> str:
    """Album without version, disc number and "(Original Soundtrack)"."""
    short = _SOUNDTRACK.sub("", _DISC.sub("", album)).strip()
    return plain_title(short or album)


def same_album(a: str, b: str) -> bool:
    """Also if one of them leaves out the subtitle: "ABBA Gold" and "ABBA Gold: Greatest Hits"."""
    a, b = plain_album(a), plain_album(b)
    return same(a, b) or same(a.split(":")[0], b) or same(a, b.split(":")[0])
