# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Durable task evidence and conversation references for Compile."""

import json
import logging
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


class CompileHistory:
    def __init__(self, root: Path):
        self.path = root.expanduser() / "history.sqlite3"

    @contextmanager
    def _connection(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS tasks ("
                    "task_id TEXT PRIMARY KEY, conversation_id TEXT, evidence TEXT NOT NULL)"
                )
                db.execute("CREATE INDEX IF NOT EXISTS tasks_by_conversation ON tasks(conversation_id)")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS discussion ("
                    "conversation_id TEXT PRIMARY KEY, program_id TEXT NOT NULL, version TEXT)"
                )
                yield db
        except sqlite3.Error as error:
            raise OSError(f"Cannot access Compile history {self.path}: {error}") from error

    def record(self, source):
        evidence = {key: getattr(source, key) for key in ("id", "query", "conversation_id", "calls", "answer")}
        with self._connection() as db:
            db.execute(
                "INSERT INTO tasks(task_id, conversation_id, evidence) VALUES (?, ?, ?) "
                "ON CONFLICT(task_id) DO UPDATE SET evidence=excluded.evidence",
                (source.id, source.conversation_id, json.dumps(evidence, ensure_ascii=True)),
            )

    def latest(self, task_id=None, conversation_id=None):
        if not self.path.is_file():
            return None
        sql, args = "SELECT evidence FROM tasks", ()
        if task_id is not None:
            sql, args = sql + " WHERE task_id=?", (task_id,)
        elif conversation_id is not None:
            sql, args = sql + " WHERE conversation_id=?", (conversation_id,)
        with self._connection() as db:
            row = db.execute(sql + " ORDER BY rowid DESC LIMIT 1", args).fetchone()
        return json.loads(row[0]) if row is not None else None

    def has_source(self, conversation_id):
        if not self.path.is_file():
            return False
        with self._connection() as db:
            if conversation_id is None:
                return db.execute("SELECT 1 FROM tasks LIMIT 1").fetchone() is not None
            return (
                db.execute("SELECT 1 FROM tasks WHERE conversation_id=? LIMIT 1", (conversation_id,)).fetchone()
                is not None
            )

    def discuss(self, conversation_id, program_id, version=None):
        if not conversation_id or not program_id:
            return
        try:
            with self._connection() as db:
                db.execute(
                    "INSERT INTO discussion VALUES (?, ?, ?) ON CONFLICT(conversation_id) DO UPDATE SET "
                    "program_id=excluded.program_id, version=excluded.version",
                    (conversation_id, program_id, version),
                )
        except OSError:
            # Losing a conversation pointer does not invalidate the completed publication or execution.
            logger.warning("Could not save the discussed Compile method", exc_info=True)

    def discussion(self, conversation_id):
        if not conversation_id or not self.path.is_file():
            return None
        with self._connection() as db:
            row = db.execute(
                "SELECT program_id, version FROM discussion WHERE conversation_id=?", (conversation_id,)
            ).fetchone()
        if row is None:
            return None
        return {"program_id": row[0], "version": row[1]}

    def discussed(self, conversation_id):
        reference = self.discussion(conversation_id)
        return reference["program_id"] if reference else None
