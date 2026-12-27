"""Find covers online: MusicBrainz knows the albums, the Cover Art Archive the pictures."""
import asyncio
import re

import httpx

from app.config import settings
from app.models.file_info import TagData
from app.models.responses import CoverCandidate, LookupResult
from app.services import apple_service, deezer_service, musicbrainz_service, song_search
from app.services.cover_service import MAX_COVER_BYTES, InvalidCoverError
from app.services.song_match import plain_album, plain_artist, same, same_album

_ARCHIVE_URL = "https://coverartarchive.org/release"
_GROUP_URL = "https://coverartarchive.org/release-group"
_MAX_GROUPS = 3
# The server must not be used to open other addresses, such as those in the home network
_COVER_ADDRESS = re.compile(
    r"https://coverartarchive\.org/release(-group)?/[0-9a-f-]{36}/front-1200"
    r"|https://is\d+-ssl\.mzstatic\.com/image/thumb/[\w./%-]+\.jpg"
    r"|https://[\w-]+\.dzcdn\.net/images/cover/[\w/-]+\.jpg",
    re.IGNORECASE,
)

# Only the last picture is kept: it is saved to every song of an album in turn
_download_lock = asyncio.Lock()
_last_download: tuple[str, bytes] | None = None

_find_lock = asyncio.Lock()
_last_found: tuple[tuple, LookupResult] | None = None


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


async def find_cover(tags: TagData) -> LookupResult:
    """Cover of the album, not of the single."""
    album, artist = tags.album or "", tags.album_artist or tags.artist or ""
    key = (album, artist)

    async def ask_musicbrainz() -> LookupResult:
        quote = musicbrainz_service.quote_query
        data = await song_search.ask_musicbrainz(
            "https://musicbrainz.org/ws/2/release",
            {"query": f"+release:{quote(plain_album(album))} +artist:{quote(plain_artist(artist))}", "limit": 50},
        )
        matches = [
            r for r in data.get("releases", [])
            if same_album(album, r.get("title", "")) and song_search.is_by(r, artist) and r.get("release-group")
        ]
        # Same name first. All editions of an album are one group, with one cover
        matches.sort(key=lambda r: not same(album, r["title"]))
        groups = list(dict.fromkeys(r["release-group"]["id"] for r in matches))
        for group in groups[:_MAX_GROUPS]:
            url = f"{_GROUP_URL}/{group}/front"
            if await _exists(f"{url}-250"):
                return LookupResult(value=f"{url}-1200", thumbnail_url=f"{url}-250")
        return LookupResult(note="No cover known" if groups else "Album not found")

    def result(urls: tuple[str, str] | None) -> LookupResult | None:
        return LookupResult(value=urls[0], thumbnail_url=urls[1]) if urls else None

    async def ask_deezer() -> LookupResult | None:
        return result(await deezer_service.find_cover(album, artist, tags.title or "", tags.artist or ""))

    async def ask_apple() -> LookupResult | None:
        return result(await apple_service.find_cover(album, artist))

    # The songs of an album follow each other
    async with _find_lock:
        global _last_found
        if _last_found is None or _last_found[0] != key:
            # Deezer before Apple, which refuses more often
            found = await song_search.musicbrainz_or_backup(
                ask_musicbrainz, {"Deezer": ask_deezer, "Apple": ask_apple}
            )
            if found.retry:
                return found
            _last_found = key, found
        return _last_found[1]


def forget() -> None:
    global _last_found
    _last_found = None


async def _exists(url: str) -> bool:
    """The archive sends the browser on to the picture, or answers 404."""
    headers = {"User-Agent": settings.musicbrainz_user_agent}
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.head(url, headers=headers)
    if resp.status_code == 404:
        return False
    if not resp.is_redirect:
        resp.raise_for_status()
    return True


def release_cover_url(release_id: str) -> str:
    # 1200 px is sharp enough everywhere; originals can be huge scans
    return f"{_ARCHIVE_URL}/{release_id}/front-1200"


async def download_picture(url: str) -> bytes | None:
    """Download a cover that was found, or None if it is gone. Refuses any other address."""
    global _last_download
    if not _COVER_ADDRESS.fullmatch(url):
        raise InvalidCoverError("This is not the address of a cover")
    async with _download_lock:
        if _last_download and _last_download[0] == url:
            return _last_download[1]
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
        _last_download = (url, bytes(data))
        return _last_download[1]
