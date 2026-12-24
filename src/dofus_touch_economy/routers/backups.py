from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dofus_touch_economy.app import get_session, get_settings
from dofus_touch_economy.backup_schema import MAX_BACKUP_BYTES
from dofus_touch_economy.config import Settings
from dofus_touch_economy.models import utc_now
from dofus_touch_economy.routers.web import templates
from dofus_touch_economy.services.backup_storage import BackupStorage
from dofus_touch_economy.services.workspace_backup import (
    BackupTable,
    WorkspaceBackupService,
    read_backup,
)

router = APIRouter(prefix="/settings/backups")
BackupSession = Annotated[Session, Depends(get_session)]
BackupSettings = Annotated[Settings, Depends(get_settings)]


def _service(request: Request, session: Session, settings: Settings) -> WorkspaceBackupService:
    world = request.state.world
    return WorkspaceBackupService(session, world.key, world.server, settings.market_context)


def _storage(request: Request, settings: Settings) -> BackupStorage:
    return BackupStorage(settings, request.state.world, request.state.account.id)


def _render(request: Request, settings: Settings, **context) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "backups.html",
        context={
            "active_tab": "backups",
            "days": _storage(request, settings).days(utc_now()),
            **context,
        },
        status_code=422 if "error" in context else 200,
    )


@router.get("", response_class=HTMLResponse)
def backups_page(request: Request, settings: BackupSettings, restored: int | None = None):
    return _render(request, settings, restored=restored)


@router.get("/export")
def download_export(request: Request, session: BackupSession, settings: BackupSettings):
    service = _service(request, session, settings)
    export = service.export()
    filename = f"{service.workspace}-export-{export.backup.exported_at.date()}.zip"
    return Response(
        export.zip(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get("/csv/{table}")
def download_csv(
    table: BackupTable, request: Request, session: BackupSession, settings: BackupSettings
):
    service = _service(request, session, settings)
    export = service.export()
    filename = f"{service.workspace}-{table}-{export.backup.exported_at.date()}.csv"
    return Response(
        export.csv(table),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get("/daily/{day}")
def download_snapshot(day: date, request: Request, settings: BackupSettings):
    storage = _storage(request, settings)
    if day not in storage.days(utc_now()):
        raise HTTPException(404, "Backup not found.")
    return FileResponse(
        storage.snapshot(day),
        media_type="application/zip",
        filename=f"{request.state.world.key}-export-{day}.zip",
    )


@router.post("/preview", response_class=HTMLResponse)
def preview_restore(
    request: Request,
    session: BackupSession,
    settings: BackupSettings,
    backup_file: Annotated[UploadFile, File()],
    replace_prices: Annotated[bool, Form()] = False,
):
    try:
        backup = read_backup(backup_file.file.read(MAX_BACKUP_BYTES + 1), request.state.world.key)
        preview = _service(request, session, settings).preview(
            backup, replace_prices=replace_prices
        )
        storage = _storage(request, settings)
        storage.purge(utc_now())
        key = (
            storage.stage(backup, preview.fingerprint(), replace_prices) if preview.writes else None
        )
    except ValidationError:
        return _render(request, settings, error="The file is not a valid workspace backup.")
    except ValueError as error:
        return _render(request, settings, error=str(error))
    return _render(request, settings, preview=preview, key=key)


@router.post("/restore", response_model=None)
def confirm_restore(
    request: Request, session: BackupSession, settings: BackupSettings, key: Annotated[UUID, Form()]
) -> RedirectResponse | HTMLResponse:
    try:
        backup, fingerprint, replace_prices = _storage(request, settings).staged(key, utc_now())
        applied = _service(request, session, settings).restore(
            backup, fingerprint, replace_prices=replace_prices
        )
    except IntegrityError:
        session.rollback()
        return _render(
            request,
            settings,
            error="A restored row conflicts with existing data. No changes were applied.",
        )
    except ValueError as error:
        session.rollback()
        return _render(request, settings, error=str(error))
    return RedirectResponse(f"/settings/backups?restored={applied}", status_code=303)
