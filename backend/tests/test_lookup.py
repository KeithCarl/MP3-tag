"""Tests for finding BPM, genre and lyrics. Nothing here uses the real websites."""
import asyncio
import math
import struct
import subprocess
import sys
from types import SimpleNamespace

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.api import lookup
from app.config import settings
from app.dependencies import register_file
from app.models.file_info import TagData
from app.services import (
    apple_service, bpm_service, bpm_worker, album_artist_service, cover_service, genre_service, lyrics_service,
    musicbrainz_service, song_search,
)
from app.services.song_match import plain_title, same_album, same_artist, same_title
from app.services.tag_writer import write_tags
from main import app

MB = "https://musicbrainz.org/ws/2/recording"
APPLE = "https://itunes.apple.com/search"
DEEZER = "https://api.deezer.com/search"
LRC = "https://lrclib.net/api"


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def song(sample_mp3, monkeypatch):
    """ABBA - Waterloo, 165 seconds. Its bytes must never change."""
    tags = TagData(title="Waterloo", artist="ABBA", album="Waterloo")
    write_tags(str(sample_mp3), tags, dry_run=False, backup=False)
    monkeypatch.setattr(
        lookup, "MP3", lambda path: SimpleNamespace(info=SimpleNamespace(length=165.2))
    )
    monkeypatch.setattr(lyrics_service, "_PAUSE_SECONDS", 0)
    before = sample_mp3.read_bytes()
    yield register_file(str(sample_mp3))
    assert sample_mp3.read_bytes() == before
    assert not sample_mp3.with_name(sample_mp3.name + ".bak").exists()


def genres(**votes):
    return [{"name": name.replace("_", " "), "count": n} for name, n in votes.items()]


def recording(id_="r1", title="Waterloo", artist="ABBA", **more):
    credit = [{"name": artist, "artist": {"name": artist, "genres": more.pop("artist_genres", [])}}]
    return {"id": id_, "title": title, "artist-credit": credit, **more}


def apple(genre="Pop", title="Waterloo", artist="ABBA", **more):
    return {"trackName": title, "artistName": artist, "primaryGenreName": genre, **more}


@pytest.fixture
def clock(monkeypatch):
    """Time that only passes by sleeping. Holds the moment of every request in `requests`."""
    now = SimpleNamespace(time=1000.0, requests=[])

    async def sleep(seconds):
        now.time += seconds

    for service in (musicbrainz_service, apple_service, song_search):
        monkeypatch.setattr(service, "time", SimpleNamespace(monotonic=lambda: now.time))
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(settings, "musicbrainz_rate_limit_seconds", 1.1)
    monkeypatch.setattr(musicbrainz_service, "_last_request_time", float("-inf"))
    monkeypatch.setattr(musicbrainz_service, "_RETRY_SECONDS", 2)
    monkeypatch.setattr(song_search, "_PATIENCE_SECONDS", 30)
    monkeypatch.setattr(apple_service, "_PAUSE_SECONDS", 3)
    monkeypatch.setattr(apple_service, "_BUSY_PAUSE_SECONDS", 10)
    monkeypatch.setattr(apple_service, "_next_request", float("-inf"))
    return now


def lyrics(synced="[00:01.00] My", plain="My", **more):
    return {
        "trackName": "Waterloo", "artistName": "ABBA", "albumName": "Waterloo", "duration": 166.0,
        "instrumental": False, "syncedLyrics": synced, "plainLyrics": plain, **more,
    }


# --- Recognising a song ---

@pytest.mark.parametrize("a,b", [
    ("Song - Remastered 2011", "Song"),
    ("Song (2011 Remaster)", "song"),
    ("Song (feat. Someone)", "Song"),
    ("Don't Stop", "Don’t stop!"),
    ("Déjà Vu", "Deja vu"),
    ("Rock & Roll", "Rock and Roll"),
])
def test_same_title(a, b):
    assert same_title(a, b)


@pytest.mark.parametrize("a,b", [
    ("Waterloo", "Waterloo Sunset"),
    ("Song Part 1", "Song Part 2"),
    ("!!!", "???"),
    ("愛", "夢"),
    ("Delivered", "Deliver"),
])
def test_other_title(a, b):
    assert not same_title(a, b)


def test_title_is_never_emptied():
    assert plain_title("(Live)") == "(Live)"
    assert plain_title("(I Can't Get No) Satisfaction") == "(I Can't Get No) Satisfaction"


def test_same_artist():
    assert same_artist("The Beatles", "Beatles")
    assert same_artist("Beyoncé feat. JAY-Z", "Beyoncé")
    assert not same_artist("ABBA", "Björn Again")


# --- Genre ---

