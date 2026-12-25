"""Regression tests for bugs that could lose data or silently ignore input."""
import os

import pytest
import respx
from fastapi.testclient import TestClient
from httpx import Response
from mutagen.id3 import ID3

from app.dependencies import get_registry, register_file
from app.models.file_info import ID3Version, TagData
from app.services import backup_service, rename_service
from app.services.tag_reader import read_tags
from app.services.tag_writer import write_tags
from main import app
from tests.helpers import create_minimal_mp3


@pytest.fixture
def client():
    return TestClient(app)


def _rename(path, title, apply=True):
    func = rename_service.apply_renames if apply else rename_service.preview_renames
    return func([("id1", str(path), TagData(title=title))], "{title}", None, None)[0]


# --- rename ---


def test_rename_never_overwrites_existing_file(tmp_path):
    src, other = tmp_path / "a.mp3", tmp_path / "b.mp3"
    src.write_bytes(b"song a")
    other.write_bytes(b"song b")

    preview = _rename(src, "b", apply=False)
    assert preview.conflict
    assert preview.error

    result = _rename(src, "b")
    assert not result.success
    assert src.read_bytes() == b"song a"
    assert other.read_bytes() == b"song b"


def test_rename_moves_existing_backup_along(tmp_path):
    src = tmp_path / "a.mp3"
    src.write_bytes(b"original")
    backup_service.create_backup(str(src))
    src.write_bytes(b"edited")

    assert _rename(src, "b").success
    assert (tmp_path / "b.mp3").read_bytes() == b"edited"
    assert (tmp_path / "b.mp3.bak").read_bytes() == b"original"
    assert not (tmp_path / "a.mp3.bak").exists()


def test_rename_does_not_overwrite_another_backup(tmp_path):
    src, bak = tmp_path / "a.mp3", tmp_path / "b.mp3.bak"
    src.write_bytes(b"song a")
    bak.write_bytes(b"backup of b")

    assert not _rename(src, "b").success
    assert src.exists()
    assert bak.read_bytes() == b"backup of b"


def test_rename_reverts_when_backup_cannot_be_moved(tmp_path, monkeypatch):
    src = tmp_path / "a.mp3"
    src.write_bytes(b"song")
    backup_service.create_backup(str(src))
    real_rename = os.rename

    def failing_rename(a, b):
        if str(a).endswith(".bak"):
            raise OSError("disk problem")
        real_rename(a, b)

    monkeypatch.setattr(os, "rename", failing_rename)
    assert not _rename(src, "b").success
    assert src.exists()
    assert not (tmp_path / "b.mp3").exists()


def test_rename_allows_changing_only_letter_case(tmp_path):
    src = tmp_path / "song.mp3"
    src.write_bytes(b"song")
    assert _rename(src, "Song").success
    assert [p.name for p in tmp_path.iterdir()] == ["Song.mp3"]


def test_invalid_regex_is_reported(tmp_path):
    src = tmp_path / "a.mp3"
    src.touch()
    item = rename_service.preview_renames(
        [("id1", str(src), TagData())], None, "(", ""
    )[0]
    assert item.error


def test_rename_api_keeps_file_usable(client, tmp_path):
    src = create_minimal_mp3(tmp_path / "a.mp3")
    old_id = register_file(str(src))
    resp = client.post(
        "/api/v1/rename/apply", json={"file_ids": [old_id], "template": "{title}"}
    )
    result = resp.json()[0]
    assert result["success"]
    assert old_id not in get_registry()
    info = client.get(f"/api/v1/files/{result['new_file_id']}/tags")
    assert info.json()["filename"] == "Test Title.mp3"


# --- backup ---


def test_second_save_keeps_the_original_backup(sample_mp3):
    original = sample_mp3.read_bytes()
    for title in ("First edit", "Second edit"):
        write_tags(
            str(sample_mp3), TagData(title=title), ID3Version.V2_4, False, True
        )
    assert backup_service.restore_backup(str(sample_mp3))
    assert sample_mp3.read_bytes() == original


