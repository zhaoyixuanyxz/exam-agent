from fastapi import APIRouter, Query

from app.models.schemas import ResourceDirectoryItemDTO, ResourceDirectoryListResponse
from app.services.resource_directory import filter_items, load_catalog

router = APIRouter(prefix="/api/resource-directory", tags=["resource-directory"])


@router.get("", response_model=ResourceDirectoryListResponse)
def list_resource_directory(
    kind: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    subject: str | None = Query(default=None),
) -> ResourceDirectoryListResponse:
    rows = filter_items(load_catalog(), kind=kind, stage=stage, subject=subject)
    return ResourceDirectoryListResponse(
        items=[ResourceDirectoryItemDTO.model_validate(row) for row in rows]
    )