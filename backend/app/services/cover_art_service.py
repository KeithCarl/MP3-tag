"""Find covers online: MusicBrainz knows the albums, the Cover Art Archive the pictures."""
import asyncio

import httpx

from app.config import settings
from app.models.responses import CoverCandidate
from app.services import musicbrainz_service
from app.services.cover_service import MAX_COVER_BYTES, InvalidCoverError

_ARCHIVE_URL = "https://coverartarchive.org/release"

# Only the last picture is kept: it is saved to every song of an album in turn
_download_lock = asyncio.Lock()
_last_download: tuple[str, bytes] | None = None


async def search_covers(
    album: str, artist: str | None, limit: int = 12
) -> list[CoverCandidate]:
    quote = musicbrainz_service.quote_query
    query = f"release:{quote(album)}"
    if artist:
        query += f" AND artist:{quote(artist)}"
    data = await musicbrainz_service._mb_get(
        "https://musicbrainz.org/ws/2/release",
        {"query": query, "fmt": "json", "limit": limit},
    )
    return [
        CoverCandidate(
            release_id=r["id"],
            title=r.get("title", ""),
            artist="".join(
                c.get("name", "") + c.get("joinphrase", "")
                for c in r.get("artist-credit", [])
            ),
            year=(r.get("date") or "")[:4] or None,
            country=r.get("country"),
            thumbnail_url=f"{_ARCHIVE_URL}/{r['id']}/front-250",
        )
        for r in data.get("releases", [])
    ]


async def download_cover(release_id: str) -> bytes | None:
    """Download the front cover of a release, or None if the archive has none."""
    global _last_download
    async with _download_lock:
        if _last_download and _last_download[0] == release_id:
            return _last_download[1]
        # 1200 px is sharp enough everywhere; originals can be huge scans
        url = f"{_ARCHIVE_URL}/{release_id}/front-1200"
        headers = {"User-Agent": settings.musicbrainz_user_agent}
        async with (
            httpx.AsyncClient(follow_redirects=True, timeout=30) as client,
            client.stream("GET", url, headers=headers) as resp,
        ):
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = bytearray()
            async for chunk in resp.aiter_bytes():
                data += chunk
                if len(data) > MAX_COVER_BYTES:
                    raise InvalidCoverError("The picture is larger than 10 MB")
        _last_download = (release_id, bytes(data))
        return _last_download[1]
