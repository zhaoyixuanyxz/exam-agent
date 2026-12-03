"""治理队列 HTTP API。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Header, Query

from app.api.deps import get_or_ensure_user
from app.db.models import AppUser, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.db.v23_ids import DEFAULT_USER_ID
from app.models.schemas import (
    GovernanceGroupDetail,
    GovernanceGroupListResponse,
    GovernanceRejectBody,
)
from app.services.governance_query import (
    get_governance_group_detail,
    group_to_list_item,
    is_governance_group_visible,
    list_governance_groups,
)
from app.services.governance_review import (
    approve_group,
    approve_item,
    reject_group,
    reject_item,
)

router = APIRouter(prefix="/api/governance", tags=["governance"])


def _map_value_error(exc: ValueError) -> HTTPException:
    msg = str(exc).strip() or "请求无效"
    return HTTPException(400, msg)


def _require_group(
    session,
    user: AppUser,
    group_id: str,
    *,
    mutate: bool = False,
) -> GovernanceGroup:
    group = session.get(GovernanceGroup, group_id)
    if group is None:
        raise HTTPException(404, "治理组不存在")
    if not is_governance_group_visible(session, user, group):
        if mutate:
            raise HTTPException(403, "forbidden")
        raise HTTPException(404, "治理组不存在")
    return group


def _require_item(
    session,
    user: AppUser,
    item_id: str,
    *,
    mutate: bool = False,
) -> GovernanceItem:
    item = session.get(GovernanceItem, item_id)
    if item is None:
        raise HTTPException(404, "治理项不存在")
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        raise HTTPException(404, "治理项不存在")
    if not is_governance_group_visible(session, user, group):
        if mutate:
            raise HTTPException(403, "forbidden")
        raise HTTPException(404, "治理项不存在")
    return item


@router.get("/groups", response_model=GovernanceGroupListResponse)
def list_groups(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    status: str | None = None,
    source: str | None = None,
    paper_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> GovernanceGroupListResponse:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        rows, total = list_governance_groups(
            s,
            user=user,
            status=status,
            source=source,
            paper_id=paper_id,
            page=page,
            page_size=page_size,
        )
        items = [group_to_list_item(s, g, its) for g, its in rows]
    return GovernanceGroupListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/groups/{group_id}", response_model=GovernanceGroupDetail)
def get_group(
    group_id: str,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> GovernanceGroupDetail:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        detail = get_governance_group_detail(s, group_id, user=user)
        if detail is None:
            raise HTTPException(404, "治理组不存在")
        return detail


@router.post("/groups/{group_id}/approve")
def post_approve_group(
    group_id: str,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, str]:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        _require_group(s, user, group_id, mutate=True)
        try:
            approve_group(s, group_id=group_id)
            s.commit()
        except ValueError as e:
            raise _map_value_error(e) from e
    return {"status": "ok"}


@router.post("/groups/{group_id}/reject")
def post_reject_group(
    group_id: str,
    body: GovernanceRejectBody,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, str]:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        _require_group(s, user, group_id, mutate=True)
        try:
            reject_group(s, group_id=group_id, reason=body.reason)
            s.commit()
        except ValueError as e:
            raise _map_value_error(e) from e
    return {"status": "ok"}


@router.post("/items/{item_id}/approve")
def post_approve_item(
    item_id: str,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, str]:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        _require_item(s, user, item_id, mutate=True)
        try:
            approve_item(s, item_id=item_id)
            s.commit()
        except ValueError as e:
            raise _map_value_error(e) from e
    return {"status": "ok"}


@router.post("/items/{item_id}/reject")
def post_reject_item(
    item_id: str,
    body: GovernanceRejectBody,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, str]:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        _require_item(s, user, item_id, mutate=True)
        try:
            reject_item(s, item_id=item_id, reason=body.reason)
            s.commit()
        except ValueError as e:
            raise _map_value_error(e) from e
    return {"status": "ok"}