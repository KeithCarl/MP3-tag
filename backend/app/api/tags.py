from fastapi import APIRouter, HTTPException
from pathlib import Path

from app.dependencies import get_registered_path, get_registry
from app.models.requests import TagWriteRequest, BatchTagWriteRequest
from app.models.responses import TagWriteResult, TagDiffResult
from app.services import tag_writer

router = APIRouter()

# Not async: FastAPI then runs these in threads, so saving to a slow drive does not
# block the rest of the app, and several files can be saved at once


@router.put("/{file_id}", response_model=TagWriteResult)
def update_tags(file_id: str, request: TagWriteRequest):
    """Update tags for a single file."""
    path = get_registered_path(file_id)
    filename = Path(path).name

    try:
        diff = tag_writer.write_tags(
            path=path,
            tag_data=request.tags,
            version=request.version,
            dry_run=request.dry_run,
            backup=request.backup,
        )
        return TagWriteResult(
            file_id=file_id,
            filename=filename,
            success=True,
            diff=diff,
        )
    except Exception as e:
        raise HTTPException(500, f"Failed to write tags: {e}")


@router.post("/batch", response_model=list[TagWriteResult])
def batch_update_tags(request: BatchTagWriteRequest):
    """Update the same tags across multiple files."""
    results: list[TagWriteResult] = []

    for file_id in request.file_ids:
        try:
            path = get_registered_path(file_id)
            filename = Path(path).name
        except HTTPException as e:
            results.append(
                TagWriteResult(
                    file_id=file_id,
                    filename="",
                    success=False,
                    diff=[],
                    error=e.detail,
                )
            )
            continue

        try:
            diff = tag_writer.write_tags(
                path=path,
                tag_data=request.tags,
                version=request.version,
                dry_run=request.dry_run,
                backup=request.backup,
            )
            results.append(
                TagWriteResult(
                    file_id=file_id,
                    filename=filename,
                    success=True,
                    diff=diff,
                )
            )
        except Exception as e:
            results.append(
                TagWriteResult(
                    file_id=file_id,
                    filename=Path(get_registry().get(file_id, "")).name,
                    success=False,
                    diff=[],
                    error=str(e),
                )
            )

    return results


@router.post("/preview", response_model=list[TagDiffResult])
def preview_tag_changes(request: BatchTagWriteRequest):
    """Preview tag changes (dry_run forced to True) for multiple files."""
    results: list[TagDiffResult] = []

    for file_id in request.file_ids:
        try:
            path = get_registered_path(file_id)
            filename = Path(path).name
        except HTTPException as e:
            results.append(
                TagDiffResult(
                    file_id=file_id,
                    filename="",
                    diff=[],
                    error=e.detail,
                )
            )
            continue

        try:
            diff = tag_writer.write_tags(
                path=path,
                tag_data=request.tags,
                version=request.version,
                dry_run=True,  # Always dry_run for preview
                backup=False,
            )
            results.append(
                TagDiffResult(
                    file_id=file_id,
                    filename=filename,
                    diff=diff,
                )
            )
        except Exception as e:
            results.append(
                TagDiffResult(
                    file_id=file_id,
                    filename=filename,
                    diff=[],
                    error=str(e),
                )
            )

    return results