@respx.mock
def test_three_most_voted_genres(client, song):
    respx.get(MB).respond(json={"recordings": [recording()]})
    respx.get(f"{MB}/r1").respond(json=recording(genres=genres(rock=1, europop=3, pop=9, hip_hop=2, noise=0)))
    assert client.get(f"/api/v1/lookup/genre/{song}").json() == {"value": "Pop; Europop; Hip Hop", "note": "", "retry": False, "thumbnail_url": None}


@respx.mock
def test_genre_of_album_then_artist(client, song):
    no_deezer()
    respx.get(APPLE).respond(json={"results": []})
    respx.get(MB).respond(json={"recordings": [recording()]})
    this = {"title": "Waterloo", "genres": [], "release-group": {"id": "g", "genres": genres(glam_rock=2)}}
    other = {"title": "Party Mix", "genres": genres(techno=9), "release-group": {"id": "h", "genres": []}}
    route = respx.get(f"{MB}/r1").respond(
        json=recording(releases=[other, this], artist_genres=genres(pop=5))
    )
    assert client.get(f"/api/v1/lookup/genre/{song}").json() == {"value": "Glam Rock", "note": "Genre of the album", "retry": False, "thumbnail_url": None}
    route.respond(json=recording(releases=[other], artist_genres=genres(pop=5)))
    assert client.get(f"/api/v1/lookup/genre/{song}").json() == {"value": "Pop", "note": "Genre of the artist", "retry": False, "thumbnail_url": None}
    route.respond(json=recording())
    assert client.get(f"/api/v1/lookup/genre/{song}").json() == {"value": None, "note": "No genre known", "retry": False, "thumbnail_url": None}


@respx.mock
def test_genre_of_another_song_is_refused(client, song):
    no_deezer()
    respx.get(APPLE).respond(json={"results": [apple(title="Waterloo Sunset"), apple(artist="Other"), apple("Music")]})
    wrong = [recording(title="Waterloo Sunset"), recording(artist="Doctor and the Medics")]
    respx.get(MB).respond(json={"recordings": wrong})
    assert client.get(f"/api/v1/lookup/genre/{song}").json() == {"value": None, "note": "Song not found", "retry": False, "thumbnail_url": None}


@respx.mock
def test_genre_uses_the_recording_with_votes(client, song):
    voted = recording("r2", tags=[{"name": "pop", "count": 4}])
    respx.get(MB).respond(json={"recordings": [recording(), voted]})
    route = respx.get(f"{MB}/r2").respond(json=recording("r2", genres=genres(pop=4)))
    assert client.get(f"/api/v1/lookup/genre/{song}").json()["value"] == "Pop"
    assert route.called


@pytest.mark.parametrize("name,expected", [
    ("contemporary r&b", "Contemporary R&B"), ("k-pop", "K-Pop"), ("edm", "EDM"),
    ("synth-pop", "Synth-Pop"), ("uk garage", "UK Garage"),
])
def test_genre_names(name, expected):
    assert genre_service._write_name(name) == expected


def ask(client, song, first=True):
    return client.get(f"/api/v1/lookup/genre/{song}", params={"first": first})


@respx.mock
def test_waits_for_a_busy_musicbrainz(client, song, clock):
    no_deezer()
    apple_route = respx.get(APPLE)

    def answer(request):
        clock.requests.append(clock.time)
        if clock.time < 1025:
            return httpx.Response(503, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"recordings": [recording()]})

    respx.get(MB).mock(side_effect=answer)
    respx.get(f"{MB}/r1").respond(json=recording(genres=genres(pop=1)))
    assert ask(client, song).json()["value"] == "Pop"
    assert not apple_route.called
    gaps = [b - a for a, b in zip(clock.requests, clock.requests[1:])]
    assert len(gaps) > 10 and min(gaps) >= 1.1


@respx.mock
def test_never_waits_longer_than_30_seconds_for_an_answer(client, song, clock):
    no_deezer()
    respx.get(MB).mock(side_effect=lambda r: httpx.Response(200 if clock.time > 1020 else 503, json={"recordings": [recording()]}))
    respx.get(f"{MB}/r1").respond(503)
    respx.get(APPLE).respond(json={"results": [apple()]})
    assert ask(client, song).json() == {"value": "Pop", "note": "From Apple", "retry": False, "thumbnail_url": None}
    assert 1020 < clock.time <= 1055


@respx.mock
def test_busy_musicbrainz_is_left_alone_for_a_while(client, song, clock):
    no_deezer()
    musicbrainz = respx.get(MB).respond(503)
    respx.get(APPLE).respond(json={"results": [apple()]})
    assert ask(client, song).json()["note"] == "From Apple"
    count, start = musicbrainz.call_count, clock.time
    assert ask(client, song, first=False).json()["note"] == "From Apple"
    assert musicbrainz.call_count == count and clock.time - start <= 3
    # A new search, or two minutes later
    ask(client, song, first=True)
    assert musicbrainz.call_count > count
    count = musicbrainz.call_count
    clock.time += 121
    ask(client, song, first=False)
    assert musicbrainz.call_count > count


