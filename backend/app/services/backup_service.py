import os
import shutil
from pathlib import Path

from app.config import settings


def create_backup(path: str) -> str:
    """
    Create a .bak backup of the file. Returns backup path.

    An existing backup is kept, so it always holds the original file rather
    than the result of an earlier edit.
    """
    backup_path = get_backup_path(path)
    if Path(backup_path).exists():
        return backup_path

    # Copy to a temporary name first: a half-written backup would never be replaced
    tmp_path = Path(backup_path + ".tmp")
    try:
        shutil.copy2(path, str(tmp_path))
        os.replace(tmp_path, backup_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return backup_path


def get_backup_path(path: str) -> str:
    """Return the expected backup path for a file."""
    src = Path(path)
    return str(src.with_suffix(src.suffix + settings.default_backup_suffix))


def backup_exists(path: str) -> bool:
    """Check if backup exists for a given file."""
    return Path(get_backup_path(path)).exists()


def restore_backup(path: str) -> bool:
    """Restore a backup file to its original path. Returns True on success."""
    backup = Path(get_backup_path(path))
    if not backup.exists():
        return False
    shutil.copy2(str(backup), path)
    return True


def delete_backup(path: str) -> bool:
    """Delete backup file. Returns True if it existed and was deleted."""
    backup = Path(get_backup_path(path))
    if backup.exists():
        backup.unlink()
        return True
    return False
