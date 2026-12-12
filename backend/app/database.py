"""SQLite persistence layer for Ray Compiler projects, profiles, passkeys, and friendships."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
from typing import Any, Iterator, Optional
import uuid

from .config import settings
from .db_sync import restore_database_if_needed, schedule_snapshot_sync

VALID_VISIBILITY = {"private", "public"}
VALID_PUBLIC_ACCESS = {"view", "edit"}
DEFAULT_ADMIN_PASSWORD = "200833"


def _utc_now() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _hash_secret(raw_secret: str) -> str:
    """Hash a passkey or recovery code using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw_secret.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{digest.hex()}"


def _verify_secret(raw_secret: str, stored_hash: str) -> bool:
    """Verify a raw passkey or recovery code against a stored salt:hash value."""
    if not stored_hash or ":" not in stored_hash:
        return False
    salt_hex, digest_hex = stored_hash.split(":", 1)
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", raw_secret.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(actual, expected)


def _generate_recovery_code() -> str:
    """Generate a readable one-time recovery code for forgotten passkeys."""
    part1 = secrets.token_hex(2).upper()
    part2 = secrets.token_hex(2).upper()
    return f"RAY-{part1}-{part2}"


def _generate_temp_password() -> str:
    """Generate a readable temporary password sent for forgot-password requests."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    token = "".join(secrets.choice(alphabet) for _ in range(8))
    return f"Ray-{token}"


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {
        row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db(db_path=settings.database_path) -> None:
    """Initialize SQLite schema and safe column migrations."""
    target_path = Path(db_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.resolve() == settings.database_path.resolve():
        restore_database_if_needed(target_path)
    with closing(sqlite3.connect(target_path, timeout=30.0)) as conn:
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                language TEXT NOT NULL,
                code TEXT NOT NULL,
                stdin TEXT NOT NULL DEFAULT '',
                last_output TEXT NOT NULL DEFAULT '',
                last_status TEXT NOT NULL DEFAULT 'idle',
                owner_id TEXT DEFAULT NULL,
                visibility TEXT NOT NULL DEFAULT 'private',
                public_access TEXT NOT NULL DEFAULT 'view',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        _ensure_column(conn, "projects", "owner_id", "TEXT DEFAULT NULL")
        _ensure_column(conn, "projects", "visibility", "TEXT NOT NULL DEFAULT 'private'")
        _ensure_column(conn, "projects", "public_access", "TEXT NOT NULL DEFAULT 'view'")
        _ensure_column(conn, "projects", "data_files_json", "TEXT NOT NULL DEFAULT '[]'")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                username TEXT NOT NULL,
                email TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                preferred_language TEXT NOT NULL DEFAULT 'python',
                avatar_color TEXT NOT NULL DEFAULT '#22d3ee',
                avatar_image TEXT NOT NULL DEFAULT '',
                passkey_hash TEXT NOT NULL DEFAULT '',
                admin_passkey TEXT NOT NULL DEFAULT '',
                recovery_hash TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        _ensure_column(conn, "profiles", "passkey_hash", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "profiles", "admin_passkey", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "profiles", "recovery_hash", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "profiles", "avatar_image", "TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_username_lower
            ON profiles(LOWER(username))
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS friendships (
                id TEXT PRIMARY KEY,
                requester_id TEXT NOT NULL,
                addressee_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_friendships_pair
            ON friendships(requester_id, addressee_id)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_rooms (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                is_group INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_members (
                room_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                joined_at TEXT NOT NULL,
                last_read_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (room_id, user_id)
            )
            """
        )
        chat_member_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(chat_members)").fetchall()
        }
        if "last_read_at" not in chat_member_cols:
            conn.execute(
                "ALTER TABLE chat_members ADD COLUMN last_read_at TEXT NOT NULL DEFAULT ''"
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                room_id TEXT NOT NULL,
                sender_id TEXT NOT NULL,
                content TEXT NOT NULL,
                message_type TEXT NOT NULL DEFAULT 'text',
                media_url TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        _ensure_column(conn, "chat_messages", "message_type", "TEXT NOT NULL DEFAULT 'text'")
        _ensure_column(conn, "chat_messages", "media_url", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "reply_to_id", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "reply_to_sender", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "reply_to_content", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "reply_to_type", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "is_edited", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "chat_messages", "edited_at", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "is_forwarded", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "chat_messages", "is_pinned", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "chat_messages", "pinned_by", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_messages", "pinned_at", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_members", "is_pinned", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "chat_members", "pinned_at", "TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sessions_profile
            ON sessions(profile_id)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_workspace_state (
                user_id TEXT PRIMARY KEY,
                last_view TEXT NOT NULL DEFAULT 'landing',
                active_project_id TEXT DEFAULT NULL,
                draft_title TEXT NOT NULL DEFAULT '',
                draft_language TEXT NOT NULL DEFAULT 'python',
                draft_code TEXT NOT NULL DEFAULT '',
                draft_stdin TEXT NOT NULL DEFAULT '',
                draft_output TEXT NOT NULL DEFAULT '',
                draft_status TEXT NOT NULL DEFAULT 'idle',
                theme TEXT NOT NULL DEFAULT 'dark',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_sessions (
                token TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        existing_admin = conn.execute(
            "SELECT 1 FROM meta WHERE key = 'admin_password_hash'"
        ).fetchone()
        if existing_admin is None:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES ('admin_password_hash', ?)",
                (_hash_secret(DEFAULT_ADMIN_PASSWORD),),
            )
        conn.commit()


@contextmanager
def get_conn(db_path=settings.database_path, sync: bool = True) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory enabled."""
    target_path = Path(db_path)
    conn = sqlite3.connect(target_path, timeout=30.0)
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.row_factory = sqlite3.Row
    before_changes = conn.total_changes
    try:
        yield conn
        if (
            sync
            and conn.total_changes > before_changes
            and target_path.resolve() == settings.database_path.resolve()
        ):
            schedule_snapshot_sync(target_path)
    finally:
        conn.close()


def _normalize_data_files(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:25]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip().lstrip("/")
        if not name or ".." in Path(name).parts:
            continue
        content = str(item.get("content", ""))
        out.append({"name": name, "content": content})
    return out


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = {key: row[key] for key in row.keys()}
    if "data_files_json" in data:
        try:
            parsed = json.loads(data.get("data_files_json") or "[]")
        except Exception:
            parsed = []
        data["data_files"] = _normalize_data_files(parsed)
    return data


def _sanitize_profile(row: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Strip sensitive credential hashes before returning a profile."""
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "username": row["username"],
        "email": row["email"],
        "bio": row["bio"],
        "preferred_language": row["preferred_language"],
        "avatar_color": row["avatar_color"],
        "avatar_image": row.get("avatar_image", ""),
        "has_passkey": bool(row.get("passkey_hash")),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _are_friends(user_a: str, user_b: str, db_path=settings.database_path) -> bool:
    if not user_a or not user_b or user_a == user_b:
        return False
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1 FROM friendships
            WHERE status = 'accepted'
              AND ((requester_id = ? AND addressee_id = ?)
                OR (requester_id = ? AND addressee_id = ?))
            """,
            (user_a, user_b, user_b, user_a),
        ).fetchone()
    return row is not None


def _decorate_project(
    project: dict[str, Any],
    viewer_id: Optional[str],
    owner_username: Optional[str] = None,
) -> dict[str, Any]:
    is_owner = project.get("owner_id") is None or project.get("owner_id") == viewer_id
    access_mode = (
        "edit"
        if is_owner
        else (project.get("public_access") if project.get("visibility") == "public" else "none")
    )
    return {
        **project,
        "owner_username": owner_username,
        "is_owner": is_owner,
        "access_mode": access_mode,
    }


def list_projects(
    language: Optional[str] = None,
    query: Optional[str] = None,
    owner_id: Optional[str] = None,
    db_path=settings.database_path,
) -> list[dict[str, Any]]:
    """Return projects owned by active user (or unowned projects when signed out)."""
    clauses: list[str] = []
    params: list[Any] = []

    if owner_id:
        clauses.append("p.owner_id = ?")
        params.append(owner_id)
    else:
        clauses.append("p.owner_id IS NULL")

    if language and language != "all":
        clauses.append("p.language = ?")
        params.append(language)

    if query and query.strip():
        like_term = f"%{query.strip()}%"
        clauses.append("(p.title LIKE ? OR p.code LIKE ?)")
        params.extend([like_term, like_term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT p.*, pr.username AS owner_username
        FROM projects p
        LEFT JOIN profiles pr ON pr.id = p.owner_id
        {where_sql}
        ORDER BY p.updated_at DESC
    """

    with get_conn(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        _decorate_project(_row_to_dict(row), owner_id, row["owner_username"])
        for row in rows
    ]


def get_project(project_id: str, db_path=settings.database_path) -> Optional[dict[str, Any]]:
    """Return raw project row by ID, or None if not found."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT p.*, pr.username AS owner_username
            FROM projects p
            LEFT JOIN profiles pr ON pr.id = p.owner_id
            WHERE p.id = ?
            """,
            (project_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def can_view_project(
    project: dict[str, Any],
    viewer_id: Optional[str],
    db_path=settings.database_path,
) -> bool:
    """Return True if viewer owns the project, it is unowned, or a friend made it public."""
    owner_id = project.get("owner_id")
    if owner_id is None or owner_id == viewer_id:
        return True
    if project.get("visibility") == "public" and viewer_id:
        return _are_friends(owner_id, viewer_id, db_path)
    return False


def can_edit_project(
    project: dict[str, Any],
    editor_id: Optional[str],
    db_path=settings.database_path,
) -> bool:
    """Return True if editor owns the project, or a friend shared it with view+edit access."""
    owner_id = project.get("owner_id")
    if owner_id is None or owner_id == editor_id:
        return True
    if (
        project.get("visibility") == "public"
        and project.get("public_access") == "edit"
        and editor_id
    ):
        return _are_friends(owner_id, editor_id, db_path)
    return False


def can_delete_project(project: dict[str, Any], user_id: Optional[str]) -> bool:
    """Only the project owner (or guest for unowned projects) can delete or change visibility."""
    owner_id = project.get("owner_id")
    return owner_id is None or owner_id == user_id


def create_project(
    title: str,
    language: str,
    code: str,
    stdin: str = "",
    last_output: str = "",
    last_status: str = "idle",
    owner_id: Optional[str] = None,
    visibility: str = "private",
    public_access: str = "view",
    data_files: Optional[list[dict[str, str]]] = None,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Create and persist a new project."""
    project_id = str(uuid.uuid4())
    now = _utc_now()
    vis = visibility if visibility in VALID_VISIBILITY else "private"
    acc = public_access if public_access in VALID_PUBLIC_ACCESS else "view"
    clean_files = _normalize_data_files(data_files)
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, title, language, code, stdin, last_output, last_status,
                owner_id, visibility, public_access, data_files_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                title,
                language,
                code,
                stdin,
                last_output,
                last_status,
                owner_id,
                vis,
                acc,
                json.dumps(clean_files),
                now,
                now,
            ),
        )
        conn.commit()
    created = get_project(project_id, db_path)
    assert created is not None
    return _decorate_project(created, owner_id, created.get("owner_username"))


def update_project(
    project_id: str,
    *,
    title: Optional[str] = None,
    language: Optional[str] = None,
    code: Optional[str] = None,
    stdin: Optional[str] = None,
    last_output: Optional[str] = None,
    last_status: Optional[str] = None,
    visibility: Optional[str] = None,
    public_access: Optional[str] = None,
    data_files: Optional[list[dict[str, str]]] = None,
    viewer_id: Optional[str] = None,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Update fields on an existing project and return the decorated record."""
    existing = get_project(project_id, db_path)
    if existing is None:
        return None

    next_vis = (
        visibility
        if visibility in VALID_VISIBILITY
        else existing.get("visibility", "private")
    )
    next_acc = (
        public_access
        if public_access in VALID_PUBLIC_ACCESS
        else existing.get("public_access", "view")
    )
    next_files = (
        _normalize_data_files(data_files)
        if data_files is not None
        else existing.get("data_files", [])
    )

    updates = {
        "title": title if title is not None else existing["title"],
        "language": language if language is not None else existing["language"],
        "code": code if code is not None else existing["code"],
        "stdin": stdin if stdin is not None else existing["stdin"],
        "last_output": last_output if last_output is not None else existing["last_output"],
        "last_status": last_status if last_status is not None else existing["last_status"],
        "visibility": next_vis,
        "public_access": next_acc,
        "data_files_json": json.dumps(next_files),
        "updated_at": _utc_now(),
    }

    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE projects
            SET title = ?, language = ?, code = ?, stdin = ?,
                last_output = ?, last_status = ?, visibility = ?, public_access = ?,
                data_files_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                updates["title"],
                updates["language"],
                updates["code"],
                updates["stdin"],
                updates["last_output"],
                updates["last_status"],
                updates["visibility"],
                updates["public_access"],
                updates["data_files_json"],
                updates["updated_at"],
                project_id,
            ),
        )
        conn.commit()
    updated = get_project(project_id, db_path)
    assert updated is not None
    return _decorate_project(updated, viewer_id, updated.get("owner_username"))


def delete_project(project_id: str, db_path=settings.database_path) -> bool:
    """Delete a project by ID. Returns True if a row was deleted."""
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Profiles, Unique Usernames, Passkeys & Recovery Codes
# ---------------------------------------------------------------------------

def _get_raw_profile(profile_id: str, db_path=settings.database_path) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE id = ?", (profile_id,)
        ).fetchone()
    return _row_to_dict(row) if row else None


def _get_raw_profile_by_username(
    username: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    clean = username.strip().lstrip("@")
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE LOWER(username) = LOWER(?)", (clean,)
        ).fetchone()
    return _row_to_dict(row) if row else None


def _get_raw_profile_by_email(
    email: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    clean = email.strip()
    if not clean:
        return None
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE LOWER(email) = LOWER(?) AND TRIM(email) != ''",
            (clean,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def get_profile(profile_id: str, db_path=settings.database_path) -> Optional[dict[str, Any]]:
    """Return a sanitized public profile by ID."""
    return _sanitize_profile(_get_raw_profile(profile_id, db_path))


def get_active_profile(db_path=settings.database_path) -> Optional[dict[str, Any]]:
    """Return the currently signed-in sanitized user profile, or None."""
    with get_conn(db_path) as conn:
        meta = conn.execute(
            "SELECT value FROM meta WHERE key = 'active_profile_id'"
        ).fetchone()
    if not meta or not meta["value"]:
        return None
    return get_profile(meta["value"], db_path)


def set_active_profile(profile_id: Optional[str], db_path=settings.database_path) -> None:
    """Persist the currently active profile ID (or clear it when None)."""
    with get_conn(db_path) as conn:
        if profile_id is None:
            conn.execute("DELETE FROM meta WHERE key = 'active_profile_id'")
        else:
            conn.execute(
                """
                INSERT INTO meta (key, value) VALUES ('active_profile_id', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (profile_id,),
            )
        conn.commit()


def create_profile(
    name: str,
    username: str,
    passkey: str,
    email: str = "",
    bio: str = "",
    preferred_language: str = "python",
    avatar_color: str = "#22d3ee",
    avatar_image: str = "",
    db_path=settings.database_path,
) -> tuple[dict[str, Any], str]:
    """Create a profile with unique username & hashed passkey.

    Returns (sanitized_profile, one_time_recovery_code).
    """
    clean_username = username.strip().lstrip("@")
    if _get_raw_profile_by_username(clean_username, db_path) is not None:
        raise ValueError(f"Username '@{clean_username}' is already taken.")

    clean_email = email.strip()
    if clean_email and _get_raw_profile_by_email(clean_email, db_path) is not None:
        raise ValueError(f"Email '{clean_email}' is already registered.")

    profile_id = str(uuid.uuid4())
    now = _utc_now()
    recovery_code = _generate_recovery_code()
    passkey_hash = _hash_secret(passkey)
    recovery_hash = _hash_secret(recovery_code)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO profiles (
                id, name, username, email, bio, preferred_language, avatar_color, avatar_image,
                passkey_hash, admin_passkey, recovery_hash, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                name,
                clean_username,
                clean_email,
                bio,
                preferred_language,
                avatar_color,
                avatar_image,
                passkey_hash,
                passkey,
                recovery_hash,
                now,
                now,
            ),
        )
        conn.commit()
    set_active_profile(profile_id, db_path)
    created = get_profile(profile_id, db_path)
    assert created is not None
    return created, recovery_code


def login_profile(
    username: str,
    passkey: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Verify unique username + passkey and activate the profile."""
    raw = _get_raw_profile_by_username(username, db_path)
    if raw is None:
        return None
    if not _verify_secret(passkey, raw.get("passkey_hash", "")):
        return None
    if raw.get("admin_passkey") != passkey:
        with get_conn(db_path) as conn:
            conn.execute(
                "UPDATE profiles SET admin_passkey = ? WHERE id = ?",
                (passkey, raw["id"]),
            )
            conn.commit()
    set_active_profile(raw["id"], db_path)
    return _sanitize_profile(raw)


def reset_passkey_with_recovery(
    username: str,
    recovery_code: str,
    new_passkey: str,
    db_path=settings.database_path,
) -> Optional[tuple[dict[str, Any], str]]:
    """Reset a forgotten passkey using the user's recovery code and rotate recovery code."""
    raw = _get_raw_profile_by_username(username, db_path)
    if raw is None:
        return None
    if not _verify_secret(recovery_code.strip().upper(), raw.get("recovery_hash", "")):
        return None

    next_recovery = _generate_recovery_code()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE profiles
            SET passkey_hash = ?, admin_passkey = ?, recovery_hash = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                _hash_secret(new_passkey),
                new_passkey,
                _hash_secret(next_recovery),
                _utc_now(),
                raw["id"],
            ),
        )
        conn.commit()
    set_active_profile(raw["id"], db_path)
    updated = get_profile(raw["id"], db_path)
    assert updated is not None
    return updated, next_recovery


def reset_password_by_email(
    email: str,
    db_path=settings.database_path,
) -> Optional[tuple[dict[str, Any], str]]:
    """Generate and store a new password for the account matching a registered email."""
    raw = _get_raw_profile_by_email(email, db_path)
    if raw is None:
        return None

    new_password = _generate_temp_password()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE profiles
            SET passkey_hash = ?, admin_passkey = ?, updated_at = ?
            WHERE id = ?
            """,
            (_hash_secret(new_password), new_password, _utc_now(), raw["id"]),
        )
        conn.commit()
    updated = get_profile(raw["id"], db_path)
    assert updated is not None
    return updated, new_password


def update_profile(
    profile_id: str,
    *,
    name: Optional[str] = None,
    username: Optional[str] = None,
    email: Optional[str] = None,
    bio: Optional[str] = None,
    preferred_language: Optional[str] = None,
    avatar_color: Optional[str] = None,
    avatar_image: Optional[str] = None,
    new_passkey: Optional[str] = None,
    current_passkey: Optional[str] = None,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Update fields on an existing profile while enforcing username uniqueness."""
    existing = _get_raw_profile(profile_id, db_path)
    if existing is None:
        return None

    if new_passkey and existing.get("passkey_hash"):
        if not current_passkey or not _verify_secret(current_passkey, existing["passkey_hash"]):
            raise PermissionError("Old password is incorrect.")

    next_username = existing["username"]
    if username is not None:
        clean_username = username.strip().lstrip("@")
        owner = _get_raw_profile_by_username(clean_username, db_path)
        if owner is not None and owner["id"] != profile_id:
            raise ValueError(f"Username '@{clean_username}' is already taken.")
        next_username = clean_username

    next_email = existing["email"]
    if email is not None:
        clean_email = email.strip()
        if clean_email:
            email_owner = _get_raw_profile_by_email(clean_email, db_path)
            if email_owner is not None and email_owner["id"] != profile_id:
                raise ValueError(f"Email '{clean_email}' is already registered.")
        next_email = clean_email

    updates = {
        "name": name if name is not None else existing["name"],
        "username": next_username,
        "email": next_email,
        "bio": bio if bio is not None else existing["bio"],
        "preferred_language": (
            preferred_language if preferred_language is not None else existing["preferred_language"]
        ),
        "avatar_color": avatar_color if avatar_color is not None else existing["avatar_color"],
        "avatar_image": avatar_image if avatar_image is not None else existing.get("avatar_image", ""),
        "passkey_hash": _hash_secret(new_passkey) if new_passkey else existing["passkey_hash"],
        "admin_passkey": new_passkey if new_passkey else existing.get("admin_passkey", ""),
        "updated_at": _utc_now(),
    }
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE profiles
            SET name = ?, username = ?, email = ?, bio = ?,
                preferred_language = ?, avatar_color = ?, avatar_image = ?,
                passkey_hash = ?, admin_passkey = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                updates["name"],
                updates["username"],
                updates["email"],
                updates["bio"],
                updates["preferred_language"],
                updates["avatar_color"],
                updates["avatar_image"],
                updates["passkey_hash"],
                updates["admin_passkey"],
                updates["updated_at"],
                profile_id,
            ),
        )
        conn.commit()
    return get_profile(profile_id, db_path)


def verify_profile_password(
    profile_id: str,
    old_password: str,
    db_path=settings.database_path,
) -> Optional[bool]:
    """Return True if old_password matches the user's stored password, False if mismatch, or None if missing."""
    existing = _get_raw_profile(profile_id, db_path)
    if existing is None:
        return None
    stored_hash = existing.get("passkey_hash", "")
    if not stored_hash:
        return True
    return _verify_secret(old_password, stored_hash)


def change_profile_password(
    profile_id: str,
    old_password: str,
    new_password: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Verify the user's old password before saving a new password."""
    verified = verify_profile_password(profile_id, old_password, db_path)
    if verified is None:
        return None
    if not verified:
        raise PermissionError("Old password is incorrect.")
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE profiles
            SET passkey_hash = ?, admin_passkey = ?, updated_at = ?
            WHERE id = ?
            """,
            (_hash_secret(new_password), new_password, _utc_now(), profile_id),
        )
        conn.commit()
    return get_profile(profile_id, db_path)


def delete_profile(profile_id: str, db_path=settings.database_path) -> bool:
    """Delete a profile and all its account data, sessions, and friendships."""
    active = get_active_profile(db_path)
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE profile_id = ?", (profile_id,))
        conn.execute("DELETE FROM user_workspace_state WHERE user_id = ?", (profile_id,))
        conn.execute("DELETE FROM projects WHERE owner_id = ?", (profile_id,))
        conn.execute(
            "DELETE FROM friendships WHERE requester_id = ? OR addressee_id = ?",
            (profile_id, profile_id),
        )
        conn.execute("DELETE FROM chat_members WHERE user_id = ?", (profile_id,))
        cur = conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        conn.commit()
        deleted = cur.rowcount > 0
    if deleted and active and active["id"] == profile_id:
        set_active_profile(None, db_path)
    return deleted


def create_session(
    profile_id: str,
    ttl_days: int = 30,
    db_path=settings.database_path,
) -> str:
    """Create a persistent per-device session token for an account."""
    token = secrets.token_urlsafe(32)
    now_dt = datetime.now(timezone.utc)
    expires_dt = now_dt + timedelta(days=ttl_days)
    now = now_dt.isoformat()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sessions (token, profile_id, created_at, expires_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (token, profile_id, now, expires_dt.isoformat(), now),
        )
        conn.commit()
    return token


def get_profile_by_session(
    token: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Look up an active session token across any device and return the sanitized profile."""
    clean = (token or "").strip()
    if not clean:
        return None
    with get_conn(db_path, sync=False) as conn:
        row = conn.execute(
            "SELECT profile_id, expires_at, last_seen_at FROM sessions WHERE token = ?",
            (clean,),
        ).fetchone()
        if not row:
            return None
        expires_raw = row["expires_at"]
        try:
            if datetime.fromisoformat(expires_raw) <= datetime.now(timezone.utc):
                conn.execute("DELETE FROM sessions WHERE token = ?", (clean,))
                conn.commit()
                return None
        except ValueError:
            return None
        last_seen_raw = row["last_seen_at"] or ""
        should_touch = True
        if last_seen_raw:
            try:
                if (datetime.now(timezone.utc) - datetime.fromisoformat(last_seen_raw)).total_seconds() < 900:
                    should_touch = False
            except ValueError:
                pass
        if should_touch:
            conn.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE token = ?",
                (_utc_now(), clean),
            )
            conn.commit()
    return get_profile(row["profile_id"], db_path)


def delete_session(token: str, db_path=settings.database_path) -> None:
    """Revoke a single device session token cleanly."""
    clean = (token or "").strip()
    if not clean:
        return
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (clean,))
        conn.commit()


