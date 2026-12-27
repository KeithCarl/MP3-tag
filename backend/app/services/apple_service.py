"""Apple's iTunes search, for when MusicBrainz has no answer."""
import asyncio
import re
import time

import httpx

from app.config import settings
from app.services.song_match import (
    plain_album, plain_artist, plain_title, same, same_album, same_artist, same_title,
)

_URL = "https://itunes.apple.com/search"
# Apple allows about 20 requests a minute, and answers 403 or 429 if there are more
_PAUSE_SECONDS = 3
_BUSY_PAUSE_SECONDS = 10  # after such a refusal
_BUSY = (403, 429, 503)
_ATTEMPTS = 3
_MAX_REMEMBERED = 30

_lock = asyncio.Lock()
_next_request = float("-inf")
_answers: dict[tuple, list[dict]] = {}


def forget() -> None:
    _answers.clear()


async def _search(entity: str, term: str) -> list[dict]:
    """Raises httpx.HTTPError if Apple doesn't answer."""
    global _next_request
    key = (entity, term)
    params = {"term": term, "media": "music", "entity": entity, "limit": 25}
    headers = {"User-Agent": settings.musicbrainz_user_agent}
    async with _lock, httpx.AsyncClient(timeout=10) as client:
        if key in _answers:
            return _answers[key]
        for _ in range(_ATTEMPTS):
            await asyncio.sleep(max(0, _next_request - time.monotonic()))
            resp = await client.get(_URL, params=params, headers=headers)
            busy = resp.status_code in _BUSY
            _next_request = time.monotonic() + (_BUSY_PAUSE_SECONDS if busy else _PAUSE_SECONDS)
            if not busy:
                break
        resp.raise_for_status()
        if len(_answers) >= _MAX_REMEMBERED:
            del _answers[next(iter(_answers))]
        _answers[key] = resp.json().get("results", [])
        return _answers[key]


async def find_songs(title: str, artist: str) -> list[dict]:
    """Every version of this song that Apple has."""
    return [
        song for song in await _search("song", f"{plain_artist(artist)} {plain_title(title)}")
        if same_title(title, song.get("trackName") or "")
        and same_artist(artist, song.get("artistName") or "")
    ]


async def find_cover(album: str, artist: str) -> tuple[str, str] | None:
    """Addresses of the cover, large and small."""
    albums = [
        a for a in await _search("album", f"{plain_artist(artist)} {plain_album(album)}")
        if same_album(album, a.get("collectionName") or "")
        and same_artist(artist, a.get("artistName") or "")
        and a.get("artworkUrl100")
    ]
    if not albums:
        return None
    # The same edition, if there are several
    best = max(albums, key=lambda a: same(album, a["collectionName"]))
    return tuple(
        re.sub(r"/100x100bb\.jpg$", f"/{size}x{size}bb.jpg", best["artworkUrl100"]) for size in (1200, 200)
    )
