"""Tests that every tag field can be written, read and removed."""
import pytest
from mutagen.id3 import COMM, ID3

from app.models.file_info import ID3Version, TagData
from app.services import backup_service, rename_service, scanner
from app.services.tag_frames import TAG_FRAMES
from app.services.tag_reader import read_tags
from app.services.tag_writer import write_tags

VALUES = {field: f"Å {field}" for field in TagData.model_fields} | {
    "year": "1999",
    "track_number": "3/12",
    "disc_number": "1/2",
}


def test_every_field_has_a_frame():
    assert set(TAG_FRAMES) == set(TagData.model_fields)


@pytest.mark.parametrize("version", [ID3Version.V2_3, ID3Version.V2_4])
def test_all_fields_round_trip_and_clear(sample_mp3, version):
    path = str(sample_mp3)
    write_tags(path, TagData(**VALUES), version, False, False)
    assert read_tags(path) == (TagData(**VALUES), version)

    write_tags(path, TagData(**dict.fromkeys(VALUES, "")), version, False, False)
    assert read_tags(path)[0] == TagData()


def test_itunes_technical_comments_are_hidden_and_kept(sample_mp3):
    path = str(sample_mp3)
    tags = ID3(path)
    tags.add(COMM(encoding=3, lang="eng", desc="iTunNORM", text="000A"))
    tags.save(path)
    assert read_tags(path)[0].comment is None

    write_tags(path, TagData(comment="Mine"), ID3Version.V2_4, False, False)
    assert read_tags(path)[0].comment == "Mine"
    write_tags(path, TagData(comment=""), ID3Version.V2_4, False, False)
    assert str(ID3(path)["COMM:iTunNORM:eng"]) == "000A"


def test_new_rename_tokens(tmp_path):
    tags = TagData(album_artist="AA", disc_number="2", composer="C")
    item = rename_service.preview_renames(
        [("id", str(tmp_path / "a.mp3"), tags)],
        "{album_artist} {disc} {composer}",
        None,
        None,
    )[0]
    assert item.new_name == "AA 2 C.mp3"


def test_file_info_reports_backup(sample_mp3):
    assert not scanner._build_file_info(str(sample_mp3)).has_backup
    backup_service.create_backup(str(sample_mp3))
    assert scanner._build_file_info(str(sample_mp3)).has_backup
