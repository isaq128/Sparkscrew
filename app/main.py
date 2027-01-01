"""Sparkcrew — Bangalore Student Part-Time & Full-Time Shifts Platform.

Starlette backend with AES-256-GCM field/photo encryption, scrypt password hashing,
DPDP-safe ID masking, atomic 100-student launch cap, waitlist queue, and audit logging.
"""

from __future__ import annotations

import csv
import hmac
import io
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from app.config import (
    APPLICATION_STATUSES,
    BANGALORE_AREAS,
    COOKIE_NAME,
    CSRF_HEADER,
    DB_PATH,
    FORCE_SECURE_COOKIE,
    ID_TYPES,
    JOB_TYPES,
    MAX_ID_PHOTO_BYTES,
    PAY_TYPES,
    SESSION_TTL_HOURS,
    SKILL_SUGGESTIONS,
    STATIC_DIR,
    SUCCESS_FEE_PERCENT,
    UPI_ID,
    WAITLIST_FEE_INR,
    estimate_distance_km,
    format_distance_label,
)
from app.db import (
    connect_db,
    get_student_cap,
    get_student_count,
    init_db,
    set_student_cap,
    transaction,
    utc_now,
)
from app.security import (
    FieldCipher,
    RateLimiter,
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_token,
    load_or_create_master_key,
    mask_and_validate_id,
    normalize_phone,
    phone_digits_only,
    sanitize_id_image,
    verify_password,
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

cipher = FieldCipher(load_or_create_master_key())
rate_limiter = RateLimiter()


def init_app_state(db_path: Path = DB_PATH, seed_demo: bool | None = None) -> None:
    if seed_demo is None:
        init_db(cipher, db_path=db_path)
    else:
        init_db(cipher, db_path=db_path, seed_demo=seed_demo)


# ---------------------------------------------------------------------------
# Security Headers Middleware
# ---------------------------------------------------------------------------

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "script-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store, private")
            response.headers.setdefault("Pragma", "no-cache")
        return response


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _db(request: Request) -> sqlite3.Connection:
    return connect_db(request.app.state.db_path)


def _json_error(message: str, status: int = 400, code: str | None = None, extra: dict | None = None):
    payload: dict[str, Any] = {"error": message}
    if code:
        payload["code"] = code
    if extra:
        payload.update(extra)
    return JSONResponse(payload, status_code=status)


def _check_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return True
    parsed = urlparse(origin)
    req_host = request.headers.get("host", "")
    return parsed.netloc.lower() == req_host.lower()


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x).strip()[:40] for x in data if str(x).strip()][:20]
    except Exception:
        pass
    return []


def _parse_skills(val: Any) -> list[str]:
    if isinstance(val, list):
        items = [str(x).strip() for x in val]
    elif isinstance(val, str):
        items = [x.strip() for x in val.split(",")]
    else:
        items = []
    seen = set()
    cleaned = []
    for item in items:
        if not item:
            continue
        item = item[:40]
        k = item.lower()
        if k not in seen:
            seen.add(k)
            cleaned.append(item)
        if len(cleaned) >= 16:
            break
    return cleaned


def _format_time_12h(hhmm: str) -> str:
    try:
        h, m = map(int, hhmm.split(":"))
        suffix = "AM" if h < 12 else "PM"
        h12 = h % 12 or 12
        return f"{h12}:{m:02d} {suffix}"
    except Exception:
        return hhmm


def _shift_window(hhmm: str) -> str:
    try:
        h = int(hhmm.split(":")[0])
        if 5 <= h < 12:
            return "morning"
        if 12 <= h < 16:
            return "afternoon"
        return "evening"
    except Exception:
        return "evening"


def _decrypt_user_phone(row: sqlite3.Row) -> str:
    if not row["phone_enc"]:
        return ""
    try:
        return cipher.decrypt_text(row["phone_enc"], f"user:{row['id']}:phone")
    except Exception:
        return ""


def _decrypt_user_id_masked(row: sqlite3.Row) -> str:
    if not row["id_masked"]:
        return ""
    try:
        return cipher.decrypt_text(row["id_masked"], f"user:{row['id']}:id_masked")
    except Exception:
        return ""


def _serialize_self_user(
    conn: sqlite3.Connection, row: sqlite3.Row, unread_override: int | None = None
) -> dict[str, Any]:
    if unread_override is not None:
        unread = unread_override
    else:
        unread = conn.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
            (row["id"],),
        ).fetchone()["c"]
    phone = _decrypt_user_phone(row)
    return {
        "id": row["id"],
        "role": row["role"],
        "email": row["email"],
        "full_name": row["full_name"],
        "phone": phone,
        "area": row["area"],
        "business_name": row["business_name"],
        "college": row["college"],
        "skills": _safe_json_list(row["skills_json"]),
        "desired_hours": row["desired_hours"],
        "bio": row["bio"],
        "availability": row["availability"],
        "id_type": row["id_type"],
        "id_type_label": ID_TYPES.get(row["id_type"], ""),
        "id_masked": _decrypt_user_id_masked(row),
        "id_status": row["id_status"],
        "id_has_photo": row["id_photo_enc"] is not None,
        "id_photo_purged_at": row["id_photo_purged_at"],
        "id_consent_at": row["id_consent_at"],
        "id_verified_at": row["id_verified_at"],
        "fee_status": row["fee_status"] if "fee_status" in row.keys() else "none",
        "first_earning_inr": int(row["first_earning_inr"] or 0) if "first_earning_inr" in row.keys() else 0,
        "fee_due_inr": int(row["fee_due_inr"] or 0) if "fee_due_inr" in row.keys() else 0,
        "fee_utr": row["fee_utr"] if "fee_utr" in row.keys() else "",
        "fee_paid_at": row["fee_paid_at"] if "fee_paid_at" in row.keys() else None,
        "jobs_locked": (row["fee_status"] in {"due", "submitted"}) if "fee_status" in row.keys() else False,
        "unread_notifications": int(unread),
        "created_at": row["created_at"],
    }


def _get_session(request: Request, conn: sqlite3.Connection) -> tuple[sqlite3.Row | None, str]:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None, ""
    th = hash_token(token)
    row = conn.execute(
        """
        SELECT s.csrf_token, s.expires_at, u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ?
        """,
        (th,),
    ).fetchone()
    if not row:
        return None, ""
    try:
        exp = datetime.fromisoformat(row["expires_at"])
        if exp < datetime.now(timezone.utc):
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
            return None, ""
    except Exception:
        return None, ""
    return row, row["csrf_token"]


def _require_auth(
    request: Request,
    conn: sqlite3.Connection,
    roles: set[str] | None = None,
    check_csrf: bool = False,
):
    if check_csrf and not _check_origin(request):
        return None, _json_error("Cross-origin request blocked.", 403, "BAD_ORIGIN")
    user, csrf = _get_session(request, conn)
    if not user:
        return None, _json_error("Please sign in to continue.", 401, "UNAUTHENTICATED")
    if check_csrf:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, csrf):
            return None, _json_error("Invalid security token. Please refresh the page.", 403, "BAD_CSRF")
    if roles and user["role"] not in roles:
        return None, _json_error("You do not have permission for this action.", 403, "FORBIDDEN")
    return user, None


def _create_session_cookie(conn: sqlite3.Connection, user_id: int, response: JSONResponse) -> str:
    raw = generate_session_token()
    csrf = generate_csrf_token()
    now = utc_now()
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)).replace(
        microsecond=0
    ).isoformat()
    conn.execute(
        """
        INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (hash_token(raw), user_id, csrf, expires, now),
    )
    response.set_cookie(
        key=COOKIE_NAME,
        value=raw,
        max_age=SESSION_TTL_HOURS * 3600,
        httponly=True,
        samesite="lax",
        secure=FORCE_SECURE_COOKIE,
        path="/",
    )
    return csrf


def _add_notification(
    conn: sqlite3.Connection, user_id: int, kind: str, title: str, body: str, link: str = ""
) -> None:
    conn.execute(
        """
        INSERT INTO notifications (user_id, kind, title, body, link, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, kind, title[:160], body[:500], link[:120], utc_now()),
    )


