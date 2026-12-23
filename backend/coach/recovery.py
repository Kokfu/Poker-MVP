"""Host-only Coach portability and recovery. AccessBoundary runs before body parsing."""
from contextlib import contextmanager
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from . import access as levels, backups, pairing, portable
from .store import HandStore

router = APIRouter(prefix="/api/coach")


@contextmanager
def errors():
    try:
        yield
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, RecursionError, OverflowError,
            AssertionError, sqlite3.IntegrityError) as exc:
        raise HTTPException(422, "Invalid, conflicting or stale Coach history. Check the file and preview again.") from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Could not read, verify or write Coach data. Check storage and retry.") from exc


@router.get("/access")
def access(request: Request):
    level = request.scope["coach_level"]
    result = {"level": levels.NAMES[level]}
    if level == levels.GUEST:
        return result
    with errors():
        if level == levels.PAIRED:
            result["device"] = pairing.device_name(request.scope["coach_client"])
        store = HandStore()
        with store._connect() as db:
            return {**result, "target": store.target(db)}


@router.get("/export")
def export_history():
    with errors(), HandStore()._connect() as db:
        db.execute("BEGIN")
        return Response(portable.export(db), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="coach-history.json"'})


def import_history(data, confirmation):
    with errors():
        hands = portable.parse(data)
        store = HandStore()
        with store._connect() as db:
            db.execute("BEGIN IMMEDIATE" if confirmation is not None else "BEGIN")
            result = portable.merge(store, db, hands, confirmation)
        if confirmation is not None and result["add"]:
            backups.automatic(store)
        return result


@router.post("/import")
async def upload(request: Request, confirm: str | None = None):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > portable.MAX_BYTES:
            raise HTTPException(413, "Coach imports are limited to 16 MiB.")
        data.extend(chunk)
    return await run_in_threadpool(import_history, data, confirm)


@router.get("/backups")
def list_backups():
    store = HandStore()
    with errors():
        return backups.listing(store)


@router.post("/backups")
def create_backup():
    with errors():
        store = HandStore()
        backups.snapshot(store, force=True)
        return backups.listing(store)


@router.post("/backups/{name}/restore")
def restore_backup(name: str, confirm: str | None = None):
    with errors():
        return backups.restore(HandStore(), name, confirm)


@router.delete("/backups")
def delete_backups(confirm: Literal["delete-backups"]):
    with errors():
        store = HandStore()
        with store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            backups.purge(store.path)
        return backups.listing(store)
