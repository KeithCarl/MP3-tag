"""Tests for playing songs."""
import pytest
from app.dependencies import register_file
from fastapi.testclient import TestClient
from main import app

from tests.helpers import create_minimal_mp3


@pytest.fixture
def song(tmp_path):
    return create_minimal_mp3(tmp_path / "Åäö song.mp3")


def get(song, **headers):
    url = f"/api/v1/audio/{register_file(str(song))}"
    return TestClient(app).get(url, headers=headers)


def test_whole_song(song):
    before = song.read_bytes()
    resp = get(song)
    assert resp.status_code == 200
    assert resp.content == before
    assert resp.headers["content-type"] == "audio/mpeg"
    assert resp.headers["accept-ranges"] == "bytes"
    assert song.read_bytes() == before


def test_part_of_song(song):
    data = song.read_bytes()
    resp = get(song, Range="bytes=100-199")
    assert resp.status_code == 206
    assert resp.content == data[100:200]
    assert resp.headers["content-range"] == f"bytes 100-199/{len(data)}"


def test_part_past_the_end(song):
    assert get(song, Range="bytes=99999999-").status_code == 416


def test_unknown_or_deleted_song(song):
    assert TestClient(app).get("/api/v1/audio/nope").status_code == 404
    file_id = register_file(str(song))
    song.unlink()
    assert TestClient(app).get(f"/api/v1/audio/{file_id}").status_code == 404
