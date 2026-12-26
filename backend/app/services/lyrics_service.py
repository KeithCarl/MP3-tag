"""Lyrics from LRCLIB, a free database. Its rules: https://lrclib.net/docs"""
import asyncio
import random
import time

import httpx

from app.config import settings
from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services.song_match import plain_artist, plain_title, same_artist, same_title

_URL = "https://lrclib.net/api"
# Another length means another version, whose times would be wrong
_MAX_DIFFERENCE_SECONDS = 3
_MAX_DURATION = 3600
_PAUSE_SECONDS = 0.3
_MAX_WAIT_SECONDS = 60

_lock = asyncio.Lock()
_last_request = 0.0


async def _get(path: str, params: dict) -> dict | list | None:
    """One request at a time, with a pause between them. None if there is no match."""
    global _last_request
    async with _lock, httpx.AsyncClient(timeout=20) as client:
        for attempt in range(3):
            await asyncio.sleep(max(0, _last_request + _PAUSE_SECONDS - time.monotonic()))
            # The name of this app, also used for MusicBrainz
            headers = {"User-Agent": settings.musicbrainz_user_agent}
            resp = await client.get(f"{_URL}/{path}", params=params, headers=headers)
            _last_request = time.monotonic()
            if resp.status_code not in (429, 503) or attempt == 2:
                break
            wait = resp.headers.get("Retry-After", "")
            seconds = int(wait) if wait.isdecimal() else 2
            if seconds > _MAX_WAIT_SECONDS:
                break
            await asyncio.sleep(seconds * random.uniform(1, 1.3))
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()


async def find_lyrics(tags: TagData, duration: float) -> LookupResult:
    """Lyrics with times if there are any, else plain ones."""
    title, artist = tags.title or "", tags.artist or ""
    if not 1 <= duration <= _MAX_DURATION:
        return LookupResult(note="Too short or too long")

    def fits(song: dict) -> bool:
        return (
            same_title(title, song.get("trackName") or "")
            and same_artist(artist, song.get("artistName") or "")
            and abs((song.get("duration") or 0) - duration) <= _MAX_DIFFERENCE_SECONDS
        )

    params = {"track_name": title, "artist_name": artist, "duration": round(duration)}
    if tags.album:
        params["album_name"] = tags.album
    exact = await _get("get", params)
    songs = [exact] if exact and fits(exact) else []
    if not songs or not (songs[0].get("syncedLyrics") or songs[0].get("instrumental")):
        found = await _get(
            "search", {"track_name": plain_title(title), "artist_name": plain_artist(artist)}
        )
        others = [s for s in found or [] if fits(s)]
        songs += sorted(others, key=lambda s: abs(s["duration"] - duration))

    for kind in ("syncedLyrics", "plainLyrics"):
        for song in songs:
            if text := (song.get(kind) or "").strip():
                return LookupResult(value=text, note="" if kind == "syncedLyrics" else "Without times")
    if any(song.get("instrumental") for song in songs):
        return LookupResult(note="Instrumental, no lyrics")
    return LookupResult(note="No lyrics found")
