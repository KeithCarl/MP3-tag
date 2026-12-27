import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.dependencies import get_registered_path
from app.models.requests import CoverFromAddressRequest, CoverFromReleaseRequest
from app.models.responses import CoverCandidate
from app.services import cover_art_service, cover_service
from app.services.cover_service import MAX_COVER_BYTES, InvalidCoverError

router = APIRouter()


async def _save(path: str, data: bytes, backup: bool) -> None:
    try:
        await run_in_threadpool(cover_service.write_cover, path, data, backup)
    except InvalidCoverError as e:
        raise HTTPException(415, str(e))
    except Exception as e:
        raise HTTPException(500, f"Failed to save cover: {e}")


# Must come before "/{file_id}", which would otherwise match "search"
@router.get("/search", response_model=list[CoverCandidate])
async def search_covers(
    album: str = Query(..., min_length=1), artist: str | None = Query(None)
):
    """Search online for albums whose cover can be used."""
    try:
        return await cover_art_service.search_covers(album, artist)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Could not search MusicBrainz: {e or type(e).__name__}")


@router.get("/{file_id}")
def get_cover(file_id: str, download: bool = False):
    """Return the embedded cover picture."""
    data = cover_service.read_cover(get_registered_path(file_id))
    if data is None:
        raise HTTPException(404, "This file has no cover")
    mime = cover_service.detect_mime(data)
    if mime is None:
        raise HTTPException(415, "The cover is not a JPEG or PNG picture")
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
    if download:
        extension = "png" if mime == "image/png" else "jpg"
        headers["Content-Disposition"] = f'attachment; filename="cover.{extension}"'
    return Response(data, media_type=mime, headers=headers)


@router.put("/{file_id}", status_code=204)
async def put_cover(file_id: str, request: Request, backup: bool = True):
    """Set the cover. The request body is the JPEG or PNG file itself."""
    path = get_registered_path(file_id)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_COVER_BYTES:
            raise HTTPException(413, "The picture is larger than 10 MB")
    await _save(path, bytes(data), backup)


@router.delete("/{file_id}", status_code=204)
def delete_cover(file_id: str, backup: bool = True):
    """Remove the cover; other embedded pictures are kept."""
    path = get_registered_path(file_id)
    try:
        cover_service.write_cover(path, None, backup)
    except Exception as e:
        raise HTTPException(500, f"Failed to remove cover: {e}")


async def _download_and_save(file_id: str, url: str, backup: bool) -> None:
    path = get_registered_path(file_id)
    try:
        data = await cover_art_service.download_picture(url)
    except InvalidCoverError as e:
        raise HTTPException(415, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Could not download the cover: {e or type(e).__name__}")
    if data is None:
        raise HTTPException(404, "No cover found for this album")
    await _save(path, data, backup)


@router.post("/{file_id}/from-release", status_code=204)
async def cover_from_release(file_id: str, request: CoverFromReleaseRequest):
    """Download the front cover of a MusicBrainz release and save it to the file."""
    url = cover_art_service.release_cover_url(str(request.release_id))
    await _download_and_save(file_id, url, request.backup)


@router.post("/{file_id}/from-address", status_code=204)
async def cover_from_address(file_id: str, request: CoverFromAddressRequest):
    """Download a cover found by /lookup/cover and save it to the file."""
    await _download_and_save(file_id, request.url, request.backup)