@respx.mock
def test_musicbrainz_down(client, song):
    no_deezer()
    respx.get(MB).mock(side_effect=httpx.ConnectError("no"))
    respx.get(APPLE).respond(json={"results": [apple("Other"), apple("Schlager")]})
    assert ask(client, song).json()["value"] == "Schlager"


@respx.mock
def test_apple_is_asked_before_the_artist(client, song):
    no_deezer()
    respx.get(MB).respond(json={"recordings": [recording()]})
    respx.get(f"{MB}/r1").respond(json=recording(artist_genres=genres(disco=5)))
    route = respx.get(APPLE).respond(json={"results": [apple()]})
    assert ask(client, song).json()["value"] == "Pop"
    # Apple being down is no reason to fail
    route.respond(500)
    assert ask(client, song).json() == {"value": "Disco", "note": "Genre of the artist", "retry": False, "thumbnail_url": None}


@respx.mock
def test_song_can_be_tried_again_later(client, song):
    no_deezer(error={"code": 700, "message": "Service busy"})
    respx.get(MB).respond(503)
    route = respx.get(APPLE).respond(json={"results": []})
    assert ask(client, song).json()["retry"] is True
    route.respond(403)
    for first in (True, False):
        resp = ask(client, song, first)
        assert (resp.status_code, resp.json()["detail"]) == (502, "The music websites don't answer. Try again later.")


@respx.mock
def test_apple_is_not_asked_too_often(client, song, clock):
    no_deezer()
    respx.get(MB).respond(json={"recordings": []})

    def answer(request):
        clock.requests.append(clock.time)
        return httpx.Response(403 if len(clock.requests) < 3 else 200, json={"results": [apple()]})

    respx.get(APPLE).mock(side_effect=answer)
    for _ in range(3):
        assert ask(client, song).json()["value"] == "Pop"
    assert min(b - a for a, b in zip(clock.requests, clock.requests[1:])) >= 3


# --- Year ---

def year(client, song, first=True):
    return client.get(f"/api/v1/lookup/year/{song}", params={"first": first}).json()


@respx.mock
def test_year_the_song_first_came_out(client, song):
    dates = ["1992-09-21", "1974-03-04", "", None, "0000", "2002"]
    found = [recording(**{"first-release-date": d}) for d in dates] + [recording(), recording(title="Other", **{"first-release-date": "1950"})]
    route = respx.get(MB).respond(json={"count": 8, "recordings": found})
    assert year(client, song)["value"] == "1974"
    assert route.call_count == 1


@respx.mock
def test_year_looks_for_earlier_recordings(client, song):
    def answer(request):
        query = request.url.params["query"]
        first = "1974" if "TO 1991]" in query else "1992"
        found = [] if "TO 1973]" in query else [recording(**{"first-release-date": first})]
        return httpx.Response(200, json={"count": 0 if not found else 300, "recordings": found})

    respx.get(MB).mock(side_effect=answer)
    assert year(client, song)["value"] == "1974"


@respx.mock
def test_year_from_apple(client, song):
    respx.get(MB).respond(503)
    songs = [apple(releaseDate="1992-01-01T00:00:00Z"), apple(releaseDate="1974-03-04T00:00:00Z"), apple(title="X", releaseDate="1950"), apple()]
    route = respx.get(APPLE).respond(json={"results": songs})
    assert (year(client, song)["value"], year(client, song, False)["note"]) == ("1974", "From Apple")
    route.respond(json={"results": []})
    assert year(client, song)["retry"] is True


@respx.mock
def test_year_and_genre_share_their_searches(client, song):
    search = respx.get(MB).respond(json={"recordings": [recording(**{"first-release-date": "1974"})]})
    respx.get(f"{MB}/r1").respond(json=recording(genres=genres(pop=1)))
    ask(client, song)
    assert year(client, song, first=False)["value"] == "1974"
    assert search.call_count == 1
    year(client, song, first=True)
    assert search.call_count == 2


# --- Deezer's genres, and album artist ---

def on_deezer(*songs):
    """Songs as (title, album, album id)."""
    data = [{"title": t, "artist": {"name": "ABBA"}, "album": deezer(a, id_=i)} for t, a, i in songs]
    return respx.get(DEEZER).respond(json={"data": data})


def deezer_album(id_, artist="ABBA", *names):
    answer = {"artist": {"name": artist}, "genres": {"data": [{"name": n} for n in names]}}
    return respx.get(f"https://api.deezer.com/album/{id_}").respond(json=answer)


