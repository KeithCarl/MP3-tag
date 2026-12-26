import asyncio
import json
from itertools import islice

from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse
from pathlib import Path

from app.config import settings
from app.dependencies import get_registry
from app.models.requests import ScanRequest
from app.models.responses import FileInfoResponse, FolderTreeResponse
from app.models.file_info import MP3FileInfo
from app.services import scanner
from app.utils.path_guard import validate_path

router = APIRouter()

READ_AT_ONCE = 8


@router.get("/tree", response_model=FolderTreeResponse)
def get_folder_tree(
    path: str = Query("", description="Folder to browse; empty for all music"),
):
    """Return a folder and its immediate subdirectories, with MP3 counts."""
    folder = path.strip() or settings.allowed_root
    nodes = scanner.list_subdirs(folder)
    return FolderTreeResponse(root=scanner.describe_folder(folder), nodes=nodes)


@router.post("/scan-stream")
async def scan_files_stream(request: ScanRequest):
    """Stream scan progress as Server-Sent Events. Each event is a JSON line."""
    max_files = request.limit or settings.max_scan_files
    # Report a folder that can't be opened, instead of an empty list
    for path in request.paths:
        validate_path(path)

    async def read(fpath: str) -> MP3FileInfo | None:
        try:
            return await asyncio.to_thread(scanner._build_file_info, fpath)
        except Exception:
            return None

    async def generate():
        scanned = 0
        skipped = 0
        paths = scanner.iter_mp3_paths(request.paths, settings.max_scan_depth)
        capped = False
        while True:
            # Threads keep the app responsive on slow drives, and reading a few
            # files at a time makes network drives much faster.
            chunk = await asyncio.to_thread(lambda: list(islice(paths, READ_AT_ONCE)))
            if not chunk:
                break
            left = max_files - scanned
            if len(chunk) > left:
                capped = True
                chunk = chunk[:left]
            for info in await asyncio.gather(*(read(p) for p in chunk)):
                if info is None:
                    skipped += 1
                    continue
                scanned += 1
                event = {"type": "file", "scanned": scanned, "file": info.model_dump()}
                yield f"data: {json.dumps(event)}\n\n"
            if capped:
                break
        done = {
            "type": "done",
            "total": scanned,
            "capped": capped,
            "skipped": skipped,
        }
        yield f"data: {json.dumps(done)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/scan", response_model=FileInfoResponse)
async def scan_files(request: ScanRequest):
    """Scan folder paths for MP3 files and populate the file registry."""
    max_files = request.limit or settings.max_scan_files
    files, capped = scanner.scan_folders(
        request.paths,
        max_depth=settings.max_scan_depth,
        max_files=max_files,
    )
    return FileInfoResponse(
        files=files,
        total=len(files),
        capped=capped,
        scanned_paths=request.paths,
    )


@router.get("/{file_id}/tags", response_model=MP3FileInfo)
def get_file_tags(file_id: str, full: bool = False):
    """
    Get tags for a file by its file_id (must be in registry from a prior scan).
    Long texts in native frames are cut unless `full`.
    """
    registry = get_registry()
    if file_id not in registry:
        raise HTTPException(404, f"File '{file_id}' not found in registry")

    path = registry[file_id]
    p = Path(path)
    if not p.exists():
        raise HTTPException(404, f"File no longer exists: {path}")

    return scanner._build_file_info(path, full)
