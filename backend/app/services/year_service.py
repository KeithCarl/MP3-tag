"""The year a song first came out, also when it is on a later album."""
from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import apple_service, song_search

# Each time only earlier recordings are asked for, so this is rarely needed more than once
_MAX_STEPS = 3
_NO_YEAR = 9999


def _first_year(dates: list[str | None]) -> int:
    years = [int(d[:4]) for d in dates if d and d[:4].isdecimal() and len(d) >= 4]
    return min((y for y in years if y >= 1000), default=_NO_YEAR)


async def find_year(tags: TagData) -> LookupResult:
    async def ask_musicbrainz() -> LookupResult:
        recordings, more = await song_search.find_recordings(tags)
        if not recordings:
            return LookupResult(note="Song not found")
        year = _first_year([r.get("first-release-date") for r in recordings])
        # A famous song has hundreds of recordings, and the first one may not be in the answer
        for _ in range(_MAX_STEPS):
            if not more:
                break
            earlier = f" +firstreleasedate:[1000 TO {year - 1}]"
            recordings, more = await song_search.find_recordings(tags, earlier)
            found = _first_year([r.get("first-release-date") for r in recordings])
            if found >= year:
                break
            year = found
        if year == _NO_YEAR:
            return LookupResult(note="No year known")
        return LookupResult(value=str(year))

    async def ask_apple() -> LookupResult | None:
        songs = await apple_service.find_songs(tags.title or "", tags.artist or "")
        year = _first_year([s.get("releaseDate") for s in songs])
        return None if year == _NO_YEAR else LookupResult(value=str(year))

    return await song_search.musicbrainz_or_backup(ask_musicbrainz, {"Apple": ask_apple})
