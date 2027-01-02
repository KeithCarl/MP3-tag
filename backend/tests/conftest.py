"""
Shared test fixtures.
"""
import pytest
from pathlib import Path

from app.dependencies import clear_registry, register_file
from app.config import settings
from app.services import apple_service, cover_art_service, deezer_service, musicbrainz_service, song_search
from tests.helpers import create_minimal_mp3  # noqa: F401 – re-exported for test files


@pytest.fixture
def sample_mp3(tmp_path: Path) -> Path:
    """Create a real minimal MP3 file in tmp_path."""
    mp3_path = tmp_path / "test.mp3"
    create_minimal_mp3(mp3_path)
    return mp3_path


@pytest.fixture(autouse=True)
def reset_registry():
    """Clear the file registry before each test."""
    clear_registry()
    yield
    clear_registry()


@pytest.fixture
def allowed_root_override(tmp_path: Path, monkeypatch):
    """Override ALLOWED_ROOT to tmp_path for tests."""
    monkeypatch.setattr(settings, "allowed_root", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def no_added_folders(tmp_path_factory, monkeypatch):
    """Tests never use the real list of added folders."""
    monkeypatch.setattr(settings, "folders_file", str(tmp_path_factory.mktemp("list") / "folders.json"))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    """Tests never talk to the real websites, so there is no need to be patient."""
    monkeypatch.setattr(settings, "musicbrainz_rate_limit_seconds", 0)
    monkeypatch.setattr(musicbrainz_service, "_RETRY_SECONDS", 0)
    monkeypatch.setattr(musicbrainz_service, "_PATIENCE_SECONDS", 0)
    monkeypatch.setattr(song_search, "_PATIENCE_SECONDS", 0)
    monkeypatch.setattr(deezer_service, "_BUSY_PAUSE_SECONDS", 0)
    song_search.start_new_search()
    cover_art_service.forget()
    monkeypatch.setattr(apple_service, "_PAUSE_SECONDS", 0)
    monkeypatch.setattr(apple_service, "_BUSY_PAUSE_SECONDS", 0)
    monkeypatch.setattr(apple_service, "_next_request", float("-inf"))
