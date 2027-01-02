"""The list of music folders, and looking for a new one on the server."""
import asyncio
import os
from pathlib import Path

from fastapi import APIRouter, Query

from app.models.requests import AddFolderRequest
from app.models.responses import FolderPlace, MusicFolder, ServerFolder
from app.services import music_folders, scanner

router = APIRouter()

# A disk that sleeps needs some seconds to start; a network drive that is gone can take minutes
_PATIENCE_SECONDS = 10


def _describe(folder: Path) -> MusicFolder:
    available = folder.is_dir()
    return MusicFolder(
        **scanner.folder_node(folder).model_dump(),
        removable=folder != music_folders.main_folder(),
        available=available,
        writable=available and os.access(folder, os.W_OK),
    )


async def _describe_in_time(folder: Path) -> MusicFolder:
    try:
        return await asyncio.wait_for(asyncio.to_thread(_describe, folder), _PATIENCE_SECONDS)
    except TimeoutError:
        return MusicFolder(
            name=folder.name, path=str(folder), mp3_count=0, has_subdirs=False,
            removable=str(folder) in music_folders.added_folders(), available=False, writable=False,
        )


@router.get("", response_model=list[MusicFolder])
async def list_folders():
    """All music folders, also those that are not connected now."""
    return await asyncio.gather(*map(_describe_in_time, music_folders.all_folders()))


@router.post("", response_model=MusicFolder)
def add_folder(request: AddFolderRequest):
    """Add a folder or drive of the server to the music."""
    return _describe(music_folders.add(request.path))


@router.delete("", status_code=204)
def remove_folder(path: str = Query(...)):
    """Take a folder off the list. The songs in it stay as they are."""
    music_folders.remove(path)


@router.get("/look", response_model=ServerFolder)
def look_for_folder(path: str = Query("", description="Empty for the drives of the server")):
    """Names of the folders on the server, to choose one to add."""
    if not path:
        places = [FolderPlace(name=name, path=place) for name, place in music_folders.places()]
        return ServerFolder(path="", parent="", folders=places, mp3_count=0)
    folder, subfolders, mp3_count = music_folders.look_inside(path)
    return ServerFolder(
        path=str(folder),
        parent="" if folder.parent == folder else str(folder.parent),
        folders=[FolderPlace(name=name, path=place) for name, place in subfolders],
        mp3_count=mp3_count,
    )