def test_failed_backup_leaves_no_partial_file(sample_mp3, monkeypatch):
    def broken_copy(src, dst):
        with open(dst, "wb") as f:
            f.write(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(backup_service.shutil, "copy2", broken_copy)
    with pytest.raises(OSError):
        backup_service.create_backup(str(sample_mp3))
    assert [p.name for p in sample_mp3.parent.iterdir()] == [sample_mp3.name]


# --- tags ---


@pytest.mark.parametrize("version", [ID3Version.V2_3, ID3Version.V2_4])
def test_empty_string_removes_tag(sample_mp3, version):
    path = str(sample_mp3)
    write_tags(path, TagData(comment="hi", lyrics="la"), version, False, False)
    diff = write_tags(
        path, TagData(genre="", comment="", lyrics=""), version, False, False
    )

    assert {(d.field, d.new_value) for d in diff} == {
        ("genre", None),
        ("comment", None),
        ("lyrics", None),
    }
    frames = ID3(path)
    assert not [k for k in frames if k[:4] in ("TCON", "COMM", "USLT")]
    assert read_tags(path)[0].title == "Test Title"


def test_empty_string_for_missing_tag_is_no_change(sample_mp3):
    assert write_tags(
        str(sample_mp3), TagData(comment=""), ID3Version.V2_4, True, False
    ) == []


def test_id3v1_save_writes_v1_tag(sample_mp3):
    write_tags(str(sample_mp3), TagData(title="Old"), ID3Version.V1_1, False, False)
    assert sample_mp3.read_bytes()[-128:].startswith(b"TAGOld")
    assert read_tags(str(sample_mp3))[0].title == "Old"


def test_file_with_only_id3v1_is_recognised(tmp_path):
    mp3 = tmp_path / "v1.mp3"
    tag = b"TAG" + b"Old Song".ljust(30, b"\0") + bytes(94) + b"\xff"
    mp3.write_bytes(b"\xff\xfb\x90\x00" + bytes(413) + tag)
    tags, version = read_tags(str(mp3))
    assert tags.title == "Old Song"
    assert version == ID3Version.V1_1


def test_v2_3_stores_year_where_older_players_look(sample_mp3):
    write_tags(str(sample_mp3), TagData(year="1999"), ID3Version.V2_3, False, False)
    raw = ID3(str(sample_mp3), translate=False)
    assert str(raw["TYER"]) == "1999"
    assert "TDRC" not in raw
    assert read_tags(str(sample_mp3))[0].year == "1999"


def test_default_version_is_v2_4(client, sample_mp3):
    file_id = register_file(str(sample_mp3))
    client.put(f"/api/v1/tags/{file_id}", json={"tags": {"title": "x"}})
    assert read_tags(str(sample_mp3))[1] == ID3Version.V2_4


def test_file_info_includes_path(client, allowed_root_override):
    album = allowed_root_override / "Album"
    album.mkdir()
    file_id = register_file(str(create_minimal_mp3(album / "a.mp3")))
    assert client.get(f"/api/v1/files/{file_id}/tags").json()["path"] == "Album"


# --- MusicBrainz ---


@respx.mock
def test_musicbrainz_apply_skips_missing_values(client, sample_mp3):
    route = respx.get(url__startswith="https://musicbrainz.org/").mock(
        return_value=Response(
            200,
            json={
                "id": "rec",
                "title": "MB Title",
                "releases": [
                    {"title": "MB Album", "media": [{"tracks": [{"title": "x"}]}]}
                ],
            },
        )
    )
    file_id = register_file(str(sample_mp3))
    resp = client.post(
        "/api/v1/musicbrainz/apply",
        json={"file_id": file_id, "recording_id": "rec", "backup": False},
    )
    assert resp.status_code == 200
    assert route.call_count == 1
    tags = read_tags(str(sample_mp3))[0]
    assert (tags.title, tags.album) == ("MB Title", "MB Album")
    assert (tags.track_number, tags.year) == ("1", "2024")
