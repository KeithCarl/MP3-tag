"""Songs are only ever saved as ID3v2.4, whatever version they had."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mutagen.id3 import ID3, TPE1, TSOA, TYER

from app.api import musicbrainz
from app.dependencies import register_file
from app.services.tag_reader import read_tags
from main import app

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20
V1_TAG = b"TAG" + b"Old Song".ljust(30, b"\0") + bytes(94) + b"\xff"


@pytest.fixture
def v23_song(sample_mp3: Path) -> str:
    """As iTunes writes it: v2.3, with a sort order that is only official in v2.4."""
    path = str(sample_mp3)
    ID3(path).delete(path)
    tags = ID3()
    for frame in (TPE1(3, ["ABBA"]), TYER(3, ["1976"]), TSOA(3, ["Arrival, The"])):
        tags.add(frame)
    tags.save(path, v2_version=3)
    assert ID3(path).version == (2, 3, 0)
    return path


def post(url, body):
    return lambda client, i: client.post(url, json={**body, "file_ids": [i]})


@pytest.mark.parametrize(
    "save",
    [
        post("/api/v1/tags/batch", {"tags": {"title": "x"}}),
        post("/api/v1/tags/batch", {"tags": {"title": "x"}, "version": "id3v2.3"}),
        post("/api/v1/tags/batch", {"tags": {}, "frames": {"TBPM": "98"}}),
        post("/api/v1/transform/apply", {"action": {"type": "number"}}),
        lambda c, i: c.put(f"/api/v1/tags/{i}", json={"tags": {"title": "x"}}),
        lambda c, i: c.put(f"/api/v1/covers/{i}", content=PNG),
        lambda c, i: c.post(
            "/api/v1/musicbrainz/apply", json={"file_id": i, "recording_id": "r"}
        ),
    ],
)
def test_every_save_is_v24_and_loses_nothing(v23_song, save, monkeypatch):
    async def recording(*_):
        return {"id": "r", "title": "From MB"}

    monkeypatch.setattr(musicbrainz.musicbrainz_service, "_mb_get", recording)

    response = save(TestClient(app), register_file(v23_song))
    assert response.status_code < 300, response.text

    tags = ID3(v23_song)
    assert tags.version == (2, 4, 0)
    assert str(tags["TSOA"]) == "Arrival, The"
    fields, _ = read_tags(v23_song)
    assert (fields.artist, fields.year) == ("ABBA", "1976")


def test_song_with_only_v1_gets_v24(tmp_path):
    path = tmp_path / "v1.mp3"
    path.write_bytes(b"\xff\xfb\x90\x00" + bytes(413) + V1_TAG)
    body = {"file_ids": [register_file(str(path))], "tags": {"artist": "A"}}
    assert TestClient(app).post("/api/v1/tags/batch", json=body).json()[0]["success"]
    tags = ID3(path)
    assert (tags.version, str(tags["TIT2"])) == ((2, 4, 0), "Old Song")
