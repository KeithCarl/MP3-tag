from uuid import UUID

from pydantic import BaseModel, Field
from app.models.file_info import TagData


class ScanRequest(BaseModel):
    paths: list[str]
    limit: int | None = None


class AddFolderRequest(BaseModel):
    path: str


class TagWriteRequest(BaseModel):
    tags: TagData
    # Native frames by key, such as TBPM. Missing = keep, empty = remove
    frames: dict[str, str] = {}
    dry_run: bool = False
    backup: bool = True


class BatchTagWriteRequest(BaseModel):
    file_ids: list[str]
    tags: TagData
    # Native frames by key, such as TBPM. Missing = keep, empty = remove
    frames: dict[str, str] = {}
    dry_run: bool = False
    backup: bool = True


class RenamePreviewRequest(BaseModel):
    file_ids: list[str]
    template: str | None = None
    regex_match: str | None = None
    regex_replace: str | None = None
    dry_run: bool = True


class RenameApplyRequest(BaseModel):
    file_ids: list[str]
    template: str | None = None
    regex_match: str | None = None
    regex_replace: str | None = None


class CoverFromReleaseRequest(BaseModel):
    release_id: UUID
    backup: bool = True


class CoverFromAddressRequest(BaseModel):
    url: str
    backup: bool = True


class MBApplyRequest(BaseModel):
    file_id: str
    recording_id: str
    fields: list[str] = Field(
        default=["title", "artist", "album", "year", "track_number"]
    )
    dry_run: bool = False
    backup: bool = True
