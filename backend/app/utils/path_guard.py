from pathlib import Path
from fastapi import HTTPException
from app.services import music_folders


def validate_path(user_path: str) -> Path:
    """Validate that a path is within one of the music folders and exists."""
    p = Path(user_path).resolve()
    if music_folders.folder_of(p) is None:
        raise HTTPException(403, "This folder is not in your music folders. Use Add folder to add it")
    if not p.exists():
        raise HTTPException(404, "This folder does not exist")
    return p
