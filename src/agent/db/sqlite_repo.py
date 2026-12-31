"""SQLite is owned by the server event loop. Keep legacy tables untouched."""

import json
import sqlite3
import time
from pathlib import Path
from uuid import uuid4


def uid():
    return uuid4().hex


class Store:
    def __init__(self, path: str):
        Path(path).parent.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS projects(root TEXT PRIMARY KEY, opened REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS threads(
                id TEXT PRIMARY KEY, root TEXT NOT NULL REFERENCES projects(root),
                title TEXT NOT NULL, pinned INTEGER DEFAULT 0, archived INTEGER DEFAULT 0,
                updated REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS thread_project ON threads(root,updated);
            CREATE TABLE IF NOT EXISTS turns(
                id TEXT PRIMARY KEY, thread TEXT REFERENCES threads(id) ON DELETE CASCADE,
                data TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS turn_thread ON turns(thread);
            CREATE TABLE IF NOT EXISTS schedules(
                id TEXT PRIMARY KEY, root TEXT REFERENCES projects(root),
                name TEXT, spec TEXT, minutes INTEGER, due REAL, enabled INTEGER,
                last_thread TEXT
            );
        """)
        for row in self.db.execute(
            "SELECT data,thread FROM turns WHERE json_extract(data,'$.status') IN ('running','waiting')"
        ).fetchall():
            turn = json.loads(row["data"])
            turn.update(status="stopped", error="本地服务已重启，任务中断。", approval=None)
            self.save(row["thread"], turn)

    def open(self, root):
        self.db.execute(
            "INSERT INTO projects VALUES (?,?) ON CONFLICT(root) DO UPDATE SET opened=excluded.opened",
            (root, time.time()),
        )

    def projects(self):
        return [r[0] for r in self.db.execute("SELECT root FROM projects ORDER BY opened DESC")]

    def new(self, root, title):
        key = uid()
        self.db.execute(
            "INSERT INTO threads (id,root,title,updated) VALUES (?,?,?,?)",
            (key, root, title, time.time()),
        )
        return key

    def threads(self, root, query=""):
        return [
            dict(row)
            for row in self.db.execute(
                """
            SELECT t.*, (SELECT json_extract(data, '$.status') FROM turns
                WHERE thread=t.id ORDER BY rowid DESC LIMIT 1) AS status
            FROM threads t WHERE t.root=? AND
            (?='' OR instr(lower(title),lower(?)) OR EXISTS(
                SELECT 1 FROM turns WHERE thread=t.id AND
                (instr(lower(json_extract(data,'$.message')),lower(?)) OR
                 instr(lower(json_extract(data,'$.content')),lower(?)))))
            ORDER BY pinned DESC,updated DESC
        """,
                (root, query, query, query, query),
            )
        ]

    def check(self, root, key):
        row = self.db.execute("SELECT * FROM threads WHERE root=? AND id=?", (root, key)).fetchone()
        if not row:
            raise ValueError("未找到该项目的会话")
        return dict(row)

    def update(self, key, title=None, pinned=None, archived=None):
        self.db.execute(
            """UPDATE threads SET title=coalesce(?,title),
            pinned=coalesce(?,pinned),archived=coalesce(?,archived) WHERE id=?""",
            (title, pinned, archived, key),
        )

    def delete(self, key):
        self.db.execute("DELETE FROM threads WHERE id=?", (key,))

    def save(self, key, turn):
        self.db.execute(
            """INSERT INTO turns VALUES(?,?,?)
            ON CONFLICT(id) DO UPDATE SET data=excluded.data""",
            (turn["id"], key, json.dumps(turn, ensure_ascii=False)),
        )
        self.db.execute("UPDATE threads SET updated=? WHERE id=?", (time.time(), key))

    def turns(self, key):
        return [
            json.loads(r[0])
            for r in self.db.execute("SELECT data FROM turns WHERE thread=? ORDER BY rowid", (key,))
        ]

    def fork(self, root, key, through):
        info = self.check(root, key)
        turns = self.turns(key)
        if through and not any(t["id"] == through for t in turns):
            raise ValueError("找不到分叉点")
        forked = self.new(root, info["title"] + " · 分支")
        for t in turns:
            original, t["id"] = t["id"], uid()
            self.save(forked, t)
            if original == through:
                break
        return forked

    def add_schedule(self, root, name, spec, minutes):
        key = uid()
        self.db.execute(
            "INSERT INTO schedules VALUES(?,?,?,?,?,?,1,NULL)",
            (
                key,
                root,
                name,
                json.dumps(spec, ensure_ascii=False),
                minutes,
                time.time() + minutes * 60,
            ),
        )
        return key

    def schedules(self, root=None):
        sql = "SELECT * FROM schedules WHERE "
        rows = (
            self.db.execute(sql + "root=? ORDER BY rowid DESC", (root,))
            if root
            else self.db.execute(sql + "enabled=1 AND due<=?", (time.time(),))
        )
        return [{**dict(row), "spec": json.loads(row["spec"])} for row in rows]

    def enable_schedule(self, root, key, enabled):
        self.db.execute(
            "UPDATE schedules SET enabled=?,due=?+minutes*60 WHERE root=? AND id=?",
            (enabled, time.time(), root, key),
        )

    def launched(self, key, thread):
        self.db.execute(
            "UPDATE schedules SET last_thread=?,due=?+minutes*60 WHERE id=?",
            (thread, time.time(), key),
        )

    def delete_schedule(self, root, key):
        self.db.execute("DELETE FROM schedules WHERE root=? AND id=?", (root, key))
