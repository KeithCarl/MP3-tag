import os
from collections.abc import Iterator
from pathlib import Path

from fastapi import HTTPException

from app.config import settings
from app.dependencies import register_file, make_file_id
from app.models.file_info import MP3FileInfo, FolderNode, ID3Version, TagData
from app.services.backup_service import backup_exists
from app.services.cover_service import cover_id
from app.services.frame_service import read_frames
from app.services.tag_reader import load_id3, read_tags, read_audio_info
from app.utils.path_guard import validate_path


def scan_folders(
    paths: list[str],
    max_depth: int | None = None,
    max_files: int | None = None,
) -> tuple[list[MP3FileInfo], bool]:
    """
    Scan folder paths for MP3 files up to max_depth.
    Returns (files, was_capped) where was_capped=True if file limit hit.
    """
    if max_depth is None:
        max_depth = settings.max_scan_depth
    if max_files is None:
        max_files = settings.max_scan_files

    results: list[MP3FileInfo] = []
    capped = False

    for base_path in paths:
        # Validate the path
        try:
            validated = validate_path(base_path)
        except Exception:
            continue

        base_str = str(validated)
        base_depth = base_str.rstrip(os.sep).count(os.sep)

        for root, dirs, files in os.walk(base_str):
            current_depth = root.rstrip(os.sep).count(os.sep) - base_depth
            if current_depth >= max_depth:
                dirs.clear()
                continue

            # Sort for consistent ordering
            dirs.sort()

            for fname in sorted(files):
                if not fname.lower().endswith(".mp3"):
                    continue
                if len(results) >= max_files:
                    capped = True
                    return results, capped

                fpath = os.path.join(root, fname)
                try:
                    info = _build_file_info(fpath)
                    results.append(info)
                except Exception:
                    # Skip files that can't be read
                    continue

    return results, capped


def iter_mp3_paths(paths: list[str], max_depth: int) -> Iterator[str]:
    """Find MP3 files in folders and their subfolders, up to max_depth levels."""
    for base_path in paths:
        base = str(validate_path(base_path))
        base_depth = base.rstrip(os.sep).count(os.sep)
        for root, dirs, files in os.walk(base):
            if root.rstrip(os.sep).count(os.sep) - base_depth >= max_depth:
                dirs.clear()
                continue
            dirs.sort()
            for name in sorted(files):
                if name.lower().endswith(".mp3"):
                    yield os.path.join(root, name)


def _build_file_info(fpath: str, full: bool = False) -> MP3FileInfo:
    """
    Build MP3FileInfo for a given file path, registering it.
    Long texts in frames are cut unless `full`.
    """
    file_id = register_file(fpath)
    stat = os.stat(fpath)
    size_bytes = stat.st_size

    try:
        duration, bitrate = read_audio_info(fpath)
    except Exception:
        duration, bitrate = 0.0, 0

    id3 = load_id3(fpath)
    try:
        tag_data, id3_ver = read_tags(fpath, id3)
    except Exception:
        tag_data = TagData()
        id3_ver = ID3Version.NONE

    allowed_root = Path(settings.allowed_root).resolve()
    try:
        rel_dir = str(Path(fpath).parent.relative_to(allowed_root))
    except ValueError:
        rel_dir = str(Path(fpath).parent)

    return MP3FileInfo(
        file_id=file_id,
        filename=os.path.basename(fpath),
        path=rel_dir,
        size_bytes=size_bytes,
        duration_seconds=round(duration, 2),
        bitrate_kbps=bitrate,
        id3_version=id3_ver,
        tags=tag_data,
        frames=read_frames(id3, full),
        has_backup=backup_exists(fpath),
        cover_id=cover_id(id3),
    )


def _folder_node(folder: Path) -> FolderNode:
    """Count the MP3s directly in a folder and check for subfolders."""
    mp3_count = 0
    has_subdirs = False
    try:
        # One pass with scandir: much faster than separate calls on network drives
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_dir():
                    has_subdirs = True
                elif entry.name.lower().endswith(".mp3"):
                    mp3_count += 1
    except OSError:
        pass
    return FolderNode(
        name=folder.name or str(folder),
        path=str(folder),
        mp3_count=mp3_count,
        has_subdirs=has_subdirs,
    )


def describe_folder(path: str) -> FolderNode:
    """Describe one folder. Raises HTTPException like list_subdirs."""
    return _folder_node(validate_path(path))


def list_subdirs(path: str) -> list[FolderNode]:
    """
    Return immediate subdirectories with MP3 counts.
    Raises HTTPException if path is outside allowed root or does not exist.
    """
    # Let HTTPException propagate to the API layer
    validated = validate_path(path)
    if not validated.is_dir():
        raise HTTPException(400, "This is a file, not a folder")
    try:
        folders = [entry for entry in validated.iterdir() if entry.is_dir()]
    except PermissionError:
        raise HTTPException(403, "The app is not allowed to read this folder")
    return [_folder_node(f) for f in sorted(folders, key=lambda f: f.name.lower())]
