import hashlib

from mutagen.id3 import APIC, ID3, ID3NoHeaderError, PictureType

from app.services import backup_service

MAX_COVER_BYTES = 10 * 1024 * 1024


class InvalidCoverError(ValueError):
    """The data is not a picture we can store as a cover."""


def detect_mime(data: bytes) -> str | None:
    """Recognise a picture by its content; file names and headers can be wrong."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def find_cover(tags: ID3 | None) -> APIC | None:
    """The front cover, or else the first picture, as music players do."""
    pictures = tags.getall("APIC") if tags else []
    fronts = [p for p in pictures if p.type == PictureType.COVER_FRONT]
    return next(iter(fronts or pictures), None)


def cover_id(tags: ID3 | None) -> str | None:
    """Short fingerprint of the cover: equal covers have equal ids."""
    cover = find_cover(tags)
    return hashlib.sha256(cover.data).hexdigest()[:16] if cover else None


def read_cover(path: str) -> bytes | None:
    try:
        cover = find_cover(ID3(path))
    except ID3NoHeaderError:
        return None
    return cover.data if cover else None


def write_cover(path: str, data: bytes | None, backup: bool = True) -> None:
    """
    Replace the cover, or remove it if data is None.
    Other pictures (back cover, artist...), tags and the ID3 version are kept.
    """
    mime = None
    if data is not None:
        if len(data) > MAX_COVER_BYTES:
            raise InvalidCoverError("The picture is larger than 10 MB")
        mime = detect_mime(data)
        if mime is None:
            raise InvalidCoverError("The file is not a JPEG or PNG picture")

    try:
        tags = ID3(path)
        # v2.2 cannot be written, so it becomes v2.3; v1 has no room for pictures
        version = 3 if tags.version[:2] in ((2, 2), (2, 3)) else 4
    except ID3NoHeaderError:
        tags = ID3()
        version = 4

    current = find_cover(tags)
    if data is None and current is None:
        return
    if backup:
        backup_service.create_backup(path)

    others = [
        p
        for p in tags.getall("APIC")
        if p is not current and p.type != PictureType.COVER_FRONT
    ]
    tags.setall("APIC", others)
    if data is not None:
        # Pictures with the same description would replace each other
        description = "Cover"
        while f"APIC:{description}" in tags:
            description += " "
        tags.add(
            APIC(
                encoding=3,
                mime=mime,
                type=PictureType.COVER_FRONT,
                desc=description,
                data=data,
            )
        )

    if version == 3:
        tags.update_to_v23()
    tags.save(path, v2_version=version)
