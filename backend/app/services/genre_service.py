"""Genres of a song, as voted by the users of MusicBrainz, or else from Deezer or Apple."""
from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import apple_service, deezer_service, song_search
from app.services.song_match import plain_artist, same, same_title

MAX_GENRES = 3
# These say nothing about the song
_NO_GENRES = {"", "music", "other"}
_UPPERCASE = {"edm", "ebm", "idm", "uk", "us", "nwobhm", "aor", "r&b", "dj", "j-pop", "k-pop"}
_SPECIAL = {"j-pop": "J-Pop", "k-pop": "K-Pop"}

_OF_ARTIST = "Genre of the artist"


def _write_name(genre: str) -> str:
    """MusicBrainz writes all genres in lower case."""
    words = [
        _SPECIAL.get(w) or (w.upper() if w in _UPPERCASE else "-".join(p.capitalize() for p in w.split("-")))
        for w in genre.split()
    ]
    return " ".join(words)


def _top_genres(*entities: dict) -> str | None:
    votes: dict[str, int] = {}
    for entity in entities:
        for genre in entity.get("genres") or []:
            votes[genre["name"]] = votes.get(genre["name"], 0) + genre.get("count", 0)
    names = sorted((n for n in votes if votes[n] > 0), key=lambda n: (-votes[n], n))
    return "; ".join(_write_name(n) for n in names[:MAX_GENRES]) or None


def _votes(recording: dict) -> int:
    return sum(max(tag.get("count", 0), 0) for tag in recording.get("tags") or [])


async def find_genre(tags: TagData) -> LookupResult:
    """Genres of the song or its album, else from Deezer or Apple, else of its artist."""

    async def ask_deezer() -> LookupResult | None:
        genres = await deezer_service.find_genres(tags.title or "", tags.artist or "", tags.album or "")
        return LookupResult(value="; ".join(genres[:MAX_GENRES])) if genres else None

    async def ask_apple() -> LookupResult | None:
        songs = await apple_service.find_songs(tags.title or "", tags.artist or "")
        genres = [s.get("primaryGenreName") or "" for s in songs]
        genre = next((g for g in genres if g.casefold() not in _NO_GENRES), None)
        return LookupResult(value=genre) if genre else None

    return await song_search.musicbrainz_or_backup(
        lambda: _ask_musicbrainz(tags),
        {"Deezer": ask_deezer, "Apple": ask_apple},
        lambda result: result.note != _OF_ARTIST,
    )


async def _ask_musicbrainz(tags: TagData) -> LookupResult:
    artist, album = tags.artist or "", tags.album or ""
    matches, _ = await song_search.find_recordings(tags)
    if not matches:
        return LookupResult(note="Song not found")

    # A song has many recordings, such as concerts. Usually one of them has the votes
    def quality(recording: dict) -> tuple:
        releases = recording.get("releases") or []
        on_album = bool(album) and any(same_title(album, r.get("title", "")) for r in releases)
        return _votes(recording), on_album, len(releases)

    best = max(matches, key=quality)
    song = await song_search.ask_musicbrainz(
        f"{song_search.RECORDING_URL}/{best['id']}",
        {"inc": "genres+artists+releases+release-groups"},
    )
    releases = [r for r in song.get("releases") or [] if album and same_title(album, r.get("title", ""))]
    groups = {r["release-group"]["id"]: r["release-group"] for r in releases if r.get("release-group")}
    artists = [
        c.get("artist") or {} for c in song.get("artist-credit") or []
        if same(plain_artist(artist), c.get("name", ""))
    ] or [c.get("artist") or {} for c in (song.get("artist-credit") or [])[:1]]

    if value := _top_genres(song):
        return LookupResult(value=value)
    if value := _top_genres(*releases, *groups.values()):
        return LookupResult(value=value, note="Genre of the album")
    if value := _top_genres(*artists):
        return LookupResult(value=value, note=_OF_ARTIST)
    return LookupResult(note="No genre known")
