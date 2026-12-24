import asyncio
import json
import logging
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from sqlalchemy import select

from dofus_touch_economy.backup_schema import WorkspaceBackup
from dofus_touch_economy.capture_evidence import create_integrity_checked_backup
from dofus_touch_economy.config import Settings
from dofus_touch_economy.models import UserAccount, utc_now
from dofus_touch_economy.ownership import OWNER_ID
from dofus_touch_economy.services.workspace_backup import WorkspaceBackupService
from dofus_touch_economy.worlds import (
    DEFAULT_WORLD,
    WORLDS,
    World,
    validate_world_paths,
    world_settings,
)

DAILY_RETENTION = timedelta(days=30)
PREVIEW_LIFETIME = timedelta(hours=1)
CHECK_INTERVAL_SECONDS = 15 * 60
logger = logging.getLogger(__name__)


def _private_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def _remove_expired(directory: Path, pattern: str, cutoff: datetime) -> None:
    for path in directory.glob(pattern):
        try:
            if path.stat().st_mtime <= cutoff.timestamp():
                path.unlink(missing_ok=True)
        except FileNotFoundError:
            continue


class BackupStorage:
    def __init__(self, settings: Settings, world: World, owner_id: str):
        # The account key is assigned by the registry, never supplied by an upload.
        self.directory = settings.database_path.parent / "backups" / world.key / owner_id

    def snapshot(self, day: date) -> Path:
        return self.directory / "daily" / f"{day.isoformat()}.zip"

    def days(self, now: datetime) -> list[date]:
        return [
            day
            for offset in range(DAILY_RETENTION.days)
            if self.snapshot(day := now.date() - timedelta(days=offset)).is_file()
        ]

    def save_snapshot(self, service: WorkspaceBackupService, now: datetime) -> None:
        path = self.snapshot(now.date())
        if not path.is_file():
            _private_write(path, service.export(now).zip())

    def stage(self, backup: WorkspaceBackup, fingerprint: str, replace_prices: bool) -> UUID:
        key = uuid4()
        content = json.dumps(
            {
                "backup": backup.model_dump(mode="json"),
                "fingerprint": fingerprint,
                "replace_prices": replace_prices,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
        _private_write(self.directory / "restore" / f"{key}.json", content)
        return key

    def staged(self, key: UUID, now: datetime) -> tuple[WorkspaceBackup, str, bool]:
        path = self.directory / "restore" / f"{key}.json"
        try:
            if path.stat().st_mtime <= (now - PREVIEW_LIFETIME).timestamp():
                raise FileNotFoundError
            staged = json.loads(path.read_bytes())
        except FileNotFoundError as error:
            raise ValueError(
                "The restore preview expired or is unavailable. Upload the file again."
            ) from error
        return (
            WorkspaceBackup.model_validate(staged["backup"]),
            staged["fingerprint"],
            staged["replace_prices"],
        )

    def purge(self, now: datetime) -> None:
        _remove_expired(self.directory / "restore", "*.json", now - PREVIEW_LIFETIME)
        for path in (self.directory / "daily").glob("*.zip"):
            if date.fromisoformat(path.stem) <= now.date() - DAILY_RETENTION:
                path.unlink(missing_ok=True)


def take_daily_backups(settings: Settings, factories, now: datetime) -> None:
    with factories[DEFAULT_WORLD.key]() as registry:
        accounts = (
            dict(
                registry.execute(
                    select(UserAccount.id, UserAccount.is_admin).where(
                        UserAccount.status == "approved"
                    )
                ).all()
            )
            if settings.accounts_enabled
            else {}
        )
    accounts.setdefault(OWNER_ID, True)
    for world in WORLDS:
        scoped = world_settings(settings, world)
        world_backup_root = scoped.database_path.parent / "backups" / world.key
        for directory in world_backup_root.iterdir() if world_backup_root.is_dir() else ():
            if directory.is_dir():
                BackupStorage(scoped, world, directory.name).purge(now)
        if not scoped.database_path.is_file():
            continue
        for owner_id, is_admin in accounts.items():
            with factories[world.key](info={"owner_id": owner_id, "is_admin": is_admin}) as session:
                service = WorkspaceBackupService(
                    session, world.key, world.server, scoped.market_context
                )
                BackupStorage(scoped, world, owner_id).save_snapshot(service, now)


async def run_daily_backups(settings: Settings, factories, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(take_daily_backups, settings, factories, utc_now())
        except Exception:
            logger.exception("Could not complete automatic workspace backups.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=CHECK_INTERVAL_SECONDS)
        except TimeoutError:
            continue


def backup_database(database_path: Path, label: str) -> Path:
    directory = database_path.parent / "backups" / "before-deploy"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return create_integrity_checked_backup(database_path, directory, label=label, now=utc_now())


def before_deploy(settings: Settings) -> None:
    validate_world_paths(settings)
    for world in WORLDS:
        database_path = world_settings(settings, world).database_path
        if database_path.is_file():
            print(backup_database(database_path, f"{world.key}-before-deploy"))


if __name__ == "__main__":
    before_deploy(Settings.from_env())
