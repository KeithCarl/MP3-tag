"""The folders with music: ALLOWED_ROOT, and those added in the app."""
import json
import os
import threading
from pathlib import Path

from fastapi import HTTPException

from app.config import settings

# Drives of these types can hold music; a server also has many technical ones
_DRIVE_TYPES = {
    "ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs", "bcachefs", "jfs", "reiserfs",
    "ntfs", "ntfs3", "fuseblk", "vfat", "exfat", "hfsplus", "apfs", "iso9660", "udf",
    "cifs", "smb3", "nfs", "nfs4", "9p", "virtiofs", "fuse.sshfs", "fuse.rclone", "fuse.mergerfs",
}
_NOT_MUSIC = ("/boot", "/snap", "/var", "/etc", "/usr")
# Not real files, so never to be searched
_SYSTEM = ("/proc", "/sys", "/dev")

_lock = threading.Lock()
# Remembered, as every path is checked against it. By file, which differs in tests
_added: dict[str, list[str]] = {}


def _store() -> Path:
    return Path(settings.folders_file)


def added_folders() -> list[str]:
    store = _store()
    if str(store) not in _added:
        try:
            saved = json.loads(store.read_text())
        except FileNotFoundError:
            saved = []
        except (OSError, ValueError) as e:
            # Not remembered as empty: adding a folder would then lose the others
            raise HTTPException(500, f"Could not read your list of folders, {store}: {e}")
        _added[str(store)] = [str(path) for path in saved]
    return _added[str(store)]


def _save(folders: list[str]) -> None:
    store = _store()
    # Replaced in one go, so a crash can't leave half a list
    temporary = store.with_name(store.name + ".new")
    try:
        temporary.write_text(json.dumps(folders, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, store)
    except OSError as e:
        raise HTTPException(500, f"Could not save your list of folders, {store}: {e.strerror}")
    _added[str(store)] = folders


def main_folder() -> Path:
    return Path(settings.allowed_root).resolve()


def all_folders() -> list[Path]:
    main = main_folder()
    return [main, *(p for p in map(Path, added_folders()) if p != main)]


def folder_of(path: Path) -> Path | None:
    """The music folder that a resolved path is in; the nearest, if there are several."""
    inside = [folder for folder in all_folders() if path.is_relative_to(folder)]
    return max(inside, key=lambda folder: len(folder.parts), default=None)


def display_dir(directory: Path) -> str:
    """Where a song is, short. Starts with the name of the music folder, except for the main one."""
    folder = folder_of(directory)
    if folder is None:
        return str(directory)
    inside = directory.relative_to(folder)
    return str(inside if folder == main_folder() else folder.name / inside)


def _is_system(path: Path) -> bool:
    return any(path.is_relative_to(system) for system in _SYSTEM)


def add(path: str) -> Path:
    folder = Path(path.strip())
    if not folder.is_absolute():
        raise HTTPException(400, "Give the whole path of the folder, starting with /")
    folder = folder.resolve()
    if not folder.is_dir():
        raise HTTPException(404, "This folder does not exist")
    if folder == Path("/") or _is_system(folder):
        raise HTTPException(400, "This is not a music folder. Open it and choose a folder inside")
    try:
        os.scandir(folder).close()
    except OSError:
        raise HTTPException(403, "The app is not allowed to read this folder")
    with _lock:
        if known := folder_of(folder):
            raise HTTPException(409, f"This folder is already in your music, in {known}")
        # Folders inside the new one are part of it now
        _save([p for p in added_folders() if not Path(p).is_relative_to(folder)] + [str(folder)])
    return folder


def remove(path: str) -> None:
    """Takes a folder off the list. Nothing in it is changed."""
    with _lock:
        folders = added_folders()
        if path not in folders:
            raise HTTPException(404, "This folder is not in your list")
        _save([p for p in folders if p != path])


def _drives() -> list[str]:
    """Where drives are connected, including network drives."""
    try:
        lines = Path("/proc/self/mounts").read_text().splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        _, place, kind, *_ = line.split(" ")
        # Spaces and the like are written as \040
        place = place.encode().decode("unicode_escape").encode("latin-1").decode(errors="replace")
        # The drives are not opened here, as a network drive that is gone can hang
        if kind in _DRIVE_TYPES and place != "/" and not any(Path(place).is_relative_to(p) for p in _NOT_MUSIC):
            found.append(place)
    return sorted(set(found), key=str.lower)


def places() -> list[tuple[str, str]]:
    """(name, path) of good places to start looking for music."""
    home = str(Path.home())
    drives = [(Path(d).name, d) for d in _drives() if d != home]
    return [*drives, ("Home folder", home), ("Whole server", "/")]


def look_inside(path: str) -> tuple[Path, list[tuple[str, str]], int]:
    """Any folder on the server, its subfolders as (name, path), and how many MP3s it has."""
    folder = Path(path)
    if not folder.is_absolute() or not folder.is_dir():
        raise HTTPException(404, "This folder does not exist")
    folder = folder.resolve()
    subfolders, mp3_count = [], 0
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith(".") or _is_system(Path(entry.path)):
                    continue
                try:
                    if entry.is_dir():
                        subfolders.append((entry.name, entry.path))
                    elif entry.name.lower().endswith(".mp3"):
                        mp3_count += 1
                except OSError:
                    continue
    except OSError:
        raise HTTPException(403, "The app is not allowed to read this folder")
    return folder, sorted(subfolders, key=lambda f: f[0].lower()), mp3_count
