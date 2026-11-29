"""Active work (v0.30.0): everything that runs, waits or is planned, per customer, and the work items that keep
track of longer work Stackpilot cannot see by itself."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mmn.api.deps import client_ip, current_user, require_admin
from mmn.db import get_db
from mmn.models import Environment, User, WorkItem
from mmn.services import activework, events
from mmn.services.audit import audit

router = APIRouter(prefix="/api/work", tags=["work"])


def _bad(e: Exception) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))


async def _item(db: AsyncSession, wid: str) -> WorkItem:
    w = await db.get(WorkItem, wid)
    if w is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    return w


async def _out(db: AsyncSession, w: WorkItem) -> dict[str, Any]:
    e = await db.get(Environment, w.customer_id) if w.customer_id else None
    return activework.work_item_out(w, e.name if e else None)


def _split(v: str | None, allowed: tuple[str, ...], name: str) -> set[str] | None:
    if not v:
        return None
    out = {x.strip() for x in v.split(",") if x.strip()}
    if out - set(allowed):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=name)
    return out or None


@router.get("")
async def overview(customer_id: str | None = None, recent_hours: int = 24, horizon_days: int = 7,
                   source: str | None = None, state: str | None = None, db: AsyncSession = Depends(get_db),
                   _: User = Depends(current_user)):
    return await activework.collect(db, customer_id=customer_id, recent_hours=recent_hours, horizon_days=horizon_days,
                                    sources=_split(source, activework.SOURCES, "source"),
                                    statuses=_split(state, activework.STATUSES, "state"))


@router.get("/badge")
async def badge(db: AsyncSession = Depends(get_db), _: User = Depends(current_user)):
    return await activework.badge(db)


class StepIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    done: bool = False


class LinkIn(BaseModel):
    kind: Literal["transfer", "task_run", "runbook_run", "change", "ticket", "url", "thread"] = "url"
    id: str = Field(min_length=1, max_length=500)
    label: str | None = Field(default=None, max_length=200)


class WorkIn(BaseModel):
    customer_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    kind: Literal["migration", "project", "maintenance", "incident", "other"] = "project"
    status: Literal["planned", "in_progress", "waiting", "blocked", "done", "cancelled"] = "in_progress"
    progress: int | None = Field(default=None, ge=0, le=100)
    description: str | None = Field(default=None, max_length=20000)
    next_step: str | None = Field(default=None, max_length=500)
    waiting_on: str | None = Field(default=None, max_length=300)
    steps: list[StepIn] = Field(default_factory=list, max_length=50)
    links: list[LinkIn] = Field(default_factory=list, max_length=30)
    due_at: str | None = None
    note: str | None = Field(default=None, max_length=2000)


@router.get("/items/{wid}")
async def get_item(wid: str, db: AsyncSession = Depends(get_db), _: User = Depends(current_user)):
    return await _out(db, await _item(db, wid))


@router.post("/items", status_code=201)
async def create_item(body: WorkIn, request: Request, db: AsyncSession = Depends(get_db),
                      admin: User = Depends(require_admin)):
    try:
        w = await activework.save_work_item(db, body.model_dump(), by=admin.username)
    except activework.WorkError as e:
        raise _bad(e) from e
    await audit(db, "work.create", user=admin, target=w.title, ip=client_ip(request), customer=w.customer_id)
    await db.commit()
    events.publish("work.updated", {"id": w.id})
    return await _out(db, w)


@router.put("/items/{wid}")
async def update_item(wid: str, body: WorkIn, request: Request, db: AsyncSession = Depends(get_db),
                      admin: User = Depends(require_admin)):
    w = await _item(db, wid)
    try:
        await activework.save_work_item(db, body.model_dump(), by=admin.username, item=w)
    except activework.WorkError as e:
        raise _bad(e) from e
    await audit(db, "work.update", user=admin, target=w.title, ip=client_ip(request), status=w.status)
    await db.commit()
    events.publish("work.updated", {"id": w.id})
    return await _out(db, w)


@router.delete("/items/{wid}", status_code=204)
async def delete_item(wid: str, request: Request, db: AsyncSession = Depends(get_db),
                      admin: User = Depends(require_admin)):
    w = await _item(db, wid)
    await audit(db, "work.delete", user=admin, target=w.title, ip=client_ip(request))
    await db.delete(w)
    await db.commit()
    events.publish("work.updated", {"id": wid})
