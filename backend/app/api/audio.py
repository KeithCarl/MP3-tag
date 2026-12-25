from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.dependencies import get_registered_path

router = APIRouter()


@router.get("/{file_id}")
def get_audio(file_id: str):
    """Send a song to the music player, or the part it asks for when jumping."""
    return FileResponse(
        get_registered_path(file_id),
        media_type="audio/mpeg",
        # Tags may change, which moves the sound inside the file
        headers={"Cache-Control": "no-cache"},
    )
