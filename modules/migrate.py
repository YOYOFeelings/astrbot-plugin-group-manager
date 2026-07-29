"""
数据迁移工具 - 将旧的 JSON 数据迁移到 SQLite (v1.2.0)
"""

import json
import os
import time
from typing import Any, Dict

from astrbot.api import logger

from .base import PLUGIN_NAME, DATA_DIR
from .db_manager import get_db


def _load_json(path: str, default: Any = None) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"[{PLUGIN_NAME}] 读取 {path} 失败: {e}")
        return default


def _save_json(path: str, data: Any):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"[{PLUGIN_NAME}] 备份 {path} 失败: {e}")


def _migrate_admins(db):
    """迁移 admins.json"""
    data = _load_json(os.path.join(DATA_DIR, "admins.json"), {"groups": {}}) or {"groups": {}}
    groups = data.get("groups", {})
    total = 0
    for gid, info in groups.items():
        admins = info.get("admins", []) or []
        names = info.get("admin_names", {}) or {}
        for uid in admins:
            name = names.get(uid, "")
            if db.admin_add(gid, uid, name):
                total += 1
    if total > 0:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {total} 条管理员记录到 SQLite")


def _migrate_admin_sessions(db):
    """迁移 admin_sessions.json"""
    data = _load_json(os.path.join(DATA_DIR, "admin_sessions.json"), {}) or {}
    for uid, info in data.items():
        db.session_set(uid, info)
    if data:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {len(data)} 条管理员会话到 SQLite")


def _migrate_checkin(db):
    """迁移 checkins.json（v1.2.0: 同时填充关系表与 blob 存储）"""
    data = _load_json(os.path.join(DATA_DIR, "checkins.json"), {"groups": {}}) or {"groups": {}}
    db.ns_set("plugin_blob", "checkin_data", data)
    groups = data.get("groups", {})
    total = 0
    for gid, info in groups.items():
        users = info.get("users", {}) or {}
        for uid, udata in users.items():
            db.checkin_set(gid, uid, udata)
            total += 1
    if total > 0:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {total} 条打卡数据到 SQLite")


def _migrate_sleep(db):
    """迁移 sleep_data.json（v1.2.0: 同时填充关系表与 blob 存储）"""
    data = _load_json(os.path.join(DATA_DIR, "sleep_data.json"), {}) or {}
    groups = data.get("groups", {}) or {}
    next_id = data.get("next_id", 1)
    db.sleep_meta_set("next_id", next_id)
    # 同时写入 blob 存储（新版采用 blob 模式以保持内存结构）
    db.ns_set("plugin_blob", "sleep_data", data)
    # 也写入关系表（兼容未来可能的查询）
    for gid, info in groups.items():
        sessions = info.get("sessions", []) or []
        for sess in sessions:
            db.sleep_session_insert(gid, sess.get("user_id", ""), sess)
        users = info.get("users", {}) or {}
        for uid, udata in users.items():
            db.sleep_user_set(gid, uid, udata)
    if groups:
        logger.info(f"[{PLUGIN_NAME}] 迁移睡眠数据到 SQLite")


def _migrate_stats(db):
    """迁移 stats_data.json（v1.2.0: 同时填充关系表与 blob 存储）"""
    data = _load_json(os.path.join(DATA_DIR, "stats_data.json"), {"groups": {}}) or {"groups": {}}
    groups = data.get("groups", {})
    db.ns_set("plugin_blob", "stat_data", data)
    total_users = 0
    for gid, info in groups.items():
        active = info.get("active_users", {}) or {}
        for uid, udata in active.items():
            db.stat_user_set(gid, uid, udata)
            total_users += 1
        daily = info.get("daily_active", {}) or {}
        for date, users in daily.items():
            for uid in users:
                db.stat_daily_mark(gid, uid, date)
        joins = info.get("join_records", []) or []
        for j in joins:
            db.stat_join_record(
                gid,
                j.get("user_id", ""),
                j.get("user_name", ""),
                j.get("joined_at", int(time.time())),
            )
    if total_users > 0:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {total_users} 条统计数据到 SQLite")


