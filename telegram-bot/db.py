# -*- coding: utf-8 -*-
"""Хранилище заявок: SQLite без ORM, чтобы проект запускался одной командой."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class Request:
    """Одна заявка из базы."""

    id: int
    user_id: int
    username: str | None
    name: str
    phone: str
    comment: str
    created_at: str


class Storage:
    """Обёртка над SQLite: создаёт таблицу и хранит заявки."""

    def __init__(self, path: str | Path = "data/bot.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                comment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def add(self, user_id: int, username: str | None, name: str, phone: str, comment: str) -> int:
        """Сохраняет заявку и возвращает её номер."""
        cursor = self._conn.execute(
            "INSERT INTO requests (user_id, username, name, phone, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, name, phone, comment, datetime.now().strftime("%d.%m.%Y %H:%M")),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def recent(self, limit: int = 10) -> list[Request]:
        rows = self._conn.execute("SELECT * FROM requests ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [Request(**dict(row)) for row in rows]

    def count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0])

    def close(self) -> None:
        self._conn.close()