def _log_audit(
    conn: sqlite3.Connection,
    actor_user_id: int | None,
    actor_role: str,
    action: str,
    target_user_id: int | None = None,
    target_application_id: int | None = None,
    details: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (
            actor_user_id, actor_role, action, target_user_id,
            target_application_id, details, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (actor_user_id, actor_role, action, target_user_id, target_application_id, details[:300], utc_now()),
    )


def _serialize_job(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "employer_id": row["employer_id"],
        "store_name": row["store_name"],
        "title": row["title"],
        "area": row["area"],
        "address_hint": row["address_hint"],
        "job_type": row["job_type"],
        "job_type_label": JOB_TYPES.get(row["job_type"], row["job_type"]),
        "shift_start": row["shift_start"],
        "shift_end": row["shift_end"],
        "shift_label": f"{_format_time_12h(row['shift_start'])} – {_format_time_12h(row['shift_end'])}",
        "shift_window": _shift_window(row["shift_start"]),
        "shift_days": row["shift_days"],
        "pay_type": row["pay_type"],
        "pay_type_label": PAY_TYPES.get(row["pay_type"], row["pay_type"]),
        "pay_amount": row["pay_amount"],
        "slots": row["slots"],
        "requirements": row["requirements"],
        "skills": _safe_json_list(row["skills_json"]),
        "description": row["description"],
        "status": row["status"],
        "applicant_count": int(row["applicant_count"]) if "applicant_count" in row.keys() else 0,
        "created_at": row["created_at"],
    }


def _csv_safe(value: Any) -> str:
    s = str(value or "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


# ---------------------------------------------------------------------------
# Public & Meta Endpoints
# ---------------------------------------------------------------------------

async def api_health(request: Request):
    from app.db import is_turso_configured
    return JSONResponse(
        {
            "status": "ok",
            "service": "sparkcrew",
            "database": "turso-persistent" if is_turso_configured() else "sqlite-local",
            "encryption": "AES-256-GCM",
            "password_kdf": "scrypt",
            "timestamp": utc_now(),
        }
    )


async def api_meta(request: Request):
    return JSONResponse(
        {
            "brand": "Sparkcrew",
            "city": "Bengaluru, Karnataka",
            "areas": BANGALORE_AREAS,
            "skills": SKILL_SUGGESTIONS,
            "id_types": [{"id": k, "label": v} for k, v in ID_TYPES.items()],
            "pay_types": [{"id": k, "label": v} for k, v in PAY_TYPES.items()],
            "job_types": [{"id": k, "label": v} for k, v in JOB_TYPES.items()],
            "application_statuses": APPLICATION_STATUSES,
            "waitlist_fee_inr": WAITLIST_FEE_INR,
            "success_fee_percent": SUCCESS_FEE_PERCENT,
            "upi_id": UPI_ID,
            "max_id_photo_mb": MAX_ID_PHOTO_BYTES // (1024 * 1024),
        }
    )


async def api_stats(request: Request):
    conn = _db(request)
    try:
        token = request.cookies.get(COOKIE_NAME)
        if hasattr(conn, "execute_batch"):
            stmts = [
                ("SELECT value FROM settings WHERE key = 'student_cap'", ()),
                ("SELECT COUNT(*) AS c FROM users WHERE role = 'student'", ()),
                ("SELECT COUNT(*) AS c FROM waitlist", ()),
                ("SELECT COUNT(*) AS c FROM users WHERE role = 'employer'", ()),
                ("SELECT COUNT(*) AS c FROM jobs WHERE status = 'open'", ()),
            ]
            if token:
                stmts.append(
                    (
                        "SELECT 1 AS ok FROM sessions WHERE token_hash = ? AND expires_at > ? LIMIT 1",
                        (hash_token(token), utc_now()),
                    )
                )
            cursors = conn.execute_batch(stmts, close_after=True)
            cap_row = cursors[0].fetchone()
            cap = int(cap_row["value"]) if cap_row else DEFAULT_STUDENT_CAP
            student_count = int(cursors[1].fetchone()["c"])
            waitlist_count = int(cursors[2].fetchone()["c"])
            employer_count = int(cursors[3].fetchone()["c"])
            open_jobs = int(cursors[4].fetchone()["c"]) if (token and cursors[5].fetchone()) else None
        else:
            cap = get_student_cap(conn)
            student_count = get_student_count(conn)
            waitlist_count = int(conn.execute("SELECT COUNT(*) AS c FROM waitlist").fetchone()["c"])
            employer_count = int(
                conn.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'employer'").fetchone()["c"]
            )
            user, _ = _get_session(request, conn)
            open_jobs = (
                int(conn.execute("SELECT COUNT(*) AS c FROM jobs WHERE status = 'open'").fetchone()["c"])
                if user
                else None
            )
        return JSONResponse(
            {
                "student_count": student_count,
                "student_cap": cap,
                "spots_left": max(0, cap - student_count),
                "cap_reached": student_count >= cap,
                "waitlist_open": student_count >= cap,
                "waitlist_count": waitlist_count,
                "open_jobs_count": open_jobs,
                "employer_count": employer_count,
                "waitlist_fee_inr": WAITLIST_FEE_INR,
                "success_fee_percent": SUCCESS_FEE_PERCENT,
            }
        )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------

async def api_register(request: Request):
    if not _check_origin(request):
        return _json_error("Cross-origin request blocked.", 403, "BAD_ORIGIN")
    if not rate_limiter.allow(f"register:{_client_ip(request)}", 12, 300):
        return _json_error("Too many signup attempts. Please wait a few minutes.", 429, "RATE_LIMITED")

    try:
        body = await request.json()
    except Exception:
        return _json_error("Invalid JSON payload.")

    role = str(body.get("role", "student")).strip().lower()
    if role not in {"student", "employer"}:
        return _json_error("Account role must be student or employer.")

    full_name = str(body.get("full_name", "")).strip()[:80]
    email = str(body.get("email", "")).strip().lower()[:120]
    password = str(body.get("password", ""))
    area = str(body.get("area", "")).strip()[:60]
    business_name = str(body.get("business_name", "")).strip()[:100]
    college = str(body.get("college", "")).strip()[:100]
    desired_hours = str(body.get("desired_hours", "")).strip()[:80]
    skills = _parse_skills(body.get("skills"))
    raw_phone = str(body.get("phone", "")).strip()

    if len(full_name) < 2:
        return _json_error("Please enter your full name.")
    if not EMAIL_RE.match(email):
        return _json_error("Please enter a valid email address.")
    if len(password) < 8 or len(password) > 128:
        return _json_error("Password must be between 8 and 128 characters.")
    if not area:
        return _json_error("Please select your Bangalore area.")
    if role == "employer" and len(business_name) < 2:
        return _json_error("Please enter your store or business name.")

    phone_norm = ""
    if raw_phone:
        try:
            phone_norm = normalize_phone(raw_phone)
        except ValueError as exc:
            return _json_error(str(exc))

    pw_hash = hash_password(password)
    now = utc_now()

    conn = _db(request)
    try:
        with transaction(conn, immediate=True):
            # Atomic check for the 100-student launch cap
            if role == "student":
                cap = get_student_cap(conn)
                current = get_student_count(conn)
                if current >= cap:
                    return _json_error(
                        f"All {cap} founding student spots are filled! Join the priority waitlist to get early access when we roll out.",
                        status=409,
                        code="CAP_REACHED",
                        extra={"student_count": current, "student_cap": cap},
                    )

            existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                return _json_error("An account with this email already exists.", 409, "EMAIL_EXISTS")

            cur = conn.execute(
                """
                INSERT INTO users (
                    role, email, password_hash, full_name, area, business_name,
                    college, skills_json, desired_hours, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    role,
                    email,
                    pw_hash,
                    full_name,
                    area,
                    business_name if role == "employer" else "",
                    college if role == "student" else "",
                    json.dumps(skills) if role == "student" else "[]",
                    desired_hours if role == "student" else "",
                    now,
                    now,
                ),
            )
            uid = cur.lastrowid

            if phone_norm:
                conn.execute(
                    "UPDATE users SET phone_enc = ? WHERE id = ?",
                    (cipher.encrypt_text(phone_norm, f"user:{uid}:phone"), uid),
                )

            if role == "student":
                spot = get_student_count(conn)
                cap = get_student_cap(conn)
                _add_notification(
                    conn,
                    uid,
                    "welcome",
                    f"Welcome to Sparkcrew! (Spot #{spot} of {cap})",
                    "Complete your optional working hours, skills, and encrypted ID verification to apply faster.",
                    "/student",
                )
            else:
                _add_notification(
                    conn,
                    uid,
                    "welcome",
                    "Welcome to Sparkcrew for Stores!",
                    "Post your first Bangalore shift (7–11 PM, weekends, or full-time) and receive instant applicant alerts.",
                    "/employer",
                )

            _log_audit(conn, uid, role, "register", target_user_id=uid, details=f"Area: {area}")
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            resp = JSONResponse({"user": _serialize_self_user(conn, user_row)}, status_code=201)
            csrf = _create_session_cookie(conn, uid, resp)
            resp_body = json.loads(resp.body.decode("utf-8"))
            resp_body["csrf_token"] = csrf
            final = JSONResponse(resp_body, status_code=201)
            for k, v in resp.raw_headers:
                if k.lower() == b"set-cookie":
                    final.raw_headers.append((k, v))
            return final
    finally:
        conn.close()


async def api_login(request: Request):
    if not _check_origin(request):
        return _json_error("Cross-origin request blocked.", 403, "BAD_ORIGIN")
    if not rate_limiter.allow(f"login:{_client_ip(request)}", 20, 300):
        return _json_error("Too many login attempts. Please wait a few minutes.", 429, "RATE_LIMITED")

    try:
        body = await request.json()
    except Exception:
        return _json_error("Invalid JSON payload.")

    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    if not email or not password:
        return _json_error("Please enter both email and password.")

    conn = _db(request)
    try:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return _json_error("Invalid email or password.", 401, "INVALID_CREDENTIALS")

        raw_tok = generate_session_token()
        csrf = generate_csrf_token()
        now = utc_now()
        expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)).replace(
            microsecond=0
        ).isoformat()
        tok_hash = hash_token(raw_tok)

        # Single round-trip session create + audit log + unread count on Turso!
        if hasattr(conn, "execute_batch"):
            cursors = conn.execute_batch(
                [
                    (
                        "INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                        (tok_hash, row["id"], csrf, expires, now),
                    ),
                    (
                        "INSERT INTO audit_logs (actor_user_id, actor_role, action, target_user_id, target_application_id, details, created_at) VALUES (?, ?, 'login', ?, NULL, '', ?)",
                        (row["id"], row["role"], row["id"], now),
                    ),
                    (
                        "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
                        (row["id"],),
                    ),
                ],
                close_after=True,
            )
            unread = int(cursors[2].fetchone()["c"])
        else:
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (tok_hash, row["id"], csrf, expires, now),
            )
            _log_audit(conn, row["id"], row["role"], "login", target_user_id=row["id"])
            unread = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
                    (row["id"],),
                ).fetchone()["c"]
            )

        user_payload = _serialize_self_user(conn, row, unread_override=unread)

        final = JSONResponse({"user": user_payload, "csrf_token": csrf}, status_code=200)
        final.set_cookie(
            key=COOKIE_NAME,
            value=raw_tok,
            max_age=SESSION_TTL_HOURS * 3600,
            httponly=True,
            samesite="lax",
            secure=FORCE_SECURE_COOKIE,
            path="/",
        )
        return final
    finally:
        conn.close()


async def api_logout(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    conn = _db(request)
    try:
        if token:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
    finally:
        conn.close()
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


async def api_me(request: Request):
    conn = _db(request)
    try:
        user, csrf = _get_session(request, conn)
        if not user:
            return JSONResponse({"user": None, "csrf_token": None})
        return JSONResponse({"user": _serialize_self_user(conn, user), "csrf_token": csrf})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Profile & Encrypted ID Verification Vault
# ---------------------------------------------------------------------------

async def api_update_profile(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, check_csrf=True)
        if err:
            return err

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        full_name = str(body.get("full_name", user["full_name"])).strip()[:80]
        area = str(body.get("area", user["area"])).strip()[:60]
        business_name = str(body.get("business_name", user["business_name"])).strip()[:100]
        college = str(body.get("college", user["college"])).strip()[:100]
        desired_hours = str(body.get("desired_hours", user["desired_hours"])).strip()[:80]
        bio = str(body.get("bio", user["bio"])).strip()[:400]
        availability = str(body.get("availability", user["availability"])).strip()[:120]
        skills = _parse_skills(body.get("skills", _safe_json_list(user["skills_json"])))

        if len(full_name) < 2:
            return _json_error("Name must be at least 2 characters.")

        phone_enc = user["phone_enc"]
        if "phone" in body:
            raw_phone = str(body.get("phone") or "").strip()
            if raw_phone:
                try:
                    norm = normalize_phone(raw_phone)
                except ValueError as exc:
                    return _json_error(str(exc))
                phone_enc = cipher.encrypt_text(norm, f"user:{user['id']}:phone")
            else:
                phone_enc = None

        conn.execute(
            """
            UPDATE users
            SET full_name = ?, area = ?, phone_enc = ?, business_name = ?,
                college = ?, skills_json = ?, desired_hours = ?, bio = ?,
                availability = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                full_name,
                area,
                phone_enc,
                business_name if user["role"] == "employer" else user["business_name"],
                college if user["role"] == "student" else user["college"],
                json.dumps(skills) if user["role"] == "student" else user["skills_json"],
                desired_hours if user["role"] == "student" else user["desired_hours"],
                bio,
                availability,
                utc_now(),
                user["id"],
            ),
        )
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        return JSONResponse({"user": _serialize_self_user(conn, updated)})
    finally:
        conn.close()


async def api_submit_verification(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"}, check_csrf=True)
        if err:
            return err

        form = await request.form()
        id_type = str(form.get("id_type", "masked_aadhaar")).strip()
        raw_id = str(form.get("id_number", "")).strip()
        consent = str(form.get("consent", "")).lower() in {"1", "true", "on", "yes"}
        photo_file = form.get("id_photo")

        if id_type not in ID_TYPES:
            return _json_error("Please choose a valid ID type.")
        if not consent:
            return _json_error(
                "Please confirm your consent so we can store your masked/encrypted verification reference safely."
            )

        try:
            masked_display, hash_input, was_auto_masked = mask_and_validate_id(id_type, raw_id)
        except ValueError as exc:
            return _json_error(str(exc))

        blind_hash = cipher.blind_index("id", hash_input)
        # Prevent duplicate full-ID registrations (skip collision check on last-4-only masked Aadhaar)
        if not hash_input.startswith("aadhaar-last4:"):
            dup = conn.execute(
                "SELECT id FROM users WHERE id_blind_hash = ? AND id != ?",
                (blind_hash, user["id"]),
            ).fetchone()
            if dup:
                return _json_error(
                    "This ID reference is already linked to another Sparkcrew student account.",
                    409,
                    "DUPLICATE_ID",
                )

        photo_enc = user["id_photo_enc"]
        photo_purged_at = user["id_photo_purged_at"]
        uploaded_new_photo = False
        if photo_file is not None and hasattr(photo_file, "read"):
            raw_bytes = await photo_file.read()
            if raw_bytes:
                try:
                    clean_jpg = sanitize_id_image(raw_bytes)
                except ValueError as exc:
                    return _json_error(str(exc))
                photo_enc = cipher.encrypt_bytes(clean_jpg, f"user:{user['id']}:id_photo")
                photo_purged_at = None
                uploaded_new_photo = True

        now = utc_now()
        id_masked_enc = cipher.encrypt_text(masked_display, f"user:{user['id']}:id_masked")

        conn.execute(
            """
            UPDATE users
            SET id_type = ?, id_masked = ?, id_blind_hash = ?,
                id_photo_enc = ?, id_photo_purged_at = ?, id_consent_at = ?,
                id_status = 'submitted', id_verified_at = NULL, id_verified_by = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (
                id_type,
                id_masked_enc,
                blind_hash,
                photo_enc,
                photo_purged_at,
                now,
                now,
                user["id"],
            ),
        )
        _log_audit(
            conn,
            user["id"],
            "student",
            "submit_id_verification",
            target_user_id=user["id"],
            details=(
                f"type={id_type}; masked={masked_display}; "
                f"auto_masked={was_auto_masked}; photo={uploaded_new_photo}"
            ),
        )
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        return JSONResponse(
            {
                "user": _serialize_self_user(conn, updated),
                "auto_masked": was_auto_masked,
                "message": (
                    "Saved securely with AES-256-GCM encryption! For your safety under Indian law, "
                    "only the last 4 digits were kept — the first 8 digits were discarded immediately."
                    if was_auto_masked
                    else "Your verification reference has been encrypted with AES-256-GCM and saved safely."
                ),
            }
        )
    finally:
        conn.close()


async def api_delete_verification(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"}, check_csrf=True)
        if err:
            return err
        now = utc_now()
        conn.execute(
            """
            UPDATE users
            SET id_type = '', id_masked = '', id_blind_hash = '',
                id_photo_enc = NULL, id_photo_purged_at = ?,
                id_status = 'purged', id_verified_at = NULL, id_verified_by = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (now, now, user["id"]),
        )
        _log_audit(
            conn,
            user["id"],
            "student",
            "erase_id_data",
            target_user_id=user["id"],
            details="Student exercised DPDP right to erase encrypted ID data.",
        )
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        return JSONResponse(
            {
                "user": _serialize_self_user(conn, updated),
                "message": "Your encrypted ID reference and photo have been permanently erased.",
            }
        )
    finally:
        conn.close()


async def api_own_id_photo(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"})
        if err:
            return err
        if not user["id_photo_enc"]:
            return _json_error("No ID verification photo on file.", 404)
        plaintext = cipher.decrypt_bytes(user["id_photo_enc"], f"user:{user['id']}:id_photo")
        return Response(
            content=plaintext,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store, private", "Content-Disposition": "inline"},
        )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Jobs Endpoints
# ---------------------------------------------------------------------------

async def api_list_jobs(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn)
        if err:
            return _json_error(
                "Please sign up or log in to view available shifts.",
                status=401,
                code="UNAUTHENTICATED",
            )

        params = request.query_params
        q = params.get("q", "").strip().lower()
        area = params.get("area", "").strip()
        job_type = params.get("job_type", "").strip()
        pay_type = params.get("pay_type", "").strip()
        shift_window = params.get("shift_window", "").strip()

        clauses = ["j.status = 'open'"]
        args: list[Any] = []
        if area:
            clauses.append("j.area = ?")
            args.append(area)
        if job_type in JOB_TYPES:
            clauses.append("j.job_type = ?")
            args.append(job_type)
        if pay_type in PAY_TYPES:
            clauses.append("j.pay_type = ?")
            args.append(pay_type)
        if q:
            like = f"%{q}%"
            clauses.append(
                "(LOWER(j.title) LIKE ? OR LOWER(j.store_name) LIKE ? OR "
                "LOWER(j.requirements) LIKE ? OR LOWER(j.description) LIKE ? OR "
                "LOWER(j.skills_json) LIKE ? OR LOWER(j.area) LIKE ?)"
            )
            args.extend([like, like, like, like, like, like])

        where = " AND ".join(clauses)
        rows = conn.execute(
            f"""
            SELECT j.*,
                   (SELECT COUNT(*) FROM applications a WHERE a.job_id = j.id AND a.status != 'withdrawn') AS applicant_count
            FROM jobs j
            WHERE {where}
            ORDER BY j.id DESC
            """,
            args,
        ).fetchall()

        user, _ = _get_session(request, conn)
        applied_ids: set[int] = set()
        if user and user["role"] == "student":
            arows = conn.execute(
                "SELECT job_id FROM applications WHERE student_id = ? AND status != 'withdrawn'",
                (user["id"],),
            ).fetchall()
            applied_ids = {int(r["job_id"]) for r in arows}

        student_area = user["area"] if user["role"] == "student" else ""
        items = []
        for r in rows:
            item = _serialize_job(r)
            if shift_window in {"morning", "afternoon", "evening"} and item["shift_window"] != shift_window:
                continue
            item["has_applied"] = item["id"] in applied_ids
            if student_area:
                km = estimate_distance_km(student_area, item["area"])
                same = student_area.strip().lower() == item["area"].strip().lower()
                item["distance_km"] = km
                item["distance_label"] = format_distance_label(km, same_area=same)
            else:
                item["distance_km"] = None
                item["distance_label"] = ""
            items.append(item)

        # Sort nearest shifts to the top for students (fallback newest first)!
        if student_area and params.get("sort", "nearest") != "newest":
            items.sort(key=lambda j: (j["distance_km"] if j["distance_km"] is not None else 9999.0, -j["id"]))

        return JSONResponse({"jobs": items, "sorted_by": "nearest" if student_area else "newest", "reference_area": student_area})
    finally:
        conn.close()


async def api_create_job(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"}, check_csrf=True)
        if err:
            return err

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        store_name = str(body.get("store_name") or user["business_name"] or "").strip()[:100]
        title = str(body.get("title", "")).strip()[:100]
        area = str(body.get("area") or user["area"] or "").strip()[:60]
        address_hint = str(body.get("address_hint", "")).strip()[:160]
        job_type = str(body.get("job_type", "part_time")).strip()
        shift_start = str(body.get("shift_start", "19:00")).strip()
        shift_end = str(body.get("shift_end", "23:00")).strip()
        shift_days = str(body.get("shift_days", "Mon–Sat")).strip()[:60]
        pay_type = str(body.get("pay_type", "hourly")).strip()
        raw_pay_amount = body.get("pay_amount")
        requirements = str(body.get("requirements", "")).strip()[:500]
        description = str(body.get("description", "")).strip()[:800]
        skills = _parse_skills(body.get("skills"))

        try:
            slots = int(body.get("slots", 1))
        except Exception:
            return _json_error("Slots must be a whole number.")

        if len(store_name) < 2:
            return _json_error("Please enter your store or business name.")
        if len(title) < 3:
            return _json_error("Please enter a clear shift title.")
        if not area:
            return _json_error("Please select the Bangalore area.")
        if job_type not in JOB_TYPES:
            return _json_error("Invalid job type.")
        if not TIME_RE.match(shift_start) or not TIME_RE.match(shift_end):
            return _json_error("Shift timings must use HH:MM (24-hour) format.")
        if pay_type not in PAY_TYPES:
            return _json_error("Invalid pay type.")
        if not (1 <= slots <= 50):
            return _json_error("Open spots must be between 1 and 50.")

        pay_amount = None
        if pay_type != "student_decides":
            try:
                pay_amount = int(raw_pay_amount)
            except Exception:
                return _json_error("Please enter a valid pay amount in ₹ (or select 'Student Decides').")
            if pay_amount < 10 or pay_amount > 500000:
                return _json_error("Pay amount must be between ₹10 and ₹5,00,000.")

        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO jobs (
                employer_id, store_name, title, area, address_hint, job_type,
                shift_start, shift_end, shift_days, pay_type, pay_amount, slots,
                requirements, skills_json, description, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
            """,
            (
                user["id"],
                store_name,
                title,
                area,
                address_hint,
                job_type,
                shift_start,
                shift_end,
                shift_days,
                pay_type,
                pay_amount,
                slots,
                requirements,
                json.dumps(skills),
                description,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT j.*, 0 AS applicant_count FROM jobs j WHERE j.id = ?",
            (cur.lastrowid,),
        ).fetchone()

        # Notify store owner confirmation + notify all students about the new shift!
        pay_summary = (
            "Student decides pay"
            if pay_type == "student_decides"
            else f"₹{pay_amount:,} ({pay_type})"
        )
        shift_label = f"{_format_time_12h(shift_start)} – {_format_time_12h(shift_end)}"
        jtype_label = JOB_TYPES.get(job_type, job_type)
        with transaction(conn):
            _add_notification(
                conn,
                user["id"],
                "job_posted",
                f"Shift live: {title}",
                f"Your {shift_label} shift in {area} is now live ({pay_summary}). Students have been notified.",
                "/employer",
            )
            students = conn.execute("SELECT id, area FROM users WHERE role = 'student'").fetchall()
            for stu in students:
                km = estimate_distance_km(stu["area"], area)
                same = (stu["area"] or "").strip().lower() == area.strip().lower()
                if same:
                    ntitle = f"New shift < 1 km from you: {title}"
                    dist_note = f"Right in {area} (near your place)."
                elif km is not None and km <= 5.0:
                    km_txt = f"{int(km)}" if km == int(km) else f"{km:.1f}"
                    ntitle = f"New shift ~{km_txt} km from you: {title}"
                    dist_note = f"About ~{km_txt} km from {stu['area']}."
                elif km is not None:
                    km_txt = f"{int(km)}" if km == int(km) else f"{km:.1f}"
                    ntitle = f"New shift in {area} (~{km_txt} km): {title}"
                    dist_note = f"About ~{km_txt} km from {stu['area']}."
                else:
                    ntitle = f"New shift in {area}: {title}"
                    dist_note = ""
                _add_notification(
                    conn,
                    stu["id"],
                    "new_job",
                    ntitle,
                    f"{store_name} · {jtype_label} ({shift_label}, {shift_days}) · {pay_summary}. {dist_note}".strip(),
                    "/student",
                )
        return JSONResponse({"job": _serialize_job(row)}, status_code=201)
    finally:
        conn.close()


async def api_employer_jobs(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"})
        if err:
            return err
        rows = conn.execute(
            """
            SELECT j.*,
                   (SELECT COUNT(*) FROM applications a WHERE a.job_id = j.id AND a.status != 'withdrawn') AS applicant_count
            FROM jobs j
            WHERE j.employer_id = ?
            ORDER BY j.id DESC
            """,
            (user["id"],),
        ).fetchall()
        return JSONResponse({"jobs": [_serialize_job(r) for r in rows]})
    finally:
        conn.close()


async def api_update_job(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"}, check_csrf=True)
        if err:
            return err
        job_id = int(request.path_params["job_id"])
        job = conn.execute(
            "SELECT * FROM jobs WHERE id = ? AND employer_id = ?", (job_id, user["id"])
        ).fetchone()
        if not job:
            return _json_error("Shift not found.", 404)

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        status = str(body.get("status", job["status"])).strip()
        if status not in {"open", "paused", "closed"}:
            return _json_error("Invalid status.")

        conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
            (status, utc_now(), job_id),
        )
        if status != job["status"]:
            applicants = conn.execute(
                "SELECT student_id FROM applications WHERE job_id = ? AND status NOT IN ('withdrawn', 'declined')",
                (job_id,),
            ).fetchall()
            for ap in applicants:
                _add_notification(
                    conn,
                    ap["student_id"],
                    "job_status",
                    f"Shift {status}: {job['title']}",
                    f"{job['store_name']} marked this shift as '{status}'.",
                    "/student",
                )
        row = conn.execute(
            """
            SELECT j.*,
                   (SELECT COUNT(*) FROM applications a WHERE a.job_id = j.id AND a.status != 'withdrawn') AS applicant_count
            FROM jobs j WHERE j.id = ?
            """,
            (job_id,),
        ).fetchone()
        return JSONResponse({"job": _serialize_job(row)})
    finally:
        conn.close()


async def api_delete_job(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"}, check_csrf=True)
        if err:
            return err
        job_id = int(request.path_params["job_id"])
        cur = conn.execute(
            "DELETE FROM jobs WHERE id = ? AND employer_id = ?", (job_id, user["id"])
        )
        if cur.rowcount == 0:
            return _json_error("Shift not found.", 404)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Applications & Notifications
# ---------------------------------------------------------------------------

async def api_apply_job(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"}, check_csrf=True)
        if err:
            return err
        if not rate_limiter.allow(f"apply:{user['id']}", 25, 300):
            return _json_error("Slow down — too many applications sent quickly.", 429)

        # Enforce pay-after-first-earning lock server-side!
        if user["fee_status"] in {"due", "submitted"}:
            return _json_error(
                f"Your account is temporarily locked from new applications until the ₹{user['fee_due_inr']} ({SUCCESS_FEE_PERCENT}%) first-earning fee is cleared.",
                status=402,
                code="FEE_LOCKED",
                extra={"fee_due_inr": int(user["fee_due_inr"] or 0), "fee_status": user["fee_status"]},
            )

        job_id = int(request.path_params["job_id"])
        job = conn.execute("SELECT * FROM jobs WHERE id = ? AND status = 'open'", (job_id,)).fetchone()
        if not job:
            return _json_error("This shift is no longer accepting applications.", 404)

        try:
            body = await request.json()
        except Exception:
            body = {}

        note = str(body.get("note", "")).strip()[:500]
        proposed_amt = None
        proposed_unit = None

        if job["pay_type"] == "student_decides":
            raw_amt = body.get("proposed_pay_amount")
            proposed_unit = str(body.get("proposed_pay_unit", "hourly")).strip()
            if proposed_unit not in {"hourly", "weekly", "monthly"}:
                return _json_error("Please choose hourly, weekly, or monthly for your proposed pay.")
            try:
                proposed_amt = int(raw_amt)
            except Exception:
                return _json_error("This shift lets you decide the pay — please enter your expected amount in ₹.")
            if proposed_amt < 10 or proposed_amt > 500000:
                return _json_error("Proposed pay must be between ₹10 and ₹5,00,000.")

        now = utc_now()
        with transaction(conn, immediate=True):
            existing = conn.execute(
                "SELECT id, status FROM applications WHERE job_id = ? AND student_id = ?",
                (job_id, user["id"]),
            ).fetchone()
            if existing and existing["status"] != "withdrawn":
                return _json_error("You have already applied to this shift.", 409, "ALREADY_APPLIED")
            if existing:
                conn.execute(
                    """
                    UPDATE applications
                    SET status = 'applied', note = ?, proposed_pay_amount = ?,
                        proposed_pay_unit = ?, employer_message = '', updated_at = ?
                    WHERE id = ?
                    """,
                    (note, proposed_amt, proposed_unit, now, existing["id"]),
                )
                app_id = existing["id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO applications (
                        job_id, student_id, proposed_pay_amount, proposed_pay_unit,
                        note, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'applied', ?, ?)
                    """,
                    (job_id, user["id"], proposed_amt, proposed_unit, note, now, now),
                )
                app_id = cur.lastrowid

            pay_note = (
                f" Proposed pay: ₹{proposed_amt}/{proposed_unit}."
                if proposed_amt
                else ""
            )
            id_note = (
                " ID verification submitted (encrypted)."
                if user["id_status"] in {"submitted", "verified"}
                else " ID not yet uploaded."
            )
            _add_notification(
                conn,
                job["employer_id"],
                "new_application",
                f"New application: {job['title']}",
                f"{user['full_name']} ({user['area']}) applied.{pay_note}{id_note}",
                "/employer",
            )
            _log_audit(
                conn,
                user["id"],
                "student",
                "apply_job",
                target_user_id=job["employer_id"],
                target_application_id=app_id,
                details=f"job_id={job_id}",
            )

        return JSONResponse({"ok": True, "application_id": app_id}, status_code=201)
    finally:
        conn.close()


async def api_student_applications(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"})
        if err:
            return err
        rows = conn.execute(
            """
            SELECT a.*, j.title, j.store_name, j.area, j.address_hint,
                   j.shift_start, j.shift_end, j.shift_days, j.job_type,
                   j.pay_type, j.pay_amount, j.employer_id,
                   e.full_name AS employer_name, e.phone_enc AS emp_phone_enc
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            JOIN users e ON e.id = j.employer_id
            WHERE a.student_id = ?
            ORDER BY a.updated_at DESC, a.id DESC
            """,
            (user["id"],),
        ).fetchall()
        items = []
        for r in rows:
            # Reveal employer contact phone once shortlisted, invited, verified, or hired
            reveal_phone = r["status"] in {"shortlisted", "interview", "verified", "hired"}
            emp_phone = ""
            if reveal_phone and r["emp_phone_enc"]:
                try:
                    emp_phone = cipher.decrypt_text(
                        r["emp_phone_enc"], f"user:{r['employer_id']}:phone"
                    )
                except Exception:
                    emp_phone = ""
            items.append(
                {
                    "id": r["id"],
                    "job_id": r["job_id"],
                    "title": r["title"],
                    "store_name": r["store_name"],
                    "area": r["area"],
                    "address_hint": r["address_hint"],
                    "shift_label": f"{_format_time_12h(r['shift_start'])} – {_format_time_12h(r['shift_end'])}",
                    "shift_days": r["shift_days"],
                    "job_type_label": JOB_TYPES.get(r["job_type"], r["job_type"]),
                    "pay_type": r["pay_type"],
                    "pay_amount": r["pay_amount"],
                    "proposed_pay_amount": r["proposed_pay_amount"],
                    "proposed_pay_unit": r["proposed_pay_unit"],
                    "note": r["note"],
                    "employer_message": r["employer_message"],
                    "employer_name": r["employer_name"],
                    "employer_phone": emp_phone,
                    "status": r["status"],
                    "status_label": APPLICATION_STATUSES.get(r["status"], r["status"]),
                    "id_verified_at": r["id_verified_at"],
                    "payment_done_at": r["payment_done_at"],
                    "paid_amount_inr": r["paid_amount_inr"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return JSONResponse({"applications": items})
    finally:
        conn.close()


async def api_withdraw_application(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"}, check_csrf=True)
        if err:
            return err
        app_id = int(request.path_params["app_id"])
        existing = conn.execute(
            """
            SELECT a.id, j.employer_id, j.title
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.id = ? AND a.student_id = ? AND a.status != 'withdrawn'
            """,
            (app_id, user["id"]),
        ).fetchone()
        if not existing:
            return _json_error("Application not found.", 404)
        conn.execute(
            "UPDATE applications SET status = 'withdrawn', updated_at = ? WHERE id = ? AND student_id = ?",
            (utc_now(), app_id, user["id"]),
        )
        _add_notification(
            conn,
            existing["employer_id"],
            "application_withdrawn",
            f"Application withdrawn: {existing['title']}",
            f"{user['full_name']} withdrew their application.",
            "/employer",
        )
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_employer_applications(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"})
        if err:
            return err
        rows = conn.execute(
            """
            SELECT a.*, j.title AS job_title, j.store_name, j.shift_start, j.shift_end,
                   j.pay_type, j.pay_amount,
                   s.id AS stu_id, s.full_name AS student_name, s.email AS student_email,
                   s.phone_enc AS stu_phone_enc, s.area AS student_area, s.college,
                   s.skills_json, s.desired_hours, s.bio,
                   s.id_type, s.id_masked, s.id_status, s.id_verified_at AS stu_id_verified_at,
                   s.id_photo_enc IS NOT NULL AS has_id_photo, s.id_photo_purged_at,
                   s.fee_status AS stu_fee_status, s.fee_due_inr AS stu_fee_due_inr
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            JOIN users s ON s.id = a.student_id
            WHERE j.employer_id = ? AND a.status != 'withdrawn'
            ORDER BY a.id DESC
            """,
            (user["id"],),
        ).fetchall()

        items = []
        for r in rows:
            phone = ""
            if r["stu_phone_enc"]:
                try:
                    phone = cipher.decrypt_text(r["stu_phone_enc"], f"user:{r['stu_id']}:phone")
                except Exception:
                    phone = ""
            masked_id = ""
            if r["id_masked"]:
                try:
                    masked_id = cipher.decrypt_text(r["id_masked"], f"user:{r['stu_id']}:id_masked")
                except Exception:
                    masked_id = ""
            items.append(
                {
                    "id": r["id"],
                    "job_id": r["job_id"],
                    "job_title": r["job_title"],
                    "store_name": r["store_name"],
                    "shift_label": f"{_format_time_12h(r['shift_start'])} – {_format_time_12h(r['shift_end'])}",
                    "pay_type": r["pay_type"],
                    "pay_amount": r["pay_amount"],
                    "proposed_pay_amount": r["proposed_pay_amount"],
                    "proposed_pay_unit": r["proposed_pay_unit"],
                    "note": r["note"],
                    "employer_message": r["employer_message"],
                    "status": r["status"],
                    "status_label": APPLICATION_STATUSES.get(r["status"], r["status"]),
                    "id_verified_at": r["id_verified_at"],
                    "payment_done_at": r["payment_done_at"],
                    "paid_amount_inr": r["paid_amount_inr"],
                    "student": {
                        "id": r["stu_id"],
                        "full_name": r["student_name"],
                        "email": r["student_email"],
                        "phone": phone,
                        "phone_digits": phone_digits_only(phone) if phone else "",
                        "area": r["student_area"],
                        "college": r["college"],
                        "skills": _safe_json_list(r["skills_json"]),
                        "desired_hours": r["desired_hours"],
                        "bio": r["bio"],
                        "id_type": r["id_type"],
                        "id_type_label": ID_TYPES.get(r["id_type"], ""),
                        "id_masked": masked_id,
                        "id_status": r["id_status"],
                        "id_verified_at": r["stu_id_verified_at"],
                        "has_id_photo": bool(r["has_id_photo"]),
                        "id_photo_purged_at": r["id_photo_purged_at"],
                        "fee_status": r["stu_fee_status"],
                        "fee_due_inr": int(r["stu_fee_due_inr"] or 0),
                    },
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return JSONResponse({"applications": items})
    finally:
        conn.close()


async def api_application_id_photo(request: Request):
    """Decrypts student's verification photo strictly for the hiring employer (audit-logged)."""
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer", "student", "admin"})
        if err:
            return err
        app_id = int(request.path_params["app_id"])
        row = conn.execute(
            """
            SELECT a.student_id, j.employer_id, s.id_photo_enc
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            JOIN users s ON s.id = a.student_id
            WHERE a.id = ?
            """,
            (app_id,),
        ).fetchone()
        if not row:
            return _json_error("Application not found.", 404)

        is_allowed = (
            (user["role"] == "employer" and row["employer_id"] == user["id"])
            or (user["role"] == "student" and row["student_id"] == user["id"])
            or user["role"] == "admin"
        )
        if not is_allowed:
            return _json_error("You are not authorized to view this verification photo.", 403)
        if not row["id_photo_enc"]:
            return _json_error("No ID verification photo is currently stored (or it was purged).", 404)

        plaintext = cipher.decrypt_bytes(row["id_photo_enc"], f"user:{row['student_id']}:id_photo")
        _log_audit(
            conn,
            user["id"],
            user["role"],
            "view_id_photo",
            target_user_id=row["student_id"],
            target_application_id=app_id,
            details="Decrypted in-memory for authorized verification review.",
        )
        return Response(
            content=plaintext,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "no-store, private",
                "Pragma": "no-cache",
                "Content-Disposition": "inline",
            },
        )
    finally:
        conn.close()


async def api_update_application(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"}, check_csrf=True)
        if err:
            return err
        app_id = int(request.path_params["app_id"])
        row = conn.execute(
            """
            SELECT a.*, j.employer_id, j.title AS job_title, j.store_name
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            WHERE a.id = ? AND j.employer_id = ?
            """,
            (app_id, user["id"]),
        ).fetchone()
        if not row:
            return _json_error("Application not found.", 404)

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        new_status = str(body.get("status", row["status"])).strip()
        if new_status not in {"applied", "shortlisted", "interview", "verified", "hired", "declined"}:
            return _json_error("Invalid status.")
        message = str(body.get("employer_message", row["employer_message"])).strip()[:400]
        verify_in_person = bool(body.get("verify_id_in_person", False)) or new_status == "verified"
        purge_photo = bool(body.get("purge_photo", False))

        now = utc_now()
        id_verified_at = row["id_verified_at"]

        with transaction(conn):
            if verify_in_person:
                id_verified_at = now
                if purge_photo:
                    conn.execute(
                        """
                        UPDATE users
                        SET id_status = 'verified', id_verified_at = ?, id_verified_by = ?,
                            id_photo_enc = NULL, id_photo_purged_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (now, user["id"], now, now, row["student_id"]),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE users
                        SET id_status = 'verified', id_verified_at = ?, id_verified_by = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (now, user["id"], now, row["student_id"]),
                    )
                _log_audit(
                    conn,
                    user["id"],
                    "employer",
                    "verify_id_in_person",
                    target_user_id=row["student_id"],
                    target_application_id=app_id,
                    details=f"store={row['store_name']}; photo_purged={purge_photo}",
                )

            conn.execute(
                """
                UPDATE applications
                SET status = ?, employer_message = ?, id_verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, message, id_verified_at, now, app_id),
            )

            status_label = APPLICATION_STATUSES.get(new_status, new_status)
            notif_body = f"{row['store_name']} updated your application to '{status_label}'."
            if message:
                notif_body += f" Message: {message}"
            if verify_in_person and purge_photo:
                notif_body += " Your ID photo was purged after in-person verification."
            _add_notification(
                conn,
                row["student_id"],
                "application_update",
                f"Update on {row['job_title']}",
                notif_body,
                "/student",
            )

        return JSONResponse({"ok": True, "status": new_status, "id_verified_at": id_verified_at})
    finally:
        conn.close()


async def api_mark_payment_done(request: Request):
    """Store owner marks first job payment done; triggers student's 20% fee lock until cleared."""
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer"}, check_csrf=True)
        if err:
            return err
        app_id = int(request.path_params["app_id"])
        row = conn.execute(
            """
            SELECT a.*, j.employer_id, j.title AS job_title, j.store_name,
                   s.fee_status AS stu_fee_status, s.full_name AS stu_name
            FROM applications a
            JOIN jobs j ON j.id = a.job_id
            JOIN users s ON s.id = a.student_id
            WHERE a.id = ? AND j.employer_id = ?
            """,
            (app_id, user["id"]),
        ).fetchone()
        if not row:
            return _json_error("Application not found.", 404)
        if row["payment_done_at"]:
            return _json_error("Payment has already been marked done for this shift.", 409)

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        try:
            paid_amount = int(body.get("paid_amount_inr"))
        except Exception:
            return _json_error("Please enter the amount paid to the student in ₹.")
        if paid_amount < 50 or paid_amount > 500000:
            return _json_error("Paid amount must be between ₹50 and ₹5,00,000.")

        now = utc_now()
        fee_triggered = False
        fee_due = 0

        with transaction(conn, immediate=True):
            conn.execute(
                """
                UPDATE applications
                SET payment_done_at = ?, paid_amount_inr = ?, status = 'hired', updated_at = ?
                WHERE id = ?
                """,
                (now, paid_amount, now, app_id),
            )
            # Only lock on the student's FIRST completed earning (fee_status == 'none').
            if row["stu_fee_status"] == "none":
                fee_due = max(1, round(paid_amount * SUCCESS_FEE_PERCENT / 100))
                fee_triggered = True
                conn.execute(
                    """
                    UPDATE users
                    SET fee_status = 'due', first_earning_inr = ?, fee_due_inr = ?,
                        fee_job_app_id = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (paid_amount, fee_due, app_id, now, row["student_id"]),
                )
                _add_notification(
                    conn,
                    row["student_id"],
                    "fee_due",
                    f"Payment received! Unlock next jobs (₹{fee_due} due)",
                    (
                        f"{row['store_name']} marked ₹{paid_amount:,} paid for {row['job_title']}. "
                        f"Pay the {SUCCESS_FEE_PERCENT}% Sparkcrew fee (₹{fee_due:,}) to unlock applying to more jobs."
                    ),
                    "/student",
                )
            else:
                _add_notification(
                    conn,
                    row["student_id"],
                    "payment_done",
                    f"Payment marked done: {row['job_title']}",
                    f"{row['store_name']} confirmed paying you ₹{paid_amount:,}.",
                    "/student",
                )

            _log_audit(
                conn,
                user["id"],
                "employer",
                "mark_payment_done",
                target_user_id=row["student_id"],
                target_application_id=app_id,
                details=f"paid={paid_amount}; fee_triggered={fee_triggered}; fee_due={fee_due}",
            )

        return JSONResponse(
            {
                "ok": True,
                "paid_amount_inr": paid_amount,
                "fee_triggered": fee_triggered,
                "fee_due_inr": fee_due,
                "fee_percent": SUCCESS_FEE_PERCENT,
            }
        )
    finally:
        conn.close()


async def api_submit_fee_payment(request: Request):
    """Student submits UPI/UTR reference after paying the first-earning fee."""
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"student"}, check_csrf=True)
        if err:
            return err
        if user["fee_status"] not in {"due", "submitted"}:
            return _json_error("No Sparkcrew fee is currently due on your account.")

        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")

        utr = str(body.get("utr_ref", "")).strip().upper()[:40]
        if len(utr) < 6:
            return _json_error("Please enter a valid UPI / transaction reference (at least 6 characters).")

        now = utc_now()
        with transaction(conn):
            conn.execute(
                "UPDATE users SET fee_status = 'submitted', fee_utr = ?, updated_at = ? WHERE id = ?",
                (utr, now, user["id"]),
            )
            admins = conn.execute("SELECT id FROM users WHERE role = 'admin'").fetchall()
            for a in admins:
                _add_notification(
                    conn,
                    a["id"],
                    "fee_submitted",
                    f"Fee payment submitted: {user['full_name']} (₹{user['fee_due_inr']})",
                    f"Earned ₹{user['first_earning_inr']:,} · Fee ₹{user['fee_due_inr']:,} · Ref: {utr}. Confirm in Admin to unlock.",
                    "/admin",
                )
            _log_audit(
                conn,
                user["id"],
                "student",
                "submit_fee_payment",
                target_user_id=user["id"],
                details=f"fee_due={user['fee_due_inr']}; utr={utr}",
            )
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        return JSONResponse(
            {
                "ok": True,
                "user": _serialize_self_user(conn, updated),
                "message": "Payment reference submitted! Your account will be unlocked as soon as Sparkcrew verifies it.",
            }
        )
    finally:
        conn.close()


async def api_admin_unlock_fee(request: Request):
    """Admin verifies first-earning fee payment and unlocks all jobs for the student."""
    conn = _db(request)
    try:
        admin, err = _require_auth(request, conn, roles={"admin"}, check_csrf=True)
        if err:
            return err
        student_id = int(request.path_params["student_id"])
        stu = conn.execute(
            "SELECT * FROM users WHERE id = ? AND role = 'student'", (student_id,)
        ).fetchone()
        if not stu:
            return _json_error("Student not found.", 404)

        now = utc_now()
        with transaction(conn):
            conn.execute(
                "UPDATE users SET fee_status = 'paid', fee_paid_at = ?, updated_at = ? WHERE id = ?",
                (now, now, student_id),
            )
            _add_notification(
                conn,
                student_id,
                "fee_unlocked",
                "Account unlocked! You can apply to jobs again",
                f"Your ₹{stu['fee_due_inr']:,} Sparkcrew fee is confirmed. All open Bengaluru shifts are unlocked!",
                "/student",
            )
            _log_audit(
                conn,
                admin["id"],
                "admin",
                "unlock_student_fee",
                target_user_id=student_id,
                details=f"fee_inr={stu['fee_due_inr']}; utr={stu['fee_utr']}",
            )
        return JSONResponse({"ok": True})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Notifications Endpoints
# ---------------------------------------------------------------------------

async def api_notifications(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn)
        if err:
            return err
        rows = conn.execute(
            """
            SELECT id, kind, title, body, link, is_read, created_at
            FROM notifications
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 40
            """,
            (user["id"],),
        ).fetchall()
        unread = sum(1 for r in rows if not r["is_read"])
        return JSONResponse(
            {
                "notifications": [
                    {
                        "id": r["id"],
                        "kind": r["kind"],
                        "title": r["title"],
                        "body": r["body"],
                        "link": r["link"],
                        "is_read": bool(r["is_read"]),
                        "created_at": r["created_at"],
                    }
                    for r in rows
                ],
                "unread_count": unread,
            }
        )
    finally:
        conn.close()


async def api_notifications_read_all(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, check_csrf=True)
        if err:
            return err
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_notification_read_one(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, check_csrf=True)
        if err:
            return err
        nid = int(request.path_params["nid"])
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
            (nid, user["id"]),
        )
        return JSONResponse({"ok": True})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Waitlist Endpoint (for post-100-student rollout)
# ---------------------------------------------------------------------------

async def api_join_waitlist(request: Request):
    if not _check_origin(request):
        return _json_error("Cross-origin request blocked.", 403, "BAD_ORIGIN")
    if not rate_limiter.allow(f"waitlist:{_client_ip(request)}", 10, 300):
        return _json_error("Too many waitlist requests. Please try again shortly.", 429)

    try:
        body = await request.json()
    except Exception:
        return _json_error("Invalid JSON payload.")

    full_name = str(body.get("full_name", "")).strip()[:80]
    email = str(body.get("email", "")).strip().lower()[:120]
    raw_phone = str(body.get("phone", "")).strip()
    area = str(body.get("area", "")).strip()[:60]
    college = str(body.get("college", "")).strip()[:100]
    desired_hours = str(body.get("desired_hours", "")).strip()[:80]
    fee_ack = bool(body.get("fee_acknowledged", False))

    if len(full_name) < 2:
        return _json_error("Please enter your full name.")
    if not EMAIL_RE.match(email):
        return _json_error("Please enter a valid email address.")
    if not area:
        return _json_error("Please select your Bangalore area.")
    if not fee_ack:
        return _json_error(
            "Please acknowledge that Batch 2 will cost a minimal fee when you are invited."
        )

    phone_norm = ""
    if raw_phone:
        try:
            phone_norm = normalize_phone(raw_phone)
        except ValueError as exc:
            return _json_error(str(exc))

    conn = _db(request)
    try:
        cap = get_student_cap(conn)
        current_students = get_student_count(conn)
        if current_students < cap:
            return _json_error(
                f"Waitlist isn't open yet — {cap - current_students} of {cap} free student spots are still available! Sign up directly instead.",
                status=403,
                code="WAITLIST_CLOSED",
                extra={"spots_left": cap - current_students, "student_cap": cap},
            )

        existing = conn.execute("SELECT id FROM waitlist WHERE email = ?", (email,)).fetchone()
        if existing:
            pos = conn.execute(
                "SELECT COUNT(*) AS c FROM waitlist WHERE id <= ?", (existing["id"],)
            ).fetchone()["c"]
            return JSONResponse(
                {
                    "ok": True,
                    "already_joined": True,
                    "position": int(pos),
                    "message": f"You're already on the Sparkcrew priority waitlist at position #{pos}!",
                }
            )

        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO waitlist (
                full_name, email, area, college, desired_hours,
                fee_acknowledged, payment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, 1, 'pending_rollout', ?)
            """,
            (full_name, email, area, college, desired_hours, now),
        )
        wid = cur.lastrowid
        if phone_norm:
            conn.execute(
                "UPDATE waitlist SET phone_enc = ? WHERE id = ?",
                (cipher.encrypt_text(phone_norm, f"waitlist:{wid}:phone"), wid),
            )
        pos = conn.execute("SELECT COUNT(*) AS c FROM waitlist WHERE id <= ?", (wid,)).fetchone()["c"]
        return JSONResponse(
            {
                "ok": True,
                "position": int(pos),
                "waitlist_fee_inr": WAITLIST_FEE_INR,
                "message": (
                    f"You're #{pos} on the Batch 2 waitlist! Zero payment today — "
                    "we'll reach out with the minimal access fee details when Batch 2 opens."
                ),
            },
            status_code=201,
        )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Audit Logs & Founder Admin Endpoints
# ---------------------------------------------------------------------------

async def api_audit_logs(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"employer", "admin"})
        if err:
            return err
        if user["role"] == "admin":
            rows = conn.execute(
                """
                SELECT l.*, u.full_name AS actor_name
                FROM audit_logs l
                LEFT JOIN users u ON u.id = l.actor_user_id
                ORDER BY l.id DESC LIMIT 60
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT l.*, u.full_name AS actor_name
                FROM audit_logs l
                LEFT JOIN users u ON u.id = l.actor_user_id
                WHERE l.actor_user_id = ?
                ORDER BY l.id DESC LIMIT 40
                """,
                (user["id"],),
            ).fetchall()
        return JSONResponse(
            {
                "logs": [
                    {
                        "id": r["id"],
                        "actor_name": r["actor_name"] or "System",
                        "actor_role": r["actor_role"],
                        "action": r["action"],
                        "details": r["details"],
                        "created_at": r["created_at"],
                    }
                    for r in rows
                ]
            }
        )
    finally:
        conn.close()


async def api_admin_overview(request: Request):
    conn = _db(request)
    try:
        _, err = _require_auth(request, conn, roles={"admin"})
        if err:
            return err
        cap = get_student_cap(conn)
        student_count = get_student_count(conn)
        employer_count = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'employer'"
        ).fetchone()["c"]
        jobs_count = conn.execute("SELECT COUNT(*) AS c FROM jobs").fetchone()["c"]
        apps_count = conn.execute("SELECT COUNT(*) AS c FROM applications").fetchone()["c"]
        verified_ids = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'student' AND id_status = 'verified'"
        ).fetchone()["c"]
        purged_photos = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'student' AND id_photo_purged_at IS NOT NULL"
        ).fetchone()["c"]
        encrypted_photos = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'student' AND id_photo_enc IS NOT NULL"
        ).fetchone()["c"]

        wrows = conn.execute("SELECT * FROM waitlist ORDER BY id ASC").fetchall()
        waitlist = []
        for idx, r in enumerate(wrows, start=1):
            phone = ""
            if r["phone_enc"]:
                try:
                    phone = cipher.decrypt_text(r["phone_enc"], f"waitlist:{r['id']}:phone")
                except Exception:
                    phone = ""
            waitlist.append(
                {
                    "position": idx,
                    "id": r["id"],
                    "full_name": r["full_name"],
                    "email": r["email"],
                    "phone": phone,
                    "area": r["area"],
                    "college": r["college"],
                    "desired_hours": r["desired_hours"],
                    "payment_status": r["payment_status"],
                    "created_at": r["created_at"],
                }
            )

        fee_rows = conn.execute(
            """
            SELECT id, full_name, email, area, fee_status, first_earning_inr,
                   fee_due_inr, fee_utr, fee_paid_at, updated_at
            FROM users
            WHERE role = 'student' AND fee_status IN ('due', 'submitted', 'paid')
            ORDER BY CASE fee_status WHEN 'submitted' THEN 0 WHEN 'due' THEN 1 ELSE 2 END, updated_at DESC
            """
        ).fetchall()
        fee_requests = [
            {
                "student_id": r["id"],
                "full_name": r["full_name"],
                "email": r["email"],
                "area": r["area"],
                "fee_status": r["fee_status"],
                "first_earning_inr": int(r["first_earning_inr"] or 0),
                "fee_due_inr": int(r["fee_due_inr"] or 0),
                "fee_utr": r["fee_utr"],
                "fee_paid_at": r["fee_paid_at"],
                "updated_at": r["updated_at"],
            }
            for r in fee_rows
        ]

        return JSONResponse(
            {
                "stats": {
                    "student_count": student_count,
                    "student_cap": cap,
                    "spots_left": max(0, cap - student_count),
                    "employer_count": int(employer_count),
                    "jobs_count": int(jobs_count),
                    "applications_count": int(apps_count),
                    "waitlist_count": len(waitlist),
                    "verified_ids": int(verified_ids),
                    "encrypted_photos": int(encrypted_photos),
                    "purged_photos": int(purged_photos),
                    "waitlist_fee_inr": WAITLIST_FEE_INR,
                    "success_fee_percent": SUCCESS_FEE_PERCENT,
                    "fee_due_count": sum(1 for x in fee_requests if x["fee_status"] in {"due", "submitted"}),
                },
                "security": {
                    "cipher": "AES-256-GCM (authenticated encryption with per-record nonce & AAD)",
                    "password_kdf": "scrypt (N=16384, r=8, p=1, random 128-bit salt)",
                    "aadhaar_policy": "DPDP-safe: first 8 digits never persisted; masked last-4 + HMAC blind hash only",
                    "exif_stripping": "Enabled (Pillow JPEG re-encode before encryption)",
                    "session_security": "256-bit opaque token (SHA-256 hashed in DB), HttpOnly + SameSite=Lax + CSRF header",
                },
                "waitlist": waitlist,
                "fee_requests": fee_requests,
            }
        )
    finally:
        conn.close()


async def api_admin_waitlist_csv(request: Request):
    conn = _db(request)
    try:
        _, err = _require_auth(request, conn, roles={"admin"})
        if err:
            return err
        rows = conn.execute("SELECT * FROM waitlist ORDER BY id ASC").fetchall()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Position", "Full Name", "Email", "Phone", "Area", "College", "Desired Hours", "Status", "Joined At"])
        for idx, r in enumerate(rows, start=1):
            phone = ""
            if r["phone_enc"]:
                try:
                    phone = cipher.decrypt_text(r["phone_enc"], f"waitlist:{r['id']}:phone")
                except Exception:
                    phone = ""
            writer.writerow(
                [
                    idx,
                    _csv_safe(r["full_name"]),
                    _csv_safe(r["email"]),
                    _csv_safe(phone),
                    _csv_safe(r["area"]),
                    _csv_safe(r["college"]),
                    _csv_safe(r["desired_hours"]),
                    _csv_safe(r["payment_status"]),
                    _csv_safe(r["created_at"]),
                ]
            )
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="sparkcrew-waitlist.csv"',
                "Cache-Control": "no-store, private",
            },
        )
    finally:
        conn.close()


async def api_admin_settings(request: Request):
    conn = _db(request)
    try:
        user, err = _require_auth(request, conn, roles={"admin"}, check_csrf=True)
        if err:
            return err
        try:
            body = await request.json()
        except Exception:
            return _json_error("Invalid JSON payload.")
        try:
            new_cap = int(body.get("student_cap"))
        except Exception:
            return _json_error("Student cap must be an integer.")
        if not (1 <= new_cap <= 100000):
            return _json_error("Student cap must be between 1 and 100,000.")
        set_student_cap(conn, new_cap)
        _log_audit(conn, user["id"], "admin", "update_student_cap", details=f"new_cap={new_cap}")
        return JSONResponse({"ok": True, "student_cap": new_cap})
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# SPA Fallback
# ---------------------------------------------------------------------------

async def serve_spa(request: Request):
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return PlainTextResponse("Sparkcrew frontend missing.", status_code=500)
    return FileResponse(str(index_path), media_type="text/html; charset=utf-8")


# ---------------------------------------------------------------------------
# App Factory
# ---------------------------------------------------------------------------

def create_app(db_path: Path = DB_PATH, seed_demo: bool | None = None) -> Starlette:
    init_app_state(db_path=db_path, seed_demo=seed_demo)

    routes = [
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/meta", api_meta, methods=["GET"]),
        Route("/api/stats", api_stats, methods=["GET"]),
        Route("/api/auth/register", api_register, methods=["POST"]),
        Route("/api/auth/login", api_login, methods=["POST"]),
        Route("/api/auth/logout", api_logout, methods=["POST"]),
        Route("/api/auth/me", api_me, methods=["GET"]),
        Route("/api/profile", api_update_profile, methods=["PATCH"]),
        Route("/api/profile/verification", api_submit_verification, methods=["POST"]),
        Route("/api/profile/verification", api_delete_verification, methods=["DELETE"]),
        Route("/api/profile/id-photo", api_own_id_photo, methods=["GET"]),
        Route("/api/jobs", api_list_jobs, methods=["GET"]),
        Route("/api/jobs", api_create_job, methods=["POST"]),
        Route("/api/jobs/{job_id:int}", api_update_job, methods=["PATCH"]),
        Route("/api/jobs/{job_id:int}", api_delete_job, methods=["DELETE"]),
        Route("/api/jobs/{job_id:int}/apply", api_apply_job, methods=["POST"]),
        Route("/api/employer/jobs", api_employer_jobs, methods=["GET"]),
        Route("/api/employer/applications", api_employer_applications, methods=["GET"]),
        Route("/api/student/applications", api_student_applications, methods=["GET"]),
        Route("/api/applications/{app_id:int}", api_update_application, methods=["PATCH"]),
        Route("/api/applications/{app_id:int}", api_withdraw_application, methods=["DELETE"]),
        Route("/api/applications/{app_id:int}/id-photo", api_application_id_photo, methods=["GET"]),
        Route("/api/applications/{app_id:int}/mark-payment-done", api_mark_payment_done, methods=["POST"]),
        Route("/api/student/fee-payment", api_submit_fee_payment, methods=["POST"]),
        Route("/api/admin/students/{student_id:int}/unlock-fee", api_admin_unlock_fee, methods=["POST"]),
        Route("/api/notifications", api_notifications, methods=["GET"]),
        Route("/api/notifications/read-all", api_notifications_read_all, methods=["POST"]),
        Route("/api/notifications/{nid:int}/read", api_notification_read_one, methods=["POST"]),
        Route("/api/waitlist", api_join_waitlist, methods=["POST"]),
        Route("/api/audit-logs", api_audit_logs, methods=["GET"]),
        Route("/api/admin/overview", api_admin_overview, methods=["GET"]),
        Route("/api/admin/waitlist.csv", api_admin_waitlist_csv, methods=["GET"]),
        Route("/api/admin/settings", api_admin_settings, methods=["PATCH"]),
        Mount("/static", app=StaticFiles(directory=str(STATIC_DIR)), name="static"),
        Route("/", serve_spa, methods=["GET"]),
        Route("/{full_path:path}", serve_spa, methods=["GET"]),
    ]

    app = Starlette(debug=False, routes=routes)
    app.state.db_path = db_path
    app.add_middleware(SecurityHeadersMiddleware)
    return app


app = create_app()
