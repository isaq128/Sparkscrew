"""SQLite database initialization, schema, settings, and realistic Bangalore seed data."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import ADMIN_EMAIL, ADMIN_PASSWORD, DB_PATH, DEFAULT_STUDENT_CAP, SEED_DEMO_DATA
from app.security import FieldCipher, hash_password
from app.turso import TursoConnection


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL CHECK (role IN ('student', 'employer', 'admin')),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    phone_enc TEXT,
    area TEXT NOT NULL DEFAULT '',
    business_name TEXT NOT NULL DEFAULT '',
    college TEXT NOT NULL DEFAULT '',
    skills_json TEXT NOT NULL DEFAULT '[]',
    desired_hours TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    availability TEXT NOT NULL DEFAULT '',
    id_type TEXT NOT NULL DEFAULT '',
    id_masked TEXT NOT NULL DEFAULT '',
    id_blind_hash TEXT NOT NULL DEFAULT '',
    id_photo_enc BLOB,
    id_photo_purged_at TEXT,
    id_consent_at TEXT,
    id_status TEXT NOT NULL DEFAULT 'none'
        CHECK (id_status IN ('none', 'submitted', 'verified', 'purged')),
    id_verified_at TEXT,
    id_verified_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    fee_status TEXT NOT NULL DEFAULT 'none',
    first_earning_inr INTEGER NOT NULL DEFAULT 0,
    fee_due_inr INTEGER NOT NULL DEFAULT 0,
    fee_utr TEXT NOT NULL DEFAULT '',
    fee_paid_at TEXT,
    fee_job_app_id INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    store_name TEXT NOT NULL,
    title TEXT NOT NULL,
    area TEXT NOT NULL,
    address_hint TEXT NOT NULL DEFAULT '',
    job_type TEXT NOT NULL CHECK (job_type IN ('part_time', 'full_time')),
    shift_start TEXT NOT NULL,
    shift_end TEXT NOT NULL,
    shift_days TEXT NOT NULL DEFAULT 'Mon–Sat',
    pay_type TEXT NOT NULL CHECK (pay_type IN ('hourly', 'weekly', 'monthly', 'student_decides')),
    pay_amount INTEGER,
    slots INTEGER NOT NULL DEFAULT 1 CHECK (slots >= 1 AND slots <= 50),
    requirements TEXT NOT NULL DEFAULT '',
    skills_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'paused', 'closed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    proposed_pay_amount INTEGER,
    proposed_pay_unit TEXT CHECK (proposed_pay_unit IS NULL OR proposed_pay_unit IN ('hourly', 'weekly', 'monthly')),
    note TEXT NOT NULL DEFAULT '',
    employer_message TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'applied'
        CHECK (status IN ('applied', 'shortlisted', 'interview', 'verified', 'hired', 'declined', 'withdrawn')),
    id_verified_at TEXT,
    payment_done_at TEXT,
    paid_amount_inr INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(job_id, student_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    link TEXT NOT NULL DEFAULT '',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS waitlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone_enc TEXT,
    area TEXT NOT NULL DEFAULT '',
    college TEXT NOT NULL DEFAULT '',
    desired_hours TEXT NOT NULL DEFAULT '',
    fee_acknowledged INTEGER NOT NULL DEFAULT 0,
    payment_status TEXT NOT NULL DEFAULT 'pending_rollout'
        CHECK (payment_status IN ('pending_rollout', 'invited', 'paid', 'admitted')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    target_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    target_application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_area ON jobs(status, area);
CREATE INDEX IF NOT EXISTS idx_applications_job ON applications(job_id);
CREATE INDEX IF NOT EXISTS idx_applications_student ON applications(student_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user_unread ON notifications(user_id, is_read);
CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_logs(target_user_id, created_at);
"""


def is_turso_configured() -> bool:
    return bool(
        os.environ.get("TURSO_DATABASE_URL", "").strip()
        and os.environ.get("TURSO_AUTH_TOKEN", "").strip()
    )


def connect_db(db_path: Path = DB_PATH):
    """Connects to permanent Turso cloud DB when env vars are set, else local SQLite."""
    turso_url = os.environ.get("TURSO_DATABASE_URL", "").strip()
    turso_token = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
    if turso_url and turso_token:
        # Shared pooled HTTP client; avoid wasted PRAGMA round-trip on every API request.
        return TursoConnection(turso_url, turso_token)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE;" if immediate else "BEGIN;")
    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise


def get_student_cap(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM settings WHERE key = 'student_cap'").fetchone()
    if row:
        return int(row["value"])
    return DEFAULT_STUDENT_CAP


def set_student_cap(conn: sqlite3.Connection, cap: int) -> None:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO settings(key, value, updated_at) VALUES ('student_cap', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (str(cap), now),
    )


def get_student_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'student'").fetchone()
    return int(row["c"])


def _ensure_column(conn, table: str, column: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _migrate_schema(conn) -> None:
    _ensure_column(conn, "users", "fee_status", "TEXT NOT NULL DEFAULT 'none'")
    _ensure_column(conn, "users", "first_earning_inr", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "users", "fee_due_inr", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "users", "fee_utr", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "users", "fee_paid_at", "TEXT")
    _ensure_column(conn, "users", "fee_job_app_id", "INTEGER")
    _ensure_column(conn, "applications", "payment_done_at", "TEXT")
    _ensure_column(conn, "applications", "paid_amount_inr", "INTEGER")


def init_db(cipher: FieldCipher, db_path: Path = DB_PATH, seed_demo: bool = SEED_DEMO_DATA) -> None:
    conn = connect_db(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _migrate_schema(conn)
        now = utc_now()

        conn.execute(
            """
            INSERT OR IGNORE INTO settings(key, value, updated_at)
            VALUES ('student_cap', ?, ?)
            """,
            (str(DEFAULT_STUDENT_CAP), now),
        )

        # Ensure founder/admin account exists
        admin_exists = conn.execute(
            "SELECT id FROM users WHERE email = ?", (ADMIN_EMAIL,)
        ).fetchone()
        if not admin_exists:
            conn.execute(
                """
                INSERT INTO users (
                    role, email, password_hash, full_name, area, business_name, created_at, updated_at
                ) VALUES ('admin', ?, ?, 'Sparkscrew Founder', 'Indiranagar', 'Sparkscrew HQ', ?, ?)
                """,
                (ADMIN_EMAIL, hash_password(ADMIN_PASSWORD), now, now),
            )
    finally:
        conn.close()
