import json
import os
import time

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
    LEVELS = VALID_LEVELS
    TYPES = VALID_TYPES

    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._log_file = os.path.join(DATA_DIR, "logs.json")
        self._log_data = self._load_logs()
        self._dirty = False
        self._last_save = time.time()
        self._save_interval = 10
        self.cleanup_expired()

    def _load_logs(self) -> dict:
        if os.path.exists(self._log_file):
            try:
                with open(self._log_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "logs" not in data:
                    data["logs"] = []
                if "next_id" not in data:
                    data["next_id"] = 1
                if not isinstance(data["logs"], list):
                    data["logs"] = []
                if not isinstance(data["next_id"], int):
                    data["next_id"] = 1
                return data
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 加载日志数据失败: {e}")
        return {"logs": [], "next_id": 1}

    def _save_log(self, log_entry: dict):
        self._log_data["logs"].append(log_entry)
        self._log_data["next_id"] = max(self._log_data["next_id"], log_entry["id"] + 1)
        self._dirty = True
        self._maybe_flush()

    def _maybe_flush(self):
        if self._dirty and time.time() - self._last_save >= self._save_interval:
            self._save_logs()

    def _save_logs(self, force: bool = False):
        if not force:
            if not self._dirty:
                return
        try:
            os.makedirs(os.path.dirname(self._log_file), exist_ok=True)
            with open(self._log_file, "w", encoding="utf-8") as f:
                json.dump(self._log_data, f, ensure_ascii=False, indent=2)
            self._dirty = False
            self._last_save = time.time()
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存日志数据失败: {e}")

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
            "id": self._log_data["next_id"],
            "timestamp": int(time.time()),
            "level": level,
            "log_type": log_type,
            "message": str(message)[:2000],
            "source": str(source)[:200],
        }
        self._save_log(log_entry)

    def get_logs(self, level: str = None, log_type: str = None,
                 start_time: int = None, end_time: int = None,
                 keyword: str = None) -> list:
        logs = self._log_data.get("logs", [])
        result = []
        for log_entry in logs:
            if level and log_entry.get("level", "").upper() != level.upper():
                continue
            if log_type and log_entry.get("log_type", "").lower() != log_type.lower():
                continue
            ts = log_entry.get("timestamp", 0)
            if start_time is not None and ts < start_time:
                continue
            if end_time is not None and ts > end_time:
                continue
            if keyword:
                kw = keyword.lower()
                msg = str(log_entry.get("message", "")).lower()
                src = str(log_entry.get("source", "")).lower()
                if kw not in msg and kw not in src:
                    continue
            result.append(log_entry)
        result.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
        return result

    def clear_logs(self, before_days: int = None):
        logs = self._log_data.get("logs", [])
        if before_days is not None and before_days > 0:
            cutoff = int(time.time()) - before_days * 86400
            new_logs = [l for l in logs if l.get("timestamp", 0) >= cutoff]
            removed = len(logs) - len(new_logs)
            self._log_data["logs"] = new_logs
            self._dirty = True
            self._save_logs(force=True)
            logger.info(f"[{PLUGIN_NAME}] 已清除 {removed} 条 {before_days} 天前的日志")
            return removed
        else:
            count = len(logs)
            self._log_data["logs"] = []
            self._log_data["next_id"] = 1
            self._dirty = True
            self._save_logs(force=True)
            logger.info(f"[{PLUGIN_NAME}] 已清空所有日志，共 {count} 条")
            return count

    def export_logs(self, filters: dict = None) -> dict:
        filters = filters or {}
        logs = self.get_logs(
            level=filters.get("level"),
            log_type=filters.get("log_type"),
            start_time=filters.get("start_time"),
            end_time=filters.get("end_time"),
            keyword=filters.get("keyword"),
        )
        export_data = {
            "exported_at": int(time.time()),
            "total_count": len(logs),
            "filters": filters,
            "logs": logs,
        }
        return export_data

    def cleanup_expired(self):
        config = self._get_log_config()
        retention_days = config.get("retention_days", 30)
        if retention_days <= 0:
            return
        logs = self._log_data.get("logs", [])
        cutoff = int(time.time()) - retention_days * 86400
        new_logs = [l for l in logs if l.get("timestamp", 0) >= cutoff]
        removed = len(logs) - len(new_logs)
        if removed > 0:
            self._log_data["logs"] = new_logs
            self._dirty = True
            logger.info(f"[{PLUGIN_NAME}] 日志清理：移除 {removed} 条超过 {retention_days} 天的日志")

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
        logs = self._log_data.get("logs", [])
        level_counts = {}
        type_counts = {}
        for log_entry in logs:
            lvl = log_entry.get("level", "INFO")
            level_counts[lvl] = level_counts.get(lvl, 0) + 1
            tp = log_entry.get("log_type", "system")
            type_counts[tp] = type_counts.get(tp, 0) + 1
        return {
            "total": len(logs),
            "level_counts": level_counts,
            "type_counts": type_counts,
            "config": self._get_log_config(),
        }

    def save_logs(self, force: bool = False):
        self._save_logs(force=force)