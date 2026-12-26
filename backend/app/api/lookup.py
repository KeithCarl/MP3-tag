"""Find tags for a song. Nothing is saved here."""
import httpx
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from mutagen import MutagenError
from mutagen.mp3 import MP3

from app.dependencies import get_registered_path
from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import bpm_service, genre_service, lyrics_service
from app.services.tag_reader import read_tags

router = APIRouter()

_NAME_NEEDED = LookupResult(note="Needs a title and an artist")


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


@router.get("/genre/{file_id}", response_model=LookupResult)
async def find_genre(file_id: str, first: bool = True):
    """Search MusicBrainz, and else Apple, for the genres of the song. `first`: a new search starts."""
    _, tags, _ = await _read(file_id)
    if not tags.title or not tags.artist:
        return _NAME_NEEDED
    try:
        return await genre_service.find_genre(tags, first)
    except httpx.HTTPError:
        raise HTTPException(502, "MusicBrainz and Apple don't answer. Try again later.")


@router.get("/lyrics/{file_id}", response_model=LookupResult)
async def find_lyrics(file_id: str):
    """Search LRCLIB for the lyrics of the song."""
    _, tags, duration = await _read(file_id)
    if not tags.title or not tags.artist:
        return _NAME_NEEDED
    try:
        return await lyrics_service.find_lyrics(tags, duration)
    except httpx.HTTPError as e:
        raise _lrclib_error(e)
