import hashlib
from pathlib import Path

from fastapi import HTTPException

# Global registry: {file_id: absolute_path_str}
# Populated by scan, used by all write operations
_file_registry: dict[str, str] = {}


def get_registry() -> dict[str, str]:
    return _file_registry


def make_file_id(path: str) -> str:
    return hashlib.sha256(path.encode()).hexdigest()[:16]


def register_file(path: str) -> str:
    """Register a file path and return its file_id."""
    file_id = make_file_id(path)
    _file_registry[file_id] = path
    return file_id


def get_registered_path(file_id: str) -> str:
    """Path of a scanned file. Raises 404 if it is unknown or gone."""
    if file_id not in _file_registry:
        raise HTTPException(404, f"File '{file_id}' not found in registry")
    path = _file_registry[file_id]
    if not Path(path).exists():
        raise HTTPException(404, f"File no longer exists: {path}")
    return path


def unregister_file(file_id: str) -> None:
    """Forget a file, e.g. because it was renamed."""
    _file_registry.pop(file_id, None)


def clear_registry() -> None:
    """Clear the registry (used in tests)."""
    _file_registry.clear()
