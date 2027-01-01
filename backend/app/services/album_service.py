"""The original album of a song, for songs without an album tag."""
import re
from pathlib import Path

import httpx

from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import deezer_service, song_search
from app.services.song_match import plain_title, same_artist

_ONLY_ALBUMS = " +primarytype:album +status:official"
_NO_DATE = "9999"
# A live version is not on the original album, and there can be many concerts
_LIVE = re.compile(r"(?:[(\[]|\s-\s)[^()\[\]]*\blive\b", re.IGNORECASE)


def _rank(release: dict, artist: str) -> int:
    """0 for an album of the artist, more for collections and the like."""
    kinds = set(release["release-group"].get("secondary-types") or [])
    if not song_search.is_by(release, artist):
        return 3
    if not kinds:
        return 0
    return 1 if kinds <= {"Compilation", "Soundtrack"} else 2


def _album_of_folder(path: str) -> str:
    """Album from a folder named "Artist - Album", else empty."""
    _, _, album = Path(path).parent.name.partition(" - ")
    return album.strip()


async def find_album(tags: TagData, path: str) -> LookupResult:
    """The name of the folder is used if no website has the album (the owner's choice)."""
    folder_album = _album_of_folder(path)
    try:
        result = await _search(tags)
    except httpx.HTTPError:
        if not folder_album:
            raise
        result = LookupResult(note="The music websites don't answer", retry=True)
    if result.value or not folder_album:
        return result
    return LookupResult(value=folder_album, note=f"From the folder name. {result.note}", retry=result.retry)


async def _search(tags: TagData) -> LookupResult:
    title, artist = tags.title or "", tags.artist or ""
    if _LIVE.search(title):
        return LookupResult(note="Live version, can be from any concert")

    async def ask_musicbrainz() -> LookupResult:
        recordings, _ = await song_search.find_recordings(tags, _ONLY_ALBUMS)
        # All editions of an album are one group
        albums: dict[str, tuple[int, str, str]] = {}
        for release in (r for recording in recordings for r in recording.get("releases") or []):
            group = release.get("release-group") or {}
            if group.get("primary-type") != "Album" or release.get("status") != "Official":
                continue
            name = group.get("title") or release.get("title") or ""
            found = _rank(release, artist), release.get("date") or _NO_DATE, name
            albums[group["id"]] = min(found, albums.get(group["id"], found))
        if not albums:
            return LookupResult(note="Album not found")
        rank, _, name = min(albums.values())
        return LookupResult(value=name, note="No album of the artist, but a collection" if rank else "")

    async def ask_deezer() -> LookupResult | None:
        albums = [
            a for a in await deezer_service.find_albums(title, artist)
            if a.get("record_type") == "album" and same_artist(artist, (a.get("artist") or {}).get("name") or "")
        ]
        if not albums:
            return None
        first = min(albums, key=lambda a: a.get("release_date") or _NO_DATE)
        return LookupResult(value=plain_title(first["title"]))

    return await song_search.musicbrainz_or_backup(
        ask_musicbrainz, {"Deezer": ask_deezer}, lambda result: not result.note
    )
