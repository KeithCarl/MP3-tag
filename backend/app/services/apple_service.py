"""Genre of a song from Apple's iTunes search, for when MusicBrainz has no answer."""
import asyncio
import time

import httpx

from app.config import settings
from app.services.song_match import plain_artist, plain_title, same_artist, same_title

_URL = "https://itunes.apple.com/search"
# Apple allows about 20 requests a minute, and answers 403 or 429 if there are more
_PAUSE_SECONDS = 3
_BUSY = (403, 429, 503)
_ATTEMPTS = 3
# These say nothing about the song
_NO_GENRES = {"", "music", "other"}

_lock = asyncio.Lock()
_last_request = float("-inf")


async def find_genre(title: str, artist: str) -> str | None:
    """None if Apple doesn't know the song. Raises httpx.HTTPError if it doesn't answer."""
    global _last_request
    params = {
        "term": f"{plain_artist(artist)} {plain_title(title)}",
        "media": "music", "entity": "song", "limit": 25,
    }
    headers = {"User-Agent": settings.musicbrainz_user_agent}
    async with _lock, httpx.AsyncClient(timeout=10) as client:
        for _ in range(_ATTEMPTS):
            await asyncio.sleep(max(0, _last_request + _PAUSE_SECONDS - time.monotonic()))
            resp = await client.get(_URL, params=params, headers=headers)
            _last_request = time.monotonic()
            if resp.status_code not in _BUSY:
                break
        resp.raise_for_status()

    for song in resp.json().get("results", []):
        genre = song.get("primaryGenreName") or ""
        if (
            same_title(title, song.get("trackName") or "")
            and same_artist(artist, song.get("artistName") or "")
            and genre.casefold() not in _NO_GENRES
        ):
            return genre
    return None
