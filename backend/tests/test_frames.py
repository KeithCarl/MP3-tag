from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mutagen.id3 import ID3, Frames

from app.dependencies import register_file
from app.models.file_info import TagData
from app.services.frame_service import read_frames
from app.services.tag_reader import read_tags
from app.services.tag_writer import write_tags
from main import app

F = Frames


@pytest.fixture
def song(sample_mp3: Path) -> str:
    tags = ID3(sample_mp3)
    tags.delete(sample_mp3)
    tags = ID3()
    for frame in [
        F["TIT2"](3, ["Title"]),
        F["TBPM"](3, ["120"]),
        F["TXXX"](3, "MOOD", ["Happy", "Calm"]),
        F["TXXX"](3, "a:b", ["one\ntwo"]),
        F["WOAR"]("http://x"),
        F["WXXX"](3, "d", "http://y"),
        F["PRIV"]("WM/x", b"\x01\x02"),
        F["POPM"]("me", 128, 3),
        F["UFID"]("mb", b"id-1"),
        F["TIPL"](3, [["producer", "X"]]),
        F["TMOO"](3, ["sad"]),
        F["TDOR"](3, ["2020-01-02"]),
        F["COMM"](3, "eng", "", ["main"]),
        F["COMM"](3, "eng", "note", ["other"]),
        F["COMM"](3, "eng", "iTunNORM", ["0000"]),
        F["USLT"](3, "swe", "", "la\nla"),
        F["APIC"](3, "image/png", 3, "c", b"12345"),
        F["RVA2"]("vol", 1, 1.5, 0.5),
    ]:
        tags.add(frame)
    tags.save(sample_mp3, v2_version=4)
    return str(sample_mp3)


def audio(path: str) -> bytes:
    data = Path(path).read_bytes()
    size = 0
    for b in data[6:10]:
        size = size * 128 + b
    return data[10 + size :]


def frames(path: str) -> dict[str, str]:
    return {k: f.text for k, f in read_frames(ID3(path)).items()}


def save(path, changes, dry_run=False, tags=None):
    return write_tags(path, tags or TagData(), dry_run, True, changes)


def test_every_other_frame_is_listed(song):
    info = read_frames(ID3(song))
    assert {k: (f.kind.value, f.text) for k, f in info.items()} == {
        "APIC": ("picture", "image/png, 5 bytes"),
        "COMM:iTunNORM:eng": ("data", "0000"),
        "COMM:note:eng": ("text", "other"),
        "POPM:me": ("data", "rating 128 of 255"),
        "PRIV:WM/x": ("data", "2 bytes"),
        "RVA2:vol": ("data", "+1.5 dB"),
        "TBPM": ("text", "120"),
        "TDOR": ("text", "2020-01-02"),
        "TIPL": ("data", "producer: X"),
        "TMOO": ("text", "sad"),
        "TXXX:MOOD": ("text", "Happy\nCalm"),
        "TXXX:a:b": ("text", "one\ntwo"),
        "UFID:mb": ("data", "id-1"),
        "WOAR": ("text", "http://x"),
        "WXXX:d": ("text", "http://y"),
    }


@pytest.mark.parametrize(
    "key, text",
    [
        ("TBPM", "98"),
        ("TXXX:MOOD", "Happy\nSad\nCalm"),
        ("TXXX:a:b", "one\nthree"),
        ("TXXX:new", "x"),
        ("TPUB", "Label"),
        ("WOAR", "http://q\nhttp://z"),
        ("WXXX:d", "http://z"),
        ("COMM:note:eng", "changed"),
        ("TDOR", "2021"),
        ("TBPM", ""),
        ("PRIV:WM/x", ""),
        ("COMM:iTunNORM:eng", ""),
        ("TIPL", ""),
    ],
)
def test_change_leaves_the_rest_alone(song, key, text):
    before, sound, original = frames(song), audio(song), Path(song).read_bytes()
    diff = save(song, {key: text})
    assert [(d.field, d.old_value, d.new_value) for d in diff] == [
        (key, before.get(key), text or None)
    ]
    expected = {**before, key: text}
    if not text:
        del expected[key]
    assert frames(song) == expected
    assert audio(song) == sound
    tags, _ = read_tags(song)
    assert (tags.title, tags.comment, tags.lyrics) == ("Title", "main", "la\nla")
    assert Path(song + ".bak").read_bytes() == original


def test_values_stay_separate(song):
    save(song, {"TXXX:MOOD": "A\nB", "TXXX:a:b": "one\nthree"})
    tags = ID3(song)
    assert tags["TXXX:MOOD"].text == ["A", "B"]
    assert tags["TXXX:a:b"].text == ["one\nthree"]


def test_frames_and_fields_together(song):
    diff = save(song, {"TBPM": "98"}, tags=TagData(title="New", comment="c"))
    assert [d.field for d in diff] == ["title", "comment", "TBPM"]
    assert read_tags(song)[0].title == "New"
    assert frames(song)["TBPM"] == "98"


@pytest.mark.parametrize("key", ["TIT2", "APIC", "PRIV:WM/x", "TIPL", "XXXX", "COMM", ""])
@pytest.mark.parametrize("dry_run", [True, False])
def test_refused(song, key, dry_run):
    before = Path(song).read_bytes()
    with pytest.raises(ValueError):
        save(song, {"TBPM": "1", key: "x"}, dry_run=dry_run)
    assert Path(song).read_bytes() == before
    assert not Path(song + ".bak").exists()


@pytest.mark.parametrize("key", ["TIT2", "APIC"])
def test_can_not_be_removed_here(song, key):
    with pytest.raises(ValueError):
        save(song, {key: ""})


def test_bad_date(song):
    with pytest.raises(ValueError, match="date"):
        save(song, {"TDOR": "last year"})


def test_long_text_is_cut_only_in_the_list(song):
    save(song, {"TXXX:long": "x" * 1000})
    client = TestClient(app)
    file_id = register_file(song)
    short = client.get(f"/api/v1/files/{file_id}/tags").json()["frames"]["TXXX:long"]
    full = client.get(f"/api/v1/files/{file_id}/tags?full=true").json()["frames"]
    assert (len(short["text"]), short["cut"]) == (300, True)
    assert (len(full["TXXX:long"]["text"]), full["TXXX:long"]["cut"]) == (1000, False)


def test_api(song):
    client = TestClient(app)
    body = {"file_ids": [register_file(song)], "tags": {}, "frames": {"TBPM": "99"}}
    diff = [{"field": "TBPM", "old_value": "120", "new_value": "99"}]
    assert client.post("/api/v1/tags/preview", json=body).json()[0]["diff"] == diff
    assert frames(song)["TBPM"] == "120"
    assert client.post("/api/v1/tags/batch", json=body).json()[0]["diff"] == diff
    assert frames(song)["TBPM"] == "99"


def test_file_without_tags(sample_mp3):
    ID3(sample_mp3).delete(sample_mp3)
    save(str(sample_mp3), {"TBPM": "98"})
    assert frames(str(sample_mp3)) == {"TBPM": "98"}
