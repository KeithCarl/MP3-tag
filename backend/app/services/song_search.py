"""Shared by the searches for genre, year, album artist and cover: MusicBrainz first, others as backup."""
import asyncio
import time
from collections.abc import Awaitable, Callable

import httpx

from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import apple_service, deezer_service, musicbrainz_service
from app.services.song_match import plain_artist, plain_title, same_artist, same_title

RECORDING_URL = "https://musicbrainz.org/ws/2/recording"
PAGE_SIZE = 100  # the most MusicBrainz gives
# How long to keep trying for one answer, and how long to leave a busy MusicBrainz alone
_PATIENCE_SECONDS = 30
_REST_SECONDS = 120
# Genre, year and album artist use the same search, and one may be some songs ahead of the other
_MAX_REMEMBERED = 30

_rest_until = float("-inf")
_recordings: dict[tuple, tuple[list[dict], bool]] = {}
_lock = asyncio.Lock()


class RestingError(httpx.HTTPError):
    """MusicBrainz was busy a moment ago, so it is not asked."""


def start_new_search() -> None:
    """Ask the websites again, also what they answered or refused before."""
    global _rest_until
    _rest_until = float("-inf")
    _recordings.clear()
    apple_service.forget()
    deezer_service.forget()


async def ask_musicbrainz(url: str, params: dict) -> dict:
    if time.monotonic() < _rest_until:
        raise RestingError("MusicBrainz is busy")
    return await musicbrainz_service._mb_get(url, {**params, "fmt": "json"}, _PATIENCE_SECONDS)


def is_by(entity: dict, artist: str) -> bool:
    """Whether this song or album is by this artist, alone or with others."""
    credits = entity.get("artist-credit") or []
    full = "".join(c.get("name", "") + c.get("joinphrase", "") for c in credits)
    return any(same_artist(artist, name) for name in [full, *(c.get("name", "") for c in credits)])


async def find_recordings(tags: TagData, extra: str = "") -> tuple[list[dict], bool]:
    """The recordings of this song, and whether there are more than were given."""
    quote = musicbrainz_service.quote_query
    title, artist, album = tags.title or "", tags.artist or "", tags.album or ""
    # "+" is required; the album only puts recordings from that album first
    query = f"+recording:{quote(plain_title(title))} +artist:{quote(plain_artist(artist))}"
    if album:
        query += f" release:{quote(plain_title(album))}"
    key = (title, artist, album, extra)
    async with _lock:
        if key not in _recordings:
            data = await ask_musicbrainz(RECORDING_URL, {"query": query + extra, "limit": PAGE_SIZE})
            found = data.get("recordings", [])
            matches = [r for r in found if same_title(title, r.get("title", "")) and is_by(r, artist)]
            if len(_recordings) >= _MAX_REMEMBERED:
                del _recordings[next(iter(_recordings))]
            _recordings[key] = matches, data.get("count", 0) > len(found)
        return _recordings[key]


async def musicbrainz_or_backup(
    ask_first: Callable[[], Awaitable[LookupResult]],
    backups: dict[str, Callable[[], Awaitable[LookupResult | None]]],
    is_good: Callable[[LookupResult], bool] = lambda result: True,
) -> LookupResult:
    """
    The backups, by name, are asked in turn if MusicBrainz gives nothing good. After
    MusicBrainz was busy, it is left alone for a while. Raises httpx.HTTPError if none answers.
    """
    global _rest_until
    problem: httpx.HTTPError | None = None
    result = LookupResult()
    try:
        result = await ask_first()
    except httpx.HTTPError as e:
        problem = e
        if not isinstance(e, RestingError):
            _rest_until = time.monotonic() + _REST_SECONDS
    if result.value and is_good(result):
        return result

    without, busy = [], ["MusicBrainz"] if problem else []
    for name, ask in backups.items():
        try:
            backup = await ask()
        except httpx.HTTPError:
            busy.append(name)
            continue
        if backup:
            backup.note = f"From {name}"
            return backup
        without.append(name)
    if problem and not without:
        raise problem
    if problem:
        verb = "is" if len(busy) == 1 else "are"
        note = f"Not at {' or '.join(without)}, and {' and '.join(busy)} {verb} busy"
        return LookupResult(note=note, retry=True)
    return result
