"""
LONG-TERM MEMORY
----------------
Persists to disk (SQLite) and survives across sessions.
Phase 3 additions:
  - Junior performance tracking: detects repeated blockers, security patterns
  - Project history: open items, decisions, milestones
  - get_junior_history() / get_project_history(): agents call these before acting
    so they have cross-session context ("Arjun was blocked 3 times this week")
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "memory.db"


class LongTermMemory:
    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(exist_ok=True)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._bootstrap()

    def _bootstrap(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS facts (
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                category   TEXT NOT NULL,
                summary    TEXT NOT NULL,
                metadata   TEXT,
                created_at TEXT NOT NULL
            );

            -- Phase 3: junior history across sessions
            CREATE TABLE IF NOT EXISTS junior_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                junior      TEXT NOT NULL,
                event_type  TEXT NOT NULL,
                detail      TEXT NOT NULL,
                project     TEXT,
                created_at  TEXT NOT NULL
            );

            -- Phase 3: project history — decisions, milestones, open items
            CREATE TABLE IF NOT EXISTS project_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                project     TEXT NOT NULL,
                event_type  TEXT NOT NULL,
                detail      TEXT NOT NULL,
                created_at  TEXT NOT NULL
            );

            -- Phase 3: meeting action items
            CREATE TABLE IF NOT EXISTS action_items (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting      TEXT NOT NULL,
                owner        TEXT NOT NULL,
                action       TEXT NOT NULL,
                due_date     TEXT,
                status       TEXT DEFAULT 'open',
                created_at   TEXT NOT NULL
            );
        """)
        self._conn.commit()

    # --- Key/value store ---

    def remember(self, key: str, value) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO facts (key, value, updated_at) VALUES (?, ?, ?)",
            (key, json.dumps(value), datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def recall(self, key: str, default=None):
        row = self._conn.execute(
            "SELECT value FROM facts WHERE key = ?", (key,)
        ).fetchone()
        return json.loads(row["value"]) if row else default

    def forget(self, key: str) -> None:
        self._conn.execute("DELETE FROM facts WHERE key = ?", (key,))
        self._conn.commit()

    # --- General event log ---

    def log_event(self, category: str, summary: str, metadata: dict = None) -> None:
        self._conn.execute(
            "INSERT INTO events (category, summary, metadata, created_at) VALUES (?, ?, ?, ?)",
            (category, summary, json.dumps(metadata or {}), datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def recent_events(self, category: str = None, limit: int = 20) -> list[dict]:
        if category:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE category = ? ORDER BY created_at DESC LIMIT ?",
                (category, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM events ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Junior history (Phase 3) ---

    def log_junior_event(self, junior: str, event_type: str, detail: str, project: str = None) -> None:
        """
        event_type: "blocked", "security_issue", "mr_rejected", "mr_approved",
                    "task_completed", "unblocked", "guidance_sent"
        """
        self._conn.execute(
            "INSERT INTO junior_history (junior, event_type, detail, project, created_at) VALUES (?, ?, ?, ?, ?)",
            (junior.lower(), event_type, detail, project, datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def get_junior_history(self, junior: str, limit: int = 10) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM junior_history WHERE junior = ? ORDER BY created_at DESC LIMIT ?",
            (junior.lower(), limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_junior_pattern_summary(self, junior: str) -> str:
        """
        Returns a human-readable pattern summary for a junior.
        Agents use this as context before deciding how to handle that junior.
        """
        history = self.get_junior_history(junior, limit=20)
        if not history:
            return f"No history found for {junior}."

        counts: dict[str, int] = {}
        for h in history:
            counts[h["event_type"]] = counts.get(h["event_type"], 0) + 1

        lines = [f"History for {junior} (last {len(history)} events):"]
        for event_type, count in sorted(counts.items(), key=lambda x: -x[1]):
            lines.append(f"  {event_type}: {count}x")

        recent = history[:3]
        lines.append("Recent:")
        for r in recent:
            lines.append(f"  [{r['created_at'][:10]}] {r['event_type']} — {r['detail'][:80]}")

        return "\n".join(lines)

    # --- Project history (Phase 3) ---

    def log_project_event(self, project: str, event_type: str, detail: str) -> None:
        """
        event_type: "decision", "milestone", "incident", "client_feedback", "open_item"
        """
        self._conn.execute(
            "INSERT INTO project_history (project, event_type, detail, created_at) VALUES (?, ?, ?, ?)",
            (project, event_type, detail, datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def get_project_history(self, project: str, limit: int = 10) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM project_history WHERE project = ? ORDER BY created_at DESC LIMIT ?",
            (project, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    # --- Action items (Phase 3 — Meeting Agent) ---

    def add_action_item(self, meeting: str, owner: str, action: str, due_date: str = None) -> int:
        cur = self._conn.execute(
            "INSERT INTO action_items (meeting, owner, action, due_date, created_at) VALUES (?, ?, ?, ?, ?)",
            (meeting, owner, action, due_date, datetime.utcnow().isoformat()),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_open_action_items(self, owner: str = None) -> list[dict]:
        if owner:
            rows = self._conn.execute(
                "SELECT * FROM action_items WHERE status = 'open' AND owner = ? ORDER BY created_at DESC",
                (owner,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM action_items WHERE status = 'open' ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def close_action_item(self, item_id: int) -> None:
        self._conn.execute(
            "UPDATE action_items SET status = 'done' WHERE id = ?", (item_id,)
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
