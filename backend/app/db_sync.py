"""Persistent PostgreSQL snapshot sync for Ray Compiler's SQLite database.

When DATABASE_URL is configured (e.g. Render Postgres, Neon, Supabase, or Railway Postgres),
this module restores the latest SQLite database snapshot on container startup and
continuously syncs committed writes back to PostgreSQL using SQLite's online backup API.
This prevents user accounts, saved projects, friends, and chats from being lost across
ephemeral container restarts or free-tier spin-downs.
"""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import logging
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from typing import Optional
from urllib.parse import quote
import zlib

import httpx

from .config import settings

logger = logging.getLogger("ray.db_sync")

SQLITE_HEADER = b"SQLite format 3\x00"
SNAPSHOT_ID = "primary"
_B2_AUTH_TTL_SECONDS = 12 * 3600
_B2_BACKGROUND_INTERVAL_SECONDS = 30.0
_B2_CAP_COOLDOWN_SECONDS = 3600.0

_lock = threading.Lock()
_sync_in_progress = False
_sync_dirty = False
_restored_paths: set[Path] = set()
_active_worker: Optional[threading.Thread] = None
_b2_auth_cache: dict[tuple[str, str], tuple[str, str, str, str, float]] = {}
_b2_upload_url_cache: dict[tuple[str, str], tuple[str, str]] = {}
_last_b2_sha1_cache: dict[tuple[str, str, str, str], str] = {}
_last_b2_sync_monotonic: dict[tuple[str, str, str, str], float] = {}
_b2_cooldown_until: float = 0.0
_pg_fallback_active: bool = False


def _pg_connect(database_url: str):
    import psycopg

    return psycopg.connect(database_url, connect_timeout=10)


def _b2_settings(
    b2_key_id: Optional[str] = None,
    b2_application_key: Optional[str] = None,
    b2_bucket_name: Optional[str] = None,
    b2_object_name: Optional[str] = None,
) -> tuple[str, str, str, str]:
    key_id = (settings.b2_key_id if b2_key_id is None else b2_key_id).strip()
    app_key = (
        settings.b2_application_key if b2_application_key is None else b2_application_key
    ).strip()
    bucket = (settings.b2_bucket_name if b2_bucket_name is None else b2_bucket_name).strip()
    obj = (
        (settings.b2_object_name if b2_object_name is None else b2_object_name).strip()
        or "ray_compiler_snapshot.db.zlib"
    )
    return key_id, app_key, bucket, obj


def _has_remote_sync() -> bool:
    key_id, app_key, bucket, _ = _b2_settings()
    return bool(settings.database_url.strip()) or bool(key_id and app_key and bucket)


def _b2_http_client() -> httpx.Client:
    return httpx.Client(timeout=20.0)


def _b2_authorize(
    client: httpx.Client,
    key_id: str,
    app_key: str,
    bucket_name: str,
    force_refresh: bool = False,
) -> tuple[str, str, str, str]:
    """Authorize with Backblaze B2 (cached) and return (auth_token, api_url, download_url, bucket_id)."""
    cache_key = (key_id, bucket_name)
    now_mono = time.monotonic()
    if not force_refresh:
        cached = _b2_auth_cache.get(cache_key)
        if cached and (now_mono - cached[4]) < _B2_AUTH_TTL_SECONDS:
            return cached[0], cached[1], cached[2], cached[3]

    auth_resp = client.get(
        "https://api.backblazeb2.com/b2api/v3/b2_authorize_account",
        auth=(key_id, app_key),
    )
    auth_resp.raise_for_status()
    data = auth_resp.json()

    auth_token = str(data.get("authorizationToken") or "")
    storage_api = (data.get("apiInfo") or {}).get("storageApi") or {}
    api_url = str(storage_api.get("apiUrl") or data.get("apiUrl") or "").rstrip("/")
    download_url = str(
        storage_api.get("downloadUrl") or data.get("downloadUrl") or ""
    ).rstrip("/")
    storage_allowed = storage_api.get("allowed") or {}
    root_allowed = data.get("allowed") or {}
    bucket_id = str(
        storage_api.get("bucketId")
        or storage_allowed.get("bucketId")
        or root_allowed.get("bucketId")
        or ""
    )

    if not bucket_id:
        account_id = str(data.get("accountId") or "")
        list_resp = client.post(
            f"{api_url}/b2api/v3/b2_list_buckets",
            headers={"Authorization": auth_token},
            json={"accountId": account_id, "bucketName": bucket_name},
        )
        list_resp.raise_for_status()
        buckets = list_resp.json().get("buckets") or []
        for item in buckets:
            if item.get("bucketName") == bucket_name:
                bucket_id = str(item.get("bucketId") or "")
                break

    if not (auth_token and api_url and download_url and bucket_id):
        raise RuntimeError(f"Could not resolve Backblaze B2 bucket '{bucket_name}'.")
    _b2_auth_cache[cache_key] = (auth_token, api_url, download_url, bucket_id, now_mono)
    return auth_token, api_url, download_url, bucket_id


