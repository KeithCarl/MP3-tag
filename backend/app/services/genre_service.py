"""Genres of a song, as voted by the users of MusicBrainz, or else from Apple."""
import time

import httpx

from app.models.file_info import TagData
from app.models.responses import LookupResult
from app.services import apple_service, musicbrainz_service
from app.services.song_match import plain_artist, plain_title, same, same_artist, same_title

MAX_GENRES = 3
# How long to keep trying for one song, and how long to leave a busy MusicBrainz alone
_PATIENCE_SECONDS = 30
_REST_SECONDS = 120
_URL = "https://musicbrainz.org/ws/2/recording"
_UPPERCASE = {"edm", "ebm", "idm", "uk", "us", "nwobhm", "aor", "r&b", "dj", "j-pop", "k-pop"}
_SPECIAL = {"j-pop": "J-Pop", "k-pop": "K-Pop"}

_rest_until = float("-inf")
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


def _is_by(entity: dict, artist: str) -> bool:
    credits = entity.get("artist-credit") or []
    full = "".join(c.get("name", "") + c.get("joinphrase", "") for c in credits)
    return any(same_artist(artist, name) for name in [full, *(c.get("name", "") for c in credits)])


def _votes(recording: dict) -> int:
    return sum(max(tag.get("count", 0), 0) for tag in recording.get("tags") or [])


async def find_genre(tags: TagData, first: bool = True) -> LookupResult:
    """
    Genres of the song or its album, else from Apple, else of its artist.
    After MusicBrainz was busy, the next songs only ask Apple for a while, unless
    `first` says that a new search starts. Raises httpx.HTTPError if neither answers.
    """
    global _rest_until
    problem: httpx.HTTPError | None = None
    if first:
        _rest_until = float("-inf")
    resting = time.monotonic() < _rest_until
    if resting:
        result = LookupResult()
    else:
        try:
            result = await _ask_musicbrainz(tags)
        except httpx.HTTPError as e:
            problem = e
            result = LookupResult()
            _rest_until = time.monotonic() + _REST_SECONDS
    if result.value and result.note != _OF_ARTIST:
        return result

    no_answer = resting or problem is not None
    try:
        genre = await apple_service.find_genre(tags.title or "", tags.artist or "")
    except httpx.HTTPError as e:
        if no_answer:
            raise problem or e
        return result
    if genre:
        return LookupResult(value=genre, note="From Apple")
    if no_answer:
        return LookupResult(note="Not at Apple, and MusicBrainz is busy", retry=True)
    return result


async def _ask_musicbrainz(tags: TagData) -> LookupResult:
    give_up_at = time.monotonic() + _PATIENCE_SECONDS
    quote = musicbrainz_service.quote_query
    title, artist, album = tags.title or "", tags.artist or "", tags.album or ""
    # "+" is required; the album only puts recordings from that album first
    query = f"+recording:{quote(plain_title(title))} +artist:{quote(plain_artist(artist))}"
    if album:
        query += f" release:{quote(plain_title(album))}"
    data = await musicbrainz_service._mb_get(
        _URL, {"query": query, "fmt": "json", "limit": 50}, _PATIENCE_SECONDS
    )
    matches = [
        r for r in data.get("recordings", [])
        if same_title(title, r.get("title", "")) and _is_by(r, artist)
    ]
    if not matches:
        return LookupResult(note="Song not found")

    # A song has many recordings, such as concerts. Usually one of them has the votes
    def quality(recording: dict) -> tuple:
        releases = recording.get("releases") or []
        on_album = bool(album) and any(same_title(album, r.get("title", "")) for r in releases)
        return _votes(recording), on_album, len(releases)

    best = max(matches, key=quality)
    song = await musicbrainz_service._mb_get(
        f"{_URL}/{best['id']}",
        {"inc": "genres+artists+releases+release-groups", "fmt": "json"},
        give_up_at - time.monotonic(),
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
