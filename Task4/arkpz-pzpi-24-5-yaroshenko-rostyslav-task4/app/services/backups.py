import hashlib
import json
import re
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from psycopg import Connection as PsycopgConnection
from psycopg import sql
from psycopg.errors import LockNotAvailable
from sqlalchemy import Connection, Engine, Identity, Table, delete, func, select, text
from sqlalchemy.engine import Dialect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.constants import AuditAction, BackupRules
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.models import Base, RefreshToken, User
from app.schemas.admin import BackupRead
from app.services.audit import AuditService
from app.services.base import BaseService

_CHUNK_BYTES = 1024 * 1024


class BackupService(BaseService):
    def __init__(self, session: Session, backup_dir: Path) -> None:
        super().__init__(session)
        self._backup_dir = backup_dir
        self._tables = Base.metadata.sorted_tables

    def list_backups(self) -> list[BackupRead]:
        return [_describe(path) for path in self._archives()]

    def create(self, admin: User, ip_address: str | None) -> BackupRead:
        backup = _describe(self.write_archive())
        self._record(AuditAction.BACKUP_CREATE, backup.name, admin, ip_address)
        self._commit()
        return backup

    def delete(self, admin: User, name: str, ip_address: str | None) -> None:
        self._find(name).unlink()
        self._record(AuditAction.BACKUP_DELETE, name, admin, ip_address)
        self._commit()

    def restore(self, admin: User, name: str, ip_address: str | None) -> BackupRead:
        path = self._find(name)
        admin_id = admin.id
        self._session.rollback()
        with _open_archive(path) as archive:
            self._verify(archive)
            safety_copy = self.write_archive()
            self._load(archive)
        self._session.expunge_all()
        restored_admin = self._session.get(User, admin_id)
        AuditService(self._session).record(
            AuditAction.BACKUP_RESTORE,
            "backup",
            name,
            None if restored_admin is None else restored_admin.id,
            ip_address,
            {"safety_copy": safety_copy.name},
        )
        self._commit()
        return _describe(path)

    def write_archive(self) -> Path:
        self._backup_dir.mkdir(parents=True, exist_ok=True)
        created_at = utc_now()
        name = created_at.strftime(
            f"{BackupRules.FILE_PREFIX}{BackupRules.TIMESTAMP_FORMAT}{BackupRules.FILE_SUFFIX}"
        )
        path = self._backup_dir / name
        draft = path.with_suffix(".partial")
        try:
            with (
                self._snapshot() as connection,
                zipfile.ZipFile(draft, "w", compression=zipfile.ZIP_DEFLATED) as archive,
            ):
                digests = {table.name: _dump_table(connection, archive, table) for table in self._tables}
                manifest = {
                    "created_at": created_at.isoformat(),
                    "schema": _schema_fingerprint(self._tables, self._engine().dialect),
                    "tables": digests,
                }
                archive.writestr(BackupRules.MANIFEST, json.dumps(manifest, indent=2))
            draft.replace(path)
        finally:
            draft.unlink(missing_ok=True)
        return path

    def remove_outdated(self, keep: int) -> None:
        for path in self._archives()[keep:]:
            path.unlink(missing_ok=True)

    def _archives(self) -> list[Path]:
        if not self._backup_dir.is_dir():
            return []
        pattern = re.compile(BackupRules.NAME_PATTERN)
        return sorted(
            (path for path in self._backup_dir.iterdir() if pattern.match(path.name)),
            key=lambda path: path.name,
            reverse=True,
        )

    def _find(self, name: str) -> Path:
        path = next((path for path in self._archives() if path.name == name), None)
        if path is None:
            raise NotFoundError("backup")
        return path

    def _verify(self, archive: zipfile.ZipFile) -> None:
        try:
            manifest = json.loads(archive.read(BackupRules.MANIFEST))
            if manifest["schema"] != _schema_fingerprint(self._tables, self._engine().dialect):
                raise ConflictError("backup_schema_mismatch")
            is_intact = manifest["tables"].keys() == {table.name for table in self._tables} and all(
                _digest(archive, name) == digest for name, digest in manifest["tables"].items()
            )
        except (KeyError, ValueError, zipfile.BadZipFile) as error:
            raise DomainValidationError("backup_corrupted") from error
        if not is_intact:
            raise DomainValidationError("backup_corrupted")

    def _load(self, archive: zipfile.ZipFile) -> None:
        try:
            with self._engine().begin() as connection:
                connection.execute(
                    text("SELECT set_config('lock_timeout', :timeout, true)"),
                    {"timeout": str(BackupRules.LOCK_TIMEOUT_MS)},
                )
                preparer = connection.dialect.identifier_preparer
                names = ", ".join(preparer.format_table(table) for table in self._tables)
                connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
                for table in self._tables:
                    _load_table(connection, archive, table)
                connection.execute(delete(RefreshToken))
        except OperationalError as error:
            if isinstance(error.orig, LockNotAvailable):
                raise ConflictError("restore_busy") from error
            raise

    @contextmanager
    def _snapshot(self) -> Iterator[Connection]:
        with self._engine().connect() as connection:
            snapshot = connection.execution_options(isolation_level="REPEATABLE READ")
            with snapshot.begin():
                yield snapshot

    def _engine(self) -> Engine:
        bind = self._session.get_bind()
        return bind if isinstance(bind, Engine) else bind.engine

    def _record(self, action: str, name: str, admin: User, ip_address: str | None) -> None:
        AuditService(self._session).record(action, "backup", name, admin.id, ip_address)


