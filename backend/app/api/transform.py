from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.dependencies import get_registered_path
from app.models.file_info import ID3Version
from app.models.responses import TagWriteResult
from app.models.transform import TransformRequest
from app.services import actions_service, tag_reader, tag_writer

router = APIRouter()


def _run(request: TransformRequest, write: bool) -> list[TagWriteResult]:
    try:
        transform = actions_service.build_transform(
            request.action, request.total_files or len(request.file_ids)
        )
    except ValueError as e:
        raise HTTPException(422, str(e))

    results = []
    for index, file_id in enumerate(request.file_ids, request.offset):
        filename = ""
        try:
            path = get_registered_path(file_id)
            filename = Path(path).name
            tags, version = tag_reader.read_tags(path)
            changes = transform(filename, tags, index)
            diff = tag_writer.compute_diff(tags, changes)
            if write and diff:
                if version == ID3Version.NONE:
                    version = ID3Version.V2_4
                tag_writer.write_tags(path, changes, version, False, request.backup)
        except Exception as e:  # one bad file must not stop the others
            error = e.detail if isinstance(e, HTTPException) else str(e)
            results.append(
                TagWriteResult(
                    file_id=file_id,
                    filename=filename,
                    success=False,
                    diff=[],
                    error=error,
                )
            )
        else:
            results.append(
                TagWriteResult(
                    file_id=file_id, filename=filename, success=True, diff=diff
                )
            )
    return results


# Not async: FastAPI then runs these in a thread, so big jobs don't block the app
@router.post("/preview", response_model=list[TagWriteResult])
def preview_transform(request: TransformRequest):
    """Show what an action would change, without changing anything."""
    return _run(request, write=False)


@router.post("/apply", response_model=list[TagWriteResult])
def apply_transform(request: TransformRequest):
    """Apply an action. Files that would not change are not written."""
    return _run(request, write=True)
