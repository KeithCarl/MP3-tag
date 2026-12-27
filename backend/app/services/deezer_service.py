"""Deezer's search, for covers. It needs no key and allows 50 requests per 5 seconds."""
import asyncio

import httpx

from app.config import settings
from app.services.song_match import (
    plain_album, plain_artist, plain_title, same, same_album, same_artist, same_title,
)

_URL = "https://api.deezer.com/search"
_QUOTA_ERROR = 4
_BUSY_PAUSE_SECONDS = 5


async def _search(path: str, query: str) -> list[dict]:
    """Raises httpx.HTTPError if Deezer doesn't answer."""
    headers = {"User-Agent": settings.musicbrainz_user_agent}
    error: dict = {}
    async with httpx.AsyncClient(timeout=10) as client:
        for attempt in range(2):
            if attempt:
                await asyncio.sleep(_BUSY_PAUSE_SECONDS)
            resp = await client.get(_URL + path, params={"q": query, "limit": 50}, headers=headers)
            resp.raise_for_status()
            # Errors also come with status 200
            answer = resp.json()
            error = answer.get("error") or {}
            if error.get("code") != _QUOTA_ERROR:
                break
    if error:
        raise httpx.HTTPError(f"Deezer: {error.get('message')}")
    return answer.get("data") or []


async def find_cover(album: str, artist: str, title: str, song_artist: str) -> tuple[str, str] | None:
    """Addresses of the cover, large and small."""
    albums = [
        a for a in await _search("/album", f"{plain_artist(artist)} {plain_album(album)}")
        if same_artist(artist, (a.get("artist") or {}).get("name") or "")
    ]
    found = _best(album, albums)
    if not found and title and song_artist:
        # A collection is not filed under the artist of the song, but the song is on it
        songs = await _search("", f"{plain_artist(song_artist)} {plain_title(title)} {plain_album(album)}")
        found = _best(album, [
            s.get("album") or {} for s in songs
            # The short title is without extras, such as (From "Top Gun")
            if any(same_title(title, s.get(name) or "") for name in ("title", "title_short"))
            and same_artist(song_artist, (s.get("artist") or {}).get("name") or "")
        ])
    return found


def _best(album: str, albums: list[dict]) -> tuple[str, str] | None:
    matches = [
        a for a in albums
        if same_album(album, a.get("title") or "") and a.get("cover_xl") and a.get("cover_medium")
    ]
    if not matches:
        return None
    # The same edition, if there are several
    best = max(matches, key=lambda a: same(album, a["title"]))
    return best["cover_xl"], best["cover_medium"]
