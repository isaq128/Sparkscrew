"""Drop-in sqlite3-compatible HTTP adapter for Turso (libSQL Hrana v2 pipeline API).

Zero native C/Rust dependencies — works identically on Windows Python 3.14 and Linux Docker.
Supports:
- ? positional parameters (null, integer, float, text, blob)
- Row dict + index access matching sqlite3.Row
- Interactive stream baton for real BEGIN IMMEDIATE / COMMIT / ROLLBACK transactions
- Automatic stream close on connection close
"""

from __future__ import annotations

import base64
import sqlite3
import threading
from typing import Any, Iterator

import httpx

# Shared module-level HTTP connection pool — keeps TCP+TLS warm to Turso across requests!
_SHARED_CLIENTS: dict[float, httpx.Client] = {}
_CLIENT_LOCK = threading.Lock()


def _get_shared_client(timeout: float = 15.0) -> httpx.Client:
    with _CLIENT_LOCK:
        client = _SHARED_CLIENTS.get(timeout)
        if client is None or client.is_closed:
            client = httpx.Client(
                timeout=timeout,
                limits=httpx.Limits(
                    max_connections=40,
                    max_keepalive_connections=20,
                    keepalive_expiry=60.0,
                ),
            )
            _SHARED_CLIENTS[timeout] = client
        return client


def _normalize_turso_url(raw_url: str) -> str:
    url = raw_url.strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://") :]
    elif url.startswith("turso://"):
        url = "https://" + url[len("turso://") :]
    if not (url.startswith("https://") or url.startswith("http://")):
        raise ValueError("TURSO_DATABASE_URL must start with libsql:// or https://")
    return url


def _encode_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": float(value)}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"type": "blob", "base64": base64.b64encode(bytes(value)).decode("ascii")}
    return {"type": "text", "value": str(value)}


def _decode_cell(cell: dict[str, Any]) -> Any:
    ctype = cell.get("type")
    if ctype == "null":
        return None
    if ctype == "integer":
        return int(cell["value"])
    if ctype == "float":
        return float(cell["value"])
    if ctype == "blob":
        return base64.b64decode(cell["base64"])
    return cell.get("value", "")


class TursoRow:
    """sqlite3.Row-compatible row supporting row['col'], row[idx], row.keys(), and iteration."""

    __slots__ = ("_cols", "_col_map", "_values")

    def __init__(self, cols: list[str], col_map: dict[str, int], values: list[Any]) -> None:
        self._cols = cols
        self._col_map = col_map
        self._values = values

    def __getitem__(self, key: int | str) -> Any:
        if isinstance(key, str):
            return self._values[self._col_map[key]]
        return self._values[key]

    def keys(self) -> list[str]:
        return list(self._cols)

    def __len__(self) -> int:
        return len(self._values)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._values)

    def __repr__(self) -> str:
        return f"TursoRow({dict(zip(self._cols, self._values))!r})"


class TursoCursor:
    def __init__(
        self,
        rows: list[TursoRow],
        lastrowid: int | None = None,
        rowcount: int = 0,
    ) -> None:
        self._rows = rows
        self._idx = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self) -> TursoRow | None:
        if self._idx >= len(self._rows):
            return None
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def fetchall(self) -> list[TursoRow]:
        rest = self._rows[self._idx :]
        self._idx = len(self._rows)
        return rest

    def __iter__(self) -> Iterator[TursoRow]:
        return iter(self.fetchall())


