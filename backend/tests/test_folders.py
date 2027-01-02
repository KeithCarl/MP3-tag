"""Music folders added in the app."""
import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import folders
from app.config import settings
from app.services import music_folders
from main import app
from tests.helpers import create_minimal_mp3

URL = "/api/v1/folders"


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def usb(tmp_path, monkeypatch):
    """A main folder, and a drive next to it with one album."""
    (tmp_path / "main").mkdir()
    monkeypatch.setattr(settings, "allowed_root", str(tmp_path / "main"))
    create_minimal_mp3(tmp_path / "main" / "a.mp3")
    album = tmp_path / "usb" / "Album"
    album.mkdir(parents=True)
    create_minimal_mp3(album / "b.mp3")
    return tmp_path / "usb"


def add(client, path):
    return client.post(URL, json={"path": str(path)})


def paths(client):
    return [f["path"] for f in client.get(URL).json()]


def scan(client, *folders):
    return client.post("/api/v1/files/scan", json={"paths": [str(f) for f in folders]}).json()["files"]


def test_add_use_and_remove(client, usb):
    tree = {"params": {"path": str(usb)}}
    assert client.get("/api/v1/files/tree", **tree).status_code == 403
    assert scan(client, usb) == []

    assert add(client, usb).json()["removable"] is True
    main, added = client.get(URL).json()
    assert (main["name"], main["removable"], main["mp3_count"]) == ("main", False, 1)
    assert (added["name"], added["available"], added["writable"], added["has_subdirs"]) == ("usb", True, True, True)
    assert [n["name"] for n in client.get("/api/v1/files/tree", **tree).json()["nodes"]] == ["Album"]
    # Songs show which drive they are on
    assert [f["path"] for f in scan(client, usb.parent / "main", usb)] == [".", "usb/Album"]

    # Kept after a restart
    music_folders._added.clear()
    assert paths(client) == [str(usb.parent / "main"), str(usb)]

    assert client.delete(URL, params={"path": str(usb)}).status_code == 204
    assert client.get("/api/v1/files/tree", **tree).status_code == 403
    assert (usb / "Album" / "b.mp3").exists()
    assert client.delete(URL, params={"path": str(usb)}).status_code == 404


def test_main_folder_stays(client, usb):
    assert client.delete(URL, params={"path": str(usb.parent / "main")}).status_code == 404


@pytest.mark.parametrize("path,status", [
    ("/", 400), ("/proc", 400), ("/sys/kernel", 400), ("/nowhere/at/all", 404), ("", 400), ("usb", 400), ("/etc/passwd", 404),
])
def test_wrong_folders(client, usb, path, status):
    assert add(client, path).status_code == status
    assert len(paths(client)) == 1


def test_folders_inside_each_other(client, usb):
    add(client, usb / "Album")
    # The larger folder replaces the one inside
    add(client, usb)
    assert paths(client)[1:] == [str(usb)]
    for again in (usb, usb / "Album", usb.parent / "main", usb / ".." / "usb"):
        assert add(client, again).status_code == 409
    # Around the main folder is fine, and its songs keep their short path
    assert add(client, usb.parent).status_code == 200
    assert paths(client) == [str(usb.parent / "main"), str(usb.parent)]
    assert [f["path"] for f in scan(client, usb.parent / "main")] == ["."]


def test_a_similar_name_is_another_folder(client, usb):
    add(client, usb)
    other = usb.with_name("usb2")
    other.mkdir()
    assert client.get("/api/v1/files/tree", params={"path": str(other)}).status_code == 403


def test_link_out_of_a_folder_is_refused(client, usb):
    (usb / "link").symlink_to("/etc")
    add(client, usb)
    assert client.get("/api/v1/files/tree", params={"path": str(usb / "link")}).status_code == 403


def test_drive_that_is_not_connected(client, usb):
    add(client, usb)
    usb.rename(usb.with_name("away"))
    added = client.get(URL).json()[1]
    assert (added["path"], added["available"], added["writable"]) == (str(usb), False, False)
    assert client.delete(URL, params={"path": str(usb)}).status_code == 204


def test_drive_that_hangs_does_not_block_the_others(client, usb, monkeypatch):
    add(client, usb)
    describe = folders._describe
    monkeypatch.setattr(folders, "_PATIENCE_SECONDS", 0.1)
    monkeypatch.setattr(folders, "_describe", lambda f: time.sleep(0.5) if f == usb else describe(f))
    main, added = client.get(URL).json()
    assert (main["available"], added["available"], added["removable"]) == (True, False, True)


def test_read_only_folder(client, usb, monkeypatch):
    monkeypatch.setattr(os, "access", lambda path, mode: False)
    assert add(client, usb).json()["writable"] is False


def test_damaged_list_is_not_overwritten(client, usb):
    Path(settings.folders_file).write_text("[")
    assert add(client, usb).status_code == 500
    assert Path(settings.folders_file).read_text() == "["


def test_list_that_cannot_be_saved(client, usb, monkeypatch):
    monkeypatch.setattr(settings, "folders_file", "/nowhere/folders.json")
    resp = add(client, usb)
    assert (resp.status_code, "Could not save" in resp.json()["detail"]) == (500, True)
    assert len(paths(client)) == 1


def test_special_characters(client, usb):
    folder = usb / "Å & 100% + #1"
    folder.mkdir()
    add(client, folder)
    assert json.loads(Path(settings.folders_file).read_text()) == [str(folder)]
    assert client.delete(URL, params={"path": str(folder)}).status_code == 204


def test_look_for_a_folder(client, usb):
    (usb / ".hidden").mkdir()
    (usb / "beta").mkdir()
    body = client.get(f"{URL}/look", params={"path": str(usb)}).json()
    assert [f["name"] for f in body["folders"]] == ["Album", "beta"]
    assert (body["parent"], body["mp3_count"]) == (str(usb.parent), 0)
    assert client.get(f"{URL}/look", params={"path": str(usb / "Album")}).json()["mp3_count"] == 1
    root = client.get(f"{URL}/look", params={"path": "/"}).json()
    assert root["parent"] == "" and "proc" not in [f["name"] for f in root["folders"]]
    for wrong in ("/nowhere", "usb", "/etc/passwd"):
        assert client.get(f"{URL}/look", params={"path": wrong}).status_code == 404


def test_places_to_start(client, monkeypatch):
    mounts = "\n".join([
        "/dev/sda1 / ext4 rw 0 0", "proc /proc proc rw 0 0", "/dev/sda2 /boot/efi vfat rw 0 0", "tmpfs /run tmpfs rw 0 0",
        r"/dev/sdb1 /media/me/My\040Music\040\303\245 ntfs3 rw 0 0", "//nas/music /mnt/nas cifs rw 0 0", "//nas/music /mnt/nas cifs rw 0 0",
    ])
    read = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda p, *a, **k: mounts if str(p) == "/proc/self/mounts" else read(p, *a, **k))
    monkeypatch.setattr(Path, "home", lambda: Path("/home/me"))
    places = client.get(f"{URL}/look").json()["folders"]
    assert [(p["name"], p["path"]) for p in places] == [
        ("My Music å", "/media/me/My Music å"), ("nas", "/mnt/nas"), ("Home folder", "/home/me"), ("Whole server", "/"),
    ]