@respx.mock
def test_genre_from_deezer(client, song):
    respx.get(MB).respond(503)
    on_deezer(("Other", "Waterloo", 1), ("Waterloo", "Gold", 2), ("Waterloo", "Waterloo", 3))
    deezer_album(3, "ABBA", "Films/Games", "Pop", "Rap/Hip Hop")
    apple_route = respx.get(APPLE)
    body = ask(client, song).json()
    assert (body["value"], body["note"]) == ("Pop; Hip Hop", "From Deezer")
    assert not apple_route.called


@respx.mock
def test_genre_from_another_album_at_deezer(client, song):
    respx.get(MB).respond(json={"recordings": []})
    on_deezer(("Waterloo", "Gold", 2), ("Waterloo", "Hits", 4))
    deezer_album(2)
    deezer_album(4, "ABBA", "Pop")
    assert ask(client, song).json()["value"] == "Pop"


def album_artist(client, song, first=True):
    return client.get(f"/api/v1/lookup/album_artist/{song}", params={"first": first}).json()


def on_release(id_, title, artist):
    return {"id": id_, "title": title, "artist-credit": [{"name": artist}]}


@respx.mock
def test_album_artist(client, song):
    releases = [
        on_release("a", "Party Mix", "DJ"), on_release("b", "Waterloo", "Various Artists"),
        on_release("c", "Waterloo", "Various Artists"), on_release("d", "Waterloo", "Abba"),
        *(on_release(f"x{i}", "Waterloo: Live", "Else") for i in range(3)), {"id": "e", "title": "Waterloo"},
    ]
    search = respx.get(MB).respond(json={"recordings": [recording(releases=releases, **{"first-release-date": "1974"}), recording(releases=releases[3:4])]})
    assert album_artist(client, song)["value"] == "Various Artists"
    # Shares its search with the year
    year(client, song, first=False)
    assert search.call_count == 1


@respx.mock
def test_album_artist_in_the_users_spelling(client, song):
    respx.get(MB).respond(json={"recordings": [recording(releases=[on_release("a", "Waterloo", "Ábba")])]})
    assert album_artist(client, song)["value"] == "ABBA"


@pytest.mark.parametrize("name,artist,expected", [
    ("JAŸ-Z", "Jay-Z/Linkin Park", "Jay-Z"), ("AC/DC", "AC/DC feat. X", "AC/DC"), ("AC/DC", "Ac/Dc", "Ac/Dc"), ("Queen", "ABBA", "Queen"),
])
def test_own_spelling(name, artist, expected):
    assert album_artist_service._own_spelling(name, artist) == expected


@respx.mock
def test_album_artist_from_deezer(client, song):
    respx.get(MB).respond(503)
    on_deezer(("Waterloo", "Waterloo", 3))
    deezer_album(3, "Various Artists")
    body = album_artist(client, song)
    assert (body["value"], body["note"]) == ("Various Artists", "From Deezer")
    # The song is not there, but the album is
    no_deezer().respond(json={"data": [deezer()]})
    assert album_artist(client, song)["value"] == "ABBA"
    no_deezer()
    body = album_artist(client, song)
    assert body["value"] == "ABBA"
    assert (body["note"], body["retry"]) == ("Artist of the song. Not at Deezer, and MusicBrainz is busy", True)


@respx.mock
@pytest.mark.parametrize("tags,value,note", [
    ({"artist": "AC/DC feat. X", "title": "T", "album": "A"}, "AC/DC", "Artist of the song. Album not found"),
    ({"artist": "ABBA", "title": "T"}, "ABBA", "Artist of the song. No album"),
    ({"artist": "ABBA", "album": "A"}, "ABBA", "Artist of the song. No title"),
    ({"title": "T", "album": "A"}, None, "Needs artist"),
])
def test_artist_of_the_song_as_album_artist(client, song, monkeypatch, tags, value, note):
    monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(**tags), None))
    respx.get(MB).respond(json={"recordings": []})
    no_deezer()
    body = album_artist(client, song)
    assert (body["value"], body["note"], body["retry"]) == (value, note, False)


@respx.mock
def test_no_album_artist_if_no_website_answers(client, song):
    respx.get(MB).respond(503)
    no_deezer(error={"code": 700, "message": "Service busy"})
    assert client.get(f"/api/v1/lookup/album_artist/{song}").status_code == 502


# --- Album ---

def album(client, song):
    return client.get(f"/api/v1/lookup/album/{song}").json()


def edition(group, title, date, artist="ABBA", *kinds, primary="Album", status="Official"):
    group = {"id": group, "title": title, "primary-type": primary, "secondary-types": list(kinds)}
    return {"title": title + " (edition)", "date": date, "status": status, "artist-credit": [{"name": artist}], "release-group": group}