def _b2_download_snapshot(
    key_id: str,
    app_key: str,
    bucket_name: str,
    object_name: str,
) -> Optional[bytes]:
    with _b2_http_client() as client:
        for attempt in range(2):
            auth_token, _api_url, download_url, _bucket_id = _b2_authorize(
                client, key_id, app_key, bucket_name, force_refresh=(attempt > 0)
            )
            encoded_obj = quote(object_name, safe="/")
            resp = client.get(
                f"{download_url}/file/{quote(bucket_name, safe='')}/{encoded_obj}",
                headers={"Authorization": auth_token},
            )
            if resp.status_code == 401 and attempt == 0:
                continue
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return bytes(resp.content)
    return None


def _b2_upload_snapshot(
    payload: bytes,
    key_id: str,
    app_key: str,
    bucket_name: str,
    object_name: str,
) -> bool:
    sha1_hex = hashlib.sha1(payload).hexdigest()
    cache_key = (key_id, bucket_name)
    with _b2_http_client() as client:
        for attempt in range(2):
            force_refresh = attempt > 0
            auth_token, api_url, _download_url, bucket_id = _b2_authorize(
                client, key_id, app_key, bucket_name, force_refresh=force_refresh
            )
            cached_up = None if force_refresh else _b2_upload_url_cache.get(cache_key)
            if not cached_up:
                up_url_resp = client.get(
                    f"{api_url}/b2api/v3/b2_get_upload_url",
                    headers={"Authorization": auth_token},
                    params={"bucketId": bucket_id},
                )
                if up_url_resp.status_code == 401 and attempt == 0:
                    _b2_auth_cache.pop(cache_key, None)
                    _b2_upload_url_cache.pop(cache_key, None)
                    continue
                up_url_resp.raise_for_status()
                up_info = up_url_resp.json()
                upload_url = str(up_info["uploadUrl"])
                upload_token = str(up_info["authorizationToken"])
                _b2_upload_url_cache[cache_key] = (upload_url, upload_token)
            else:
                upload_url, upload_token = cached_up

            up_resp = client.post(
                upload_url,
                headers={
                    "Authorization": upload_token,
                    "X-Bz-File-Name": quote(object_name, safe="/"),
                    "Content-Type": "application/octet-stream",
                    "X-Bz-Content-Sha1": sha1_hex,
                },
                content=payload,
            )
            if up_resp.status_code in {401, 503} and attempt == 0:
                _b2_upload_url_cache.pop(cache_key, None)
                continue
            up_resp.raise_for_status()
            return True
    return False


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


def _write_restored_db(db_path: Path, payload: bytes) -> None:
    raw_sqlite = _decode_snapshot_bytes(payload)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(".restore.tmp")
    tmp_path.write_bytes(raw_sqlite)
    os.replace(tmp_path, db_path)


