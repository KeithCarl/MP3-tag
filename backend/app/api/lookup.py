"""Find tags for a song. Nothing is saved here."""
import httpx
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from mutagen import MutagenError
from mutagen.mp3 import MP3

from app.dependencies import get_registered_path
from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import (
    album_artist_service,
    album_service,
    bpm_service,
    cover_art_service,
    genre_service,
    lyrics_service,
    song_search,
    year_service,
)
from app.services.tag_reader import read_tags

router = APIRouter()


async def _read(file_id: str) -> tuple[str, TagData, float]:
    path = get_registered_path(file_id)
    try:
        tags, _ = await run_in_threadpool(read_tags, path)
        audio = await run_in_threadpool(MP3, path)
    except MutagenError as e:
        raise HTTPException(422, f"Could not read this file: {e}")
    return path, tags, audio.info.length


def _lrclib_error(e: httpx.HTTPError) -> HTTPException:
    status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
    if status in (429, 503):
        return HTTPException(502, "LRCLIB is busy. Try again later.")
    return HTTPException(502, f"Could not reach LRCLIB: {status or type(e).__name__}")


@router.get("/bpm/{file_id}", response_model=LookupResult)
async def find_bpm(file_id: str):
    """Listen to the song to find its BPM."""
    path, _, duration = await _read(file_id)
    try:
        return await bpm_service.find_bpm(path, duration)
    except bpm_service.BpmUnavailableError:
        raise HTTPException(501, "BPM is not available on this server")
    except ValueError as e:
        raise HTTPException(422, str(e))


async def _search(file_id: str, first: bool, needs: tuple[str, ...], find) -> LookupResult:
    """`first`: a new search starts, so the websites are asked again."""
    _, tags, _ = await _read(file_id)
    if not all(getattr(tags, field) for field in needs):
        return LookupResult(note=f"Needs {' and '.join(needs)}")
    if first:
        song_search.start_new_search()
        cover_art_service.forget()
    try:
        return await find(tags)
    except httpx.HTTPError:
        raise HTTPException(502, "The music websites don't answer. Try again later.")


@router.get("/genre/{file_id}", response_model=LookupResult)
async def find_genre(file_id: str, first: bool = True):
    """Search MusicBrainz, and else Deezer or Apple, for the genres of the song."""
    return await _search(file_id, first, ("title", "artist"), genre_service.find_genre)


@router.get("/year/{file_id}", response_model=LookupResult)
async def find_year(file_id: str, first: bool = True):
    """Search MusicBrainz, and else Apple, for the year the song first came out."""
    return await _search(file_id, first, ("title", "artist"), year_service.find_year)


@router.get("/album/{file_id}", response_model=LookupResult)
async def find_album(file_id: str, first: bool = True):
    """Search MusicBrainz, and else Deezer, for the original album of the song. If not found, use the folder name."""
    path = get_registered_path(file_id)
    return await _search(file_id, first, ("title", "artist"), lambda tags: album_service.find_album(tags, path))


@router.get("/album_artist/{file_id}", response_model=LookupResult)
async def find_album_artist(file_id: str, first: bool = True):
    """Search MusicBrainz, and else Deezer, for the artist of the album. If not found, that of the song."""
    return await _search(file_id, first, ("artist",), album_artist_service.find_album_artist)


@router.get("/cover/{file_id}", response_model=LookupResult)
async def find_cover(file_id: str, first: bool = True):
    """Search for the cover of the album. The value is its address, for /covers/{id}/from-address."""
    return await _search(file_id, first, ("album", "artist"), cover_art_service.find_cover)


@router.get("/lyrics/{file_id}", response_model=LookupResult)
async def find_lyrics(file_id: str):
    """Search LRCLIB for the lyrics of the song."""
    _, tags, duration = await _read(file_id)
    if not tags.title or not tags.artist:
        return LookupResult(note="Needs title and artist")
    try:
        return await lyrics_service.find_lyrics(tags, duration)
    except httpx.HTTPError as e:
        raise _lrclib_error(e)