OTHERS = [
    edition("gold", "ABBA Gold", "1973", "ABBA", "Compilation"), edition("hits", "Hits", "1972", "Various Artists"),
    edition("live", "ABBA Live", "1971", "ABBA", "Live"),
]


@respx.mock
def test_original_album(client, song):
    releases = [
        *OTHERS, edition("single", "Waterloo", "1970", primary="Single"), edition("boot", "Bootleg", "1970", status="Bootleg"),
        edition("later", "Later", "1980"), edition("w", "Waterloo", "1999"), edition("w", "Waterloo", "1974-03-04"), edition("w", "Waterloo", ""),
    ]
    respx.get(MB).respond(json={"recordings": [recording(releases=releases[:5]), recording(releases=releases[5:])]})
    body = album(client, song)
    assert (body["value"], body["note"]) == ("Waterloo", "")


@respx.mock
def test_collection_if_there_is_no_album(client, song):
    respx.get(MB).respond(json={"recordings": [recording(releases=OTHERS)]})
    no_deezer()
    body = album(client, song)
    assert (body["value"], body["note"]) == ("ABBA Gold", "No album of the artist, but a collection")


@respx.mock
def test_album_from_deezer(client, song):
    respx.get(MB).respond(503)
    on_deezer(*(("Waterloo", "x", i) for i in (1, 2, 3, 4, 1)))
    details = {
        1: ("Gold", "1992", "album", "ABBA"), 2: ("Waterloo (Remastered)", "1974", "album", "ABBA"),
        3: ("Waterloo Single", "1973", "single", "ABBA"), 4: ("Hits", "1970", "album", "Various Artists"),
    }
    for id_, (title, date, kind, artist) in details.items():
        respx.get(f"https://api.deezer.com/album/{id_}").respond(
            json={"title": title, "release_date": date, "record_type": kind, "artist": {"name": artist}})
    body = album(client, song)
    assert (body["value"], body["note"]) == ("Waterloo", "From Deezer")
    no_deezer()
    assert album(client, song)["retry"] is True


@respx.mock
@pytest.mark.parametrize("title,live", [
    ("Waterloo (Live)", True), ("Waterloo - Live at Wembley", True), ("Waterloo [Recorded Live 1979]", True), ("Live and Let Die", False), ("Long Live", False),
])
def test_live_version_has_no_original_album(client, song, monkeypatch, title, live):
    monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(artist="ABBA", title=title), None))
    route = respx.get(MB).respond(json={"recordings": []})
    no_deezer()
    assert album(client, song)["note"] == ("Live version, can be from any concert" if live else "Album not found")
    assert route.called is not live


@pytest.fixture
def in_folder(song, monkeypatch):
    """Pretends that the song is in a folder with this name."""
    def move(name):
        monkeypatch.setattr(lookup, "get_registered_path", lambda file_id: f"/music/{name}/a.mp3")
        monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(artist="ABBA", title="Waterloo"), None))
    return move


@respx.mock
def test_album_from_the_folder_if_musicbrainz_is_busy(client, song, in_folder):
    in_folder("ABBA - Waterloo - Deluxe")
    respx.get(MB).respond(503)
    no_deezer()
    assert album(client, song) == {
        "value": "Waterloo - Deluxe", "retry": True, "thumbnail_url": None,
        "note": "From the folder name. Not at Deezer, and MusicBrainz is busy",
    }
    no_deezer(error={"code": 700, "message": "Service busy"})
    body = album(client, song)
    assert (body["value"], body["retry"]) == ("Waterloo - Deluxe", True)


@respx.mock
@pytest.mark.parametrize("folder,value,note", [
    ("ABBA - Waterloo", "Waterloo", "From the folder name. Album not found"),
    ("ABBA", None, "Album not found"), ("ABBA-Waterloo", None, "Album not found"), ("ABBA - ", None, "Album not found"),
])
def test_album_from_the_folder_if_not_found(client, song, in_folder, folder, value, note):
    in_folder(folder)
    respx.get(MB).respond(json={"recordings": []})
    no_deezer()
    body = album(client, song)
    assert (body["value"], body["note"], body["retry"]) == (value, note, False)


@respx.mock
def test_websites_go_before_the_folder(client, song, in_folder):
    in_folder("ABBA - My Mix")
    respx.get(MB).respond(json={"recordings": [recording(releases=[edition("w", "Waterloo", "1974")])]})
    assert album(client, song)["value"] == "Waterloo"


@respx.mock
def test_no_album_if_no_website_answers_and_no_folder_name(client, song, in_folder):
    in_folder("Music")
    respx.get(MB).respond(503)
    no_deezer(error={"code": 700, "message": "Service busy"})
    assert client.get(f"/api/v1/lookup/album/{song}").status_code == 502


