from pydantic import BaseModel
from app.models.file_info import MP3FileInfo, TagData, FolderNode


class FileInfoResponse(BaseModel):
    files: list[MP3FileInfo]
    total: int
    capped: bool
    scanned_paths: list[str]


class TagDiffField(BaseModel):
    field: str
    old_value: str | None
    new_value: str | None


class TagDiffResult(BaseModel):
    file_id: str
    filename: str
    diff: list[TagDiffField]
    error: str | None = None


class TagWriteResult(BaseModel):
    file_id: str
    filename: str
    success: bool
    diff: list[TagDiffField]
    error: str | None = None


class RenamePreviewItem(BaseModel):
    file_id: str
    old_name: str
    new_name: str
    conflict: bool = False
    error: str | None = None


class RenamePreviewResponse(BaseModel):
    items: list[RenamePreviewItem]


class RenameApplyResult(BaseModel):
    file_id: str
    old_name: str
    new_name: str
    new_file_id: str | None = None  # file_id is derived from the path, so it changes
    success: bool
    error: str | None = None


class MBRecording(BaseModel):
    id: str
    title: str
    artist: str | None = None
    album: str | None = None
    year: str | None = None
    track_number: str | None = None
    score: int | None = None


class MBRelease(BaseModel):
    id: str
    title: str
    artist: str | None = None
    year: str | None = None
    tracks: list[dict] = []


class CoverCandidate(BaseModel):
    release_id: str
    title: str
    artist: str
    year: str | None = None
    country: str | None = None
    thumbnail_url: str


class BackupInfo(BaseModel):
    file_id: str
    original_path: str
    backup_path: str
    backup_exists: bool


class FolderTreeResponse(BaseModel):
    root: FolderNode  # the browsed folder itself, which may hold songs too
    nodes: list[FolderNode]


class MusicFolder(FolderNode):
    removable: bool  # added in the app
    available: bool  # false for a drive that is not connected
    writable: bool


class FolderPlace(BaseModel):
    name: str
    path: str


class ServerFolder(BaseModel):
    path: str  # empty for the list of drives
    parent: str  # empty for the list of drives
    folders: list[FolderPlace]
    mp3_count: int


class LookupResult(BaseModel):
    value: str | None = None
    note: str = ""  # why there is no value, or where it comes from
    retry: bool = False  # no value now, but maybe later
    thumbnail_url: str | None = None  # small version, if the value is the address of a picture