def _pg_clear_snapshot(url: str) -> None:
    try:
        with closing(_pg_connect(url)) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    "DELETE FROM ray_compiler_snapshots WHERE id = %s",
                    (SNAPSHOT_ID,),
                )
            pg.commit()
    except Exception as exc:
        logger.warning("Failed to clear Neon fallback snapshot: %s", exc)


def _pg_write_snapshot(url: str, compressed: bytes) -> bool:
    now = datetime.now(timezone.utc).isoformat()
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


def restore_database_if_needed(
    db_path: Path,
    database_url: Optional[str] = None,
    force: bool = False,
    b2_key_id: Optional[str] = None,
    b2_application_key: Optional[str] = None,
    b2_bucket_name: Optional[str] = None,
    b2_object_name: Optional[str] = None,
) -> bool:
    """Restore SQLite from Neon fallback (if present) or Backblaze B2 on cold boot."""
    global _b2_cooldown_until, _pg_fallback_active
    url = (database_url if database_url is not None else settings.database_url).strip()
    key_id, app_key, bucket, obj_name = _b2_settings(
        b2_key_id, b2_application_key, b2_bucket_name, b2_object_name
    )
    has_b2 = bool(key_id and app_key and bucket)
    if not url and not has_b2:
        return False

    resolved = db_path.resolve()
    with _lock:
        if not force and resolved in _restored_paths:
            return False
        if not force and _db_has_user_data(db_path):
            _restored_paths.add(resolved)
            return False

        pg_error = False
        if url:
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
                        fallback_bytes = bytes(row[0])
                        _write_restored_db(db_path, fallback_bytes)
                        _restored_paths.add(resolved)
                        if has_b2:
                            _pg_fallback_active = True
                            if time.monotonic() >= _b2_cooldown_until:
                                try:
                                    if _b2_upload_snapshot(
                                        fallback_bytes, key_id, app_key, bucket, obj_name
                                    ):
                                        b2_hash_key = (
                                            str(resolved),
                                            key_id,
                                            bucket,
                                            obj_name,
                                        )
                                        _last_b2_sha1_cache[b2_hash_key] = hashlib.sha1(
                                            fallback_bytes
                                        ).hexdigest()
                                        _last_b2_sync_monotonic[b2_hash_key] = (
                                            time.monotonic()
                                        )
                                        _pg_clear_snapshot(url)
                                        _pg_fallback_active = False
                                except httpx.HTTPStatusError as exc:
                                    if exc.response.status_code == 403:
                                        _b2_cooldown_until = (
                                            time.monotonic() + _B2_CAP_COOLDOWN_SECONDS
                                        )
                                    logger.warning(
                                        "Failed to reconcile fallback snapshot to Backblaze B2: %s",
                                        exc,
                                    )
                                except Exception as exc:
                                    logger.warning(
                                        "Failed to reconcile fallback snapshot to Backblaze B2: %s",
                                        exc,
                                    )
                        return True
            except Exception as exc:
                pg_error = True
                logger.warning("Failed to restore SQLite snapshot from DATABASE_URL: %s", exc)

        b2_error = False
        if has_b2:
            try:
                payload = _b2_download_snapshot(key_id, app_key, bucket, obj_name)
                if payload:
                    _write_restored_db(db_path, payload)
                    _restored_paths.add(resolved)
                    return True
            except Exception as exc:
                b2_error = True
                logger.warning("Failed to restore SQLite snapshot from Backblaze B2: %s", exc)

        if not pg_error and not b2_error:
            _restored_paths.add(resolved)
        return False