# --- Cover ---

RELEASE = "https://musicbrainz.org/ws/2/release"
DZ = "https://cdn-images.dzcdn.net/images/cover/abc123"
GROUP = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-2222-3333-4444-555555555555"
ART = "https://is1-ssl.mzstatic.com/image/thumb/Music/v4/a.b/x.rgb.jpg"


def front(group):
    return f"https://coverartarchive.org/release-group/{group}/front"


def release(group, title="Waterloo", artist="ABBA"):
    return {"title": title, "artist-credit": [{"name": artist}], "release-group": {"id": group}}


def deezer(title="Waterloo", artist="ABBA", id_=1):
    return {"id": id_, "title": title, "artist": {"name": artist}, "cover_xl": f"{DZ}/1000x1000-000000-80-0-0.jpg", "cover_medium": f"{DZ}/250x250-000000-80-0-0.jpg"}


def no_deezer(**answer):
    respx.get(DEEZER).respond(json=answer or {"data": []})
    return respx.get(f"{DEEZER}/album").respond(json=answer or {"data": []})


def cover(client, song, first=True):
    return client.get(f"/api/v1/lookup/cover/{song}", params={"first": first})


@respx.mock
def test_cover_of_the_album(client, song):
    albums = [release("bad", artist="Someone"), release("bad", "Arrival"), release(OTHER, "Waterloo: Live"), release(GROUP), release(GROUP)]
    search = respx.get(RELEASE).respond(json={"releases": albums})
    respx.head(front(GROUP) + "-250").respond(307, headers={"Location": "https://archive.org/x"})
    body = cover(client, song).json()
    assert (body["value"], body["thumbnail_url"]) == (front(GROUP) + "-1200", front(GROUP) + "-250")
    # The next song of the album
    assert cover(client, song, first=False).json() == body
    assert search.call_count == 1


@respx.mock
def test_cover_from_apple(client, song):
    no_deezer()
    respx.get(RELEASE).respond(json={"releases": [release(GROUP)]})
    respx.head(front(GROUP) + "-250").respond(404)
    albums = [{"collectionName": n, "artistName": a, "artworkUrl100": f"{ART}/100x100bb.jpg"} for n, a in (("Arrival", "ABBA"), ("Waterloo", "Other"), ("Waterloo (Deluxe Edition)", "ABBA"))]
    route = respx.get(APPLE).respond(json={"results": albums})
    body = cover(client, song).json()
    assert body["value"] == f"{ART}/1200x1200bb.jpg" and body["thumbnail_url"] == f"{ART}/200x200bb.jpg"
    assert body["note"] == "From Apple"
    route.respond(json={"results": albums[:2]})
    assert cover(client, song).json()["note"] == "No cover known"


@respx.mock
def test_cover_from_deezer(client, song):
    respx.get(RELEASE).respond(503)
    route = respx.get(f"{DEEZER}/album").respond(json={"data": [deezer(artist="ABBA Tribute"), deezer("Arrival"), deezer("Waterloo (Remastered)")]})
    apple_route = respx.get(APPLE)
    assert cover(client, song).json() == {
        "value": f"{DZ}/1000x1000-000000-80-0-0.jpg", "thumbnail_url": f"{DZ}/250x250-000000-80-0-0.jpg",
        "note": "From Deezer", "retry": False,
    }
    # Too many requests comes with status 200; the second attempt works
    route.side_effect = [httpx.Response(200, json={"error": {"code": 4, "message": "Quota"}}), httpx.Response(200, json={"data": [deezer()]})]
    assert cover(client, song).json()["note"] == "From Deezer"
    assert not apple_route.called


@respx.mock
def test_cover_of_a_collection_from_deezer(client, song, monkeypatch):
    monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(artist="ABBA", title="Waterloo", album="Hits of 1974"), None))
    respx.get(RELEASE).respond(json={"releases": []})
    respx.get(f"{DEEZER}/album").respond(json={"data": [deezer("Hits of 1974", "Other")]})
    songs = [{"title": t, "artist": {"name": "ABBA"}, "album": deezer(a)} for t, a in (("Waterloo", "Gold"), ("Other", "Hits of 1974"))]
    route = respx.get(DEEZER).respond(json={"data": songs})
    respx.get(APPLE).respond(json={"results": []})
    assert cover(client, song).json()["note"] == "Album not found"
    route.respond(json={"data": [*songs, {"title": 'Waterloo (From "A Film")', "title_short": "Waterloo", "artist": {"name": "ABBA"}, "album": deezer("Hits of 1974")}]})
    assert cover(client, song).json()["note"] == "From Deezer"


