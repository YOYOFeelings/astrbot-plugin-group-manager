"""
数据库管理器 - SQLite 统一数据访问层 (v1.2.0)

采用 SQLite 存储所有结构化数据，提供高性能并发访问。
- 使用 WAL 模式提升并发读写性能
- 使用连接池与线程局部存储避免锁竞争
- 自动建表、自动迁移、提供 JSON 兼容接口
"""

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

from astrbot.api import logger

from .base import PLUGIN_NAME, DATA_DIR

DB_FILE = os.path.join(DATA_DIR, "group_manager.db")


SCHEMA_SQL = """
-- 通用键值表（用于配置、临时数据等）
CREATE TABLE IF NOT EXISTS kv_store (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- 管理员表（替代 admins.json）
CREATE TABLE IF NOT EXISTS admins (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    user_name TEXT DEFAULT '',
    created_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_admins_group ON admins(group_id);

-- 管理员会话（私信/群聊会话ID）
CREATE TABLE IF NOT EXISTS admin_sessions (
    user_id TEXT PRIMARY KEY,
    session_data TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- 打卡数据
CREATE TABLE IF NOT EXISTS checkin_users (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_checkin_group ON checkin_users(group_id);

-- 睡眠会话
CREATE TABLE IF NOT EXISTS sleep_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    data_json TEXT NOT NULL,
    sleep_time INTEGER NOT NULL,
    wake_time INTEGER,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sleep_group_user ON sleep_sessions(group_id, user_id);
CREATE INDEX IF NOT EXISTS idx_sleep_sleep_time ON sleep_sessions(sleep_time);

-- 睡眠用户统计
CREATE TABLE IF NOT EXISTS sleep_user_stats (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);

-- 睡眠全局信息（next_id 等）
CREATE TABLE IF NOT EXISTS sleep_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 统计 - 群活跃用户
CREATE TABLE IF NOT EXISTS stat_active_users (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_active_group ON stat_active_users(group_id);

-- 统计 - 每日活跃
CREATE TABLE IF NOT EXISTS stat_daily_active (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    date TEXT NOT NULL,
    PRIMARY KEY (group_id, user_id, date)
);
CREATE INDEX IF NOT EXISTS idx_daily_date ON stat_daily_active(date);

-- 统计 - 入群记录
CREATE TABLE IF NOT EXISTS stat_join_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    user_name TEXT,
    joined_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_join_group_time ON stat_join_records(group_id, joined_at);

-- 举报
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL,
    reporter_id TEXT NOT NULL,
    reporter_name TEXT,
    target_id TEXT NOT NULL,
    target_name TEXT,
    reason TEXT,
    status TEXT DEFAULT 'pending',
    handler_id TEXT,
    handler_name TEXT,
    handle_action TEXT,
    handle_note TEXT,
    created_at INTEGER NOT NULL,
    handled_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_reports_group ON reports(group_id);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status);
CREATE INDEX IF NOT EXISTS idx_reports_target ON reports(target_id);

-- 敏感词（全局）
CREATE TABLE IF NOT EXISTS sensitive_global_words (
    word TEXT PRIMARY KEY,
    created_at INTEGER NOT NULL
);

-- 敏感词（分群）
CREATE TABLE IF NOT EXISTS sensitive_group_words (
    group_id TEXT NOT NULL,
    word TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, word)
);

-- 敏感词 - 违规计数
CREATE TABLE IF NOT EXISTS sensitive_violations (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    last_violation INTEGER,
    PRIMARY KEY (group_id, user_id)
);

-- 敏感词 - 白名单
CREATE TABLE IF NOT EXISTS sensitive_whitelist (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);

-- 敏感词 - 黑名单
CREATE TABLE IF NOT EXISTS sensitive_blacklist (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_id)
);

-- 私信分层配置
CREATE TABLE IF NOT EXISTS private_config_groups (
    group_id TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

-- 系统日志
CREATE TABLE IF NOT EXISTS system_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp INTEGER NOT NULL,
    level TEXT NOT NULL,
    log_type TEXT NOT NULL,
    message TEXT,
    source TEXT
);
CREATE INDEX IF NOT EXISTS idx_logs_time ON system_logs(timestamp);
CREATE INDEX IF NOT EXISTS idx_logs_level ON system_logs(level);
CREATE INDEX IF NOT EXISTS idx_logs_type ON system_logs(log_type);

-- 私有配置存储（模块可任意使用）
CREATE TABLE IF NOT EXISTS plugin_kv (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (namespace, key)
);
"""


