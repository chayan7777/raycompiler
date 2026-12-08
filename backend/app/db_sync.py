"""Persistent PostgreSQL snapshot sync for Ray Compiler's SQLite database.

When DATABASE_URL is configured (e.g. Render Postgres, Neon, Supabase, or Railway Postgres),
this module restores the latest SQLite database snapshot on container startup and
continuously syncs committed writes back to PostgreSQL using SQLite's online backup API.
This prevents user accounts, saved projects, friends, and chats from being lost across
ephemeral container restarts or free-tier spin-downs.
"""

from contextlib import closing
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from typing import Optional
import zlib

from .config import settings

logger = logging.getLogger("ray.db_sync")

SQLITE_HEADER = b"SQLite format 3\x00"
SNAPSHOT_ID = "primary"

_lock = threading.Lock()
_sync_in_progress = False
_sync_dirty = False
_restored_paths: set[Path] = set()
_active_worker: Optional[threading.Thread] = None


def _pg_connect(database_url: str):
    import psycopg

    return psycopg.connect(database_url, connect_timeout=10)


def _export_sqlite_snapshot_bytes(db_path: Path) -> bytes:
    """Create a crash-consistent compressed snapshot using sqlite3 online backup."""
    if not db_path.exists():
        return b""
    tmp_fd, tmp_name = tempfile.mkstemp(prefix="ray-snap-", suffix=".db")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        with closing(sqlite3.connect(db_path, timeout=30.0)) as src:
            src.execute("PRAGMA busy_timeout = 30000")
            with closing(sqlite3.connect(tmp_path, timeout=30.0)) as dst:
                src.backup(dst)
        raw_bytes = tmp_path.read_bytes()
        if not raw_bytes.startswith(SQLITE_HEADER):
            return b""
        return zlib.compress(raw_bytes, level=6)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def _decode_snapshot_bytes(payload: bytes) -> bytes:
    if payload.startswith(SQLITE_HEADER):
        return payload
    raw = zlib.decompress(payload)
    if not raw.startswith(SQLITE_HEADER):
        raise ValueError("Invalid SQLite snapshot payload.")
    return raw


def _db_has_user_data(db_path: Path) -> bool:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return False
    try:
        with closing(sqlite3.connect(db_path, timeout=10.0)) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            for tbl in ("profiles", "projects", "chat_rooms"):
                if tbl in tables:
                    row = conn.execute(f"SELECT 1 FROM {tbl} LIMIT 1").fetchone()
                    if row is not None:
                        return True
    except sqlite3.Error:
        return False
    return False


def restore_database_if_needed(
    db_path: Path,
    database_url: Optional[str] = None,
    force: bool = False,
) -> bool:
    """Restore the SQLite database from PostgreSQL on cold boot / wiped ephemeral disk."""
    url = (database_url if database_url is not None else settings.database_url).strip()
    if not url:
        return False

    resolved = db_path.resolve()
    with _lock:
        if not force and resolved in _restored_paths:
            return False
        if not force and _db_has_user_data(db_path):
            _restored_paths.add(resolved)
            return False

        try:
            with closing(_pg_connect(url)) as pg:
                with pg.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS ray_compiler_snapshots (
                            id TEXT PRIMARY KEY,
                            payload BYTEA NOT NULL,
                            updated_at TEXT NOT NULL
                        )
                        """
                    )
                    pg.commit()
                    cur.execute(
                        "SELECT payload FROM ray_compiler_snapshots WHERE id = %s",
                        (SNAPSHOT_ID,),
                    )
                    row = cur.fetchone()
                if row and row[0]:
                    raw_sqlite = _decode_snapshot_bytes(bytes(row[0]))
                    db_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp_path = db_path.with_suffix(".restore.tmp")
                    tmp_path.write_bytes(raw_sqlite)
                    os.replace(tmp_path, db_path)
                    _restored_paths.add(resolved)
                    return True
        except Exception as exc:
            logger.warning("Failed to restore SQLite snapshot from DATABASE_URL: %s", exc)
            return False

        _restored_paths.add(resolved)
        return False


def sync_database_snapshot(
    db_path: Path,
    database_url: Optional[str] = None,
) -> bool:
    """Upload a consistent compressed SQLite snapshot to PostgreSQL."""
    url = (database_url if database_url is not None else settings.database_url).strip()
    if not url or not db_path.exists():
        return False

    compressed = _export_sqlite_snapshot_bytes(db_path)
    if not compressed:
        return False

    now = datetime.now(timezone.utc).isoformat()
    try:
        with closing(_pg_connect(url)) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ray_compiler_snapshots (
                        id TEXT PRIMARY KEY,
                        payload BYTEA NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    INSERT INTO ray_compiler_snapshots (id, payload, updated_at)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        payload = EXCLUDED.payload,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (SNAPSHOT_ID, compressed, now),
                )
            pg.commit()
        return True
    except Exception as exc:
        logger.warning("Failed to sync SQLite snapshot to DATABASE_URL: %s", exc)
        return False


def _run_sync_loop(db_path: Path) -> None:
    global _sync_in_progress, _sync_dirty, _active_worker
    try:
        while True:
            with _lock:
                _sync_dirty = False
            sync_database_snapshot(db_path)
            with _lock:
                if not _sync_dirty:
                    _sync_in_progress = False
                    _active_worker = None
                    return
    except Exception:
        with _lock:
            _sync_in_progress = False
            _active_worker = None


def schedule_snapshot_sync(db_path: Path) -> None:
    """Coalesce and asynchronously upload database writes to PostgreSQL."""
    global _sync_in_progress, _sync_dirty, _active_worker
    if not settings.database_url:
        return
    with _lock:
        _sync_dirty = True
        if _sync_in_progress:
            return
        _sync_in_progress = True
        worker = threading.Thread(
            target=_run_sync_loop,
            args=(db_path,),
            daemon=True,
            name="ray-db-sync",
        )
        _active_worker = worker
        worker.start()


def flush_snapshot_sync(db_path: Optional[Path] = None, timeout_seconds: float = 10.0) -> None:
    """Wait for any in-flight sync and perform one final synchronous snapshot upload."""
    target = db_path or settings.database_path
    if not settings.database_url:
        return
    with _lock:
        worker = _active_worker
    if worker is not None and worker.is_alive():
        worker.join(timeout=timeout_seconds)
    sync_database_snapshot(target)