@respx.mock
def test_cover_says_which_websites_are_busy(client, song):
    respx.get(RELEASE).respond(503)
    no_deezer()
    route = respx.get(APPLE).respond(json={"results": []})
    assert cover(client, song).json()["note"] == "Not at Deezer or Apple, and MusicBrainz is busy"
    route.respond(403)
    body = cover(client, song).json()
    assert (body["note"], body["retry"]) == ("Not at Deezer, and MusicBrainz and Apple are busy", True)


@respx.mock
def test_cover_websites_down(client, song):
    no_deezer(error={"code": 700, "message": "Service busy"})
    respx.get(RELEASE).respond(json={"releases": [release(GROUP)]})
    respx.head(front(GROUP) + "-250").mock(side_effect=httpx.ConnectError("no"))
    respx.get(APPLE).respond(500)
    assert cover(client, song).status_code == 502


@respx.mock
def test_cover_needs_an_album(client, song, monkeypatch):
    monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(artist="ABBA", title="X"), None))
    assert cover(client, song).json()["note"] == "Needs album and artist"


@pytest.mark.parametrize("a,b,expected", [
    ("ABBA Gold", "ABBA Gold: Greatest Hits", True), ("Hits [CD 2]", "Hits", True),
    ("Arrival (Deluxe Edition)", "Arrival", True), ("8 Mile (Music From And Inspired By The Motion Picture)", "8 Mile", True),
    ("Top Gun - Motion Picture Soundtrack (Special Expanded Edition)", "Top Gun", True), ("Music from Big Pink", "Big Pink", False),
    ("Now: 50", "Now: 60", False), ("Gold", "Gold Rush", False),
])
def test_same_album(a, b, expected):
    assert same_album(a, b) is expected


@respx.mock
@pytest.mark.parametrize("url", [front(GROUP) + "-1200", f"{ART}/1200x1200bb.jpg", f"{DZ}/1000x1000-000000-80-0-0.jpg"])
def test_save_found_cover(client, sample_mp3, url):
    respx.get(url).respond(content=b"\xff\xd8\xff\xe0 picture")
    file_id = register_file(str(sample_mp3))
    assert client.post(f"/api/v1/covers/{file_id}/from-address", json={"url": url}).status_code == 204
    assert cover_service.read_cover(str(sample_mp3)) == b"\xff\xd8\xff\xe0 picture"


@respx.mock
@pytest.mark.parametrize("url", [
    "http://192.168.1.1/admin", "file:///etc/passwd", "https://is1-ssl.mzstatic.com.evil.example/image/thumb/a.jpg",
    f"https://evil.example/{ART}/1200x1200bb.jpg", "https://is1-ssl.mzstatic.com@evil.example/image/thumb/a.jpg",
    front(GROUP) + "-1200\n",
    "https://evil.example/x.dzcdn.net/images/cover/a.jpg", "https://cdn-images.dzcdn.net.evil.example/images/cover/a.jpg",
])
def test_other_addresses_are_refused(client, sample_mp3, url):
    before = sample_mp3.read_bytes()
    resp = client.post(f"/api/v1/covers/{register_file(str(sample_mp3))}/from-address", json={"url": url})
    assert resp.status_code == 415
    assert not respx.calls and sample_mp3.read_bytes() == before


# --- Lyrics ---

@respx.mock
def test_lyrics_with_times(client, song):
    route = respx.get(f"{LRC}/get").respond(json=lyrics())
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json() == {"value": "[00:01.00] My", "note": "", "retry": False, "thumbnail_url": None}
    assert dict(route.calls[0].request.url.params) == {
        "track_name": "Waterloo", "artist_name": "ABBA", "album_name": "Waterloo", "duration": "165",
    }


@respx.mock
def test_lyrics_with_times_from_the_search(client, song):
    respx.get(f"{LRC}/get").respond(json=lyrics(synced=None))
    search = respx.get(f"{LRC}/search").respond(json=[lyrics("[00:02.00] far", duration=168), lyrics("[00:01.00] near", duration=165)])
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json()["value"] == "[00:01.00] near"
    search.respond(json=[])
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json() == {"value": "My", "note": "Without times", "retry": False, "thumbnail_url": None}


@respx.mock
@pytest.mark.parametrize("wrong", [
    {"duration": 300}, {"artistName": "Someone Else"}, {"trackName": "Waterloo Sunset"},
])
def test_lyrics_of_another_song_are_refused(client, song, wrong):
    respx.get(f"{LRC}/get").respond(json=lyrics(**wrong))
    respx.get(f"{LRC}/search").respond(json=[lyrics(**wrong)])
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json() == {"value": None, "note": "No lyrics found", "retry": False, "thumbnail_url": None}


