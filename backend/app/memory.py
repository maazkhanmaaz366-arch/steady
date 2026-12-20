"""Small, bounded, per-browser study memory backed by SQLite."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.settings import MEMORY_DB_PATH

WINDOW_MESSAGES = 6  # three exchanges plus a short study-state summary


class StudyMemory:
    def __init__(self, path: str = MEMORY_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS study_sessions (
                session_id TEXT PRIMARY KEY,
                summary TEXT NOT NULL DEFAULT '',
                preferences TEXT NOT NULL DEFAULT '{}',
                mind TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS study_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(session_id) REFERENCES study_sessions(session_id) ON DELETE CASCADE
            )""")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def load(self, session_id: str) -> dict[str, Any]:
        with self._connect() as db:
            session = db.execute("SELECT * FROM study_sessions WHERE session_id=?", (session_id,)).fetchone()
            messages = db.execute(
                "SELECT role,content FROM study_messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id, WINDOW_MESSAGES),
            ).fetchall()
            count = db.execute("SELECT COUNT(*) FROM study_messages WHERE session_id=?", (session_id,)).fetchone()[0]
        if not session:
            return {"summary": "", "preferences": {}, "mind": {}, "history": [], "message_count": 0}
        return {
            "summary": session["summary"],
            "preferences": json.loads(session["preferences"] or "{}"),
            "mind": json.loads(session["mind"] or "{}"),
            "history": [{"role": row["role"], "content": row["content"]} for row in reversed(messages)],
            "message_count": int(count),
        }

    def save_turn(
        self, session_id: str, user_message: str, reply: str,
        mind: dict[str, Any], preferences: dict[str, Any], prior_history: list[dict[str, str]] | None = None,
    ) -> None:
        # Summary stores only the active study area and next step, never inferred
        # stress, emotion, safety flags, or other psychological scores.
        topic = str(mind.get("student", {}).get("topic", "study"))[:64]
        goal = str(mind.get("goal", {}).get("text", ""))[:120]
        summary = f"Study area: {topic}. Current next step: {goal}" if goal else f"Study area: {topic}."
        safe_mind = {"goal": mind.get("goal", {}), "student": {"topic": topic}}
        with self._connect() as db:
            old_count = db.execute("SELECT COUNT(*) FROM study_messages WHERE session_id=?", (session_id,)).fetchone()[0]
            db.execute(
                """INSERT INTO study_sessions(session_id,summary,preferences,mind,updated_at)
                   VALUES(?,?,?,?,CURRENT_TIMESTAMP)
                   ON CONFLICT(session_id) DO UPDATE SET summary=excluded.summary,
                     preferences=excluded.preferences,mind=excluded.mind,updated_at=CURRENT_TIMESTAMP""",
                (session_id, summary, json.dumps(preferences, ensure_ascii=False), json.dumps(safe_mind, ensure_ascii=False)),
            )
            if old_count == 0 and prior_history:
                seed = [
                    (session_id, turn["role"], str(turn.get("content", ""))[:1200])
                    for turn in prior_history[-WINDOW_MESSAGES:]
                    if turn.get("role") in {"user", "assistant"} and turn.get("content")
                ]
                db.executemany("INSERT INTO study_messages(session_id,role,content) VALUES(?,?,?)", seed)
            db.executemany(
                "INSERT INTO study_messages(session_id,role,content) VALUES(?,?,?)",
                [(session_id, "user", user_message[:1200]), (session_id, "assistant", reply[:900])],
            )
            db.execute(
                """DELETE FROM study_messages WHERE session_id=? AND id NOT IN
                   (SELECT id FROM study_messages WHERE session_id=? ORDER BY id DESC LIMIT ?)""",
                (session_id, session_id, WINDOW_MESSAGES),
            )

    def update_preferences(self, session_id: str, preferences: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute(
                """INSERT INTO study_sessions(session_id,preferences) VALUES(?,?)
                   ON CONFLICT(session_id) DO UPDATE SET preferences=excluded.preferences,
                     updated_at=CURRENT_TIMESTAMP""",
                (session_id, json.dumps(preferences, ensure_ascii=False)),
            )

    def clear(self, session_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM study_messages WHERE session_id=?", (session_id,))
            db.execute("DELETE FROM study_sessions WHERE session_id=?", (session_id,))


study_memory = StudyMemory()
