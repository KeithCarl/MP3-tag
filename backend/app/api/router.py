from fastapi import APIRouter
from app.api import files, folders, tags, rename, musicbrainz, audio, backup, covers, transform, lookup

router = APIRouter()

router.include_router(files.router, prefix="/files", tags=["files"])
router.include_router(folders.router, prefix="/folders", tags=["folders"])
router.include_router(tags.router, prefix="/tags", tags=["tags"])
router.include_router(rename.router, prefix="/rename", tags=["rename"])
router.include_router(musicbrainz.router, prefix="/musicbrainz", tags=["musicbrainz"])
router.include_router(covers.router, prefix="/covers", tags=["covers"])
router.include_router(transform.router, prefix="/transform", tags=["transform"])
router.include_router(audio.router, prefix="/audio", tags=["audio"])
router.include_router(backup.router, prefix="/backup", tags=["backup"])
router.include_router(lookup.router, prefix="/lookup", tags=["lookup"])