@respx.mock
def test_instrumental(client, song):
    respx.get(f"{LRC}/get").respond(json=lyrics(None, None, instrumental=True))
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json() == {"value": None, "note": "Instrumental, no lyrics", "retry": False, "thumbnail_url": None}


@respx.mock
def test_lyrics_waits_as_long_as_asked(client, song, monkeypatch):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(lyrics_service.asyncio, "sleep", sleep)
    busy = httpx.Response(429, headers={"Retry-After": "7"})
    route = respx.get(f"{LRC}/get")
    route.side_effect = [busy, httpx.Response(200, json=lyrics())]
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json()["value"]
    assert 7 <= max(waits) <= 7 * 1.3
    route.side_effect = [busy] * 3
    assert client.get(f"/api/v1/lookup/lyrics/{song}").json()["detail"] == "LRCLIB is busy. Try again later."


@respx.mock
def test_website_down(client, song):
    respx.get(f"{LRC}/get").mock(side_effect=httpx.ConnectError("no"))
    resp = client.get(f"/api/v1/lookup/lyrics/{song}")
    assert (resp.status_code, resp.json()["detail"]) == (502, "Could not reach LRCLIB: ConnectError")


@respx.mock
def test_song_without_name_is_not_searched(client, song, monkeypatch):
    monkeypatch.setattr(lookup, "read_tags", lambda path: (TagData(artist="ABBA"), None))
    for kind in ("genre", "year", "lyrics"):
        note = client.get(f"/api/v1/lookup/{kind}/{song}").json()["note"]
        assert note == "Needs title and artist"
    assert not respx.calls


# --- BPM ---

def fake_worker(monkeypatch, tmp_path, code):
    script = tmp_path / "worker.py"
    script.write_text(code)
    monkeypatch.setattr(bpm_service, "_WORKER", script)


@pytest.mark.parametrize("output,status,body", [
    ('{"bpm": 120}', 200, {"value": "120", "note": "", "retry": False, "thumbnail_url": None}),
    ('{"bpm": null}', 200, {"value": None, "note": "No clear beat", "retry": False, "thumbnail_url": None}),
    ('{"error": "missing"}', 501, {"detail": "BPM is not available on this server"}),
    ('{"error": "x"}', 422, {"detail": "This song can't be played, so it has no BPM"}),
])
def test_bpm_answers(client, song, monkeypatch, tmp_path, output, status, body):
    fake_worker(monkeypatch, tmp_path, f"print('noise from a library')\nprint({output!r})")
    resp = client.get(f"/api/v1/lookup/bpm/{song}")
    assert (resp.status_code, resp.json()) == (status, body)


@pytest.mark.parametrize("seconds,value,note", [
    (15 * 60, "120", ""), (15 * 60 + 1, None, "Skipped, longer than 15 minutes"),
])
def test_long_songs_have_no_bpm(client, song, monkeypatch, tmp_path, seconds, value, note):
    fake_worker(monkeypatch, tmp_path, "print('{\"bpm\": 120}')")
    monkeypatch.setattr(lookup, "MP3", lambda path: SimpleNamespace(info=SimpleNamespace(length=seconds)))
    body = client.get(f"/api/v1/lookup/bpm/{song}").json()
    assert (body["value"], body["note"], body["retry"]) == (value, note, False)


def test_crash_and_endless_analysis_do_no_harm(client, song, monkeypatch, tmp_path):
    fake_worker(monkeypatch, tmp_path, "import os; os.abort()")
    assert client.get(f"/api/v1/lookup/bpm/{song}").status_code == 422
    monkeypatch.setattr(bpm_service, "_TIMEOUT_SECONDS", 0.3)
    fake_worker(monkeypatch, tmp_path, "import time; time.sleep(60)")
    assert client.get(f"/api/v1/lookup/bpm/{song}").json()["detail"] == "Listening to this song took too long"


def test_library_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "essentia", None)
    assert bpm_worker.main("x.mp3", "0", "1") == {"error": "missing"}


@pytest.mark.parametrize("bpm", [90, 120])
def test_real_beat(tmp_path, bpm):
    pytest.importorskip("essentia")
    rate, path = 44100, tmp_path / "beat.wav"
    step = rate * 60 // bpm
    beat = [int(25000 * math.exp(-i / 1500) * math.sin(i / 12)) for i in range(step)] * (bpm // 2)
    data = struct.pack(f"<{len(beat)}h", *beat)
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(data), b"WAVE", b"fmt ", 16, 1, 1, rate, rate * 2, 2, 16, b"data", len(data))
    path.write_bytes(header + data)
    out = subprocess.run([sys.executable, bpm_worker.__file__, str(path), "0", "30"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == f'{{"bpm": {bpm}}}'


def test_unknown_file(client):
    assert client.get("/api/v1/lookup/bpm/nope").status_code == 404