def _migrate_reports(db):
    """迁移 reports.json（v1.2.0: 同时填充关系表与 blob 存储）"""
    data = _load_json(os.path.join(DATA_DIR, "reports.json"), {"groups": {}}) or {"groups": {}}
    groups = data.get("groups", {})
    db.ns_set("plugin_blob", "report_data", data)
    total = 0
    for gid, info in groups.items():
        records = info.get("records", []) or []
        for r in records:
            rid = db.report_insert(
                gid,
                r.get("reporter_id", ""),
                r.get("reporter_name", ""),
                r.get("target_id", ""),
                r.get("target_name", ""),
                r.get("reason", ""),
            )
            updates = {}
            for k in ("status", "handler_id", "handler_name", "handle_action", "handle_note", "handled_at"):
                if k in r:
                    updates[k] = r[k]
            if updates:
                db.report_update(rid, updates)
            total += 1
    if total > 0:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {total} 条举报记录到 SQLite")


def _migrate_sensitive(db):
    """迁移 sensitive.json（v1.2.0: 同时填充关系表与 blob 存储）"""
    data = _load_json(os.path.join(DATA_DIR, "sensitive.json"), {}) or {}
    db.ns_set("plugin_blob", "sensitive_data", data)
    global_words = data.get("global_words", []) or data.get("words", []) or []
    for w in global_words:
        db.sensitive_global_word_add(w)
    groups = data.get("groups", {}) or {}
    for gid, info in groups.items():
        words = info.get("words", []) or []
        for w in words:
            db.sensitive_group_word_add(gid, w)
        whitelist = info.get("whitelist", []) or []
        for uid in whitelist:
            db.sensitive_whitelist_add(gid, uid)
        blacklist = info.get("blacklist", []) or []
        for uid in blacklist:
            db.sensitive_blacklist_add(gid, uid)
        violations = info.get("violations", {}) or {}
        for uid, count in violations.items():
            for _ in range(int(count)):
                db.sensitive_violation_increment(gid, uid)
    if global_words or groups:
        logger.info(f"[{PLUGIN_NAME}] 迁移敏感词数据到 SQLite")


def _migrate_private_config(db):
    """迁移 private_config.json"""
    data = _load_json(os.path.join(DATA_DIR, "private_config.json"), {}) or {}
    db.ns_set("plugin_blob", "private_config", data)
    # 全局默认值
    global_def = data.get("global", {}) or data.get("default", {}) or {}
    if global_def:
        db.kv_set("private_global_default", global_def)
    # 群级配置
    groups = data.get("groups", {}) or {}
    for gid, cfg in groups.items():
        db.private_config_set(gid, cfg)
    if global_def or groups:
        logger.info(f"[{PLUGIN_NAME}] 迁移私信配置到 SQLite")


def _migrate_logs(db):
    """迁移 logs.json"""
    data = _load_json(os.path.join(DATA_DIR, "logs.json"), {"logs": [], "next_id": 1}) or {"logs": [], "next_id": 1}
    logs = data.get("logs", []) or []
    for entry in logs:
        db.log_insert(
            entry.get("level", "INFO"),
            entry.get("log_type", "system"),
            entry.get("message", ""),
            entry.get("source", ""),
        )
    if logs:
        logger.info(f"[{PLUGIN_NAME}] 迁移 {len(logs)} 条系统日志到 SQLite")


def migrate_all() -> Dict[str, int]:
    """执行所有迁移，返回各模块迁移数量"""
    db = get_db()

    # 备份旧文件
    backup_dir = os.path.join(DATA_DIR, "json_backup")
    for name in (
        "admins.json", "admin_sessions.json", "checkins.json", "sleep_data.json",
        "stats_data.json", "reports.json", "sensitive.json", "private_config.json",
        "logs.json",
    ):
        src = os.path.join(DATA_DIR, name)
        if os.path.exists(src):
            _save_json(os.path.join(backup_dir, name), _load_json(src))

    result = {}
    _migrate_admins(db); result["admins"] = db.table_count("admins")
    _migrate_admin_sessions(db); result["admin_sessions"] = db.table_count("admin_sessions")
    _migrate_checkin(db); result["checkin_users"] = db.table_count("checkin_users")
    _migrate_sleep(db); result["sleep_sessions"] = db.table_count("sleep_sessions")
    _migrate_stats(db); result["stat_active_users"] = db.table_count("stat_active_users")
    _migrate_reports(db); result["reports"] = db.table_count("reports")
    _migrate_sensitive(db); result["sensitive_global_words"] = db.table_count("sensitive_global_words")
    _migrate_private_config(db); result["private_config_groups"] = db.table_count("private_config_groups")
    _migrate_logs(db); result["system_logs"] = db.table_count("system_logs")

    logger.info(f"[{PLUGIN_NAME}] 数据迁移完成: {result}")
    return result
