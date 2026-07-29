import json
import os
import time
from datetime import datetime

from astrbot.api import logger

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


DEFAULT_LOG_CONFIG = {
    "enabled": True,
    "retention_days": 30,
    "log_types": ["system", "checkin", "sleep", "sensitive", "report", "welcome", "private", "stat"],
    "log_levels": ["INFO", "WARNING", "ERROR"],
}

VALID_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]
VALID_TYPES = ["system", "checkin", "sleep", "sensitive", "report", "welcome", "private", "stat"]


class LogManager(BaseModule):
    """v1.2.0: 系统日志模块 - 使用 SQLite 存储（system_logs 表）"""

    LEVELS = VALID_LEVELS
    TYPES = VALID_TYPES

    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._log_file = os.path.join(DATA_DIR, "logs.json")  # 兼容旧版，v1.2.0 实际不使用
        self._dirty = False
        self._last_save = time.time()
        self._save_interval = 10
        self.cleanup_expired()

    def _save_log(self, log_entry: dict):
        """v1.2.0: 直接写入 SQLite"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            db.log_insert(
                level=log_entry.get("level", "INFO"),
                log_type=log_entry.get("log_type", "system"),
                message=log_entry.get("message", ""),
                source=log_entry.get("source", ""),
            )
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 写入日志失败: {e}")

    def _maybe_flush(self):
        # SQLite 实时写入，无需刷盘
        pass

    def _save_logs(self, force: bool = False):
        # SQLite 实时写入，无需刷盘
        pass

    def _get_log_config(self) -> dict:
        log_config = self.config.get("log_config", {}) or {}
        config = dict(DEFAULT_LOG_CONFIG)
        for key in DEFAULT_LOG_CONFIG:
            if key in log_config:
                config[key] = log_config[key]
        return config

    def _is_log_enabled(self) -> bool:
        return bool(self._get_log_config().get("enabled", True))

    def _is_level_recorded(self, level: str) -> bool:
        config = self._get_log_config()
        log_levels = config.get("log_levels", DEFAULT_LOG_CONFIG["log_levels"])
        return level.upper() in [l.upper() for l in log_levels]

    def _is_type_recorded(self, log_type: str) -> bool:
        config = self._get_log_config()
        log_types = config.get("log_types", DEFAULT_LOG_CONFIG["log_types"])
        return log_type.lower() in [t.lower() for t in log_types]

    def add_log(self, level: str, message: str, source: str, log_type: str = "system"):
        if not self._is_log_enabled():
            return
        level = level.upper()
        log_type = log_type.lower()
        if level not in VALID_LEVELS:
            level = "INFO"
        if log_type not in VALID_TYPES:
            log_type = "system"
        if not self._is_level_recorded(level):
            return
        if not self._is_type_recorded(log_type):
            return
        log_entry = {
            "id": int(time.time() * 1000),  # 仅用于兼容旧 API
            "timestamp": int(time.time()),
            "level": level,
            "log_type": log_type,
            "message": str(message)[:2000],
            "source": str(source)[:200],
        }
        self._save_log(log_entry)

    def get_logs(self, level: str = None, log_type: str = None,
                 start_time: int = None, end_time: int = None,
                 keyword: str = None, limit: int = 1000) -> list:
        """v1.2.0: 从 SQLite 读取日志"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return []
            return db.log_query(
                level=level,
                log_type=log_type,
                start_time=start_time,
                end_time=end_time,
                keyword=keyword,
                limit=limit,
            )
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 读取日志失败: {e}")
            return []

    def clear_logs(self, before_days: int = None):
        """v1.2.0: 通过 SQLite 清理日志"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return 0
            if before_days is not None and before_days > 0:
                cutoff = int(time.time()) - before_days * 86400
                before_count = db.table_count("system_logs")
                db.log_clear(before_timestamp=cutoff)
                after_count = db.table_count("system_logs")
                removed = before_count - after_count
                logger.info(f"[{PLUGIN_NAME}] 已清除 {removed} 条 {before_days} 天前的日志")
                return removed
            else:
                count = db.table_count("system_logs")
                db.log_clear()
                logger.info(f"[{PLUGIN_NAME}] 已清空所有日志，共 {count} 条")
                return count
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 清理日志失败: {e}")
            return 0

    def export_logs(self, filters: dict = None) -> dict:
        filters = filters or {}
        logs = self.get_logs(
            level=filters.get("level"),
            log_type=filters.get("log_type"),
            start_time=filters.get("start_time"),
            end_time=filters.get("end_time"),
            keyword=filters.get("keyword"),
            limit=10000,
        )
        export_data = {
            "exported_at": int(time.time()),
            "total_count": len(logs),
            "filters": filters,
            "logs": logs,
        }
        return export_data

    def cleanup_expired(self):
        """v1.2.0: 清理过期日志"""
        try:
            config = self._get_log_config()
            retention_days = config.get("retention_days", 30)
            if retention_days <= 0:
                return
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            cutoff = int(time.time()) - retention_days * 86400
            before = db.table_count("system_logs")
            db.log_clear(before_timestamp=cutoff)
            after = db.table_count("system_logs")
            removed = before - after
            if removed > 0:
                logger.info(f"[{PLUGIN_NAME}] 日志清理：移除 {removed} 条超过 {retention_days} 天的日志")
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 清理过期日志失败: {e}")

    def get_log_config(self) -> dict:
        return self._get_log_config()

    def update_log_config(self, updates: dict) -> dict:
        valid_keys = set(DEFAULT_LOG_CONFIG.keys())
        changes = {}
        for key, value in updates.items():
            if key not in valid_keys:
                continue
            if key == "enabled":
                changes[key] = bool(value)
            elif key == "retention_days":
                try:
                    v = int(value)
                    if v < 0:
                        v = 0
                    changes[key] = v
                except (ValueError, TypeError):
                    pass
            elif key in ("log_types", "log_levels"):
                if isinstance(value, list):
                    validated = []
                    valid_list = VALID_LEVELS if key == "log_levels" else VALID_TYPES
                    for item in value:
                        item_str = str(item)
                        if item_str.lower() in [v.lower() for v in valid_list]:
                            validated.append(item_str)
                    changes[key] = validated
        if changes:
            current_config = self.config.get("log_config", {}) or {}
            current_config.update(changes)
            try:
                self.config.set("log_config", current_config)
                self.config.save_config()
                logger.info(f"[{PLUGIN_NAME}] 日志配置已更新: {changes}")
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 保存日志配置失败: {e}")
        if "retention_days" in changes:
            self.cleanup_expired()
        return changes

    def get_log_stats(self) -> dict:
        """v1.2.0: 从 SQLite 统计日志"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return {
                    "total": 0,
                    "level_counts": {},
                    "type_counts": {},
                    "config": self._get_log_config(),
                }
            stats = db.log_stats()
            return {
                "total": stats.get("total", 0),
                "level_counts": stats.get("by_level", {}),
                "type_counts": stats.get("by_type", {}),
                "config": self._get_log_config(),
            }
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 统计日志失败: {e}")
            return {
                "total": 0,
                "level_counts": {},
                "type_counts": {},
                "config": self._get_log_config(),
            }

    def save_logs(self, force: bool = False):
        """v1.2.0: 兼容接口 - SQLite 实时写入，无需显式保存"""
        pass