def sync_database_snapshot(
    db_path: Path,
    database_url: Optional[str] = None,
    b2_key_id: Optional[str] = None,
    b2_application_key: Optional[str] = None,
    b2_bucket_name: Optional[str] = None,
    b2_object_name: Optional[str] = None,
    respect_b2_interval: bool = False,
) -> bool:
    """Save snapshot to Backblaze B2 primarily; fail over to Neon/Postgres only if B2 hits a limit."""
    global _b2_cooldown_until, _pg_fallback_active
    url = (database_url if database_url is not None else settings.database_url).strip()
    key_id, app_key, bucket, obj_name = _b2_settings(
        b2_key_id, b2_application_key, b2_bucket_name, b2_object_name
    )
    has_b2 = bool(key_id and app_key and bucket)
    if (not url and not has_b2) or not db_path.exists():
        return False

    compressed = _export_sqlite_snapshot_bytes(db_path)
    if not compressed:
        return False

    if has_b2:
        now_mono = time.monotonic()
        b2_hash_key = (str(db_path.resolve()), key_id, bucket, obj_name)
        payload_sha1 = hashlib.sha1(compressed).hexdigest()
        if _last_b2_sha1_cache.get(b2_hash_key) == payload_sha1:
            return True

        in_cooldown = now_mono < _b2_cooldown_until
        last_sync_at = _last_b2_sync_monotonic.get(b2_hash_key, 0.0)
        too_soon = (
            respect_b2_interval
            and not in_cooldown
            and last_sync_at > 0.0
            and (now_mono - last_sync_at) < _B2_BACKGROUND_INTERVAL_SECONDS
        )
        if too_soon:
            remaining = _B2_BACKGROUND_INTERVAL_SECONDS - (now_mono - last_sync_at)
            time.sleep(max(0.1, remaining))
            compressed = _export_sqlite_snapshot_bytes(db_path)
            if not compressed:
                return False
            payload_sha1 = hashlib.sha1(compressed).hexdigest()
            if _last_b2_sha1_cache.get(b2_hash_key) == payload_sha1:
                return True

        b2_failed = in_cooldown
        if not in_cooldown:
            try:
                if _b2_upload_snapshot(compressed, key_id, app_key, bucket, obj_name):
                    _last_b2_sha1_cache[b2_hash_key] = payload_sha1
                    _last_b2_sync_monotonic[b2_hash_key] = time.monotonic()
                    if _pg_fallback_active and url:
                        _pg_clear_snapshot(url)
                        _pg_fallback_active = False
                    return True
                b2_failed = True
            except httpx.HTTPStatusError as exc:
                b2_failed = True
                if exc.response.status_code == 403:
                    _b2_cooldown_until = time.monotonic() + _B2_CAP_COOLDOWN_SECONDS
                logger.warning("Failed to sync SQLite snapshot to Backblaze B2: %s", exc)
            except Exception as exc:
                b2_failed = True
                logger.warning("Failed to sync SQLite snapshot to Backblaze B2: %s", exc)

        # Backblaze hit a cap or failed: automatically fail over to Neon (DATABASE_URL)
        if b2_failed and url:
            try:
                _pg_write_snapshot(url, compressed)
                _pg_fallback_active = True
                return True
            except Exception as exc:
                logger.warning("Failed to fail over SQLite snapshot to DATABASE_URL: %s", exc)
        return False

    # DATABASE_URL-only mode (no Backblaze B2 configured)
    if url:
        try:
            return _pg_write_snapshot(url, compressed)
        except Exception as exc:
            logger.warning("Failed to sync SQLite snapshot to DATABASE_URL: %s", exc)

    return False


def _run_sync_loop(db_path: Path) -> None:
    global _sync_in_progress, _sync_dirty, _active_worker
    try:
        while True:
            time.sleep(2.0)
            with _lock:
                _sync_dirty = False
            sync_database_snapshot(db_path, respect_b2_interval=True)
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
    """Coalesce and asynchronously upload database writes to configured remote storage."""
    global _sync_in_progress, _sync_dirty, _active_worker
    if not _has_remote_sync():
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
    if not _has_remote_sync():
        return
    with _lock:
        worker = _active_worker
    if worker is not None and worker.is_alive():
        worker.join(timeout=timeout_seconds)
    sync_database_snapshot(target)
