from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Any

from .config import DATABASE_PATH, ensure_dirs


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    ensure_dirs()
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS repositories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repository_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                mime_type TEXT DEFAULT '',
                chars INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(repository_id) REFERENCES repositories(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repository_id INTEGER NOT NULL,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                token_cache TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(repository_id) REFERENCES repositories(id) ON DELETE CASCADE,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                mode TEXT NOT NULL,
                model_key TEXT DEFAULT '',
                repository_id INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY(repository_id) REFERENCES repositories(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model_key TEXT DEFAULT '',
                latency_ms INTEGER DEFAULT 0,
                score REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS battles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mode TEXT NOT NULL,
                evaluation_mode TEXT DEFAULT 'scored',
                repository_id INTEGER,
                prompt TEXT NOT NULL,
                winner_model TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(repository_id) REFERENCES repositories(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS battle_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                model_key TEXT NOT NULL,
                answer TEXT NOT NULL,
                latency_ms INTEGER NOT NULL,
                avg_score REAL DEFAULT 0,
                error TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(battle_id) REFERENCES battles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS battle_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                battle_id INTEGER NOT NULL,
                target_model TEXT NOT NULL,
                judge_model TEXT NOT NULL,
                score INTEGER NOT NULL,
                justification TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(battle_id) REFERENCES battles(id) ON DELETE CASCADE
            );
            """
        )

        # Migración ligera para bases ya creadas antes del selector de calificación.
        battle_columns = [row[1] for row in conn.execute("PRAGMA table_info(battles)").fetchall()]
        if "evaluation_mode" not in battle_columns:
            conn.execute("ALTER TABLE battles ADD COLUMN evaluation_mode TEXT DEFAULT 'scored'")


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) or {} for row in rows]
