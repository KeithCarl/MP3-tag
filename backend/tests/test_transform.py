"""Tests for tags from filenames and quick actions."""
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.dependencies import register_file
from app.models.file_info import ID3Version, TagData
from app.services import backup_service
from app.services.actions_service import change_case, trim
from app.services.filename_parser import FilenamePattern
from app.services.tag_reader import read_tags
from app.services.tag_writer import write_tags
from main import app
from tests.helpers import create_minimal_mp3


def parse(pattern, stem):
    found = FilenamePattern(pattern).parse(stem)
    return found.model_dump(exclude_none=True) if found else None


@pytest.mark.parametrize(
    "pattern, stem, expected",
    [
        (
            "{track} - {artist} - {title}",
            "01 - Åsa - Sång",
            {"track_number": "01", "artist": "Åsa", "title": "Sång"},
        ),
        ("{artist} - {title}.mp3", "A - B - C", {"artist": "A", "title": "B - C"}),
        ("{track} {title}", "7 99 Balloons", {"track_number": "7", "title": "99 Balloons"}),
        ("{track}{title}", "07Song", {"track_number": "07", "title": "Song"}),
        ("{skip} - {title}", "junk - Song", {"title": "Song"}),
        ("{title} ({year})", "Song (Live) (1999)", {"title": "Song (Live)", "year": "1999"}),
        ("{artist} - {title}", "A   -  B", {"artist": "A", "title": "B"}),
        # The first separator is not always the right one
        (
            "{artist} - {track} - {title}",
            "A - B - 03 - T",
            {"artist": "A - B", "track_number": "03", "title": "T"},
        ),
        ("{artist} - {title}", "No separator", None),
        ("{title} [x]", "Song x", None),
        ("{year} {title}", "99 Song", None),
    ],
)
def test_parse_filename(pattern, stem, expected):
    assert parse(pattern, stem) == expected


@pytest.mark.parametrize(
    "pattern",
    ["", "no tokens", "{skip}", "{nope}", "{}", "{title}{artist}", "{title}-{title}"],
)
def test_invalid_patterns(pattern):
    with pytest.raises(ValueError):
        FilenamePattern(pattern)


def test_difficult_filename_is_fast():
    pattern = "-".join(f"{{{t}}}" for t in ["artist", "title", "album", "genre"])
    pattern += "-{skip}" * 6 + "!"
    start = time.monotonic()
    assert parse(pattern, "-" * 250) is None
    assert time.monotonic() - start < 5


@pytest.mark.parametrize(
    "mode, text, expected",
    [
        ("title", "DON'T stop (the music)", "Don't Stop (The Music)"),
        ("title", "ÅNGEST på ön", "Ångest På Ön"),
        ("title", "'til r.e.m. ac/dc", "'Til R.E.M. Ac/Dc"),
        ("sentence", "HELLO World. ÄR du", "Hello world. är du"),
        ("sentence", "(what) EVER", "(What) ever"),
        ("upper", "åäö", "ÅÄÖ"),
        ("lower", "ÅÄÖ", "åäö"),
    ],
)
def test_change_case(mode, text, expected):
    assert change_case(text, mode) == expected


def test_trim_keeps_line_breaks():
    assert trim("  a   b\t c \n d ") == "a b c \n d"


# --- API ---


@pytest.fixture
def songs(tmp_path):
    """Three files; the last one does not look like the others."""
    paths = []
    for name in ("01 - Abba - Waterloo", "02 - Abba - SOS", "random"):
        path = str(create_minimal_mp3(tmp_path / f"{name}.mp3"))
        write_tags(path, TagData(comment="note"), ID3Version.V2_3, False, False)
        paths.append(path)
    return paths


def run(kind, paths, action, **extra):
    ids = [register_file(p) for p in paths]
    return TestClient(app).post(
        f"/api/v1/transform/{kind}", json={"file_ids": ids, "action": action, **extra}
    )


FROM_NAME = {"type": "filename", "pattern": "{track} - {artist} - {title}"}