def _open_archive(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile as error:
        raise DomainValidationError("backup_corrupted") from error


def _describe(path: Path) -> BackupRead:
    stamp = path.name.removeprefix(BackupRules.FILE_PREFIX).removesuffix(BackupRules.FILE_SUFFIX)
    created_at = datetime.strptime(stamp, BackupRules.TIMESTAMP_FORMAT).replace(tzinfo=UTC)
    return BackupRead(name=path.name, size_bytes=path.stat().st_size, created_at=created_at)


def _schema_fingerprint(tables: list[Table], dialect: Dialect) -> str:
    layout = [
        [table.name, *(f"{column.name}:{column.type.compile(dialect)}" for column in table.columns)]
        for table in tables
    ]
    return hashlib.sha256(json.dumps(layout).encode()).hexdigest()


def _digest(archive: zipfile.ZipFile, table_name: str) -> str:
    digest = hashlib.sha256()
    with archive.open(table_name) as stream:
        while chunk := stream.read(_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _driver(connection: Connection) -> PsycopgConnection[Any]:
    driver = connection.connection.driver_connection
    if not isinstance(driver, PsycopgConnection):
        raise TypeError("Backups require the psycopg driver")
    return driver


def _copy_statement(table: Table, direction: str) -> sql.Composed:
    return sql.SQL("COPY {table} ({columns}) {direction}").format(
        table=sql.Identifier(table.name),
        columns=sql.SQL(", ").join(sql.Identifier(column.name) for column in table.columns),
        direction=sql.SQL("TO STDOUT" if direction == "out" else "FROM STDIN"),
    )


def _dump_table(connection: Connection, archive: zipfile.ZipFile, table: Table) -> str:
    digest = hashlib.sha256()
    with (
        _driver(connection).cursor() as cursor,
        cursor.copy(_copy_statement(table, "out")) as copy,
        archive.open(table.name, "w", force_zip64=True) as target,
    ):
        for chunk in copy:
            digest.update(chunk)
            target.write(chunk)
    return digest.hexdigest()


def _load_table(connection: Connection, archive: zipfile.ZipFile, table: Table) -> None:
    with (
        _driver(connection).cursor() as cursor,
        archive.open(table.name) as source,
        cursor.copy(_copy_statement(table, "in")) as copy,
    ):
        while chunk := source.read(_CHUNK_BYTES):
            copy.write(chunk)
    for column in table.columns:
        if isinstance(column.server_default, Identity):
            next_value = select(func.coalesce(func.max(column), 0) + 1).scalar_subquery()
            sequence = func.pg_get_serial_sequence(table.name, column.name)
            connection.execute(select(func.setval(sequence, next_value, False)))