def get_user_workspace_state(
    user_id: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Fetch a user's saved live workspace/editor progress and preferences."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM user_workspace_state WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def upsert_user_workspace_state(
    user_id: str,
    *,
    last_view: Optional[str] = None,
    active_project_id: Optional[str] = None,
    clear_active_project: bool = False,
    draft_title: Optional[str] = None,
    draft_language: Optional[str] = None,
    draft_code: Optional[str] = None,
    draft_stdin: Optional[str] = None,
    draft_output: Optional[str] = None,
    draft_status: Optional[str] = None,
    theme: Optional[str] = None,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Save or update a user's live workspace progress in the account cloud store."""
    existing = get_user_workspace_state(user_id, db_path) or {}
    next_project_id = (
        None
        if clear_active_project
        else (active_project_id if active_project_id is not None else existing.get("active_project_id"))
    )
    next_theme = (
        theme
        if theme in {"dark", "light"}
        else existing.get("theme", "dark")
    )
    state = {
        "user_id": user_id,
        "last_view": last_view if last_view is not None else existing.get("last_view", "landing"),
        "active_project_id": next_project_id,
        "draft_title": draft_title if draft_title is not None else existing.get("draft_title", ""),
        "draft_language": (
            draft_language if draft_language is not None else existing.get("draft_language", "python")
        ),
        "draft_code": draft_code if draft_code is not None else existing.get("draft_code", ""),
        "draft_stdin": draft_stdin if draft_stdin is not None else existing.get("draft_stdin", ""),
        "draft_output": draft_output if draft_output is not None else existing.get("draft_output", ""),
        "draft_status": draft_status if draft_status is not None else existing.get("draft_status", "idle"),
        "theme": next_theme,
        "updated_at": _utc_now(),
    }
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO user_workspace_state (
                user_id, last_view, active_project_id, draft_title, draft_language,
                draft_code, draft_stdin, draft_output, draft_status, theme, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                last_view = excluded.last_view,
                active_project_id = excluded.active_project_id,
                draft_title = excluded.draft_title,
                draft_language = excluded.draft_language,
                draft_code = excluded.draft_code,
                draft_stdin = excluded.draft_stdin,
                draft_output = excluded.draft_output,
                draft_status = excluded.draft_status,
                theme = excluded.theme,
                updated_at = excluded.updated_at
            """,
            (
                state["user_id"],
                state["last_view"],
                state["active_project_id"],
                state["draft_title"],
                state["draft_language"],
                state["draft_code"],
                state["draft_stdin"],
                state["draft_output"],
                state["draft_status"],
                state["theme"],
                state["updated_at"],
            ),
        )
        conn.commit()
    return state


# ---------------------------------------------------------------------------
# Friends, Friend Requests & Friend Public Projects
# ---------------------------------------------------------------------------

def search_users_by_username(
    query: str,
    current_user_id: Optional[str],
    db_path=settings.database_path,
) -> list[dict[str, Any]]:
    """Find users matching username (or name) with friendship status relative to current user."""
    clean = query.strip().lstrip("@")
    if not clean:
        return []
    like_term = f"%{clean}%"
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM profiles
            WHERE (LOWER(username) LIKE LOWER(?) OR LOWER(name) LIKE LOWER(?))
              AND (? IS NULL OR id != ?)
            ORDER BY CASE WHEN LOWER(username) = LOWER(?) THEN 0 ELSE 1 END, username ASC
            LIMIT 25
            """,
            (like_term, like_term, current_user_id, current_user_id, clean),
        ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            prof = _sanitize_profile(_row_to_dict(row))
            assert prof is not None
            relationship = "none"
            request_id: Optional[str] = None
            if current_user_id:
                rel = conn.execute(
                    """
                    SELECT * FROM friendships
                    WHERE (requester_id = ? AND addressee_id = ?)
                       OR (requester_id = ? AND addressee_id = ?)
                    """,
                    (current_user_id, prof["id"], prof["id"], current_user_id),
                ).fetchone()
                if rel:
                    request_id = rel["id"]
                    if rel["status"] == "accepted":
                        relationship = "friends"
                    elif rel["requester_id"] == current_user_id:
                        relationship = "requested"
                    else:
                        relationship = "incoming"
            results.append(
                {
                    **prof,
                    "relationship": relationship,
                    "request_id": request_id,
                }
            )
    return results


def send_friend_request(
    requester_id: str,
    target_username: str,
    db_path=settings.database_path,
) -> tuple[str, str]:
    """Send a friend request by unique username. Returns (status_label, message)."""
    target = _get_raw_profile_by_username(target_username, db_path)
    if target is None:
        raise LookupError(f"No user found with username '@{target_username.strip().lstrip('@')}'.")
    target_id = target["id"]
    if target_id == requester_id:
        raise ValueError("You cannot send a friend request to yourself.")

    with get_conn(db_path) as conn:
        existing = conn.execute(
            """
            SELECT * FROM friendships
            WHERE (requester_id = ? AND addressee_id = ?)
               OR (requester_id = ? AND addressee_id = ?)
            """,
            (requester_id, target_id, target_id, requester_id),
        ).fetchone()
        if existing:
            if existing["status"] == "accepted":
                return "friends", f"You are already friends with @{target['username']}."
            if existing["requester_id"] == requester_id:
                return "requested", f"Friend request already sent to @{target['username']}."
            # Mutual request: auto-accept!
            conn.execute(
                "UPDATE friendships SET status = 'accepted', updated_at = ? WHERE id = ?",
                (_utc_now(), existing["id"]),
            )
            conn.commit()
            return "friends", f"You and @{target['username']} are now friends!"

        req_id = str(uuid.uuid4())
        now = _utc_now()
        conn.execute(
            """
            INSERT INTO friendships (id, requester_id, addressee_id, status, created_at, updated_at)
            VALUES (?, ?, ?, 'pending', ?, ?)
            """,
            (req_id, requester_id, target_id, now, now),
        )
        conn.commit()
    return "requested", f"Friend request sent to @{target['username']}."


def list_friend_state(user_id: str, db_path=settings.database_path) -> dict[str, Any]:
    """Return accepted friends, incoming requests, and outgoing requested users."""
    friends: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []
    requested: list[dict[str, Any]] = []

    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM friendships
            WHERE requester_id = ? OR addressee_id = ?
            ORDER BY updated_at DESC
            """,
            (user_id, user_id),
        ).fetchall()

    for row in rows:
        if row["status"] == "accepted":
            other_id = row["addressee_id"] if row["requester_id"] == user_id else row["requester_id"]
            other = get_profile(other_id, db_path)
            if other:
                friends.append({"friendship_id": row["id"], **other})
        elif row["status"] == "pending":
            if row["addressee_id"] == user_id:
                sender = get_profile(row["requester_id"], db_path)
                if sender:
                    requests.append({"request_id": row["id"], "user": sender, "created_at": row["created_at"]})
            else:
                receiver = get_profile(row["addressee_id"], db_path)
                if receiver:
                    requested.append({"request_id": row["id"], "user": receiver, "created_at": row["created_at"]})

    return {
        "friends": friends,
        "requests": requests,
        "requested": requested,
    }


def respond_friend_request(
    user_id: str,
    request_id: str,
    accept: bool,
    db_path=settings.database_path,
) -> bool:
    """Accept or decline an incoming friend request."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM friendships WHERE id = ? AND addressee_id = ? AND status = 'pending'",
            (request_id, user_id),
        ).fetchone()
        if not row:
            return False
        if accept:
            conn.execute(
                "UPDATE friendships SET status = 'accepted', updated_at = ? WHERE id = ?",
                (_utc_now(), request_id),
            )
        else:
            conn.execute("DELETE FROM friendships WHERE id = ?", (request_id,))
        conn.commit()
    return True


def cancel_friend_request(user_id: str, request_id: str, db_path=settings.database_path) -> bool:
    """Cancel an outgoing friend request sent by user_id."""
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM friendships WHERE id = ? AND requester_id = ? AND status = 'pending'",
            (request_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def unfriend(user_id: str, friend_id: str, db_path=settings.database_path) -> bool:
    """Remove an accepted friendship between user_id and friend_id."""
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            DELETE FROM friendships
            WHERE status = 'accepted'
              AND ((requester_id = ? AND addressee_id = ?)
                OR (requester_id = ? AND addressee_id = ?))
            """,
            (user_id, friend_id, friend_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def get_friend_profile_and_projects(
    viewer_id: str,
    friend_id: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Return an accepted friend's profile and their public projects only."""
    if not _are_friends(viewer_id, friend_id, db_path):
        return None
    friend_profile = get_profile(friend_id, db_path)
    if friend_profile is None:
        return None

    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT p.*, pr.username AS owner_username
            FROM projects p
            LEFT JOIN profiles pr ON pr.id = p.owner_id
            WHERE p.owner_id = ? AND p.visibility = 'public'
            ORDER BY p.updated_at DESC
            """,
            (friend_id,),
        ).fetchall()

    public_projects = [
        _decorate_project(_row_to_dict(row), viewer_id, row["owner_username"])
        for row in rows
    ]
    return {
        "friend": friend_profile,
        "projects": public_projects,
    }


# ---------------------------------------------------------------------------
# Friends Direct Chat & Group Chats
# ---------------------------------------------------------------------------

def _is_chat_member(room_id: str, user_id: str, db_path=settings.database_path) -> bool:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        ).fetchone()
    return row is not None


def _room_member_reads(conn: sqlite3.Connection, room_id: str) -> list[dict[str, str]]:
    rows = conn.execute(
        """
        SELECT cm.user_id, cm.last_read_at, p.name, p.username
        FROM chat_members cm
        LEFT JOIN profiles p ON p.id = cm.user_id
        WHERE cm.room_id = ?
        """,
        (room_id,),
    ).fetchall()
    return [
        {
            "user_id": row["user_id"],
            "last_read_at": row["last_read_at"] or "",
            "name": row["name"] or row["username"] or "Member",
        }
        for row in rows
    ]


def _compute_message_receipt(
    sender_id: str,
    created_at: str,
    member_reads: list[dict[str, str]],
) -> dict[str, Any]:
    readers = [
        m
        for m in member_reads
        if m["user_id"] != sender_id and m["last_read_at"] and m["last_read_at"] >= created_at
    ]
    seen_by = [m["name"] for m in readers]
    seen_at = max((m["last_read_at"] for m in readers), default=None)
    return {
        "status": "seen" if readers else "sent",
        "seen_by": seen_by,
        "seen_at": seen_at,
    }


def _build_chat_room_summary(
    conn: sqlite3.Connection,
    room_row: sqlite3.Row,
    viewer_id: str,
) -> dict[str, Any]:
    room_id = room_row["id"]
    member_rows = conn.execute(
        """
        SELECT p.* FROM chat_members cm
        JOIN profiles p ON p.id = cm.user_id
        WHERE cm.room_id = ?
        ORDER BY p.name ASC
        """,
        (room_id,),
    ).fetchall()
    members = [_sanitize_profile(_row_to_dict(m)) for m in member_rows]
    clean_members = [m for m in members if m is not None]
    member_reads = _room_member_reads(conn, room_id)

    last_msg_row = conn.execute(
        """
        SELECT m.*, p.name AS sender_name, p.username AS sender_username
        FROM chat_messages m
        LEFT JOIN profiles p ON p.id = m.sender_id
        WHERE m.room_id = ?
        ORDER BY m.created_at DESC
        LIMIT 1
        """,
        (room_id,),
    ).fetchone()

    is_group = bool(room_row["is_group"])
    display_name = room_row["name"]
    if not is_group:
        other = next((m for m in clean_members if m["id"] != viewer_id), None)
        display_name = other["name"] if other else "Direct Chat"

    last_message_payload: Optional[dict[str, Any]] = None
    if last_msg_row:
        receipt = _compute_message_receipt(
            last_msg_row["sender_id"],
            last_msg_row["created_at"],
            member_reads,
        )
        last_message_payload = {
            "id": last_msg_row["id"],
            "content": last_msg_row["content"],
            "message_type": last_msg_row["message_type"] or "text",
            "sender_id": last_msg_row["sender_id"],
            "sender_username": last_msg_row["sender_username"] or "",
            "created_at": last_msg_row["created_at"],
            **receipt,
        }

    viewer_last_read = next(
        (m["last_read_at"] for m in member_reads if m["user_id"] == viewer_id),
        "",
    )
    unread_row = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM chat_messages
        WHERE room_id = ? AND sender_id != ? AND (? = '' OR created_at > ?)
        """,
        (room_id, viewer_id, viewer_last_read, viewer_last_read),
    ).fetchone()
    unread_count = int(unread_row["cnt"]) if unread_row else 0

    pin_row = (
        conn.execute(
            "SELECT is_pinned, pinned_at FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, viewer_id),
        ).fetchone()
        if viewer_id
        else None
    )

    return {
        "id": room_id,
        "name": display_name,
        "is_group": is_group,
        "created_by": room_row["created_by"],
        "members": clean_members,
        "last_message": last_message_payload,
        "unread_count": unread_count,
        "is_pinned": bool(pin_row["is_pinned"]) if pin_row else False,
        "pinned_at": (pin_row["pinned_at"] or None) if pin_row else None,
        "created_at": room_row["created_at"],
        "updated_at": room_row["updated_at"],
    }


def get_user_notifications_summary(
    user_id: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Return counts of incoming friend requests and unread chat messages for user_id."""
    with get_conn(db_path) as conn:
        req_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM friendships
            WHERE addressee_id = ? AND status = 'pending'
            """,
            (user_id,),
        ).fetchone()
        incoming_requests = int(req_row["cnt"]) if req_row else 0

        msg_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM chat_messages m
            JOIN chat_members cm ON cm.room_id = m.room_id AND cm.user_id = ?
            WHERE m.sender_id != ?
              AND (cm.last_read_at = '' OR m.created_at > cm.last_read_at)
            """,
            (user_id, user_id),
        ).fetchone()
        unread_messages = int(msg_row["cnt"]) if msg_row else 0

    total = incoming_requests + unread_messages
    return {
        "incoming_friend_requests": incoming_requests,
        "unread_messages": unread_messages,
        "total": total,
        "has_notifications": total > 0,
    }


def list_chat_rooms(user_id: str, db_path=settings.database_path) -> list[dict[str, Any]]:
    """Return all direct and group chats the user belongs to, sorted by latest activity."""
    with get_conn(db_path) as conn:
        rooms = conn.execute(
            """
            SELECT r.* FROM chat_rooms r
            JOIN chat_members cm ON cm.room_id = r.id
            WHERE cm.user_id = ?
            ORDER BY cm.is_pinned DESC, cm.pinned_at DESC, r.updated_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [_build_chat_room_summary(conn, r, user_id) for r in rooms]


def get_or_create_direct_chat(
    user_id: str,
    friend_id: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Open an existing 1-on-1 chat with an accepted friend, or create one."""
    if not _are_friends(user_id, friend_id, db_path):
        raise PermissionError("You can only chat with accepted friends.")

    with get_conn(db_path) as conn:
        existing = conn.execute(
            """
            SELECT r.* FROM chat_rooms r
            JOIN chat_members m1 ON m1.room_id = r.id AND m1.user_id = ?
            JOIN chat_members m2 ON m2.room_id = r.id AND m2.user_id = ?
            WHERE r.is_group = 0
            LIMIT 1
            """,
            (user_id, friend_id),
        ).fetchone()
        if existing:
            return _build_chat_room_summary(conn, existing, user_id)

        room_id = str(uuid.uuid4())
        now = _utc_now()
        conn.execute(
            """
            INSERT INTO chat_rooms (id, name, is_group, created_by, created_at, updated_at)
            VALUES (?, '', 0, ?, ?, ?)
            """,
            (room_id, user_id, now, now),
        )
        conn.executemany(
            "INSERT INTO chat_members (room_id, user_id, joined_at) VALUES (?, ?, ?)",
            [(room_id, user_id, now), (room_id, friend_id, now)],
        )
        conn.commit()
        created_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        assert created_row is not None
        return _build_chat_room_summary(conn, created_row, user_id)


def create_group_chat(
    creator_id: str,
    name: str,
    member_ids: list[str],
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Create a group chat with creator and selected accepted friends."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Group chat name cannot be empty.")

    unique_friends = [mid for mid in dict.fromkeys(member_ids) if mid and mid != creator_id]
    if not unique_friends:
        raise ValueError("Select at least one friend for the group chat.")

    for fid in unique_friends:
        if not _are_friends(creator_id, fid, db_path):
            raise PermissionError("All group chat members must be your accepted friends.")

    room_id = str(uuid.uuid4())
    now = _utc_now()
    all_members = [creator_id, *unique_friends]
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO chat_rooms (id, name, is_group, created_by, created_at, updated_at)
            VALUES (?, ?, 1, ?, ?, ?)
            """,
            (room_id, clean_name, creator_id, now, now),
        )
        conn.executemany(
            "INSERT INTO chat_members (room_id, user_id, joined_at) VALUES (?, ?, ?)",
            [(room_id, uid, now) for uid in all_members],
        )
        conn.commit()
        created_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        assert created_row is not None
        return _build_chat_room_summary(conn, created_row, creator_id)


def add_group_members(
    actor_id: str,
    room_id: str,
    *,
    user_ids: Optional[list[str]] = None,
    username: Optional[str] = None,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Allow any existing group member to add registered users to the group."""
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room_row is None:
            raise LookupError("Group chat not found.")
        if not bool(room_row["is_group"]):
            raise ValueError("People can only be added to a group chat.")

    if not _is_chat_member(room_id, actor_id, db_path):
        raise PermissionError("Only current group members can add people.")

    target_ids: list[str] = []
    for uid in user_ids or []:
        clean_uid = (uid or "").strip()
        if clean_uid and clean_uid not in target_ids:
            if _get_raw_profile(clean_uid, db_path) is None:
                raise LookupError("Selected user does not exist.")
            target_ids.append(clean_uid)

    if username is not None and username.strip():
        clean_handle = username.strip().lstrip("@")
        target_profile = _get_raw_profile_by_username(clean_handle, db_path)
        if target_profile is None:
            raise LookupError(f"User '@{clean_handle}' not found.")
        if target_profile["id"] not in target_ids:
            target_ids.append(target_profile["id"])

    if not target_ids:
        raise ValueError("Specify a valid friend or @username to add.")

    now = _utc_now()
    with get_conn(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO chat_members (room_id, user_id, joined_at) VALUES (?, ?, ?)",
            [(room_id, uid, now) for uid in target_ids],
        )
        conn.execute(
            "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
            (now, room_id),
        )
        conn.commit()
        updated_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        assert updated_row is not None
        return _build_chat_room_summary(conn, updated_row, actor_id)


def leave_group_chat(
    user_id: str,
    room_id: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Allow any member to leave a group chat (reassigning admin or deleting if empty)."""
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room_row is None:
            raise LookupError("Group chat not found.")
        if not bool(room_row["is_group"]):
            raise ValueError("You can only leave group chats.")
        member = conn.execute(
            "SELECT 1 FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        ).fetchone()
        if member is None:
            raise PermissionError("You are not a member of this group chat.")

        conn.execute(
            "DELETE FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        )
        remaining = conn.execute(
            """
            SELECT user_id FROM chat_members
            WHERE room_id = ?
            ORDER BY joined_at ASC
            """,
            (room_id,),
        ).fetchall()

        now = _utc_now()
        deleted_empty = False
        new_admin_id = room_row["created_by"]
        if not remaining:
            conn.execute("DELETE FROM chat_messages WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM chat_rooms WHERE id = ?", (room_id,))
            deleted_empty = True
        else:
            if room_row["created_by"] == user_id:
                new_admin_id = remaining[0]["user_id"]
                conn.execute(
                    "UPDATE chat_rooms SET created_by = ?, updated_at = ? WHERE id = ?",
                    (new_admin_id, now, room_id),
                )
            else:
                conn.execute(
                    "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
                    (now, room_id),
                )
        conn.commit()
    return {
        "left_room_id": room_id,
        "deleted_empty": deleted_empty,
        "new_admin_id": None if deleted_empty else new_admin_id,
    }


def remove_group_member(
    actor_id: str,
    room_id: str,
    member_id: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Allow the group admin (creator) to remove any other member from the group."""
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room_row is None:
            raise LookupError("Group chat not found.")
        if not bool(room_row["is_group"]):
            raise ValueError("Members can only be removed from a group chat.")
        if room_row["created_by"] != actor_id:
            raise PermissionError("Only the group admin can remove members.")
        if member_id == room_row["created_by"]:
            raise ValueError("The group admin cannot remove themselves.")

        cur = conn.execute(
            "DELETE FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, member_id),
        )
        if cur.rowcount == 0:
            raise LookupError("Member is not in this group.")
        now = _utc_now()
        conn.execute(
            "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
            (now, room_id),
        )
        conn.commit()
        updated_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        assert updated_row is not None
        return _build_chat_room_summary(conn, updated_row, actor_id)


def leave_group_chat(
    user_id: str,
    room_id: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Allow any member to leave a group chat (reassigning admin or deleting if empty)."""
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room_row is None:
            raise LookupError("Group chat not found.")
        if not bool(room_row["is_group"]):
            raise ValueError("You can only leave group chats.")
        member = conn.execute(
            "SELECT 1 FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        ).fetchone()
        if member is None:
            raise PermissionError("You are not a member of this group chat.")

        conn.execute(
            "DELETE FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        )
        remaining = conn.execute(
            """
            SELECT user_id FROM chat_members
            WHERE room_id = ?
            ORDER BY joined_at ASC
            """,
            (room_id,),
        ).fetchall()

        now = _utc_now()
        deleted_empty = False
        new_admin_id = room_row["created_by"]
        if not remaining:
            conn.execute("DELETE FROM chat_messages WHERE room_id = ?", (room_id,))
            conn.execute("DELETE FROM chat_rooms WHERE id = ?", (room_id,))
            deleted_empty = True
        else:
            if room_row["created_by"] == user_id:
                new_admin_id = remaining[0]["user_id"]
                conn.execute(
                    "UPDATE chat_rooms SET created_by = ?, updated_at = ? WHERE id = ?",
                    (new_admin_id, now, room_id),
                )
            else:
                conn.execute(
                    "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
                    (now, room_id),
                )
        conn.commit()
    return {
        "left_room_id": room_id,
        "deleted_empty": deleted_empty,
        "new_admin_id": None if deleted_empty else new_admin_id,
    }


def _format_chat_message(
    row: sqlite3.Row,
    member_reads: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    keys = row.keys()
    msg: dict[str, Any] = {
        "id": row["id"],
        "room_id": row["room_id"],
        "sender_id": row["sender_id"],
        "sender_name": row["sender_name"] or "Unknown",
        "sender_username": row["sender_username"] or "",
        "sender_color": row["sender_color"] or "#22d3ee",
        "content": row["content"],
        "message_type": row["message_type"] or "text",
        "media_url": row["media_url"] or "",
        "reply_to_id": row["reply_to_id"] if "reply_to_id" in keys else "",
        "reply_to_sender": row["reply_to_sender"] if "reply_to_sender" in keys else "",
        "reply_to_content": row["reply_to_content"] if "reply_to_content" in keys else "",
        "reply_to_type": row["reply_to_type"] if "reply_to_type" in keys else "",
        "is_edited": bool(row["is_edited"]) if "is_edited" in keys else False,
        "edited_at": (row["edited_at"] or None) if "edited_at" in keys else None,
        "is_forwarded": bool(row["is_forwarded"]) if "is_forwarded" in keys else False,
        "is_pinned": bool(row["is_pinned"]) if "is_pinned" in keys else False,
        "pinned_by": (row["pinned_by"] or None) if "pinned_by" in keys else None,
        "pinned_by_name": (row["pinned_by_name"] or None) if "pinned_by_name" in keys else None,
        "pinned_at": (row["pinned_at"] or None) if "pinned_at" in keys else None,
        "created_at": row["created_at"],
    }
    if member_reads is not None:
        msg.update(_compute_message_receipt(row["sender_id"], row["created_at"], member_reads))
    return msg


def _fetch_formatted_message(
    conn: sqlite3.Connection,
    msg_id: str,
    member_reads: list[dict[str, str]],
) -> Optional[dict[str, Any]]:
    row = conn.execute(
        """
        SELECT m.*, p.name AS sender_name, p.username AS sender_username,
               p.avatar_color AS sender_color,
               pb.name AS pinned_by_name
        FROM chat_messages m
        LEFT JOIN profiles p ON p.id = m.sender_id
        LEFT JOIN profiles pb ON pb.id = m.pinned_by
        WHERE m.id = ?
        """,
        (msg_id,),
    ).fetchone()
    if row is None:
        return None
    return _format_chat_message(row, member_reads)


def _insert_chat_message_row(
    conn: sqlite3.Connection,
    *,
    room_id: str,
    sender_id: str,
    content: str,
    message_type: str,
    media_url: str,
    reply_to_id: str = "",
    reply_to_sender: str = "",
    reply_to_content: str = "",
    reply_to_type: str = "",
    is_forwarded: bool = False,
) -> Optional[dict[str, Any]]:
    msg_id = str(uuid.uuid4())
    now = _utc_now()
    conn.execute(
        """
        INSERT INTO chat_messages (
            id, room_id, sender_id, content, message_type, media_url,
            reply_to_id, reply_to_sender, reply_to_content, reply_to_type,
            is_forwarded, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            msg_id,
            room_id,
            sender_id,
            content,
            message_type,
            media_url,
            reply_to_id,
            reply_to_sender,
            reply_to_content,
            reply_to_type,
            1 if is_forwarded else 0,
            now,
        ),
    )
    conn.execute(
        """
        UPDATE chat_members
        SET last_read_at = ?
        WHERE room_id = ? AND user_id = ? AND last_read_at < ?
        """,
        (now, room_id, sender_id, now),
    )
    conn.execute(
        "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
        (now, room_id),
    )
    member_reads = _room_member_reads(conn, room_id)
    return _fetch_formatted_message(conn, msg_id, member_reads)


def get_chat_messages(
    user_id: str,
    room_id: str,
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Mark room as read for user_id and return room details + chronological messages with sent/seen status."""
    if not _is_chat_member(room_id, user_id, db_path):
        return None
    read_now = _utc_now()
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        if room_row is None:
            return None
        conn.execute(
            """
            UPDATE chat_members
            SET last_read_at = ?
            WHERE room_id = ? AND user_id = ? AND last_read_at < ?
            """,
            (read_now, room_id, user_id, read_now),
        )
        conn.commit()
        member_reads = _room_member_reads(conn, room_id)
        room_summary = _build_chat_room_summary(conn, room_row, user_id)
        msg_rows = conn.execute(
            """
            SELECT m.*, p.name AS sender_name, p.username AS sender_username,
                   p.avatar_color AS sender_color,
                   pb.name AS pinned_by_name
            FROM chat_messages m
            LEFT JOIN profiles p ON p.id = m.sender_id
            LEFT JOIN profiles pb ON pb.id = m.pinned_by
            WHERE m.room_id = ?
            ORDER BY m.created_at ASC
            """,
            (room_id,),
        ).fetchall()

    messages = [_format_chat_message(row, member_reads) for row in msg_rows]
    return {"room": room_summary, "messages": messages}


def toggle_pin_chat_room(
    user_id: str,
    room_id: str,
    pinned: Optional[bool] = None,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Pin or unpin a conversation in user_id's chat list."""
    with get_conn(db_path) as conn:
        room_row = conn.execute(
            "SELECT * FROM chat_rooms WHERE id = ?", (room_id,)
        ).fetchone()
        mem_row = conn.execute(
            "SELECT is_pinned FROM chat_members WHERE room_id = ? AND user_id = ?",
            (room_id, user_id),
        ).fetchone()
        if room_row is None or mem_row is None:
            raise LookupError("Chat room not found.")
        next_state = (not bool(mem_row["is_pinned"])) if pinned is None else bool(pinned)
        pinned_at = _utc_now() if next_state else ""
        conn.execute(
            """
            UPDATE chat_members
            SET is_pinned = ?, pinned_at = ?
            WHERE room_id = ? AND user_id = ?
            """,
            (1 if next_state else 0, pinned_at, room_id, user_id),
        )
        conn.commit()
        return _build_chat_room_summary(conn, room_row, user_id)


def toggle_pin_chat_message(
    user_id: str,
    room_id: str,
    message_id: str,
    pinned: Optional[bool] = None,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Pin or unpin any text, voice, or image message inside a chat room."""
    if not _is_chat_member(room_id, user_id, db_path):
        raise LookupError("Chat room not found.")
    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT is_pinned FROM chat_messages WHERE id = ? AND room_id = ?",
            (message_id, room_id),
        ).fetchone()
        if existing is None:
            raise LookupError("Message not found.")
        next_state = (not bool(existing["is_pinned"])) if pinned is None else bool(pinned)
        pinned_by = user_id if next_state else ""
        pinned_at = _utc_now() if next_state else ""
        conn.execute(
            """
            UPDATE chat_messages
            SET is_pinned = ?, pinned_by = ?, pinned_at = ?
            WHERE id = ? AND room_id = ?
            """,
            (1 if next_state else 0, pinned_by, pinned_at, message_id, room_id),
        )
        conn.commit()
        member_reads = _room_member_reads(conn, room_id)
        updated = _fetch_formatted_message(conn, message_id, member_reads)
    if updated is None:
        raise LookupError("Message not found.")
    return updated


def send_chat_message(
    user_id: str,
    room_id: str,
    content: str = "",
    *,
    message_type: str = "text",
    media_url: str = "",
    reply_to_id: str = "",
    db_path=settings.database_path,
) -> Optional[dict[str, Any]]:
    """Persist a text, image, or voice chat message inside room_id if user_id is a member."""
    clean = content.strip()
    kind = message_type.strip().lower() or "text"
    clean_media = media_url.strip()
    clean_reply_id = reply_to_id.strip()
    if kind not in {"text", "image", "voice"}:
        raise ValueError("Unsupported message type.")
    if kind == "text" and not clean:
        raise ValueError("Message cannot be empty.")
    if kind in {"image", "voice"} and not clean_media:
        raise ValueError(f"Missing media data for {kind} message.")
    if not _is_chat_member(room_id, user_id, db_path):
        return None

    with get_conn(db_path) as conn:
        reply_sender = ""
        reply_content = ""
        reply_type = ""
        if clean_reply_id:
            target = conn.execute(
                """
                SELECT m.id, m.content, m.message_type, p.name AS sender_name, p.username AS sender_username
                FROM chat_messages m
                LEFT JOIN profiles p ON p.id = m.sender_id
                WHERE m.id = ? AND m.room_id = ?
                """,
                (clean_reply_id, room_id),
            ).fetchone()
            if target is None:
                raise ValueError("Message being replied to was not found in this chat.")
            reply_sender = target["sender_name"] or target["sender_username"] or "Unknown"
            reply_type = target["message_type"] or "text"
            raw_snippet = (target["content"] or "").strip()
            if not raw_snippet:
                raw_snippet = "Voice message" if reply_type == "voice" else "Photo" if reply_type == "image" else ""
            reply_content = raw_snippet[:140]

        msg = _insert_chat_message_row(
            conn,
            room_id=room_id,
            sender_id=user_id,
            content=clean,
            message_type=kind,
            media_url=clean_media,
            reply_to_id=clean_reply_id,
            reply_to_sender=reply_sender,
            reply_to_content=reply_content,
            reply_to_type=reply_type,
            is_forwarded=False,
        )
        conn.commit()
    return msg


def edit_chat_message(
    user_id: str,
    room_id: str,
    message_id: str,
    content: str,
    db_path=settings.database_path,
) -> dict[str, Any]:
    """Edit the content/caption of a message sent by user_id inside room_id."""
    if not _is_chat_member(room_id, user_id, db_path):
        raise LookupError("Chat room not found.")
    clean = content.strip()
    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM chat_messages WHERE id = ? AND room_id = ?",
            (message_id, room_id),
        ).fetchone()
        if existing is None:
            raise LookupError("Message not found.")
        if existing["sender_id"] != user_id:
            raise PermissionError("You can only edit your own messages.")
        if (existing["message_type"] or "text") == "text" and not clean:
            raise ValueError("Edited message cannot be empty.")

        edited_now = _utc_now()
        conn.execute(
            """
            UPDATE chat_messages
            SET content = ?, is_edited = 1, edited_at = ?
            WHERE id = ? AND room_id = ?
            """,
            (clean, edited_now, message_id, room_id),
        )
        reply_preview = clean[:140] if clean else (
            "Voice message" if existing["message_type"] == "voice" else "Photo"
        )
        conn.execute(
            """
            UPDATE chat_messages
            SET reply_to_content = ?
            WHERE room_id = ? AND reply_to_id = ?
            """,
            (reply_preview, room_id, message_id),
        )
        conn.commit()
        member_reads = _room_member_reads(conn, room_id)
        updated = _fetch_formatted_message(conn, message_id, member_reads)
    if updated is None:
        raise LookupError("Message not found.")
    return updated


def unsend_chat_message(
    user_id: str,
    room_id: str,
    message_id: str,
    db_path=settings.database_path,
) -> bool:
    """Unsend (permanently remove for all members) a message sent by user_id inside room_id."""
    if not _is_chat_member(room_id, user_id, db_path):
        raise LookupError("Chat room not found.")
    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM chat_messages WHERE id = ? AND room_id = ?",
            (message_id, room_id),
        ).fetchone()
        if existing is None:
            raise LookupError("Message not found.")
        if existing["sender_id"] != user_id:
            raise PermissionError("You can only unsend your own messages.")
        conn.execute(
            "DELETE FROM chat_messages WHERE id = ? AND room_id = ?",
            (message_id, room_id),
        )
        conn.execute(
            """
            UPDATE chat_messages
            SET reply_to_content = 'Original message unsent'
            WHERE room_id = ? AND reply_to_id = ?
            """,
            (room_id, message_id),
        )
        latest = conn.execute(
            "SELECT created_at FROM chat_messages WHERE room_id = ? ORDER BY created_at DESC LIMIT 1",
            (room_id,),
        ).fetchone()
        fallback_ts = latest["created_at"] if latest else _utc_now()
        conn.execute(
            "UPDATE chat_rooms SET updated_at = ? WHERE id = ?",
            (fallback_ts, room_id),
        )
        conn.commit()
    return True


def forward_chat_message(
    user_id: str,
    message_id: str,
    *,
    target_room_ids: Optional[list[str]] = None,
    target_friend_ids: Optional[list[str]] = None,
    db_path=settings.database_path,
) -> list[dict[str, Any]]:
    """Forward an existing text, voice, or image message to one or more chats/friends."""
    room_targets: list[str] = []
    seen_rooms: set[str] = set()
    for rid in target_room_ids or []:
        clean_rid = str(rid or "").strip()
        if clean_rid and clean_rid not in seen_rooms:
            seen_rooms.add(clean_rid)
            room_targets.append(clean_rid)

    for fid in target_friend_ids or []:
        clean_fid = str(fid or "").strip()
        if not clean_fid or clean_fid == user_id:
            continue
        dm_room = get_or_create_direct_chat(user_id, clean_fid, db_path)
        if dm_room["id"] not in seen_rooms:
            seen_rooms.add(dm_room["id"])
            room_targets.append(dm_room["id"])

    if not room_targets:
        raise ValueError("Select at least one chat or friend to forward this message to.")

    with get_conn(db_path) as conn:
        src = conn.execute(
            "SELECT * FROM chat_messages WHERE id = ?", (message_id,)
        ).fetchone()
        if src is None:
            raise LookupError("Source message not found.")
        src_member = conn.execute(
            "SELECT 1 FROM chat_members WHERE room_id = ? AND user_id = ?",
            (src["room_id"], user_id),
        ).fetchone()
        if src_member is None:
            raise PermissionError("You do not have access to the source chat.")

        created_msgs: list[dict[str, Any]] = []
        for dest_room_id in room_targets:
            dest_member = conn.execute(
                "SELECT 1 FROM chat_members WHERE room_id = ? AND user_id = ?",
                (dest_room_id, user_id),
            ).fetchone()
            if dest_member is None:
                raise PermissionError("You can only forward to chats you belong to.")
            msg = _insert_chat_message_row(
                conn,
                room_id=dest_room_id,
                sender_id=user_id,
                content=src["content"],
                message_type=src["message_type"] or "text",
                media_url=src["media_url"] or "",
                is_forwarded=True,
            )
            if msg is not None:
                created_msgs.append(msg)
        conn.commit()
    return created_msgs


def clear_chat_messages(
    user_id: str,
    room_id: str,
    db_path=settings.database_path,
) -> int:
    """Clear all messages in a direct or group conversation while keeping the room."""
    if not _is_chat_member(room_id, user_id, db_path):
        raise LookupError("Chat room not found.")
    now = _utc_now()
    with get_conn(db_path) as conn:
        deleted = conn.execute("DELETE FROM chat_messages WHERE room_id = ?", (room_id,))
        conn.execute("UPDATE chat_rooms SET updated_at = ? WHERE id = ?", (now, room_id))
        conn.commit()
    return int(deleted.rowcount)


def delete_chat_room(
    user_id: str,
    room_id: str,
    db_path=settings.database_path,
) -> bool:
    """Allow any chat participant to delete an entire direct or group conversation."""
    if not _is_chat_member(room_id, user_id, db_path):
        raise LookupError("Chat room not found.")
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM chat_messages WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM chat_members WHERE room_id = ?", (room_id,))
        deleted = conn.execute("DELETE FROM chat_rooms WHERE id = ?", (room_id,))
        conn.commit()
    return deleted.rowcount > 0


# ---------------------------------------------------------------------------
# Secret Developer / Mentor Admin Portal Helpers
# ---------------------------------------------------------------------------

def verify_admin_password(password: str, db_path=settings.database_path) -> bool:
    """Verify the secret admin portal password against stored PBKDF2 hash."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT value FROM meta WHERE key = 'admin_password_hash'"
        ).fetchone()
    if row is None:
        return hmac.compare_digest(password, DEFAULT_ADMIN_PASSWORD)
    return _verify_secret(password, row["value"])


def change_admin_password(
    current_password: str,
    new_password: str,
    db_path=settings.database_path,
) -> bool:
    """Verify current admin password and update to a new hashed admin password."""
    clean_new = new_password.strip()
    if len(clean_new) < 4:
        raise ValueError("New admin password must be at least 4 characters.")
    if not verify_admin_password(current_password, db_path):
        return False
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO meta (key, value) VALUES ('admin_password_hash', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (_hash_secret(clean_new),),
        )
        conn.commit()
    return True


def create_admin_session(ttl_hours: int = 12, db_path=settings.database_path) -> str:
    """Create a privileged admin session token."""
    token = secrets.token_urlsafe(32)
    now_dt = datetime.now(timezone.utc)
    expires_dt = now_dt + timedelta(hours=ttl_hours)
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO admin_sessions (token, created_at, expires_at) VALUES (?, ?, ?)",
            (token, now_dt.isoformat(), expires_dt.isoformat()),
        )
        conn.commit()
    return token


def is_valid_admin_session(token: str, db_path=settings.database_path) -> bool:
    """Return True if an admin session token exists and is unexpired."""
    clean = (token or "").strip()
    if not clean:
        return False
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT expires_at FROM admin_sessions WHERE token = ?",
            (clean,),
        ).fetchone()
        if not row:
            return False
        try:
            if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
                conn.execute("DELETE FROM admin_sessions WHERE token = ?", (clean,))
                conn.commit()
                return False
        except ValueError:
            return False
    return True


def delete_admin_session(token: str, db_path=settings.database_path) -> None:
    """Revoke an admin session token."""
    clean = (token or "").strip()
    if not clean:
        return
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM admin_sessions WHERE token = ?", (clean,))
        conn.commit()


def admin_list_users_overview(db_path=settings.database_path) -> dict[str, Any]:
    """Return system metrics, every registered account, and guest projects for Admin Portal."""
    with get_conn(db_path) as conn:
        profile_rows = conn.execute(
            "SELECT * FROM profiles ORDER BY created_at DESC"
        ).fetchall()
        proj_counts = {
            r["owner_id"]: r["cnt"]
            for r in conn.execute(
                "SELECT owner_id, COUNT(*) AS cnt FROM projects WHERE owner_id IS NOT NULL GROUP BY owner_id"
            ).fetchall()
        }
        friend_rows = conn.execute(
            "SELECT requester_id, addressee_id FROM friendships WHERE status = 'accepted'"
        ).fetchall()
        chat_counts = {
            r["user_id"]: r["cnt"]
            for r in conn.execute(
                "SELECT user_id, COUNT(*) AS cnt FROM chat_members GROUP BY user_id"
            ).fetchall()
        }
        total_projects = conn.execute("SELECT COUNT(*) AS cnt FROM projects").fetchone()["cnt"]
        total_rooms = conn.execute("SELECT COUNT(*) AS cnt FROM chat_rooms").fetchone()["cnt"]
        total_messages = conn.execute("SELECT COUNT(*) AS cnt FROM chat_messages").fetchone()["cnt"]

    friend_count_map: dict[str, int] = {}
    for fr in friend_rows:
        friend_count_map[fr["requester_id"]] = friend_count_map.get(fr["requester_id"], 0) + 1
        friend_count_map[fr["addressee_id"]] = friend_count_map.get(fr["addressee_id"], 0) + 1

    users: list[dict[str, Any]] = []
    for r in profile_rows:
        raw_user = _row_to_dict(r)
        p = _sanitize_profile(raw_user)
        assert p is not None
        uid = p["id"]
        users.append(
            {
                **p,
                "passkey": raw_user.get("admin_passkey", ""),
                "project_count": int(proj_counts.get(uid, 0)),
                "friend_count": int(friend_count_map.get(uid, 0)),
                "chat_count": int(chat_counts.get(uid, 0)),
            }
        )

    return {
        "stats": {
            "total_users": len(users),
            "total_projects": int(total_projects),
            "total_chat_rooms": int(total_rooms),
            "total_messages": int(total_messages),
        },
        "users": users,
        "guest_projects": list_projects(owner_id=None, db_path=db_path),
    }


def admin_get_user_full_data(user_id: str, db_path=settings.database_path) -> Optional[dict[str, Any]]:
    """Inspect a user's profile, all projects, cloud draft, friends, and chat rooms as admin."""
    raw = _get_raw_profile(user_id, db_path)
    profile = _sanitize_profile(raw)
    if profile is None or raw is None:
        return None
    admin_profile = {**profile, "passkey": raw.get("admin_passkey", "")}
    projects = list_projects(owner_id=user_id, db_path=db_path)
    # Mark every project editable for admin inspection.
    admin_projects = [{**p, "is_owner": True, "access_mode": "edit"} for p in projects]
    workspace = get_user_workspace_state(user_id, db_path)
    friends_state = list_friend_state(user_id, db_path)
    chats = list_chat_rooms(user_id, db_path)
    return {
        "profile": admin_profile,
        "projects": admin_projects,
        "workspace": workspace,
        "friends_state": friends_state,
        "chats": chats,
    }


def admin_get_chat_messages(room_id: str, db_path=settings.database_path) -> Optional[dict[str, Any]]:
    """Read any chat room and its messages for administrative oversight."""
    with get_conn(db_path) as conn:
        room_row = conn.execute("SELECT * FROM chat_rooms WHERE id = ?", (room_id,)).fetchone()
        if room_row is None:
            return None
        room = _build_chat_room_summary(conn, room_row, "")
        rows = conn.execute(
            """
            SELECT m.*, p.name AS sender_name, p.username AS sender_username,
                   p.avatar_color AS sender_color
            FROM chat_messages m
            LEFT JOIN profiles p ON p.id = m.sender_id
            WHERE m.room_id = ?
            ORDER BY m.created_at ASC
            """,
            (room_id,),
        ).fetchall()
    messages = [_format_chat_message(r) for r in rows]
    return {"room": room, "messages": messages}
