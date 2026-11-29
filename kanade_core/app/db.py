from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .config import DEFAULT_SETTINGS, deep_merge

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    api_key TEXT NOT NULL,
    model TEXT NOT NULL,
    headers TEXT NOT NULL DEFAULT '{}',
    extra_body TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    umo TEXT NOT NULL,
    platform TEXT NOT NULL,
    type TEXT NOT NULL,
    group_id TEXT NOT NULL DEFAULT '',
    sender_id TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_umo ON messages(umo, id);
CREATE TABLE IF NOT EXISTS sessions (
    umo TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    type TEXT NOT NULL,
    group_id TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    last_message_at REAL NOT NULL,
    message_count INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL DEFAULT 'group',
    content TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS players (
    qq TEXT PRIMARY KEY,
    names TEXT NOT NULL DEFAULT '[]',
    profile TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '[]',
    site_role TEXT NOT NULL DEFAULT '',
    is_owner INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    umo TEXT NOT NULL DEFAULT '',
    sender TEXT NOT NULL DEFAULT '',
    tool TEXT NOT NULL,
    args TEXT NOT NULL DEFAULT '',
    result TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    token TEXT PRIMARY KEY,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    machine TEXT NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_window ON bookings(start_ms, end_ms);
CREATE TABLE IF NOT EXISTS points (
    qq TEXT PRIMARY KEY,
    points INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'cron',
    cron TEXT NOT NULL DEFAULT '',
    run_at TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    target TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    last_run REAL NOT NULL DEFAULT 0,
    last_result TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS presence_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    qq TEXT NOT NULL,
    nick TEXT NOT NULL DEFAULT '',
    group_id TEXT NOT NULL DEFAULT '',
    raw TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_day ON tickets(day);
CREATE TABLE IF NOT EXISTS ticket_digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL UNIQUE,
    group_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    acked_by TEXT NOT NULL DEFAULT '',
    acked_at REAL NOT NULL DEFAULT 0,
    archived_at REAL NOT NULL DEFAULT 0,
    reminder_count INTEGER NOT NULL DEFAULT 0,
    last_sent_at REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
"""


def _now() -> float:
    return time.time()


class Database:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")

    def init(self) -> None:
        with self.lock:
            self.conn.executescript(SCHEMA)
            self._ensure_columns()
            self.conn.commit()

    def _ensure_columns(self) -> None:
        """Add columns introduced by the whosin-compatible profile store.

        SQLite has no portable ``ADD COLUMN IF NOT EXISTS``; inspect first so
        this remains safe for existing KanadeCore databases.
        """
        wanted = {
            "count": "INTEGER NOT NULL DEFAULT 0",
            "active_hours": "TEXT NOT NULL DEFAULT '[]'",
            "group_role": "TEXT NOT NULL DEFAULT ''",
            "site_nick": "TEXT NOT NULL DEFAULT ''",
            "last_seen": "TEXT NOT NULL DEFAULT ''",
            "source": "TEXT NOT NULL DEFAULT 'local'",
        }
        existing = {row[1] for row in self.conn.execute("PRAGMA table_info(players)").fetchall()}
        for name, ddl in wanted.items():
            if name not in existing:
                self.conn.execute(f"ALTER TABLE players ADD COLUMN {name} {ddl}")

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    # ---------- settings ----------
    def get_settings(self) -> dict:
        with self.lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key='config'").fetchone()
        data = json.loads(row["value"]) if row else {}
        merged = deep_merge(DEFAULT_SETTINGS, data)
        return merged

    def save_settings(self, data: dict) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES('config', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(data, ensure_ascii=False),),
            )
            self.conn.commit()

    def patch_settings(self, patch: dict) -> dict:
        merged = deep_merge(self.get_settings(), patch)
        self.save_settings(merged)
        return merged

    # ---------- providers ----------
    def list_providers(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM providers ORDER BY is_default DESC, created_at ASC"
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["enabled"] = bool(item.get("enabled"))
            item["is_default"] = bool(item.get("is_default"))
            item["headers"] = json.loads(item.get("headers") or "{}")
            item["extra_body"] = json.loads(item.get("extra_body") or "{}")
            out.append(item)
        return out

    def get_provider(self, provider_id: str) -> dict | None:
        for item in self.list_providers():
            if item["id"] == provider_id:
                return item
        return None

    def get_default_provider(self) -> dict | None:
        providers = [p for p in self.list_providers() if p["enabled"]]
        for provider in providers:
            if provider["is_default"]:
                return provider
        return providers[0] if providers else None

    def upsert_provider(self, data: dict) -> None:
        provider_id = str(data.get("id") or "").strip()
        if not provider_id:
            raise ValueError("provider id is required")
        headers = data.get("headers") or {}
        extra_body = data.get("extra_body") or {}
        if isinstance(headers, str):
            headers = json.loads(headers or "{}")
        if isinstance(extra_body, str):
            extra_body = json.loads(extra_body or "{}")
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO providers(id, name, base_url, api_key, model, headers, extra_body, enabled, is_default, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, base_url=excluded.base_url, api_key=excluded.api_key,
                    model=excluded.model, headers=excluded.headers, extra_body=excluded.extra_body,
                    enabled=excluded.enabled, is_default=excluded.is_default
                """,
                (
                    provider_id,
                    str(data.get("name") or provider_id),
                    str(data.get("base_url") or "").rstrip("/"),
                    str(data.get("api_key") or ""),
                    str(data.get("model") or ""),
                    json.dumps(headers, ensure_ascii=False),
                    json.dumps(extra_body, ensure_ascii=False),
                    1 if data.get("enabled", True) else 0,
                    1 if data.get("is_default", False) else 0,
                    _now(),
                ),
            )
            if data.get("is_default"):
                self.conn.execute("UPDATE providers SET is_default=0 WHERE id<>?", (provider_id,))
            self.conn.commit()

    def delete_provider(self, provider_id: str) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM providers WHERE id=?", (provider_id,))
            self.conn.commit()

    def set_default_provider(self, provider_id: str) -> None:
        with self.lock:
            self.conn.execute("UPDATE providers SET is_default=0")
            self.conn.execute("UPDATE providers SET is_default=1 WHERE id=?", (provider_id,))
            self.conn.commit()

    # ---------- messages / sessions ----------
    def add_message(
        self,
        umo: str,
        platform: str,
        mtype: str,
        group_id: str,
        sender_id: str,
        sender_name: str,
        role: str,
        content: str,
    ) -> None:
        ts = _now()
        title = f"{sender_name}（{sender_id}）" if role == "user" else "小奏"
        if mtype == "group":
            title = f"群 {group_id}"
        with self.lock:
            self.conn.execute(
                "INSERT INTO messages(umo, platform, type, group_id, sender_id, sender_name, role, content, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (umo, platform, mtype, group_id, sender_id, sender_name, role, content, ts),
            )
            self.conn.execute(
                """
                INSERT INTO sessions(umo, platform, type, group_id, title, last_message_at, message_count, enabled)
                VALUES(?, ?, ?, ?, ?, ?, 1, 1)
                ON CONFLICT(umo) DO UPDATE SET
                    last_message_at=excluded.last_message_at,
                    message_count=sessions.message_count + 1,
                    title=excluded.title
                """,
                (umo, platform, mtype, group_id, title, ts),
            )
            self.conn.commit()

    def get_messages(self, umo: str, limit: int = 50) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM messages WHERE umo=? ORDER BY id DESC LIMIT ?", (umo, max(1, limit))
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def recent_messages(self, limit: int = 20) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM messages ORDER BY id DESC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def list_sessions(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM sessions ORDER BY last_message_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_session(self, umo: str) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM messages WHERE umo=?", (umo,))
            self.conn.execute("DELETE FROM sessions WHERE umo=?", (umo,))
            self.conn.commit()

    def stats(self) -> dict:
        with self.lock:
            def one(sql: str, params: tuple = ()) -> int:
                row = self.conn.execute(sql, params).fetchone()
                return int(row[0] or 0) if row else 0

            total_messages = one("SELECT COUNT(*) FROM messages")
            total_sessions = one("SELECT COUNT(*) FROM sessions")
            total_memories = one("SELECT COUNT(*) FROM memories")
            total_players = one("SELECT COUNT(*) FROM players")
            total_bookings = one("SELECT COUNT(*) FROM bookings")
            total_points = one("SELECT COUNT(*) FROM points")
            today_messages = one(
                "SELECT COUNT(*) FROM messages WHERE date(created_at,'unixepoch','localtime')=date('now','localtime')"
            )
            daily_rows = self.conn.execute(
                "SELECT date(created_at,'unixepoch','localtime') AS d, COUNT(*) AS c "
                "FROM messages GROUP BY d ORDER BY d DESC LIMIT 7"
            ).fetchall()
        daily = [{"date": row["d"], "count": int(row["c"])} for row in reversed(daily_rows)]
        return {
            "total_messages": total_messages,
            "total_sessions": total_sessions,
            "total_memories": total_memories,
            "total_players": total_players,
            "total_bookings": total_bookings,
            "total_points": total_points,
            "today_messages": today_messages,
            "daily": daily,
        }

    # ---------- memories ----------
    def add_memory(self, content: str, scope: str = "group", source: str = "manual") -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO memories(scope, content, source, created_at) VALUES(?, ?, ?, ?)",
                (scope, content, source, _now()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    # ---------- tasks ----------
    def add_task(self, **kw: Any) -> int:
        with self.lock:
            cur = self.conn.execute(
                """INSERT INTO tasks (kind, cron, run_at, name, note, target, created_by, enabled, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(kw.get("kind") or "cron"),
                    str(kw.get("cron") or ""),
                    str(kw.get("run_at") or ""),
                    str(kw.get("name") or ""),
                    str(kw.get("note") or ""),
                    str(kw.get("target") or ""),
                    str(kw.get("created_by") or ""),
                    1 if kw.get("enabled", True) else 0,
                    _now(),
                ),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def list_tasks(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (int(task_id),)).fetchone()
        return dict(row) if row else None

    def update_task(self, task_id: int, **kw: Any) -> None:
        fields = []
        values: list[Any] = []
        for key in ("kind", "cron", "run_at", "name", "note", "target", "enabled", "last_run", "last_result"):
            if key in kw:
                fields.append(f"{key} = ?")
                values.append(1 if (key == "enabled" and kw[key]) else (0 if key == "enabled" else kw[key]))
        if not fields:
            return
        values.append(int(task_id))
        with self.lock:
            self.conn.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", values)
            self.conn.commit()

    def delete_task(self, task_id: int) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM tasks WHERE id = ?", (int(task_id),))
            self.conn.commit()

    def list_memories(self, q: str = "") -> list[dict]:
        with self.lock:
            if q:
                rows = self.conn.execute(
                    "SELECT * FROM memories WHERE content LIKE ? ORDER BY id DESC", (f"%{q}%",)
                ).fetchall()
            else:
                rows = self.conn.execute("SELECT * FROM memories ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]

    def delete_memory(self, memory_id: int) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))
            self.conn.commit()

    # ---------- players ----------
    def upsert_player(self, qq: str, data: dict) -> None:
        names = data.get("names") or []
        tags = data.get("tags") or []
        notes = data.get("notes") or []
        active_hours = data.get("active_hours") or []
        try:
            count = int(data.get("count") or 0)
        except (TypeError, ValueError):
            count = 0
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO players(
                    qq, names, profile, tags, notes, site_role, is_owner, updated_at,
                    count, active_hours, group_role, site_nick, last_seen, source
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(qq) DO UPDATE SET
                    names=excluded.names, profile=excluded.profile, tags=excluded.tags,
                    notes=excluded.notes, site_role=excluded.site_role,
                    is_owner=excluded.is_owner, updated_at=excluded.updated_at,
                    count=excluded.count, active_hours=excluded.active_hours,
                    group_role=excluded.group_role, site_nick=excluded.site_nick,
                    last_seen=excluded.last_seen, source=excluded.source
                """,
                (
                    str(qq),
                    json.dumps(names, ensure_ascii=False),
                    str(data.get("profile") or ""),
                    json.dumps(tags, ensure_ascii=False),
                    json.dumps(notes, ensure_ascii=False),
                    str(data.get("site_role") or ""),
                    1 if data.get("is_owner") else 0,
                    str(data.get("updated_at") or ""),
                    count,
                    json.dumps(active_hours, ensure_ascii=False),
                    str(data.get("group_role") or ""),
                    str(data.get("site_nick") or ""),
                    str(data.get("last_seen") or ""),
                    str(data.get("source") or "local"),
                ),
            )
            self.conn.commit()

    @staticmethod
    def _decode_player(row) -> dict:
        item = dict(row)
        for key in ("names", "tags", "notes", "active_hours"):
            try:
                item[key] = json.loads(item.get(key) or "[]")
            except (TypeError, ValueError):
                item[key] = []
        item["is_owner"] = bool(item.get("is_owner"))
        item["count"] = int(item.get("count") or 0)
        return item

    def get_player(self, qq: str) -> dict | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM players WHERE qq=?", (str(qq),)).fetchone()
        if not row:
            return None
        return self._decode_player(row)

    def list_players(self, q: str = "", limit: int = 200) -> list[dict]:
        with self.lock:
            if q:
                rows = self.conn.execute(
                    "SELECT * FROM players WHERE qq LIKE ? OR names LIKE ? OR profile LIKE ? "
                    "ORDER BY is_owner DESC, qq LIMIT ?",
                    (f"%{q}%", f"%{q}%", f"%{q}%", limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM players ORDER BY is_owner DESC, qq LIMIT ?", (limit,)
                ).fetchall()
        return [self._decode_player(row) for row in rows]

    # ---------- whosin: bookings / points / presence ----------
    def list_bookings(self, limit: int = 100) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM bookings ORDER BY start_ms ASC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [dict(row) for row in rows]

    def add_booking(self, kind: str, machine: str, start_ms: int, end_ms: int, created_by: str = "") -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO bookings(kind, machine, start_ms, end_ms, created_by, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (str(kind), str(machine), int(start_ms), int(end_ms), str(created_by), _now()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def delete_booking(self, booking_id: int) -> bool:
        with self.lock:
            cur = self.conn.execute("DELETE FROM bookings WHERE id=?", (int(booking_id),))
            self.conn.commit()
            return cur.rowcount > 0

    def prune_bookings(self, before_ms: int) -> int:
        with self.lock:
            cur = self.conn.execute("DELETE FROM bookings WHERE end_ms < ?", (int(before_ms),))
            self.conn.commit()
            return cur.rowcount

    def list_points(self, limit: int = 100) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM points ORDER BY points DESC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [dict(row) for row in rows]

    def get_points(self, qq: str) -> int:
        with self.lock:
            row = self.conn.execute("SELECT points FROM points WHERE qq=?", (str(qq),)).fetchone()
        return int(row[0] or 0) if row else 0

    def add_points(self, qq: str, delta: int) -> int:
        with self.lock:
            self.conn.execute(
                "INSERT INTO points(qq, points, updated_at) VALUES(?, ?, ?) "
                "ON CONFLICT(qq) DO UPDATE SET points=points.points + excluded.points, "
                "updated_at=excluded.updated_at",
                (str(qq), int(delta), _now()),
            )
            self.conn.commit()
            row = self.conn.execute("SELECT points FROM points WHERE qq=?", (str(qq),)).fetchone()
        return int(row[0] or 0) if row else 0

    def delete_points(self, qq: str) -> bool:
        with self.lock:
            cur = self.conn.execute("DELETE FROM points WHERE qq=?", (str(qq),))
            self.conn.commit()
            return cur.rowcount > 0

    def get_state(self, key: str, default=None):
        with self.lock:
            row = self.conn.execute("SELECT value FROM presence_state WHERE key=?", (str(key),)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row[0])
        except (TypeError, ValueError):
            return default

    def set_state(self, key: str, value) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO presence_state(key, value, updated_at) VALUES(?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (str(key), json.dumps(value, ensure_ascii=False), _now()),
            )
            self.conn.commit()

    # ---------- audit ----------
    def add_audit(self, umo: str, sender: str, tool: str, args: str, result: str) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO audit(ts, umo, sender, tool, args, result) VALUES(?, ?, ?, ?, ?, ?)",
                (_now(), umo, sender, tool, args[:4000], result[:4000]),
            )
            self.conn.commit()

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- auth ----------
    def create_auth(self, token: str, ttl: int = 7 * 86400) -> None:
        now = _now()
        with self.lock:
            self.conn.execute(
                "INSERT INTO auth_sessions(token, created_at, expires_at) VALUES(?, ?, ?)",
                (token, now, now + ttl),
            )
            self.conn.commit()

    def get_auth(self, token: str) -> dict | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM auth_sessions WHERE token=?", (token,)
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) < _now():
                self.conn.execute("DELETE FROM auth_sessions WHERE token=?", (token,))
                self.conn.commit()
                return None
        return dict(row)

    def delete_auth(self, token: str) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM auth_sessions WHERE token=?", (token,))
            self.conn.commit()


    # ---------- tickets ----------
    def add_ticket(self, qq: str, nick: str, group_id: str, raw: str, summary: str, day: str) -> int:
        with self.lock:
            cur = self.conn.execute(
                """INSERT INTO tickets (qq, nick, group_id, raw, summary, day, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (str(qq), str(nick or ""), str(group_id or ""), str(raw or ""), str(summary or ""), str(day), _now()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def list_tickets(self, day: str = "", limit: int = 200) -> list[dict]:
        sql = "SELECT * FROM tickets"
        params: tuple = ()
        if day:
            sql += " WHERE day = ?"
            params = (str(day),)
        sql += " ORDER BY id ASC LIMIT ?"
        params += (int(limit),)
        with self.lock:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def ticket_days(self, limit: int = 30) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT day, COUNT(*) AS total, MAX(created_at) AS latest FROM tickets GROUP BY day ORDER BY day DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_tickets(self, day: str) -> int:
        with self.lock:
            cur = self.conn.execute("DELETE FROM tickets WHERE day = ?", (str(day),))
            self.conn.commit()
            return cur.rowcount

    def get_digest(self, day: str) -> dict | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM ticket_digests WHERE day = ?", (str(day),)).fetchone()
        return dict(row) if row else None

    def latest_pending_digest(self, group_id: str = "") -> dict | None:
        sql = "SELECT * FROM ticket_digests WHERE status = 'pending'"
        params: tuple = ()
        if group_id:
            sql += " AND group_id = ?"
            params = (str(group_id),)
        sql += " ORDER BY day DESC LIMIT 1"
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def list_digests(self, limit: int = 30, status: str = "") -> list[dict]:
        sql = "SELECT * FROM ticket_digests"
        params: tuple = ()
        if status:
            sql += " WHERE status = ?"
            params = (str(status),)
        sql += " ORDER BY day DESC LIMIT ?"
        params += (int(limit),)
        with self.lock:
            rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def create_digest(self, day: str, group_id: str) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO ticket_digests (day, group_id, status, created_at) VALUES (?, ?, 'pending', ?)"
                " ON CONFLICT(day) DO UPDATE SET group_id=excluded.group_id",
                (str(day), str(group_id or ""), _now()),
            )
            self.conn.commit()
            row = self.conn.execute("SELECT id FROM ticket_digests WHERE day = ?", (str(day),)).fetchone()
            return int(row[0]) if row else int(cur.lastrowid or 0)

    def bump_digest(self, day: str) -> None:
        with self.lock:
            self.conn.execute(
                "UPDATE ticket_digests SET reminder_count = reminder_count + 1, last_sent_at = ? WHERE day = ?",
                (_now(), str(day)),
            )
            self.conn.commit()

    def mark_digest_sent(self, day: str) -> None:
        with self.lock:
            self.conn.execute("UPDATE ticket_digests SET last_sent_at = ? WHERE day = ?", (_now(), str(day)))
            self.conn.commit()

    def ack_digest(self, day: str, qq: str) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE ticket_digests SET status='acked', acked_by=?, acked_at=? WHERE day=? AND status='pending'",
                (str(qq), _now(), str(day)),
            )
            self.conn.commit()
            return cur.rowcount > 0

    def archive_digest(self, day: str) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE ticket_digests SET status='archived', archived_at=? WHERE day=?",
                (_now(), str(day)),
            )
            self.conn.commit()
            return cur.rowcount > 0

    def delete_digest(self, day: str) -> bool:
        with self.lock:
            cur = self.conn.execute("DELETE FROM ticket_digests WHERE day = ?", (str(day),))
            self.conn.commit()
            return cur.rowcount > 0