def _split_sql_script(script: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    in_single = False
    for line in script.splitlines():
        stripped = line.strip()
        if not in_single and (not stripped or stripped.startswith("--")):
            continue
        for ch in line:
            if ch == "'":
                in_single = not in_single
            if ch == ";" and not in_single:
                stmt = "".join(current).strip()
                if stmt:
                    statements.append(stmt)
                current = []
            else:
                current.append(ch)
        current.append("\n")
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


class TursoConnection:
    """Thread-local per-request Turso HTTP connection mimicking sqlite3.Connection."""

    def __init__(
        self,
        database_url: str,
        auth_token: str,
        timeout: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = _normalize_turso_url(database_url)
        self._endpoint = f"{self._base_url}/v2/pipeline"
        self._headers = {
            "Authorization": f"Bearer {auth_token.strip()}",
            "Content-Type": "application/json",
        }
        self._client = client or _get_shared_client(timeout)
        self._owns_client = False
        self._baton: str | None = None
        self._in_tx = False

    def _pipeline(self, requests: list[dict[str, Any]], close_after: bool = False) -> list[dict[str, Any]]:
        reqs = list(requests)
        if close_after:
            reqs.append({"type": "close"})
        payload: dict[str, Any] = {"requests": reqs}
        if self._baton:
            payload["baton"] = self._baton

        resp = self._client.post(self._endpoint, headers=self._headers, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Turso HTTP error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        self._baton = data.get("baton") if not close_after else None
        results = data.get("results", [])

        for item in results:
            if item.get("type") == "error":
                err = item.get("error") or {}
                msg = err.get("message", "Turso query error")
                lower = msg.lower()
                if "constraint" in lower or "unique" in lower:
                    raise sqlite3.IntegrityError(msg)
                raise sqlite3.OperationalError(msg)
        return results

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> TursoCursor:
        clean = sql.strip()
        upper = clean.upper()
        # libSQL/Turso handles WAL journaling server-side; ignore WAL PRAGMA cleanly.
        if upper.startswith("PRAGMA JOURNAL_MODE") or upper.startswith("PRAGMA BUSY_TIMEOUT"):
            return TursoCursor([])
        if upper.startswith("BEGIN"):
            self._in_tx = True
        elif upper.startswith("COMMIT") or upper.startswith("ROLLBACK"):
            self._in_tx = False

        stmt: dict[str, Any] = {"sql": clean}
        if params:
            stmt["args"] = [_encode_arg(p) for p in params]

        results = self._pipeline([{"type": "execute", "stmt": stmt}])
        exec_res = results[0]["response"]["result"]
        cols_meta = exec_res.get("cols") or []
        cols = [c.get("name", "") for c in cols_meta]
        col_map = {name: i for i, name in enumerate(cols)}
        decoded_rows = [
            TursoRow(cols, col_map, [_decode_cell(cell) for cell in row])
            for row in (exec_res.get("rows") or [])
        ]
        last_id_raw = exec_res.get("last_insert_rowid")
        lastrowid = int(last_id_raw) if last_id_raw is not None else None
        rowcount = int(exec_res.get("affected_row_count") or 0)
        return TursoCursor(decoded_rows, lastrowid=lastrowid, rowcount=rowcount)

    def execute_batch(
        self,
        items: list[tuple[str, tuple[Any, ...] | list[Any]]],
        close_after: bool = False,
    ) -> list[TursoCursor]:
        """Execute multiple parameterized statements in ONE single HTTP round-trip."""
        reqs = []
        for sql, params in items:
            stmt: dict[str, Any] = {"sql": sql.strip()}
            if params:
                stmt["args"] = [_encode_arg(p) for p in params]
            reqs.append({"type": "execute", "stmt": stmt})
        results = self._pipeline(reqs, close_after=close_after)
        cursors: list[TursoCursor] = []
        for item in results[: len(items)]:
            exec_res = item["response"]["result"]
            cols_meta = exec_res.get("cols") or []
            cols = [c.get("name", "") for c in cols_meta]
            col_map = {name: i for i, name in enumerate(cols)}
            decoded_rows = [
                TursoRow(cols, col_map, [_decode_cell(cell) for cell in row])
                for row in (exec_res.get("rows") or [])
            ]
            last_id_raw = exec_res.get("last_insert_rowid")
            lastrowid = int(last_id_raw) if last_id_raw is not None else None
            rowcount = int(exec_res.get("affected_row_count") or 0)
            cursors.append(TursoCursor(decoded_rows, lastrowid=lastrowid, rowcount=rowcount))
        return cursors

    def executescript(self, script: str) -> None:
        stmts = [
            s
            for s in _split_sql_script(script)
            if not s.upper().startswith("PRAGMA JOURNAL_MODE")
            and not s.upper().startswith("PRAGMA BUSY_TIMEOUT")
        ]
        if not stmts:
            return
        reqs = [{"type": "execute", "stmt": {"sql": s}} for s in stmts]
        self._pipeline(reqs)

    def close(self) -> None:
        try:
            if self._baton:
                self._client.post(
                    self._endpoint,
                    headers=self._headers,
                    json={"baton": self._baton, "requests": [{"type": "close"}]},
                )
        except Exception:
            pass
        finally:
            self._baton = None
            if self._owns_client:
                self._client.close()
