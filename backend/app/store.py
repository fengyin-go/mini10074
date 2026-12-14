"""业务记录与操作回执的持久化。

一次写事务会锁定并载入全部模块的记录，业务服务在事务里跨模块读写，
提交时把所有模块一起落库；任何一条校验失败都在事务内抛出，整批写入都不会生效。
回执表按「模块 + 单据 + 动作 + 请求号」去重，同一个请求号重复送达只会生效一次。
"""

from __future__ import annotations

from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading

from app.seed import SEED_ROWS


class ConflictError(RuntimeError):
    """事务内业务校验失败：整批写入回滚，调用方拿到可读原因。"""


class Store:
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active: ContextVar[tuple[sqlite3.Connection, dict[str, list[dict]]] | None] = ContextVar(
            "workbench_transaction", default=None)
        self._lock = threading.RLock()
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts ("
                "key TEXT PRIMARY KEY, module TEXT NOT NULL, entry_id INTEGER NOT NULL,"
                " action TEXT NOT NULL, operator TEXT NOT NULL, payload TEXT NOT NULL,"
                " created_at TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [(name, json.dumps(rows, ensure_ascii=False)) for name, rows in SEED_ROWS.items()],
            )

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def transaction(self):
        """锁定并载入全部模块；正常退出时整体提交，抛出异常时整体回滚。

        回执读写必须复用同一个连接：事务已经持有写锁，另开连接会互相等锁。
        """
        with self._lock:
            with closing(self.connect()) as db:
                db.execute("BEGIN IMMEDIATE")
                snapshot = {name: self._read(db, name) for name in self.module_names()}
                token = self.active.set((db, snapshot))
                try:
                    yield snapshot
                except Exception:
                    db.rollback()
                    raise
                else:
                    for name, records in snapshot.items():
                        db.execute(
                            "UPDATE modules SET records=? WHERE name=?",
                            (json.dumps(records, ensure_ascii=False), name),
                        )
                    db.commit()
                finally:
                    self.active.reset(token)

    @staticmethod
    def _read(db: sqlite3.Connection, module: str) -> list[dict]:
        row = db.execute("SELECT records FROM modules WHERE name=?", (module,)).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self) -> list[str]:
        return sorted(SEED_ROWS)

    def _connection(self) -> tuple[sqlite3.Connection, bool]:
        """返回当前事务连接；不在事务里时临时开一个连接并标记需要关闭。"""
        active = self.active.get()
        if active is not None:
            return active[0], False
        return self.connect(), True

    def rows(self, module: str) -> list[dict]:
        snapshot = self.active.get()
        if snapshot is not None:
            return snapshot[1][module]
        with closing(self.connect()) as db:
            return self._read(db, module)

    def find(self, module: str, entry_id: int) -> dict | None:
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def find_by(self, module: str, field: str, value: object) -> dict | None:
        return next(
            (row for row in self.rows(module) if str(row.get(field, "")) == str(value)),
            None,
        )

    def where(self, module: str, **conditions: object) -> list[dict]:
        """按字段等值筛出记录；值为 None 时表示该字段为空字符串。"""
        result = self.rows(module)
        for field, expected in conditions.items():
            if expected is None:
                result = [row for row in result if not str(row.get(field, "")).strip()]
            else:
                result = [row for row in result if str(row.get(field, "")) == str(expected)]
        return result

    def next_id(self, module: str) -> int:
        return max((int(row.get("id", 0)) for row in self.rows(module)), default=0) + 1

    def append(self, module: str, record: dict) -> dict:
        record["id"] = self.next_id(module)
        record.setdefault("version", 1)
        self.rows(module).append(record)
        return record

    def receipt(self, key: str) -> dict | None:
        db, owned = self._connection()
        try:
            return self._receipt(db, key)
        finally:
            if owned:
                db.close()

    @staticmethod
    def _receipt(db: sqlite3.Connection, key: str) -> dict | None:
        row = db.execute(
            "SELECT module, entry_id, action, operator, payload, created_at"
            " FROM receipts WHERE key=?",
            (key,),
        ).fetchone()
        if not row:
            return None
        return {
            "key": key,
            "module": row[0],
            "entry_id": row[1],
            "action": row[2],
            "operator": row[3],
            "payload": json.loads(row[4]),
            "created_at": row[5],
        }

    def save_receipt(self, key: str, module: str, entry_id: int, action: str,
                     operator: str, payload: dict) -> None:
        db, owned = self._connection()
        try:
            db.execute(
                "INSERT OR REPLACE INTO receipts VALUES (?,?,?,?,?,?,?)",
                (key, module, entry_id, action, operator,
                 json.dumps(payload, ensure_ascii=False),
                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
            if owned:
                db.commit()
        finally:
            if owned:
                db.close()

    def receipts_for(self, module: str, entry_id: int) -> list[dict]:
        db, owned = self._connection()
        try:
            rows = db.execute(
                "SELECT key, action, operator, payload, created_at FROM receipts"
                " WHERE module=? AND entry_id=? ORDER BY created_at, key",
                (module, entry_id),
            ).fetchall()
        finally:
            if owned:
                db.close()
        return [
            {
                "key": row[0],
                "action": row[1],
                "operator": row[2],
                "payload": json.loads(row[3]),
                "created_at": row[4],
            }
            for row in rows
        ]

    def overview(self) -> dict:
        modules = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append(
                dict(
                    name=name,
                    created=len(rows),
                    pending=sum(bool(row.get("pending")) for row in rows),
                    abnormal=sum(bool(row.get("abnormal")) for row in rows),
                )
            )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