def test_preview_changes_nothing(songs):
    before = [Path(p).read_bytes() for p in songs]
    results = run("preview", songs, FROM_NAME).json()
    assert [r["success"] for r in results] == [True, True, False]
    assert {d["field"] for d in results[0]["diff"]} == {"track_number", "artist", "title"}
    assert [Path(p).read_bytes() for p in songs] == before


def test_apply_from_filename(songs):
    untouched = Path(songs[2]).read_bytes()
    results = run("apply", songs, FROM_NAME).json()
    assert "does not match" in results[2]["error"]

    tags, version = read_tags(songs[0])
    assert (tags.track_number, tags.artist, tags.title) == ("01", "Abba", "Waterloo")
    assert (tags.album, tags.comment) == ("Test Album", "note")
    assert version == ID3Version.V2_3  # keeps the version the file had
    assert backup_service.backup_exists(songs[0])
    assert Path(songs[2]).read_bytes() == untouched
    assert not backup_service.backup_exists(songs[2])


def test_numbering_follows_given_order(songs):
    order = [songs[2], songs[0], songs[1]]
    run("apply", order, {"type": "number", "pad": True, "total": True})
    assert [read_tags(p)[0].track_number for p in order] == ["01/03", "02/03", "03/03"]
    run("apply", order, {"type": "number", "start": 9})
    assert [read_tags(p)[0].track_number for p in order] == ["9", "10", "11"]


def test_replace_is_plain_text(songs):
    write_tags(songs[0], TagData(title="A.b (Live)"), ID3Version.V2_4, False, False)
    action = {"type": "replace", "fields": ["title"], "find": "a.B", "replace": r"\1"}
    run("apply", songs[:1], action)
    assert read_tags(songs[0])[0].title == r"\1 (Live)"

    run("apply", songs[:1], {**action, "find": "LIVE", "match_case": True})
    assert read_tags(songs[0])[0].title == r"\1 (Live)"


def test_unchanged_files_are_not_written(songs):
    before = Path(songs[0]).read_bytes()
    result = run("apply", songs[:1], {"type": "trim", "fields": ["title"]}).json()[0]
    assert result["success"] and result["diff"] == []
    assert Path(songs[0]).read_bytes() == before
    assert not backup_service.backup_exists(songs[0])


def test_missing_tags_stay_missing(songs):
    action = {"type": "case", "fields": ["composer", "title"], "mode": "upper"}
    diff = run("preview", songs[:1], action).json()[0]["diff"]
    assert [d["field"] for d in diff] == ["title"]


@pytest.mark.parametrize(
    "action",
    [
        {"type": "filename", "pattern": "{nope}"},
        {"type": "replace", "fields": ["title"], "find": ""},
        {"type": "case", "fields": [], "mode": "upper"},
        {"type": "case", "fields": ["path"], "mode": "upper"},
        {"type": "unknown"},
    ],
)
def test_invalid_actions_are_refused(songs, action):
    assert run("apply", songs, action).status_code == 422


def test_unknown_file_does_not_stop_the_rest(songs):
    ids = ["nope", register_file(songs[0])]
    resp = TestClient(app).post(
        "/api/v1/transform/apply",
        json={"file_ids": ids, "action": {"type": "number"}},
    )
    assert [r["success"] for r in resp.json()] == [False, True]


def test_numbering_one_file_at_a_time(songs):
    action = {"type": "number", "pad": True, "total": True}
    for i, path in enumerate(songs):
        run("apply", [path], action, offset=i, total_files=3)
    assert [read_tags(p)[0].track_number for p in songs] == ["01/03", "02/03", "03/03"]


def test_saving_many_files_at_once(tmp_path):
    client = TestClient(app)
    paths = [create_minimal_mp3(tmp_path / f"{i}.mp3") for i in range(30)]
    originals = [p.read_bytes() for p in paths]

    def save(i):
        body = {"file_ids": [register_file(str(paths[i]))], "tags": {"title": f"T{i}"}}
        return client.post("/api/v1/tags/batch", json=body).json()[0]["success"]

    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(save, range(30)))
    assert [read_tags(str(p))[0].title for p in paths] == [f"T{i}" for i in range(30)]
    assert [Path(f"{p}.bak").read_bytes() for p in paths] == originals
