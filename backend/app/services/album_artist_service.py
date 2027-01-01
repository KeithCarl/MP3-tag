"""The artist of the whole album, such as "Various Artists" for a collection."""
from collections import Counter

from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import deezer_service, song_search
from app.services.song_match import plain_artist, same, same_album, without_guests


def _own_spelling(name: str, artist: str) -> str:
    """The user's "Jay-Z" instead of the website's "JAŸ-Z", so that both tags are equal."""
    return next((own for own in (artist, plain_artist(artist)) if same(own, name)), name)


async def find_album_artist(tags: TagData) -> LookupResult:
    """The artist of the song if the album is not known or not found (the owner's choice)."""
    if tags.title and tags.album:
        result = await _search(tags)
        if result.value:
            return result
    else:
        result = LookupResult(note="No title" if tags.album else "No album")
    return LookupResult(
        value=without_guests(tags.artist or ""),
        note=f"Artist of the song. {result.note}",
        retry=result.retry,
    )


async def _search(tags: TagData) -> LookupResult:
    title, artist, album = tags.title or "", tags.artist or "", tags.album or ""

    async def ask_musicbrainz() -> LookupResult:
        recordings, _ = await song_search.find_recordings(tags)
        releases = {
            r.get("id"): r for recording in recordings for r in recording.get("releases") or []
            if same_album(album, r.get("title", "")) and r.get("artist-credit")
        }.values()
        # The same edition, if there are several
        releases = [r for r in releases if same(album, r["title"])] or releases
        names = Counter(
            "".join(c.get("name", "") + c.get("joinphrase", "") for c in r["artist-credit"]) for r in releases
        )
        if not names:
            return LookupResult(note="Album not found")
        return LookupResult(value=_own_spelling(names.most_common(1)[0][0], artist))

    async def ask_deezer() -> LookupResult | None:
        name = await deezer_service.find_album_artist(album, artist, title)
        return LookupResult(value=_own_spelling(name, artist)) if name else None

    return await song_search.musicbrainz_or_backup(ask_musicbrainz, {"Deezer": ask_deezer})
