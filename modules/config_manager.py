import json
import os
import time
from pathlib import Path
from typing import Optional

from astrbot.api import logger

from .base import PLUGIN_NAME, DATA_DIR


DEFAULT_PRIVATE_CONFIG = {
    "enabled": True,
    "auto_reply": "",
    "trigger_words": [],
    "notify_method": "private",
}

VALID_NOTIFY_METHODS = ("private", "group", "both")


class ConfigManager:
    """v1.2.0: 私信配置管理，支持 SQLite 与 JSON 兜底"""

    def __init__(self, config_file_name: str = "private_config.json", plugin=None):
        self._plugin = plugin
        self._config_file = os.path.join(DATA_DIR, config_file_name)
        self._config_data = self._load_config()
        self._dirty = False
        self._last_save = time.time()
        self._save_interval = 30

    def _get_db(self):
        if self._plugin is not None:
            return getattr(self._plugin, "db", None)
        return None

    def _load_config(self) -> dict:
        # 优先从 SQLite 加载
        db = self._get_db()
        if db is not None:
            try:
                blob = db.ns_get("plugin_blob", "private_config", None)
                if blob and isinstance(blob, dict):
                    if "global_defaults" not in blob:
                        blob["global_defaults"] = {}
                    if "group_overrides" not in blob:
                        blob["group_overrides"] = {}
                    if not isinstance(blob.get("global_defaults"), dict):
                        blob["global_defaults"] = {}
                    if not isinstance(blob.get("group_overrides"), dict):
                        blob["group_overrides"] = {}
                    return blob
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 从 SQLite 加载私信配置失败: {e}")
        # 兜底：JSON 文件
        if os.path.exists(self._config_file):
            try:
                with open(self._config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "global_defaults" not in data:
                    data["global_defaults"] = {}
                if "group_overrides" not in data:
                    data["group_overrides"] = {}
                if not isinstance(data.get("global_defaults"), dict):
                    data["global_defaults"] = {}
                if not isinstance(data.get("group_overrides"), dict):
                    data["group_overrides"] = {}
                return data
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 加载私信配置失败: {e}")
        return {"global_defaults": {}, "group_overrides": {}}

    def save(self, force: bool = False):
        now = time.time()
        if not force:
            if now - self._last_save < self._save_interval:
                self._dirty = True
                return
        # 优先写 SQLite
        db = self._get_db()
        saved = False
        if db is not None:
            try:
                db.ns_set("plugin_blob", "private_config", self._config_data)
                saved = True
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 保存私信配置到 SQLite 失败: {e}")
        if not saved:
            try:
                os.makedirs(os.path.dirname(self._config_file), exist_ok=True)
                with open(self._config_file, "w", encoding="utf-8") as f:
                    json.dump(self._config_data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 保存私信配置失败: {e}")
                return
        self._dirty = False
        self._last_save = now

    def _maybe_flush(self):
        if self._dirty and time.time() - self._last_save >= self._save_interval:
            self.save(force=True)

    def get_global_defaults(self) -> dict:
        return self._config_data.get("global_defaults", {})

    def set_global_defaults(self, defaults: dict):
        existing = self._config_data.setdefault("global_defaults", {})
        for key, value in defaults.items():
            if key in DEFAULT_PRIVATE_CONFIG:
                self._validate_value(key, value)
                existing[key] = value
        self.save()

    def get_group_override(self, group_id: str) -> dict:
        return self._config_data.get("group_overrides", {}).get(group_id, {})

    def set_group_override(self, group_id: str, config: dict):
        overrides = self._config_data.setdefault("group_overrides", {})
        if group_id not in overrides:
            overrides[group_id] = {}
        group_override = overrides[group_id]
        for key, value in config.items():
            if key in DEFAULT_PRIVATE_CONFIG:
                self._validate_value(key, value)
                group_override[key] = value
        self.save()

    def reset_group_override(self, group_id: str):
        overrides = self._config_data.setdefault("group_overrides", {})
        if group_id in overrides:
            del overrides[group_id]
            self.save()
            logger.info(f"[{PLUGIN_NAME}] 已重置群 {group_id} 的私信配置为全局默认")

    def get_effective_config(self, group_id: Optional[str] = None) -> dict:
        config = {}

        for key, default_value in DEFAULT_PRIVATE_CONFIG.items():
            config[key] = default_value

        global_defaults = self.get_global_defaults()
        for key in config:
            if key in global_defaults:
                config[key] = global_defaults[key]

        if group_id:
            group_override = self.get_group_override(group_id)
            for key in config:
                if key in group_override:
                    config[key] = group_override[key]

        return config

    def get_inheritance_info(self, group_id: Optional[str] = None) -> dict:
        default_layer = {}
        for key in DEFAULT_PRIVATE_CONFIG:
            default_layer[key] = {
                "value": DEFAULT_PRIVATE_CONFIG[key],
                "source": "builtin_default",
            }

        global_defaults = self.get_global_defaults()
        global_layer = {}
        for key in DEFAULT_PRIVATE_CONFIG:
            if key in global_defaults:
                global_layer[key] = {
                    "value": global_defaults[key],
                    "source": "global_default",
                }

        group_layer = {}
        if group_id:
            group_override = self.get_group_override(group_id)
            for key in DEFAULT_PRIVATE_CONFIG:
                if key in group_override:
                    group_layer[key] = {
                        "value": group_override[key],
                        "source": f"group_override({group_id})",
                    }

        effective = self.get_effective_config(group_id)

        layers = []
        layers.append({
            "name": "builtin_default",
            "title": "内置默认值",
            "values": DEFAULT_PRIVATE_CONFIG,
        })
        if global_defaults:
            layers.append({
                "name": "global_default",
                "title": "全局默认配置",
                "values": global_defaults,
            })
        if group_id and self.get_group_override(group_id):
            layers.append({
                "name": "group_override",
                "title": f"群 {group_id} 独立配置",
                "values": self.get_group_override(group_id),
            })

        return {
            "group_id": group_id,
            "effective_config": effective,
            "layers": layers,
            "has_group_override": bool(group_id and self.get_group_override(group_id)),
            "has_global_defaults": bool(global_defaults),
        }

    def list_group_overrides(self) -> dict:
        return self._config_data.get("group_overrides", {})

    def delete_group_override(self, group_id: str):
        self.reset_group_override(group_id)

    def _validate_value(self, key: str, value):
        if key == "enabled":
            if not isinstance(value, bool):
                raise ValueError(f"enabled 必须是布尔值, 收到: {type(value)}")
        elif key == "auto_reply":
            if not isinstance(value, str):
                raise ValueError(f"auto_reply 必须是字符串, 收到: {type(value)}")
        elif key == "trigger_words":
            if not isinstance(value, list):
                raise ValueError(f"trigger_words 必须是列表, 收到: {type(value)}")
        elif key == "notify_method":
            if value not in VALID_NOTIFY_METHODS:
                raise ValueError(
                    f"notify_method 必须是 {VALID_NOTIFY_METHODS} 之一, 收到: {value}"
                )

    def export_config(self) -> dict:
        return json.loads(json.dumps(self._config_data, ensure_ascii=False))

    def import_config(self, data: dict):
        if not isinstance(data, dict):
            raise ValueError("配置数据必须是字典")
        if "global_defaults" in data and isinstance(data["global_defaults"], dict):
            self._config_data["global_defaults"] = data["global_defaults"]
        if "group_overrides" in data and isinstance(data["group_overrides"], dict):
            self._config_data["group_overrides"] = data["group_overrides"]
        self.save(force=True)

    def cleanup(self):
        try:
            if os.path.exists(self._config_file):
                os.unlink(self._config_file)
                logger.info(f"[{PLUGIN_NAME}] 私信配置文件已删除: {self._config_file}")
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 删除私信配置文件失败: {e}")