import os
import time
from pathlib import Path

from astrbot.api import logger

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


class DataManageModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)

    def on_uninstall(self) -> dict:
        report = {
            "files_cleaned": [],
            "space_freed_bytes": 0,
            "config_cleaned": True,
        }

        data_dir = Path(DATA_DIR)
        data_files = [
            ("stats.json", "统计数据"),
            ("checkins.json", "打卡数据"),
            ("sleep.json", "睡眠作息数据"),
            ("reports.json", "举报数据"),
            ("sensitive.json", "敏感词数据"),
            ("admins.json", "管理员数据"),
            ("admin_sessions.json", "管理员会话数据"),
            ("private_config.json", "私信配置数据"),
        ]

        for filename, description in data_files:
            file_path = data_dir / filename
            if file_path.exists():
                try:
                    size = file_path.stat().st_size
                    file_path.unlink()
                    report["files_cleaned"].append({
                        "file": filename,
                        "description": description,
                        "size_bytes": size,
                    })
                    report["space_freed_bytes"] += size
                    logger.info(f"[{PLUGIN_NAME}] 卸载时已清理数据文件: {filename} ({size} bytes)")
                except Exception as e:
                    logger.warning(f"[{PLUGIN_NAME}] 清理文件 {filename} 失败: {e}")

        try:
            if "private_config" in self.config:
                del self.config["private_config"]
            self.config.save_config()
            logger.info(f"[{PLUGIN_NAME}] 卸载时已清理私信配置")
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 清理配置失败: {e}")
            report["config_cleaned"] = False

        try:
            remaining_files = list(data_dir.glob("*"))
            if not remaining_files:
                data_dir.rmdir()
                logger.info(f"[{PLUGIN_NAME}] 数据目录已清空并删除: {data_dir}")
        except Exception as e:
            logger.debug(f"[{PLUGIN_NAME}] 数据目录可能仍有残留文件: {e}")

        logger.info(
            f"[{PLUGIN_NAME}] 卸载清理完成: 清理 {len(report['files_cleaned'])} 个文件, "
            f"释放 {report['space_freed_bytes']} 字节"
        )
        return report

    def clear_checkin(self) -> dict:
        report = {"action": "clear_checkin", "files_cleaned": [], "records_affected": 0}
        checkin_file = Path(DATA_DIR) / "checkins.json"
        if checkin_file.exists():
            try:
                size = checkin_file.stat().st_size
                import json
                try:
                    with open(checkin_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    group_count = len(data.get("groups", {}))
                    user_count = sum(
                        len(g.get("users", {}))
                        for g in data.get("groups", {}).values()
                    )
                    report["records_affected"] = user_count
                    report["groups_affected"] = group_count
                except Exception:
                    pass
                checkin_file.unlink()
                report["files_cleaned"].append({
                    "file": "checkins.json",
                    "size_bytes": size,
                })
                self.plugin.checkin_module.checkin_data = {"groups": {}}
                logger.info(f"[{PLUGIN_NAME}] 已清除打卡数据，影响 {report['records_affected']} 条记录")
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 清除打卡数据失败: {e}")
                report["error"] = str(e)
        return report

    def clear_sleep(self) -> dict:
        report = {"action": "clear_sleep", "files_cleaned": [], "records_affected": 0}
        sleep_file = Path(DATA_DIR) / "sleep.json"
        if sleep_file.exists():
            try:
                size = sleep_file.stat().st_size
                import json
                try:
                    with open(sleep_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    group_count = len(data.get("groups", {}))
                    session_count = sum(
                        len(g.get("sessions", []))
                        for g in data.get("groups", {}).values()
                    )
                    report["records_affected"] = session_count
                    report["groups_affected"] = group_count
                except Exception:
                    pass
                sleep_file.unlink()
                report["files_cleaned"].append({
                    "file": "sleep.json",
                    "size_bytes": size,
                })
                self.plugin.sleep_module.sleep_data = {"groups": {}, "next_id": 1}
                logger.info(f"[{PLUGIN_NAME}] 已清除睡眠作息数据，影响 {report['records_affected']} 条记录")
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 清除睡眠作息数据失败: {e}")
                report["error"] = str(e)
        return report

    def clear_stat(self) -> dict:
        report = {"action": "clear_stat", "files_cleaned": [], "records_affected": 0}
        stat_file = Path(DATA_DIR) / "stats.json"
        if stat_file.exists():
            try:
                size = stat_file.stat().st_size
                import json
                try:
                    with open(stat_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    group_count = len(data.get("groups", {}))
                    user_count = sum(
                        len(g.get("active_users", {}))
                        for g in data.get("groups", {}).values()
                    )
                    report["records_affected"] = user_count
                    report["groups_affected"] = group_count
                except Exception:
                    pass
                stat_file.unlink()
                report["files_cleaned"].append({
                    "file": "stats.json",
                    "size_bytes": size,
                })
                self.plugin.stat_module.stat_data = {"groups": {}, "join_records": {}}
                logger.info(f"[{PLUGIN_NAME}] 已清除统计数据，影响 {report['records_affected']} 条记录")
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 清除统计数据失败: {e}")
                report["error"] = str(e)
        return report

    def clear_reports(self) -> dict:
        report = {"action": "clear_reports", "files_cleaned": [], "records_affected": 0}
        report_file = Path(DATA_DIR) / "reports.json"
        if report_file.exists():
            try:
                size = report_file.stat().st_size
                import json
                try:
                    with open(report_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    record_count = sum(
                        len(g.get("records", []))
                        for g in data.get("groups", {}).values()
                    )
                    report["records_affected"] = record_count
                except Exception:
                    pass
                report_file.unlink()
                report["files_cleaned"].append({
                    "file": "reports.json",
                    "size_bytes": size,
                })
                self.plugin.report_module.report_data = {"next_id": 1, "groups": {}}
                logger.info(f"[{PLUGIN_NAME}] 已清除举报数据，影响 {report['records_affected']} 条记录")
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 清除举报数据失败: {e}")
                report["error"] = str(e)
        return report

    def clear_all_data(self) -> dict:
        reports = [
            self.clear_stat(),
            self.clear_checkin(),
            self.clear_sleep(),
            self.clear_reports(),
        ]
        report = {
            "action": "clear_all",
            "total_files_cleaned": sum(len(r["files_cleaned"]) for r in reports),
            "total_records_affected": sum(r.get("records_affected", 0) for r in reports),
            "details": reports,
        }
        self.plugin._admin_sessions = {}
        self._save_admin_sessions(force=True)
        self._init_admin_whitelist_sessions()
        logger.info(
            f"[{PLUGIN_NAME}] 已清除所有数据: "
            f"{report['total_files_cleaned']} 个文件, "
            f"{report['total_records_affected']} 条记录"
        )
        return report

    async def api_data_manage(self):
        from quart import request, jsonify

        try:
            method = request.method

            if method == "GET":
                action = request.args.get("action", "overview")
                if action == "overview":
                    return await self._api_data_overview()
                elif action == "stat_detail":
                    return await self._api_stat_detail()
                elif action == "checkin_detail":
                    return await self._api_checkin_detail()
                elif action == "report_detail":
                    return await self._api_report_detail()
                elif action == "admin_sessions":
                    return await self._api_admin_sessions_detail()
                elif action == "get_user_stat":
                    return await self._api_get_user_stat()
                elif action == "get_user_checkin":
                    return await self._api_get_user_checkin()
                elif action == "clear_status":
                    return await self._api_clear_status()
                else:
                    return jsonify({"status": "error", "message": "未知操作"}), 400

            elif method == "POST":
                try:
                    payload = await request.get_json(silent=True) or {}
                except Exception:
                    payload = {}
                action = payload.get("action", "")

                if action == "reset_stat":
                    group_id = payload.get("group_id", "")
                    if group_id:
                        if group_id in self.plugin.stat_module.stat_data.get("groups", {}):
                            del self.plugin.stat_module.stat_data["groups"][group_id]
                        if group_id in self.plugin.stat_module.stat_data.get("join_records", {}):
                            del self.plugin.stat_module.stat_data["join_records"][group_id]
                    else:
                        self.plugin.stat_module.stat_data = {
                            "groups": {},
                            "join_records": {},
                        }
                    self.plugin.stat_module._save_stat_data(force=True)
                    logger.info(f"[{PLUGIN_NAME}] 统计数据已重置（群: {group_id or '全部'}）")
                    return jsonify({"status": "ok", "message": "统计数据已重置"})

                elif action == "reset_checkin":
                    group_id = payload.get("group_id", "")
                    if group_id:
                        if group_id in self.plugin.checkin_module.checkin_data.get("groups", {}):
                            del self.plugin.checkin_module.checkin_data["groups"][group_id]
                    else:
                        self.plugin.checkin_module.checkin_data = {
                            "groups": {},
                        }
                    self.plugin.checkin_module._save_checkin_data(force=True)
                    logger.info(f"[{PLUGIN_NAME}] 打卡数据已重置（群: {group_id or '全部'}）")
                    return jsonify({"status": "ok", "message": "打卡数据已重置"})

                elif action == "reset_report":
                    group_id = payload.get("group_id", "")
                    if group_id:
                        if group_id in self.plugin.report_module.report_data.get("groups", {}):
                            del self.plugin.report_module.report_data["groups"][group_id]
                    else:
                        self.plugin.report_module.report_data = {
                            "next_id": 1,
                            "groups": {},
                        }
                    self.plugin.report_module._save_report_data(force=True)
                    logger.info(f"[{PLUGIN_NAME}] 举报数据已重置（群: {group_id or '全部'}）")
                    return jsonify({"status": "ok", "message": "举报数据已重置"})

                elif action == "reset_admin_sessions":
                    self.plugin._admin_sessions = {}
                    self._save_admin_sessions(force=True)
                    self._init_admin_whitelist_sessions()
                    logger.info(f"[{PLUGIN_NAME}] 管理员会话数据已重置")
                    return jsonify({"status": "ok", "message": "管理员会话数据已重置"})

                elif action == "reset_all":
                    self.plugin.stat_module.stat_data = {"groups": {}, "join_records": {}}
                    self.plugin.checkin_module.checkin_data = {"groups": {}}
                    self.plugin.report_module.report_data = {"next_id": 1, "groups": {}}
                    self.plugin._admin_sessions = {}
                    self.plugin.stat_module._save_stat_data(force=True)
                    self.plugin.checkin_module._save_checkin_data(force=True)
                    self.plugin.report_module._save_report_data(force=True)
                    self._save_admin_sessions(force=True)
                    self._init_admin_whitelist_sessions()
                    logger.info(f"[{PLUGIN_NAME}] 所有数据已重置")
                    return jsonify({"status": "ok", "message": "所有数据已重置"})

                elif action == "delete_user_stat":
                    group_id = payload.get("group_id", "")
                    user_id = payload.get("user_id", "")
                    if group_id and user_id:
                        group_stat = self.plugin.stat_module.stat_data.get("groups", {}).get(group_id, {})
                        if "active_users" in group_stat and user_id in group_stat["active_users"]:
                            del group_stat["active_users"][user_id]
                            self.plugin.stat_module._save_stat_data(force=True)
                            return jsonify({"status": "ok", "message": "用户统计数据已删除"})
                    return jsonify({"status": "error", "message": "参数错误"}), 400

                elif action == "delete_user_checkin":
                    group_id = payload.get("group_id", "")
                    user_id = payload.get("user_id", "")
                    if group_id and user_id:
                        group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {})
                        if "users" in group_checkin and user_id in group_checkin["users"]:
                            del group_checkin["users"][user_id]
                            self.plugin.checkin_module._save_checkin_data(force=True)
                            return jsonify({"status": "ok", "message": "用户打卡数据已删除"})
                    return jsonify({"status": "error", "message": "参数错误"}), 400

                elif action == "edit_user_stat":
                    group_id = payload.get("group_id", "")
                    user_id = payload.get("user_id", "")
                    fields = payload.get("fields", {})
                    if group_id and user_id and fields:
                        group_stat = self.plugin.stat_module.stat_data.get("groups", {}).get(group_id, {})
                        if "active_users" in group_stat and user_id in group_stat["active_users"]:
                            user_stat = group_stat["active_users"][user_id]
                            for k, v in fields.items():
                                if k in ("message_count", "first_seen", "last_seen", "user_name"):
                                    user_stat[k] = v
                            self.plugin.stat_module._save_stat_data(force=True)
                            logger.info(f"[{PLUGIN_NAME}] 已修改用户 {user_id} 的统计数据")
                            return jsonify({"status": "ok", "message": "用户统计数据已修改"})
                    return jsonify({"status": "error", "message": "参数错误"}), 400

                elif action == "edit_user_checkin":
                    group_id = payload.get("group_id", "")
                    user_id = payload.get("user_id", "")
                    fields = payload.get("fields", {})
                    if group_id and user_id and fields:
                        group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {})
                        if "users" in group_checkin and user_id in group_checkin["users"]:
                            user_checkin = group_checkin["users"][user_id]
                            for k, v in fields.items():
                                if k in ("count", "streak", "coins", "last_date", "user_name"):
                                    user_checkin[k] = v
                            self.plugin.checkin_module._save_checkin_data(force=True)
                            logger.info(f"[{PLUGIN_NAME}] 已修改用户 {user_id} 的打卡数据")
                            return jsonify({"status": "ok", "message": "用户打卡数据已修改"})
                    return jsonify({"status": "error", "message": "参数错误"}), 400

                elif action == "clear_checkin":
                    confirm = payload.get("confirm", False)
                    if not confirm:
                        return jsonify({
                            "status": "error",
                            "message": "此操作不可恢复，请传入 confirm=true 进行二次确认",
                        }), 400
                    result = self.clear_checkin()
                    return jsonify({"status": "ok", "message": "打卡数据已清除", "data": result})

                elif action == "clear_sleep":
                    confirm = payload.get("confirm", False)
                    if not confirm:
                        return jsonify({
                            "status": "error",
                            "message": "此操作不可恢复，请传入 confirm=true 进行二次确认",
                        }), 400
                    result = self.clear_sleep()
                    return jsonify({"status": "ok", "message": "睡眠作息数据已清除", "data": result})

                elif action == "clear_stat":
                    confirm = payload.get("confirm", False)
                    if not confirm:
                        return jsonify({
                            "status": "error",
                            "message": "此操作不可恢复，请传入 confirm=true 进行二次确认",
                        }), 400
                    result = self.clear_stat()
                    return jsonify({"status": "ok", "message": "统计数据已清除", "data": result})

                elif action == "clear_reports":
                    confirm = payload.get("confirm", False)
                    if not confirm:
                        return jsonify({
                            "status": "error",
                            "message": "此操作不可恢复，请传入 confirm=true 进行二次确认",
                        }), 400
                    result = self.clear_reports()
                    return jsonify({"status": "ok", "message": "举报数据已清除", "data": result})

                elif action == "clear_all":
                    confirm = payload.get("confirm", False)
                    if not confirm:
                        return jsonify({
                            "status": "error",
                            "message": "此操作将清除所有数据且不可恢复，请传入 confirm=true 进行二次确认",
                        }), 400
                    result = self.clear_all_data()
                    return jsonify({"status": "ok", "message": "所有数据已清除", "data": result})

                else:
                    return jsonify({"status": "error", "message": "未知操作"}), 400

            return jsonify({"status": "error", "message": "不支持的方法"}), 405
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 数据管理 API 出错: {e}")
            return jsonify({"status": "error", "message": f"服务器错误: {e}"}), 500

    async def _api_data_overview(self):
        from quart import jsonify

        stat_groups = len(self.plugin.stat_module.stat_data.get("groups", {}))
        checkin_groups = len(self.plugin.checkin_module.checkin_data.get("groups", {}))
        report_groups = len(self.plugin.report_module.report_data.get("groups", {}))
        total_stat_users = sum(len(g.get("active_users", {})) for g in self.plugin.stat_module.stat_data.get("groups", {}).values())
        total_checkin_users = sum(len(g.get("users", {})) for g in self.plugin.checkin_module.checkin_data.get("groups", {}).values())
        total_reports = sum(len(g.get("records", [])) for g in self.plugin.report_module.report_data.get("groups", {}).values())
        pending_reports = sum(
            sum(1 for r in g.get("records", []) if r.get("status") == "pending")
            for g in self.plugin.report_module.report_data.get("groups", {}).values()
        )
        admin_session_count = len(self.plugin._admin_sessions)

        return jsonify({
            "status": "ok",
            "data": {
                "stat_groups": stat_groups,
                "checkin_groups": checkin_groups,
                "report_groups": report_groups,
                "total_stat_users": total_stat_users,
                "total_checkin_users": total_checkin_users,
                "total_reports": total_reports,
                "pending_reports": pending_reports,
                "admin_session_count": admin_session_count,
            }
        })

    async def _api_stat_detail(self):
        from quart import jsonify, request

        group_id = request.args.get("group_id", "")
        groups_data = self.plugin.stat_module.stat_data.get("groups", {})

        if group_id:
            group_stat = groups_data.get(group_id, {})
            users = []
            for uid, ustat in group_stat.get("active_users", {}).items():
                users.append({
                    "user_id": uid,
                    "user_name": ustat.get("user_name", "") or ustat.get("custom_name", ""),
                    "message_count": ustat.get("message_count", 0),
                    "first_seen": ustat.get("first_seen", 0),
                    "last_seen": ustat.get("last_seen", 0),
                })
            users.sort(key=lambda x: x["last_seen"], reverse=True)
            return jsonify({
                "status": "ok",
                "data": {
                    "group_id": group_id,
                    "group_name": group_stat.get("group_name", group_id),
                    "users": users[:200],
                    "total_users": len(users),
                    "join_count": group_stat.get("join_count", 0),
                }
            })

        group_list = []
        for gid, gstat in groups_data.items():
            group_list.append({
                "group_id": gid,
                "group_name": gstat.get("group_name", gid),
                "user_count": len(gstat.get("active_users", {})),
                "join_count": gstat.get("join_count", 0),
            })
        return jsonify({"status": "ok", "data": group_list})

    async def _api_checkin_detail(self):
        from quart import jsonify, request

        group_id = request.args.get("group_id", "")
        groups_data = self.plugin.checkin_module.checkin_data.get("groups", {})

        if group_id:
            group_checkin = groups_data.get(group_id, {})
            users = []
            for uid, uinfo in group_checkin.get("users", {}).items():
                users.append({
                    "user_id": uid,
                    "user_name": uinfo.get("user_name", ""),
                    "count": uinfo.get("count", 0),
                    "streak": uinfo.get("streak", 0),
                    "last_date": uinfo.get("last_date", ""),
                    "coins": uinfo.get("coins", 0),
                })
            users.sort(key=lambda x: (x["streak"], x["count"]), reverse=True)
            return jsonify({
                "status": "ok",
                "data": {
                    "group_id": group_id,
                    "users": users[:200],
                    "total_users": len(users),
                }
            })

        group_list = []
        for gid, gdata in groups_data.items():
            group_list.append({
                "group_id": gid,
                "user_count": len(gdata.get("users", {})),
            })
        return jsonify({"status": "ok", "data": group_list})

    async def _api_report_detail(self):
        from quart import jsonify, request

        group_id = request.args.get("group_id", "")
        groups_data = self.plugin.report_module.report_data.get("groups", {})

        if group_id:
            group_reports = groups_data.get(group_id, {})
            records = group_reports.get("records", [])
            return jsonify({
                "status": "ok",
                "data": {
                    "group_id": group_id,
                    "records": records[-200:],
                    "total_count": len(records),
                }
            })

        group_list = []
        for gid, gdata in groups_data.items():
            records = gdata.get("records", [])
            pending = sum(1 for r in records if r.get("status") == "pending")
            group_list.append({
                "group_id": gid,
                "total_count": len(records),
                "pending_count": pending,
            })
        return jsonify({"status": "ok", "data": group_list})

    async def _api_admin_sessions_detail(self):
        from quart import jsonify

        sessions = []
        for uid, sinfo in self.plugin._admin_sessions.items():
            if isinstance(sinfo, dict):
                sessions.append({
                    "user_id": uid,
                    "has_private": bool(sinfo.get("private", "")),
                    "group_count": len(sinfo.get("group", {})),
                    "groups": list(sinfo.get("group", {}).keys()),
                })
            else:
                sessions.append({
                    "user_id": uid,
                    "has_private": True,
                    "group_count": 0,
                    "groups": [],
                })
        return jsonify({"status": "ok", "data": sessions})

    async def _api_get_user_stat(self):
        from quart import jsonify, request

        group_id = request.args.get("group_id", "")
        user_id = request.args.get("user_id", "")
        if not group_id or not user_id:
            return jsonify({"status": "error", "message": "缺少 group_id 或 user_id"}), 400

        group_stat = self.plugin.stat_module.stat_data.get("groups", {}).get(group_id, {})
        user_stat = group_stat.get("active_users", {}).get(user_id, {})
        if not user_stat:
            return jsonify({"status": "error", "message": "用户数据不存在"}), 404

        return jsonify({
            "status": "ok",
            "data": {
                "user_id": user_id,
                "group_id": group_id,
                "user_name": user_stat.get("user_name", "") or user_stat.get("custom_name", ""),
                "message_count": user_stat.get("message_count", 0),
                "first_seen": user_stat.get("first_seen", 0),
                "last_seen": user_stat.get("last_seen", 0),
            }
        })

    async def _api_get_user_checkin(self):
        from quart import jsonify, request

        group_id = request.args.get("group_id", "")
        user_id = request.args.get("user_id", "")
        if not group_id or not user_id:
            return jsonify({"status": "error", "message": "缺少 group_id 或 user_id"}), 400

        group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {})
        user_checkin = group_checkin.get("users", {}).get(user_id, {})
        if not user_checkin:
            return jsonify({"status": "error", "message": "用户数据不存在"}), 404

        return jsonify({
            "status": "ok",
            "data": {
                "user_id": user_id,
                "group_id": group_id,
                "user_name": user_checkin.get("user_name", ""),
                "count": user_checkin.get("count", 0),
                "streak": user_checkin.get("streak", 0),
                "coins": user_checkin.get("coins", 0),
                "last_date": user_checkin.get("last_date", ""),
            }
        })

    async def _api_clear_status(self):
        from quart import jsonify

        data_dir = Path(DATA_DIR)
        clearable_files = []
        total_size = 0

        data_files = [
            ("stats.json", "统计数据"),
            ("checkins.json", "打卡数据"),
            ("sleep.json", "睡眠作息数据"),
            ("reports.json", "举报数据"),
        ]

        for filename, description in data_files:
            file_path = data_dir / filename
            if file_path.exists():
                size = file_path.stat().st_size
                clearable_files.append({
                    "file": filename,
                    "description": description,
                    "size_bytes": size,
                })
                total_size += size

        return jsonify({
            "status": "ok",
            "data": {
                "clearable_files": clearable_files,
                "total_size_bytes": total_size,
                "total_size_display": self._format_size(total_size),
                "can_clear_all": len(clearable_files) > 0,
            }
        })

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
