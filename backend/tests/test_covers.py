"""Tests for embedded cover art and the online cover search."""
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from mutagen.id3 import APIC, ID3, PictureType

from app.dependencies import register_file
from app.models.file_info import ID3Version, TagData
from app.services import backup_service, cover_art_service, cover_service, scanner
from app.services.tag_reader import read_tags
from app.services.tag_writer import write_tags
from main import app

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg data"
PNG = b"\x89PNG\r\n\x1a\n" + b"png data"
RELEASE = "11111111-2222-3333-4444-555555555555"
ARCHIVE = f"https://coverartarchive.org/release/{RELEASE}/front-1200"


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def song(sample_mp3):
    return register_file(str(sample_mp3)), str(sample_mp3)


@pytest.fixture(autouse=True)
def forget_download(monkeypatch):
    monkeypatch.setattr(cover_art_service, "_last_download", None)


def add_picture(path, kind, data, desc=""):
    tags = ID3(path)
    tags.add(APIC(encoding=3, mime="image/jpeg", type=kind, desc=desc, data=data))
    tags.save(path)


# --- embedded covers ---


@pytest.mark.parametrize("version", [ID3Version.V2_3, ID3Version.V2_4])
def test_cover_round_trip_keeps_tags_and_version(song, version):
    _, path = song
    write_tags(path, TagData(title="Å"), version, False, False)
    before = read_tags(path)

    cover_service.write_cover(path, PNG)
    assert cover_service.read_cover(path) == PNG
    assert read_tags(path) == before

    cover_service.write_cover(path, None)
    assert cover_service.read_cover(path) is None
    assert read_tags(path) == before


def test_replacing_cover_keeps_other_pictures(song):
    _, path = song
    # Same description as the new cover: must not be replaced by it
    add_picture(path, PictureType.COVER_BACK, b"back", desc="Cover")
    add_picture(path, PictureType.COVER_FRONT, b"old front", desc="front")
    cover_service.write_cover(path, JPEG)
    pictures = {p.type: p.data for p in ID3(path).getall("APIC")}
    assert pictures == {PictureType.COVER_BACK: b"back", PictureType.COVER_FRONT: JPEG}


def test_cover_stored_as_other_type_is_replaced(song):
    _, path = song
    add_picture(path, PictureType.OTHER, b"old")
    cover_service.write_cover(path, JPEG)
    assert [p.data for p in ID3(path).getall("APIC")] == [JPEG]


def test_cover_change_can_be_restored(song):
    _, path = song
    original = Path(path).read_bytes()
    cover_service.write_cover(path, JPEG)
    assert backup_service.restore_backup(path)
    assert Path(path).read_bytes() == original


def test_file_without_tags_gets_cover(tmp_path):
    mp3 = tmp_path / "bare.mp3"
    mp3.write_bytes(b"\xff\xfb\x90\x00" + bytes(413))
    cover_service.write_cover(str(mp3), JPEG, backup=False)
    assert cover_service.read_cover(str(mp3)) == JPEG


def test_equal_covers_have_equal_ids(song):
    _, path = song
    assert scanner._build_file_info(path).cover_id is None
    ids = []
    for data in (JPEG, PNG, JPEG):
        cover_service.write_cover(path, data)
        ids.append(scanner._build_file_info(path).cover_id)
    assert ids[0] == ids[2] != ids[1]


# --- API ---


def test_cover_api(client, song):
    url = f"/api/v1/covers/{song[0]}"
    assert client.get(url).status_code == 404
    assert client.put(url, content=JPEG).status_code == 204

    resp = client.get(url)
    assert (resp.content, resp.headers["content-type"]) == (JPEG, "image/jpeg")
    download = client.get(url, params={"download": True})
    assert 'filename="cover.jpg"' in download.headers["content-disposition"]

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize(
    "data, status",
    [
        (b"<svg onload='alert(1)'/>", 415),
        (b"", 415),
        (JPEG + bytes(cover_service.MAX_COVER_BYTES), 413),
    ],
)
def test_bad_upload_leaves_file_alone(client, song, data, status):
    file_id, path = song
    before = Path(path).read_bytes()
    assert client.put(f"/api/v1/covers/{file_id}", content=data).status_code == status
    assert Path(path).read_bytes() == before
    assert not backup_service.backup_exists(path)


def test_unknown_file(client):
    assert client.get("/api/v1/covers/nope").status_code == 404
    assert client.put("/api/v1/covers/nope", content=JPEG).status_code == 404


# --- online ---


@respx.mock
def test_search_covers(client):
    route = respx.get("https://musicbrainz.org/ws/2/release").respond(
        json={
            "releases": [
                {
                    "id": RELEASE,
                    "title": "Album",
                    "date": "1999-05-01",
                    "country": "SE",
                    "artist-credit": [
                        {"name": "A", "joinphrase": " & "},
                        {"name": "B"},
                    ],
                }
            ]
        }
    )
    resp = client.get(
        "/api/v1/covers/search", params={"album": 'The "Best"', "artist": "A"}
    )
    assert resp.json() == [
        {
            "release_id": RELEASE,
            "title": "Album",
            "artist": "A & B",
            "year": "1999",
            "country": "SE",
            "thumbnail_url": f"https://coverartarchive.org/release/{RELEASE}/front-250",
        }
    ]
    query = route.calls[0].request.url.params["query"]
    assert query == 'release:"The \\"Best\\"" AND artist:"A"'


@respx.mock
def test_cover_from_release_downloads_once(client, song):
    file_id, path = song
    respx.get(ARCHIVE).respond(302, headers={"location": "https://archive.org/x.jpg"})
    picture = respx.get("https://archive.org/x.jpg").respond(content=JPEG)
    for _ in range(2):
        resp = client.post(
            f"/api/v1/covers/{file_id}/from-release", json={"release_id": RELEASE}
        )
        assert resp.status_code == 204
    assert picture.call_count == 1
    assert cover_service.read_cover(path) == JPEG


@respx.mock
@pytest.mark.parametrize(
    "mock, status",
    [
        ({"return_value": httpx.Response(404)}, 404),
        ({"return_value": httpx.Response(503)}, 502),
        ({"side_effect": httpx.ConnectTimeout("")}, 502),
        ({"return_value": httpx.Response(200, content=b"<html>")}, 415),
    ],
)
def test_cover_from_release_problems(client, song, mock, status):
    file_id, path = song
    respx.get(ARCHIVE).mock(**mock)
    resp = client.post(
        f"/api/v1/covers/{file_id}/from-release", json={"release_id": RELEASE}
    )
    assert resp.status_code == status
    assert resp.json()["detail"]
    assert cover_service.read_cover(path) is None


def test_from_release_only_accepts_ids(client, song):
    resp = client.post(
        f"/api/v1/covers/{song[0]}/from-release",
        json={"release_id": "../../evil.example/x"},
    )
    assert resp.status_code == 422