class DBManager:
    """SQLite 统一数据访问管理器（单例）"""

    _instance: Optional["DBManager"] = None
    _instance_lock = threading.Lock()

    def __init__(self, db_path: str = DB_FILE):
        self.db_path = db_path
        Path(os.path.dirname(db_path)).mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_lock = threading.Lock()
        self._initialized = False
        self._init_db()

    @classmethod
    def instance(cls) -> "DBManager":
        """获取单例"""
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls(DB_FILE)
        return cls._instance

    def _get_conn(self) -> sqlite3.Connection:
        """获取线程局部连接"""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(
                self.db_path,
                timeout=30.0,
                isolation_level=None,  # 自动提交模式
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row
            # 性能优化
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA temp_store=MEMORY;")
            conn.execute("PRAGMA cache_size=-20000;")
            conn.execute("PRAGMA foreign_keys=ON;")
            self._local.conn = conn
        return conn

    @contextmanager
    def transaction(self):
        """事务上下文"""
        conn = self._get_conn()
        try:
            conn.execute("BEGIN")
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    @contextmanager
    def cursor(self):
        """游标上下文"""
        conn = self._get_conn()
        cur = conn.cursor()
        try:
            yield cur
        finally:
            cur.close()

    def _init_db(self):
        """初始化数据库结构"""
        with self._init_lock:
            if self._initialized:
                return
            try:
                conn = self._get_conn()
                conn.executescript(SCHEMA_SQL)
                self._initialized = True
                logger.info(f"[{PLUGIN_NAME}] SQLite 数据库初始化完成: {self.db_path}")
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] SQLite 初始化失败: {e}")
                raise

    # ==================== 通用 KV 操作 ====================

    def kv_set(self, key: str, value: Any):
        """设置 KV 值（自动 JSON 序列化）"""
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO kv_store (key, value, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(value, ensure_ascii=False), now),
            )

    def kv_get(self, key: str, default: Any = None) -> Any:
        """获取 KV 值"""
        with self.cursor() as cur:
            row = cur.execute("SELECT value FROM kv_store WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except Exception:
                return default

    def kv_delete(self, key: str):
        """删除 KV"""
        with self.cursor() as cur:
            cur.execute("DELETE FROM kv_store WHERE key = ?", (key,))

    # ==================== 命名空间 KV（多模块使用） ====================

    def ns_set(self, namespace: str, key: str, value: Any):
        """设置命名空间 KV"""
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO plugin_kv (namespace, key, value, updated_at) VALUES (?, ?, ?, ?)",
                (namespace, key, json.dumps(value, ensure_ascii=False), now),
            )

    def ns_get(self, namespace: str, key: str, default: Any = None) -> Any:
        """获取命名空间 KV"""
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT value FROM plugin_kv WHERE namespace = ? AND key = ?",
                (namespace, key),
            ).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except Exception:
                return default

    def ns_delete(self, namespace: str, key: str = None):
        """删除命名空间 KV（key 为空时删除整个命名空间）"""
        with self.cursor() as cur:
            if key is None:
                cur.execute("DELETE FROM plugin_kv WHERE namespace = ?", (namespace,))
            else:
                cur.execute(
                    "DELETE FROM plugin_kv WHERE namespace = ? AND key = ?",
                    (namespace, key),
                )

    def ns_keys(self, namespace: str) -> List[str]:
        """列出命名空间下所有 key"""
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT key FROM plugin_kv WHERE namespace = ?", (namespace,)
            ).fetchall()
            return [r["key"] for r in rows]

    def ns_all(self, namespace: str) -> Dict[str, Any]:
        """获取整个命名空间数据"""
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT key, value FROM plugin_kv WHERE namespace = ?", (namespace,)
            ).fetchall()
            result = {}
            for r in rows:
                try:
                    result[r["key"]] = json.loads(r["value"])
                except Exception:
                    pass
            return result

    # ==================== 管理员 ====================

    def admin_list(self, group_id: str) -> List[str]:
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT user_id FROM admins WHERE group_id = ? ORDER BY created_at",
                (group_id,),
            ).fetchall()
            return [r["user_id"] for r in rows]

    def admin_add(self, group_id: str, user_id: str, user_name: str = "") -> bool:
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO admins (group_id, user_id, user_name, created_at) VALUES (?, ?, ?, ?)",
                (group_id, user_id, user_name, now),
            )
            return cur.rowcount > 0

    def admin_remove(self, group_id: str, user_id: str) -> bool:
        with self.cursor() as cur:
            cur.execute(
                "DELETE FROM admins WHERE group_id = ? AND user_id = ?", (group_id, user_id)
            )
            return cur.rowcount > 0

    def admin_name(self, group_id: str, user_id: str) -> str:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT user_name FROM admins WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            return row["user_name"] if row else ""

    def admin_all_groups(self) -> Dict[str, Dict[str, str]]:
        """获取所有群的管理员（group_id -> {user_id: name}）"""
        with self.cursor() as cur:
            rows = cur.execute("SELECT group_id, user_id, user_name FROM admins").fetchall()
            result: Dict[str, Dict[str, str]] = {}
            for r in rows:
                result.setdefault(r["group_id"], {})[r["user_id"]] = r["user_name"]
            return result

    # ==================== 管理员会话 ====================

    def session_get(self, user_id: str) -> Any:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT session_data FROM admin_sessions WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["session_data"])
            except Exception:
                return None

    def session_set(self, user_id: str, data: Any):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO admin_sessions (user_id, session_data, updated_at) VALUES (?, ?, ?)",
                (user_id, json.dumps(data, ensure_ascii=False), now),
            )

    def session_delete(self, user_id: str):
        with self.cursor() as cur:
            cur.execute("DELETE FROM admin_sessions WHERE user_id = ?", (user_id,))

    def session_all(self) -> Dict[str, Any]:
        with self.cursor() as cur:
            rows = cur.execute("SELECT user_id, session_data FROM admin_sessions").fetchall()
            result = {}
            for r in rows:
                try:
                    result[r["user_id"]] = json.loads(r["session_data"])
                except Exception:
                    pass
            return result

    # ==================== 打卡 ====================

    def checkin_get(self, group_id: str, user_id: str) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT data_json FROM checkin_users WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["data_json"])
            except Exception:
                return None

    def checkin_set(self, group_id: str, user_id: str, data: Dict):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO checkin_users (group_id, user_id, data_json, updated_at) VALUES (?, ?, ?, ?)",
                (group_id, user_id, json.dumps(data, ensure_ascii=False), now),
            )

    def checkin_delete(self, group_id: str = None, user_id: str = None):
        with self.cursor() as cur:
            if group_id is None:
                cur.execute("DELETE FROM checkin_users")
            elif user_id is None:
                cur.execute("DELETE FROM checkin_users WHERE group_id = ?", (group_id,))
            else:
                cur.execute(
                    "DELETE FROM checkin_users WHERE group_id = ? AND user_id = ?",
                    (group_id, user_id),
                )

    def checkin_all_group(self, group_id: str) -> Dict[str, Dict]:
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT user_id, data_json FROM checkin_users WHERE group_id = ?", (group_id,)
            ).fetchall()
            result = {}
            for r in rows:
                try:
                    result[r["user_id"]] = json.loads(r["data_json"])
                except Exception:
                    pass
            return result

    def checkin_all(self) -> Dict[str, Dict[str, Dict]]:
        """所有群的打卡数据 {group_id: {user_id: data}}"""
        with self.cursor() as cur:
            rows = cur.execute("SELECT group_id, user_id, data_json FROM checkin_users").fetchall()
            result: Dict[str, Dict[str, Dict]] = {}
            for r in rows:
                try:
                    result.setdefault(r["group_id"], {})[r["user_id"]] = json.loads(r["data_json"])
                except Exception:
                    pass
            return result

    # ==================== 睡眠会话 ====================

    def sleep_session_insert(self, group_id: str, user_id: str, data: Dict) -> int:
        """插入睡眠会话，返回 id"""
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT INTO sleep_sessions (group_id, user_id, data_json, sleep_time, wake_time, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    group_id,
                    user_id,
                    json.dumps(data, ensure_ascii=False),
                    data.get("sleep_time", now),
                    data.get("wake_time"),
                    now,
                ),
            )
            return cur.lastrowid

    def sleep_session_update(self, session_id: int, data: Dict):
        with self.cursor() as cur:
            cur.execute(
                "UPDATE sleep_sessions SET data_json = ?, wake_time = ? WHERE id = ?",
                (json.dumps(data, ensure_ascii=False), data.get("wake_time"), session_id),
            )

    def sleep_session_get(self, session_id: int) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT data_json FROM sleep_sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["data_json"])
            except Exception:
                return None

    def sleep_sessions_group_user(self, group_id: str, user_id: str) -> List[Dict]:
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT data_json FROM sleep_sessions WHERE group_id = ? AND user_id = ? ORDER BY sleep_time DESC",
                (group_id, user_id),
            ).fetchall()
            result = []
            for r in rows:
                try:
                    result.append(json.loads(r["data_json"]))
                except Exception:
                    pass
            return result

    def sleep_sessions_group(self, group_id: str, limit: int = None) -> List[Dict]:
        sql = "SELECT data_json FROM sleep_sessions WHERE group_id = ? ORDER BY sleep_time DESC"
        params: Tuple = (group_id,)
        if limit:
            sql += " LIMIT ?"
            params = (group_id, limit)
        with self.cursor() as cur:
            rows = cur.execute(sql, params).fetchall()
            result = []
            for r in rows:
                try:
                    result.append(json.loads(r["data_json"]))
                except Exception:
                    pass
            return result

    def sleep_sessions_all(self, limit: int = None) -> List[Dict]:
        sql = "SELECT data_json FROM sleep_sessions ORDER BY sleep_time DESC"
        params: Tuple = ()
        if limit:
            sql += " LIMIT ?"
            params = (limit,)
        with self.cursor() as cur:
            rows = cur.execute(sql, params).fetchall()
            result = []
            for r in rows:
                try:
                    result.append(json.loads(r["data_json"]))
                except Exception:
                    pass
            return result

    def sleep_delete_group(self, group_id: str):
        with self.cursor() as cur:
            cur.execute("DELETE FROM sleep_sessions WHERE group_id = ?", (group_id,))
            cur.execute("DELETE FROM sleep_user_stats WHERE group_id = ?", (group_id,))
            cur.execute("DELETE FROM sleep_meta WHERE key LIKE ?", (f"sleep:{group_id}:%",))

    def sleep_delete_all(self):
        with self.cursor() as cur:
            cur.execute("DELETE FROM sleep_sessions")
            cur.execute("DELETE FROM sleep_user_stats")
            cur.execute("DELETE FROM sleep_meta")

    def sleep_user_get(self, group_id: str, user_id: str) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT data_json FROM sleep_user_stats WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["data_json"])
            except Exception:
                return None

    def sleep_user_set(self, group_id: str, user_id: str, data: Dict):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO sleep_user_stats (group_id, user_id, data_json, updated_at) VALUES (?, ?, ?, ?)",
                (group_id, user_id, json.dumps(data, ensure_ascii=False), now),
            )

    def sleep_user_all(self, group_id: str = None) -> Dict[str, Dict]:
        """获取所有睡眠用户统计 {group_id: {user_id: data}} 或 {user_id: data}（指定 group_id）"""
        with self.cursor() as cur:
            if group_id is None:
                rows = cur.execute("SELECT group_id, user_id, data_json FROM sleep_user_stats").fetchall()
                result: Dict[str, Dict] = {}
                for r in rows:
                    try:
                        result.setdefault(r["group_id"], {})[r["user_id"]] = json.loads(r["data_json"])
                    except Exception:
                        pass
                return result
            else:
                rows = cur.execute(
                    "SELECT user_id, data_json FROM sleep_user_stats WHERE group_id = ?", (group_id,)
                ).fetchall()
                result = {}
                for r in rows:
                    try:
                        result[r["user_id"]] = json.loads(r["data_json"])
                    except Exception:
                        pass
                return result

    def sleep_meta_get(self, key: str, default: Any = None) -> Any:
        return self.kv_get(f"sleep_meta:{key}", default)

    def sleep_meta_set(self, key: str, value: Any):
        self.kv_set(f"sleep_meta:{key}", value)

    # ==================== 统计 ====================

    def stat_user_get(self, group_id: str, user_id: str) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT data_json FROM stat_active_users WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["data_json"])
            except Exception:
                return None

    def stat_user_set(self, group_id: str, user_id: str, data: Dict):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO stat_active_users (group_id, user_id, data_json, updated_at) VALUES (?, ?, ?, ?)",
                (group_id, user_id, json.dumps(data, ensure_ascii=False), now),
            )

    def stat_active_group(self, group_id: str) -> Dict[str, Dict]:
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT user_id, data_json FROM stat_active_users WHERE group_id = ?",
                (group_id,),
            ).fetchall()
            result = {}
            for r in rows:
                try:
                    result[r["user_id"]] = json.loads(r["data_json"])
                except Exception:
                    pass
            return result

    def stat_active_all(self) -> Dict[str, Dict[str, Dict]]:
        with self.cursor() as cur:
            rows = cur.execute("SELECT group_id, user_id, data_json FROM stat_active_users").fetchall()
            result: Dict[str, Dict[str, Dict]] = {}
            for r in rows:
                try:
                    result.setdefault(r["group_id"], {})[r["user_id"]] = json.loads(r["data_json"])
                except Exception:
                    pass
            return result

    def stat_daily_mark(self, group_id: str, user_id: str, date: str):
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO stat_daily_active (group_id, user_id, date) VALUES (?, ?, ?)",
                (group_id, user_id, date),
            )

    def stat_daily_count(self, group_id: str, date: str) -> int:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS cnt FROM stat_daily_active WHERE group_id = ? AND date = ?",
                (group_id, date),
            ).fetchone()
            return row["cnt"] if row else 0

    def stat_daily_count_all(self, date: str) -> int:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS cnt FROM stat_daily_active WHERE date = ?", (date,)
            ).fetchone()
            return row["cnt"] if row else 0

    def stat_join_record(self, group_id: str, user_id: str, user_name: str, joined_at: int):
        with self.cursor() as cur:
            cur.execute(
                "INSERT INTO stat_join_records (group_id, user_id, user_name, joined_at) VALUES (?, ?, ?, ?)",
                (group_id, user_id, user_name, joined_at),
            )

    def stat_join_count_range(self, group_id: str, start_ts: int, end_ts: int) -> int:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS cnt FROM stat_join_records WHERE group_id = ? AND joined_at BETWEEN ? AND ?",
                (group_id, start_ts, end_ts),
            ).fetchone()
            return row["cnt"] if row else 0

    def stat_delete_group(self, group_id: str):
        with self.cursor() as cur:
            cur.execute("DELETE FROM stat_active_users WHERE group_id = ?", (group_id,))
            cur.execute("DELETE FROM stat_daily_active WHERE group_id = ?", (group_id,))
            cur.execute("DELETE FROM stat_join_records WHERE group_id = ?", (group_id,))

    def stat_delete_all(self):
        with self.cursor() as cur:
            cur.execute("DELETE FROM stat_active_users")
            cur.execute("DELETE FROM stat_daily_active")
            cur.execute("DELETE FROM stat_join_records")

    # ==================== 举报 ====================

    def report_insert(self, group_id: str, reporter_id: str, reporter_name: str,
                      target_id: str, target_name: str, reason: str) -> int:
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT INTO reports (group_id, reporter_id, reporter_name, target_id, target_name, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (group_id, reporter_id, reporter_name, target_id, target_name, reason, now),
            )
            return cur.lastrowid

    def report_get(self, report_id: int) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            return dict(row) if row else None

    def report_update(self, report_id: int, updates: Dict):
        if not updates:
            return
        sets = ", ".join(f"{k} = ?" for k in updates.keys())
        params = list(updates.values()) + [report_id]
        with self.cursor() as cur:
            cur.execute(f"UPDATE reports SET {sets} WHERE id = ?", params)

    def report_list_group(self, group_id: str, status: str = None) -> List[Dict]:
        sql = "SELECT * FROM reports WHERE group_id = ?"
        params: List = [group_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC"
        with self.cursor() as cur:
            rows = cur.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def report_count_target(self, group_id: str, target_id: str) -> int:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT COUNT(*) AS cnt FROM reports WHERE group_id = ? AND target_id = ?",
                (group_id, target_id),
            ).fetchone()
            return row["cnt"] if row else 0

    def report_delete_all(self, group_id: str = None):
        with self.cursor() as cur:
            if group_id:
                cur.execute("DELETE FROM reports WHERE group_id = ?", (group_id,))
            else:
                cur.execute("DELETE FROM reports")

    # ==================== 敏感词 ====================

    def sensitive_global_words_list(self) -> List[str]:
        with self.cursor() as cur:
            rows = cur.execute("SELECT word FROM sensitive_global_words ORDER BY word").fetchall()
            return [r["word"] for r in rows]

    def sensitive_global_word_add(self, word: str) -> bool:
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO sensitive_global_words (word, created_at) VALUES (?, ?)",
                (word, now),
            )
            return cur.rowcount > 0

    def sensitive_global_word_remove(self, word: str) -> bool:
        with self.cursor() as cur:
            cur.execute("DELETE FROM sensitive_global_words WHERE word = ?", (word,))
            return cur.rowcount > 0

    def sensitive_group_words_list(self, group_id: str) -> List[str]:
        with self.cursor() as cur:
            rows = cur.execute(
                "SELECT word FROM sensitive_group_words WHERE group_id = ? ORDER BY word",
                (group_id,),
            ).fetchall()
            return [r["word"] for r in rows]

    def sensitive_group_word_add(self, group_id: str, word: str) -> bool:
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO sensitive_group_words (group_id, word, created_at) VALUES (?, ?, ?)",
                (group_id, word, now),
            )
            return cur.rowcount > 0

    def sensitive_group_word_remove(self, group_id: str, word: str) -> bool:
        with self.cursor() as cur:
            cur.execute(
                "DELETE FROM sensitive_group_words WHERE group_id = ? AND word = ?",
                (group_id, word),
            )
            return cur.rowcount > 0

    def sensitive_all_words(self, group_id: str) -> List[str]:
        """全局 + 分群合并"""
        return list(set(self.sensitive_global_words_list()) | set(self.sensitive_group_words_list(group_id)))

    def sensitive_violation_get(self, group_id: str, user_id: str) -> int:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT count FROM sensitive_violations WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            return row["count"] if row else 0

    def sensitive_violation_increment(self, group_id: str, user_id: str) -> int:
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT INTO sensitive_violations (group_id, user_id, count, last_violation) VALUES (?, ?, 1, ?) "
                "ON CONFLICT(group_id, user_id) DO UPDATE SET count = count + 1, last_violation = ?",
                (group_id, user_id, now, now),
            )
            return self.sensitive_violation_get(group_id, user_id)

    def sensitive_whitelist_check(self, group_id: str, user_id: str) -> bool:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT 1 FROM sensitive_whitelist WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            return row is not None

    def sensitive_whitelist_add(self, group_id: str, user_id: str):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO sensitive_whitelist (group_id, user_id, created_at) VALUES (?, ?, ?)",
                (group_id, user_id, now),
            )

    def sensitive_whitelist_remove(self, group_id: str, user_id: str):
        with self.cursor() as cur:
            cur.execute(
                "DELETE FROM sensitive_whitelist WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            )

    def sensitive_blacklist_check(self, group_id: str, user_id: str) -> bool:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT 1 FROM sensitive_blacklist WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            ).fetchone()
            return row is not None

    def sensitive_blacklist_add(self, group_id: str, user_id: str):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO sensitive_blacklist (group_id, user_id, created_at) VALUES (?, ?, ?)",
                (group_id, user_id, now),
            )

    def sensitive_blacklist_remove(self, group_id: str, user_id: str):
        with self.cursor() as cur:
            cur.execute(
                "DELETE FROM sensitive_blacklist WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            )

    # ==================== 私信分层配置 ====================

    def private_config_get(self, group_id: str) -> Optional[Dict]:
        with self.cursor() as cur:
            row = cur.execute(
                "SELECT config_json FROM private_config_groups WHERE group_id = ?", (group_id,)
            ).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["config_json"])
            except Exception:
                return None

    def private_config_set(self, group_id: str, config: Dict):
        now = int(time.time())
        with self.cursor() as cur:
            cur.execute(
                "INSERT OR REPLACE INTO private_config_groups (group_id, config_json, updated_at) VALUES (?, ?, ?)",
                (group_id, json.dumps(config, ensure_ascii=False), now),
            )

    def private_config_delete(self, group_id: str):
        with self.cursor() as cur:
            cur.execute("DELETE FROM private_config_groups WHERE group_id = ?", (group_id,))

    def private_config_all(self) -> Dict[str, Dict]:
        with self.cursor() as cur:
            rows = cur.execute("SELECT group_id, config_json FROM private_config_groups").fetchall()
            result = {}
            for r in rows:
                try:
                    result[r["group_id"]] = json.loads(r["config_json"])
                except Exception:
                    pass
            return result

    # ==================== 系统日志 ====================

    def log_insert(self, level: str, log_type: str, message: str, source: str = ""):
        with self.cursor() as cur:
            cur.execute(
                "INSERT INTO system_logs (timestamp, level, log_type, message, source) VALUES (?, ?, ?, ?, ?)",
                (int(time.time()), level, log_type, message, source),
            )

    def log_query(
        self,
        level: str = None,
        log_type: str = None,
        start_time: int = None,
        end_time: int = None,
        keyword: str = None,
        limit: int = 1000,
    ) -> List[Dict]:
        sql = "SELECT * FROM system_logs WHERE 1=1"
        params: List = []
        if level:
            sql += " AND level = ?"
            params.append(level)
        if log_type:
            sql += " AND log_type = ?"
            params.append(log_type)
        if start_time is not None:
            sql += " AND timestamp >= ?"
            params.append(start_time)
        if end_time is not None:
            sql += " AND timestamp <= ?"
            params.append(end_time)
        if keyword:
            sql += " AND (message LIKE ? OR source LIKE ?)"
            kw = f"%{keyword}%"
            params.extend([kw, kw])
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self.cursor() as cur:
            rows = cur.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def log_clear(self, before_timestamp: int = None):
        with self.cursor() as cur:
            if before_timestamp is None:
                cur.execute("DELETE FROM system_logs")
            else:
                cur.execute("DELETE FROM system_logs WHERE timestamp < ?", (before_timestamp,))

    def log_stats(self) -> Dict:
        with self.cursor() as cur:
            total = cur.execute("SELECT COUNT(*) AS cnt FROM system_logs").fetchone()["cnt"]
            by_level: Dict[str, int] = {}
            for r in cur.execute(
                "SELECT level, COUNT(*) AS cnt FROM system_logs GROUP BY level"
            ).fetchall():
                by_level[r["level"]] = r["cnt"]
            by_type: Dict[str, int] = {}
            for r in cur.execute(
                "SELECT log_type, COUNT(*) AS cnt FROM system_logs GROUP BY log_type"
            ).fetchall():
                by_type[r["log_type"]] = r["cnt"]
            return {"total": total, "by_level": by_level, "by_type": by_type}

    # ==================== 工具 ====================

    def backup_to_json(self, target_dir: str = None) -> str:
        """备份所有数据为 JSON"""
        target_dir = target_dir or os.path.join(DATA_DIR, "backup")
        Path(target_dir).mkdir(parents=True, exist_ok=True)
        ts = int(time.time())
        out_file = os.path.join(target_dir, f"backup_{ts}.json")
        data = {
            "timestamp": ts,
            "admins": self.admin_all_groups(),
            "admin_sessions": self.session_all(),
            "checkin": self.checkin_all(),
            "stat_active": self.stat_active_all(),
            "private_config": self.private_config_all(),
            "sensitive_global": self.sensitive_global_words_list(),
        }
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return out_file

    def clear_all(self, exclude_logs: bool = True):
        """清除所有数据（卸载时使用）"""
        tables = [
            "admins", "admin_sessions", "checkin_users",
            "sleep_sessions", "sleep_user_stats", "sleep_meta",
            "stat_active_users", "stat_daily_active", "stat_join_records",
            "reports", "sensitive_global_words", "sensitive_group_words",
            "sensitive_violations", "sensitive_whitelist", "sensitive_blacklist",
            "private_config_groups", "plugin_kv", "kv_store",
        ]
        if not exclude_logs:
            tables.append("system_logs")
        with self.cursor() as cur:
            for t in tables:
                try:
                    cur.execute(f"DELETE FROM {t}")
                except Exception as e:
                    logger.warning(f"[{PLUGIN_NAME}] 清空表 {t} 失败: {e}")

    def table_count(self, table: str) -> int:
        with self.cursor() as cur:
            row = cur.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
            return row["cnt"] if row else 0

    def stats_overview(self) -> Dict[str, int]:
        """总览各表数据量"""
        return {
            "admins": self.table_count("admins"),
            "admin_sessions": self.table_count("admin_sessions"),
            "checkin_users": self.table_count("checkin_users"),
            "sleep_sessions": self.table_count("sleep_sessions"),
            "sleep_user_stats": self.table_count("sleep_user_stats"),
            "stat_active_users": self.table_count("stat_active_users"),
            "stat_daily_active": self.table_count("stat_daily_active"),
            "stat_join_records": self.table_count("stat_join_records"),
            "reports": self.table_count("reports"),
            "sensitive_global_words": self.table_count("sensitive_global_words"),
            "sensitive_group_words": self.table_count("sensitive_group_words"),
            "sensitive_violations": self.table_count("sensitive_violations"),
            "private_config_groups": self.table_count("private_config_groups"),
            "system_logs": self.table_count("system_logs"),
        }


# 全局单例访问函数
def get_db() -> DBManager:
    return DBManager.instance()
