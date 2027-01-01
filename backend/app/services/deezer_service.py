"""Deezer's search, for covers, genres and album artists. It needs no key and allows 50 requests per 5 seconds."""
import asyncio

import httpx

from app.config import settings
from app.services.song_match import (
    plain_album, plain_artist, plain_title, same, same_album, same_artist, same_title,
)

_URL = "https://api.deezer.com"
_QUOTA_ERROR = 4
_BUSY_PAUSE_SECONDS = 5
_MAX_REMEMBERED = 60
_MAX_ALBUMS = 3
_MAX_ALBUMS_OF_SONG = 8
# These say nothing about the music
_NO_GENRES = {"", "All", "Films/Games", "Film Scores", "Game Scores", "Soundtracks", "Kids"}
# Some programs read "/" as the start of the next genre
_NAMES = {"Rap/Hip Hop": "Hip Hop"}

_lock = asyncio.Lock()
_answers: dict[tuple, dict] = {}


def forget() -> None:
    _answers.clear()


async def _get(path: str, **params: str | int) -> dict:
    """Raises httpx.HTTPError if Deezer doesn't answer."""
    key = (path, *params.values())
    headers = {"User-Agent": settings.musicbrainz_user_agent}
    error: dict = {}
    async with _lock, httpx.AsyncClient(timeout=10) as client:
        if key in _answers:
            return _answers[key]
        for attempt in range(2):
            if attempt:
                await asyncio.sleep(_BUSY_PAUSE_SECONDS)
            resp = await client.get(_URL + path, params=params, headers=headers)
            resp.raise_for_status()
            # Errors also come with status 200
            answer = resp.json()
            error = answer.get("error") or {}
            if error.get("code") != _QUOTA_ERROR:
                break
        if error:
            raise httpx.HTTPError(f"Deezer: {error.get('message')}")
        if len(_answers) >= _MAX_REMEMBERED:
            del _answers[next(iter(_answers))]
        _answers[key] = answer
        return answer


async def _search_albums(album: str, artist: str) -> list[dict]:
    answer = await _get("/search/album", q=f"{plain_artist(artist)} {plain_album(album)}", limit=50)
    return [
        a for a in answer.get("data") or []
        if same_artist(artist, (a.get("artist") or {}).get("name") or "")
    ]


async def _search_albums_with_song(title: str, artist: str, album: str = "") -> list[dict]:
    """A collection is not filed under the artist of the song, but the song is on it."""
    query = f"{plain_artist(artist)} {plain_title(title)} {plain_album(album)}".strip()
    answer = await _get("/search", q=query, limit=50)
    return [
        s.get("album") or {} for s in answer.get("data") or []
        # The short title is without extras, such as (From "Top Gun")
        if any(same_title(title, s.get(name) or "") for name in ("title", "title_short"))
        and same_artist(artist, (s.get("artist") or {}).get("name") or "")
    ]


async def find_cover(album: str, artist: str, title: str, song_artist: str) -> tuple[str, str] | None:
    """Addresses of the cover, large and small."""
    found = _best(album, await _search_albums(album, artist))
    if not found and title and song_artist:
        found = _best(album, await _search_albums_with_song(title, song_artist, album))
    return (found["cover_xl"], found["cover_medium"]) if found else None


async def find_album_artist(album: str, artist: str, title: str) -> str | None:
    # By song first: this artist can have another album with the name of a collection
    if on := _best(album, await _search_albums_with_song(title, artist, album)):
        return ((await _get(f"/album/{on['id']}")).get("artist") or {}).get("name")
    found = _best(album, await _search_albums(album, artist))
    return found["artist"]["name"] if found else None


async def find_albums(title: str, artist: str) -> list[dict]:
    """Details of the best known albums with this song."""
    ids = dict.fromkeys(a["id"] for a in await _search_albums_with_song(title, artist) if a.get("id"))
    return [await _get(f"/album/{id_}") for id_ in list(ids)[:_MAX_ALBUMS_OF_SONG]]


async def find_genres(title: str, artist: str, album: str) -> list[str]:
    """Genres of the album, or if it is not there, of another one with this song."""
    albums = await _search_albums_with_song(title, artist, album) if album else []
    on = _best(album, albums) if album else None
    if not on:
        albums = await _search_albums_with_song(title, artist)
    for found in [*([on] if on else []), *albums][:_MAX_ALBUMS]:
        genres = (await _get(f"/album/{found['id']}")).get("genres") or {}
        names = [g.get("name") or "" for g in genres.get("data") or []]
        if names := [_NAMES.get(n, n) for n in names if n not in _NO_GENRES]:
            return names
    return []


def _best(album: str, albums: list[dict]) -> dict | None:
    matches = [
        a for a in albums
        if same_album(album, a.get("title") or "") and a.get("cover_xl") and a.get("cover_medium")
    ]
    # The same edition, if there are several
    return max(matches, key=lambda a: same(album, a["title"]), default=None)
