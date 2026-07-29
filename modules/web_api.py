import time
import asyncio
from datetime import datetime, timedelta

from astrbot.api import logger

from .base import BaseModule, PLUGIN_NAME


class WebApiModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)

    async def api_get_stats(self):
        from quart import request, jsonify

        group_id = request.args.get("group_id", "")
        stat_config = self.config.get("stat_config", {})
        daily_hours = stat_config.get("daily_active_hours", 24)

        if not group_id:
            result = {}
            for gid in self.plugin.stat_module.stat_data["groups"]:
                group_stat = self.plugin.stat_module.stat_data["groups"][gid]
                result[gid] = {
                    "group_name": group_stat.get("group_name", ""),
                    "total_active_users": len(group_stat["active_users"]),
                    "daily_active": self.plugin.stat_module._get_daily_active_count(gid, daily_hours),
                    "today_join": self.plugin.stat_module._get_today_join_count(gid),
                    "yesterday_join": self.plugin.stat_module._get_yesterday_join_count(gid),
                    "today_messages": self.plugin.stat_module._get_today_message_count(gid),
                    "total_join": group_stat.get("join_count", 0),
                }
            return jsonify({"status": "ok", "data": result})

        group_stat = self.plugin.stat_module._get_group_stat(group_id)

        active_users_list = []
        checkin_users = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {}).get("users", {})
        for uid, ustat in group_stat["active_users"].items():
            checkin_info = checkin_users.get(uid, {})
            active_users_list.append({
                "user_id": uid,
                "user_name": ustat.get("custom_name", "") or ustat.get("user_name", ""),
                "first_seen": ustat.get("first_seen", 0),
                "last_seen": ustat.get("last_seen", 0),
                "message_count": ustat.get("message_count", 0),
                "checkin_count": checkin_info.get("count", 0),
                "checkin_streak": checkin_info.get("streak", 0),
            })

        active_users_list.sort(key=lambda x: x["last_seen"], reverse=True)

        days_data = []
        for i in range(6, -1, -1):
            date = datetime.now() - timedelta(days=i)
            date_str = date.strftime("%Y-%m-%d")
            msg_count = group_stat["messages"].get(date_str, 0)
            join_count = 0
            if group_id in self.plugin.stat_module.stat_data["join_records"]:
                join_count = len(self.plugin.stat_module.stat_data["join_records"][group_id].get(date_str, []))
            days_data.append({
                "date": date_str,
                "messages": msg_count,
                "joins": join_count,
            })

        today = datetime.now().strftime("%Y-%m-%d")
        checkin_users = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {}).get("users", {})
        today_checkin_count = sum(
            1 for u in checkin_users.values() if u.get("last_date") == today
        )
        total_checkin_users = len(checkin_users)

        night_owl_count = self.plugin.stat_module._get_night_owl_count(group_id)
        pending_reports = self.plugin.report_module._get_pending_report_count(group_id)
        avg_messages = self.plugin.stat_module._get_avg_messages_per_user(group_id)
        hourly_dist = self.plugin.stat_module._get_hourly_distribution(group_id)

        result = {
            "group_id": group_id,
            "group_name": group_stat.get("group_name", ""),
            "total_active_users": len(group_stat["active_users"]),
            "daily_active": self.plugin.stat_module._get_daily_active_count(group_id, daily_hours),
            "daily_active_hours": daily_hours,
            "today_join": self.plugin.stat_module._get_today_join_count(group_id),
            "yesterday_join": self.plugin.stat_module._get_yesterday_join_count(group_id),
            "today_messages": self.plugin.stat_module._get_today_message_count(group_id),
            "total_join": group_stat.get("join_count", 0),
            "first_seen": group_stat.get("first_seen", 0),
            "today_checkin": today_checkin_count,
            "total_checkin_users": total_checkin_users,
            "night_owl_count": night_owl_count,
            "pending_reports": pending_reports,
            "avg_messages_per_user": avg_messages,
            "hourly_distribution": hourly_dist,
            "active_users": active_users_list[:100],
            "days_data": days_data,
        }

        return jsonify({"status": "ok", "data": result})

    async def api_get_groups(self):
        from quart import jsonify

        groups = []
        for gid, gstat in self.plugin.stat_module.stat_data["groups"].items():
            groups.append({
                "group_id": gid,
                "group_name": gstat.get("group_name", gid),
            })

        return jsonify({"status": "ok", "data": groups})

    async def api_get_checkin(self):
        from quart import request, jsonify

        group_id = request.args.get("group_id", "")
        if not group_id:
            return jsonify({"status": "error", "message": "缺少 group_id"})

        group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {})
        users = group_checkin.get("users", {})

        today = datetime.now().strftime("%Y-%m-%d")
        today_checkin = sum(1 for u in users.values() if u.get("last_date") == today)

        rank_list = []
        for uid, info in users.items():
            rank_list.append({
                "user_id": uid,
                "user_name": info.get("user_name", "") or uid,
                "count": info.get("count", 0),
                "streak": info.get("streak", 0),
                "last_date": info.get("last_date", ""),
                "last_time": info.get("last_time", 0),
            })
        rank_list.sort(key=lambda x: (x["streak"], x["count"]), reverse=True)

        result = {
            "group_id": group_id,
            "total_checkin_users": len(users),
            "today_checkin": today_checkin,
            "rank": rank_list[:50],
        }
        return jsonify({"status": "ok", "data": result})

    async def api_profile(self):
        from quart import request, jsonify

        method = request.method
        group_id = request.args.get("group_id", "") or (await request.form).get("group_id", "")
        user_id = request.args.get("user_id", "") or (await request.form).get("user_id", "")

        if not group_id or not user_id:
            return jsonify({"status": "error", "message": "缺少 group_id 或 user_id"})

        group_stat = self.plugin.stat_module._get_group_stat(group_id)
        user_stat = group_stat["active_users"].get(user_id, {})

        if method == "GET":
            checkin_info = self.plugin.checkin_module.checkin_data.get("groups", {}).get(group_id, {}).get("users", {}).get(user_id, {})
            coins = checkin_info.get("coins", 0)
            is_admin = self.plugin.private_module._check_user_admin(user_id, group_id)
            role_text = "管理员" if is_admin else "普通成员"
            personal_settings = user_stat.get("personal_settings", {
                "nickname": "",
                "welcome_msg": True,
                "checkin_remind": True,
                "sleep_visibility": "public",
            })
            result = {
                "user_id": user_id,
                "user_name": user_stat.get("custom_name", "") or user_stat.get("user_name", ""),
                "message_count": user_stat.get("message_count", 0),
                "first_seen": user_stat.get("first_seen", 0),
                "last_seen": user_stat.get("last_seen", 0),
                "checkin_count": checkin_info.get("count", 0),
                "checkin_streak": checkin_info.get("streak", 0),
                "coins": coins,
                "report_count": self.plugin.report_module._get_user_report_count(group_id, user_id),
                "role": role_text,
                "personal_settings": personal_settings,
            }
            return jsonify({"status": "ok", "data": result})

        form = await request.form
        new_name = form.get("nickname", "").strip()
        if not new_name:
            return jsonify({"status": "error", "message": "昵称不能为空"})
        if len(new_name) > 20:
            return jsonify({"status": "error", "message": "昵称过长，最多20个字符"})

        if user_id not in group_stat["active_users"]:
            group_stat["active_users"][user_id] = {
                "user_name": "",
                "first_seen": int(time.time()),
                "last_seen": int(time.time()),
                "message_count": 0,
                "daily_active": {},
            }
        group_stat["active_users"][user_id]["custom_name"] = new_name
        self.plugin.stat_module._save_stat_data()

        return jsonify({"status": "ok", "data": {"nickname": new_name}})

    async def api_profile_settings(self):
        from quart import request, jsonify
        try:
            method = request.method
            group_id = request.args.get("group_id", "")
            user_id = request.args.get("user_id", "")

            post_data = {}
            if method in ("POST", "PUT"):
                try:
                    json_data = await request.get_json(silent=True)
                    if json_data and isinstance(json_data, dict):
                        post_data = json_data
                except Exception:
                    pass
                try:
                    form = await request.form
                    if form:
                        for k, v in form.items():
                            post_data.setdefault(k, v)
                except Exception:
                    pass
                group_id = group_id or post_data.get("group_id", "")
                user_id = user_id or post_data.get("user_id", "")

            if not group_id or not user_id:
                return jsonify({"status": "error", "message": "缺少 group_id 或 user_id"}), 400

            group_stat = self.plugin.stat_module._get_group_stat(group_id)
            user_stat = group_stat["active_users"].get(user_id)

            if not user_stat:
                user_stat = {
                    "user_name": "",
                    "first_seen": int(time.time()),
                    "last_seen": int(time.time()),
                    "message_count": 0,
                    "daily_active": {},
                }
                group_stat["active_users"][user_id] = user_stat

            if method == "GET":
                personal_settings = user_stat.get("personal_settings", {
                    "nickname": "",
                    "welcome_msg": True,
                    "checkin_remind": True,
                    "sleep_visibility": "public",
                })
                return jsonify({"status": "ok", "data": personal_settings})

            settings = post_data.get("settings", {})
            if not isinstance(settings, dict):
                return jsonify({"status": "error", "message": "settings 参数必须是对象"}), 400

            current_settings = user_stat.get("personal_settings", {})
            current_settings.update({
                "nickname": str(settings.get("nickname", current_settings.get("nickname", ""))),
                "welcome_msg": bool(settings.get("welcome_msg", current_settings.get("welcome_msg", True))),
                "checkin_remind": bool(settings.get("checkin_remind", current_settings.get("checkin_remind", True))),
                "sleep_visibility": str(settings.get("sleep_visibility", current_settings.get("sleep_visibility", "public"))),
            })
            user_stat["personal_settings"] = current_settings

            if current_settings.get("nickname"):
                user_stat["custom_name"] = current_settings["nickname"]

            self.plugin.stat_module._save_stat_data()
            return jsonify({"status": "ok", "data": current_settings})
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 个人设置API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    async def api_reports(self):
        from quart import request, jsonify
        method = request.method

        group_id = request.args.get("group_id", "")
        post_data = {}
        if method in ("POST", "PUT", "DELETE"):
            try:
                json_data = await request.get_json(silent=True)
                if json_data and isinstance(json_data, dict):
                    post_data = json_data
            except Exception:
                pass
            try:
                form = await request.form
                if form:
                    for k, v in form.items():
                        post_data.setdefault(k, v)
            except Exception:
                pass
            group_id = group_id or post_data.get("group_id", "")

        if not group_id:
            return jsonify({"status": "error", "message": "缺少 group_id 参数"})

        if not self._is_group_allowed(group_id):
            return jsonify({"status": "error", "message": "该群未启用插件"})

        group_reports = self.plugin.report_module._get_group_reports(group_id)
        records = group_reports.get("records", [])

        if method == "GET":
            status_filter = request.args.get("status", "")
            result = list(records)
            if status_filter:
                result = [r for r in result if r.get("status") == status_filter]
            result.sort(key=lambda x: x.get("created_at", 0), reverse=True)
            return jsonify({"status": "ok", "data": result})

        if method == "POST":
            action = str(post_data.get("action", "")).strip()
            record_id = str(post_data.get("id", "")).strip()
            handler = str(post_data.get("handler", "")).strip()

            if not record_id or not action:
                return jsonify({"status": "error", "message": "参数不完整"})

            try:
                rid = int(record_id)
            except (ValueError, TypeError):
                return jsonify({"status": "error", "message": "无效的记录ID"})

            found = None
            for r in records:
                if r.get("id") == rid:
                    found = r
                    break

            if action == "delete":
                original_len = len(records)
                group_reports["records"] = [r for r in records if r.get("id") != rid]
                if len(group_reports["records"]) == original_len:
                    return jsonify({"status": "error", "message": "记录不存在"})
                self.plugin.report_module._save_report_data(force=True)
                return jsonify({"status": "ok", "message": "删除成功"})

            if not found:
                return jsonify({"status": "error", "message": "记录不存在"})

            report_config = self.config.get("report_config", {})

            if action == "handle":
                result = str(post_data.get("result", "")).strip()
                warn = post_data.get("warn", False)
                mute_minutes = int(post_data.get("mute_minutes", 0) or 0)
                note = str(post_data.get("note", "")).strip()

                if result not in ("resolved", "rejected"):
                    return jsonify({"status": "error", "message": "无效的处理结果"})

                found["status"] = result
                found["warned"] = bool(warn)
                found["mute_minutes"] = mute_minutes
                found["mute_until"] = int(time.time()) + mute_minutes * 60 if mute_minutes > 0 else 0
                found["handle_note"] = note
                found["handled_at"] = int(time.time())
                found["handler"] = handler
                self.plugin.report_module._save_report_data(force=True)

                exec_results = []
                if result == "resolved":
                    target_id = found.get("target_id", "")
                    group_umo = self.plugin.private_module._get_group_session_any_admin(group_id)
                    if target_id and group_umo:
                        if mute_minutes > 0:
                            mute_ok = await self.plugin.private_module._mute_user(group_umo, target_id, mute_minutes)
                            exec_results.append(f"禁言{'成功' if mute_ok else '失败'}")
                            found["mute_executed"] = mute_ok
                        if warn:
                            warn_ok = await self.plugin.private_module._warn_user(group_umo, target_id, found.get("reason", "违规行为"))
                            exec_results.append(f"警告{'成功' if warn_ok else '失败'}")
                            found["warn_executed"] = warn_ok
                    else:
                        if not target_id:
                            exec_results.append("无被举报人ID")
                        if not group_umo:
                            exec_results.append("无可用群会话")
                    self.plugin.report_module._save_report_data(force=True)

                    asyncio.create_task(self.plugin.private_module._notify_target_on_handle(found, group_id))

                self.plugin.report_module._notify_reporter_on_handle(found)

                return jsonify({"status": "ok", "data": found, "exec_results": exec_results})

            if action == "resolve":
                default_warn = report_config.get("default_warn", True)
                default_mute = int(report_config.get("default_mute_minutes", 30))
                found["status"] = "resolved"
                found["warned"] = bool(default_warn)
                found["mute_minutes"] = default_mute
                found["mute_until"] = int(time.time()) + default_mute * 60 if default_mute > 0 else 0
            elif action == "reject":
                found["status"] = "rejected"
                found["warned"] = False
                found["mute_minutes"] = 0
                found["mute_until"] = 0
            else:
                return jsonify({"status": "error", "message": "无效的操作"})

            found["handled_at"] = int(time.time())
            found["handler"] = handler
            self.plugin.report_module._save_report_data(force=True)

            exec_results = []
            if action == "resolve":
                target_id = found.get("target_id", "")
                group_umo = self.plugin.private_module._get_group_session_any_admin(group_id)
                if target_id and group_umo:
                    if default_mute > 0:
                        mute_ok = await self.plugin.private_module._mute_user(group_umo, target_id, default_mute)
                        exec_results.append(f"禁言{'成功' if mute_ok else '失败'}")
                        found["mute_executed"] = mute_ok
                    if default_warn:
                        warn_ok = await self.plugin.private_module._warn_user(group_umo, target_id, found.get("reason", "违规行为"))
                        exec_results.append(f"警告{'成功' if warn_ok else '失败'}")
                        found["warn_executed"] = warn_ok
                else:
                    if not target_id:
                        exec_results.append("无被举报人ID")
                    if not group_umo:
                        exec_results.append("无可用群会话")
                self.plugin.report_module._save_report_data(force=True)
                asyncio.create_task(self.plugin.private_module._notify_target_on_handle(found, group_id))

            self.plugin.report_module._notify_reporter_on_handle(found)

            return jsonify({"status": "ok", "data": found, "exec_results": exec_results})

        return jsonify({"status": "error", "message": "不支持的方法"})

    async def api_report_stats(self):
        from quart import request, jsonify

        group_id = request.args.get("group_id", "")
        if not group_id:
            return jsonify({"status": "error", "message": "缺少 group_id 参数"})

        if not self._is_group_allowed(group_id):
            return jsonify({"status": "error", "message": "该群未启用插件"})

        group_reports = self.plugin.report_module._get_group_reports(group_id)
        records = group_reports.get("records", [])

        total = len(records)
        pending = 0
        resolved = 0
        rejected = 0
        today_count = 0

        today_start = int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())

        for r in records:
            status = r.get("status", "pending")
            if status == "pending":
                pending += 1
            elif status == "resolved":
                resolved += 1
            elif status == "rejected":
                rejected += 1
            if r.get("created_at", 0) >= today_start:
                today_count += 1

        return jsonify({
            "status": "ok",
            "data": {
                "total": total,
                "pending": pending,
                "resolved": resolved,
                "rejected": rejected,
                "today_count": today_count,
            },
        })

    async def api_config_get(self):
        from quart import jsonify
        import copy

        config_copy = copy.deepcopy(dict(self.config))
        return jsonify({"status": "ok", "data": config_copy})

    async def api_config_save(self):
        from quart import request, jsonify

        try:
            payload = await request.get_json(silent=True) or {}
        except Exception:
            payload = {}

        updates = []
        if "updates" in payload and isinstance(payload["updates"], list):
            updates = payload["updates"]
        elif "key_path" in payload and "value" in payload:
            updates = [{"key_path": payload["key_path"], "value": payload["value"]}]

        if not updates:
            return jsonify({"status": "error", "message": "缺少更新数据"}), 400

        for update_item in updates:
            key_path = update_item.get("key_path", "")
            value = update_item.get("value")

            if not key_path:
                continue

            keys = key_path.split(".")
            if len(keys) < 2:
                continue

            top_key = keys[0]

            if top_key not in self.config:
                continue

            config_obj = self.config[top_key]
            if not isinstance(config_obj, dict):
                continue

            current = config_obj
            for k in keys[1:-1]:
                if not isinstance(current, dict):
                    break
                if k not in current:
                    current[k] = {}
                current = current[k]

            if current is None or not isinstance(current, dict):
                continue

            current[keys[-1]] = value
            try:
                self.config.set(top_key, config_obj)
            except Exception:
                pass

        try:
            self.config.save_config()
            logger.info(f"[{PLUGIN_NAME}] 配置保存成功")
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存配置失败: {e}")
            return jsonify({"status": "error", "message": f"保存失败: {e}"}), 500

        return jsonify({"status": "ok", "message": "保存成功"})

    async def api_sensitive(self):
        """敏感词检测 API 接口"""
        from quart import request, jsonify
        try:
            method = request.method

            group_id = request.args.get("group_id", "")
            post_data = {}
            if method in ("POST", "PUT", "DELETE"):
                try:
                    json_data = await request.get_json(silent=True)
                    if json_data and isinstance(json_data, dict):
                        post_data = json_data
                except Exception:
                    pass
                try:
                    form = await request.form
                    if form:
                        for k, v in form.items():
                            post_data.setdefault(k, v)
                except Exception:
                    pass
                group_id = group_id or post_data.get("group_id", "")

            if method == "GET":
                action = request.args.get("action", "")

                if action == "words":
                    words = self.plugin.sensitive_module.list_words(group_id)
                    return jsonify({"status": "ok", "data": words})

                if action == "status":
                    status = self.plugin.sensitive_module.get_status(group_id)
                    return jsonify({"status": "ok", "data": status})

                if action == "violations":
                    stats = self.plugin.sensitive_module.get_violation_stats(group_id)
                    return jsonify({"status": "ok", "data": stats})

                if action == "config":
                    config = self.plugin.sensitive_module._get_config(group_id)
                    group_overrides = self.plugin.sensitive_module.sensitive_data.get("group_overrides", {}).get(group_id, {}) if group_id else {}
                    return jsonify({"status": "ok", "data": {"config": config, "group_overrides": group_overrides}})

                if action == "whitelist":
                    return jsonify({
                        "status": "ok",
                        "data": {
                        "groups": self.plugin.sensitive_module.sensitive_data.get("whitelist_groups", []),
                        "users": self.plugin.sensitive_module.sensitive_data.get("whitelist_users", []),
                    }})

                if action == "blacklist":
                    return jsonify({
                        "status": "ok",
                        "data": {
                        "groups": self.plugin.sensitive_module.sensitive_data.get("blacklist_groups", []),
                        "users": self.plugin.sensitive_module.sensitive_data.get("blacklist_users", []),
                    }})

                words = self.plugin.sensitive_module.list_words(group_id)
                status = self.plugin.sensitive_module.get_status(group_id)
                config = self.plugin.sensitive_module._get_config(group_id)
                group_overrides = self.plugin.sensitive_module.sensitive_data.get("group_overrides", {}).get(group_id, {}) if group_id else {}
                violations = self.plugin.sensitive_module.get_violation_stats(group_id)
                whitelist = {
                    "groups": self.plugin.sensitive_module.sensitive_data.get("whitelist_groups", []),
                    "users": self.plugin.sensitive_module.sensitive_data.get("whitelist_users", []),
                }
                blacklist = {
                    "groups": self.plugin.sensitive_module.sensitive_data.get("blacklist_groups", []),
                    "users": self.plugin.sensitive_module.sensitive_data.get("blacklist_users", []),
                }
                return jsonify({
                    "status": "ok",
                    "data": {
                        "words": words,
                        "status": status,
                        "config": config,
                        "group_overrides": group_overrides,
                        "violations": violations,
                        "whitelist": whitelist,
                        "blacklist": blacklist,
                    }
                })

            if method == "POST":
                action = str(post_data.get("action", "")).strip()

                if action == "add_word":
                    word = str(post_data.get("word", "")).strip()
                    scope = str(post_data.get("scope", "group")).strip()
                    target_group = group_id if scope == "group" else ""
                    if not word:
                        return jsonify({"status": "error", "message": "敏感词不能为空"})
                    ok = self.plugin.sensitive_module.add_word(word, target_group)
                    if ok:
                        return jsonify({"status": "ok", "message": "添加成功"})
                    else:
                        return jsonify({"status": "error", "message": "添加失败（可能已存在）"})

                if action == "remove_word":
                    word = str(post_data.get("word", "")).strip()
                    scope = str(post_data.get("scope", "group")).strip()
                    target_group = group_id if scope == "group" else ""
                    if not word:
                        return jsonify({"status": "error", "message": "敏感词不能为空"})
                    ok = self.plugin.sensitive_module.remove_word(word, target_group)
                    if ok:
                        return jsonify({"status": "ok", "message": "删除成功"})
                    else:
                        return jsonify({"status": "error", "message": "删除失败（不存在）"})

                if action == "set_config":
                    if not group_id:
                        return jsonify({"status": "error", "message": "缺少 group_id"})
                    config_updates = post_data.get("config", {})
                    if not isinstance(config_updates, dict):
                        return jsonify({"status": "error", "message": "配置数据格式错误"})
                    self.plugin.sensitive_module.set_group_config(group_id, config_updates)
                    return jsonify({"status": "ok", "message": "设置成功"})

                if action == "add_whitelist":
                    target_type = str(post_data.get("type", "user")).strip()
                    target_id = str(post_data.get("id", "")).strip()
                    if not target_id:
                        return jsonify({"status": "error", "message": "ID不能为空"})
                    if target_type not in ("user", "group"):
                        return jsonify({"status": "error", "message": "无效的类型"})
                    ok = self.plugin.sensitive_module.add_whitelist(target_type, target_id)
                    if ok:
                        return jsonify({"status": "ok", "message": "添加成功"})
                    else:
                        return jsonify({"status": "error", "message": "添加失败（可能已存在）"})

                if action == "remove_whitelist":
                    target_type = str(post_data.get("type", "user")).strip()
                    target_id = str(post_data.get("id", "")).strip()
                    if not target_id:
                        return jsonify({"status": "error", "message": "ID不能为空"})
                    if target_type not in ("user", "group"):
                        return jsonify({"status": "error", "message": "无效的类型"})
                    ok = self.plugin.sensitive_module.remove_whitelist(target_type, target_id)
                    if ok:
                        return jsonify({"status": "ok", "message": "删除成功"})
                    else:
                        return jsonify({"status": "error", "message": "删除失败（不存在）"})

                if action == "add_blacklist":
                    target_type = str(post_data.get("type", "user")).strip()
                    target_id = str(post_data.get("id", "")).strip()
                    if not target_id:
                        return jsonify({"status": "error", "message": "ID不能为空"})
                    if target_type not in ("user", "group"):
                        return jsonify({"status": "error", "message": "无效的类型"})
                    ok = self.plugin.sensitive_module.add_blacklist(target_type, target_id)
                    if ok:
                        return jsonify({"status": "ok", "message": "添加成功"})
                    else:
                        return jsonify({"status": "error", "message": "添加失败（可能已存在）"})

                if action == "remove_blacklist":
                    target_type = str(post_data.get("type", "user")).strip()
                    target_id = str(post_data.get("id", "")).strip()
                    if not target_id:
                        return jsonify({"status": "error", "message": "ID不能为空"})
                    if target_type not in ("user", "group"):
                        return jsonify({"status": "error", "message": "无效的类型"})
                    ok = self.plugin.sensitive_module.remove_blacklist(target_type, target_id)
                    if ok:
                        return jsonify({"status": "ok", "message": "删除成功"})
                    else:
                        return jsonify({"status": "error", "message": "删除失败（不存在）"})

                return jsonify({"status": "error", "message": "无效的操作"})

            return jsonify({"status": "error", "message": "不支持的方法"})
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 敏感词API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    async def api_data_charts(self):
        from quart import request, jsonify

        chart_type = request.args.get("type", "")
        days_str = request.args.get("days", "7")
        group_id = request.args.get("group_id", "")

        if chart_type not in ("checkin_trend", "user_growth", "feature_usage"):
            return jsonify({"status": "error", "message": "无效的图表类型"})

        try:
            days = max(1, min(int(days_str), 90))
        except (ValueError, TypeError):
            days = 7

        today = datetime.now().date()
        date_range = [
            (today - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
            for i in range(days)
        ]

        try:
            if chart_type == "checkin_trend":
                data = self._build_checkin_trend(date_range, group_id)
            elif chart_type == "user_growth":
                data = self._build_user_growth(date_range, group_id)
            else:
                data = self._build_feature_usage(date_range, group_id)
            return jsonify({"status": "ok", "data": data})
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 图表API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    def _build_checkin_trend(self, date_range, group_id):
        result = []
        for date_str in date_range:
            count = 0
            if group_id:
                groups = [group_id]
            else:
                groups = list(self.plugin.checkin_module.checkin_data.get("groups", {}).keys())

            for gid in groups:
                group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(gid, {})
                users = group_checkin.get("users", {})
                for u in users.values():
                    if u.get("last_date") == date_str:
                        count += 1

            result.append({"date": date_str, "value": count})
        return {"type": "checkin_trend", "dates": [d["date"] for d in result], "series": [{"name": "打卡人数", "data": [d["value"] for d in result]}]}

    def _build_user_growth(self, date_range, group_id):
        active_series = []
        new_user_series = []
        new_join_series = []

        for date_str in date_range:
            active_count = 0
            new_user_count = 0
            new_join_count = 0

            if group_id:
                groups = [group_id]
            else:
                groups = list(self.plugin.stat_module.stat_data.get("groups", {}).keys())

            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()

            for gid in groups:
                group_stat = self.plugin.stat_module.stat_data.get("groups", {}).get(gid, {})
                if not group_stat:
                    continue

                for uid, ustat in group_stat.get("active_users", {}).items():
                    daily_active = ustat.get("daily_active", {})
                    if date_str in daily_active and daily_active[date_str] > 0:
                        active_count += 1

                    first_seen = ustat.get("first_seen", 0)
                    if first_seen:
                        try:
                            first_date = datetime.fromtimestamp(first_seen).date()
                            if first_date == target_date:
                                new_user_count += 1
                        except (ValueError, OSError):
                            pass

                join_records = self.plugin.stat_module.stat_data.get("join_records", {}).get(gid, {})
                if date_str in join_records:
                    new_join_count += len(join_records[date_str])

            active_series.append(active_count)
            new_user_series.append(new_user_count)
            new_join_series.append(new_join_count)

        return {
            "type": "user_growth",
            "dates": date_range,
            "series": [
                {"name": "活跃用户", "data": active_series},
                {"name": "新增用户", "data": new_user_series},
                {"name": "新增入群", "data": new_join_series},
            ],
        }

    def _build_feature_usage(self, date_range, group_id):
        checkin_data = []
        sleep_data = []
        sensitive_data = []

        for date_str in date_range:
            checkin_count = 0
            sleep_count = 0
            sensitive_count = 0

            if group_id:
                groups = [group_id]
            else:
                groups = list(self.plugin.checkin_module.checkin_data.get("groups", {}).keys())
                sleep_groups = list(self.plugin.sleep_module.sleep_data.get("groups", {}).keys())
                sensitive_groups = list(self.plugin.sensitive_module.sensitive_data.get("violations", {}).keys())
                all_groups = set(groups + sleep_groups + sensitive_groups)
                groups = list(all_groups) if all_groups else []

            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()

            for gid in groups:
                group_checkin = self.plugin.checkin_module.checkin_data.get("groups", {}).get(gid, {})
                for u in group_checkin.get("users", {}).values():
                    if u.get("last_date") == date_str:
                        checkin_count += 1

                group_sleep = self.plugin.sleep_module.sleep_data.get("groups", {}).get(gid, {})
                for session in group_sleep.get("sessions", []):
                    for ts_field in ("sleep_time", "wake_time"):
                        ts = session.get(ts_field, 0)
                        if ts:
                            try:
                                session_date = datetime.fromtimestamp(ts).date()
                                if session_date == target_date:
                                    sleep_count += 1
                                    break
                            except (ValueError, OSError):
                                pass

                group_violations = self.plugin.sensitive_module.sensitive_data.get("violations", {}).get(gid, {})
                if isinstance(group_violations, dict):
                    for uid, info in group_violations.items():
                        if isinstance(info, dict):
                            last_time = info.get("last_time", 0)
                            if last_time:
                                try:
                                    violation_date = datetime.fromtimestamp(last_time).date()
                                    if violation_date == target_date:
                                        sensitive_count += 1
                                except (ValueError, OSError):
                                    pass

            checkin_data.append(checkin_count)
            sleep_data.append(sleep_count)
            sensitive_data.append(sensitive_count)

        return {
            "type": "feature_usage",
            "dates": date_range,
            "series": [
                {"name": "打卡", "data": checkin_data},
                {"name": "睡眠", "data": sleep_data},
                {"name": "敏感词", "data": sensitive_data},
            ],
        }

    async def api_sleep(self):
        from quart import request, jsonify

        try:
            method = request.method
            group_id = request.args.get("group_id", "")

            post_data = {}
            if method in ("POST", "PUT", "DELETE"):
                try:
                    json_data = await request.get_json(silent=True)
                    if json_data and isinstance(json_data, dict):
                        post_data = json_data
                except Exception:
                    pass
                try:
                    form = await request.form
                    if form:
                        for k, v in form.items():
                            post_data.setdefault(k, v)
                except Exception:
                    pass
                group_id = group_id or post_data.get("group_id", "")

            if not group_id:
                return jsonify({"status": "error", "message": "缺少 group_id 参数"})

            if not self._is_group_allowed(group_id):
                return jsonify({"status": "error", "message": "该群未启用插件"})

            if method == "GET":
                stats = self.plugin.sleep_module.get_group_sleep_stats(group_id)
                rank = self.plugin.sleep_module.get_sleep_rank(group_id, limit=50, sort_by="streak")
                sessions = self.plugin.sleep_module.get_recent_sessions(group_id, limit=100)

                result = {
                    "stats": stats,
                    "rank": rank,
                    "sessions": sessions,
                }
                return jsonify({"status": "ok", "data": result})

            if method == "POST":
                action = str(post_data.get("action", "")).strip()
                session_id = str(post_data.get("id", "")).strip()

                if not session_id or not action:
                    return jsonify({"status": "error", "message": "参数不完整"})

                try:
                    sid = int(session_id)
                except (ValueError, TypeError):
                    return jsonify({"status": "error", "message": "无效的会话ID"})

                if action == "delete":
                    success = self.plugin.sleep_module.delete_session(group_id, sid)
                    if success:
                        return jsonify({"status": "ok", "message": "删除成功"})
                    else:
                        return jsonify({"status": "error", "message": "记录不存在"})

                if action == "update":
                    sleep_time = post_data.get("sleep_time")
                    wake_time = post_data.get("wake_time")

                    if sleep_time is not None:
                        try:
                            sleep_time = int(sleep_time)
                        except (ValueError, TypeError):
                            return jsonify({"status": "error", "message": "无效的入睡时间"})
                    if wake_time is not None:
                        try:
                            wake_time = int(wake_time)
                        except (ValueError, TypeError):
                            return jsonify({"status": "error", "message": "无效的起床时间"})

                    success = self.plugin.sleep_module.update_session(
                        group_id, sid, sleep_time, wake_time
                    )
                    if success:
                        return jsonify({"status": "ok", "message": "更新成功"})
                    else:
                        return jsonify({"status": "error", "message": "记录不存在"})

                return jsonify({"status": "error", "message": "无效的操作"})

            return jsonify({"status": "error", "message": "不支持的方法"})
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 睡眠API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    async def api_logs(self):
        from quart import request, jsonify

        try:
            method = request.method
            log_module = self.plugin.log_manager_module

            if method == "GET":
                level = request.args.get("level", "")
                log_type = request.args.get("type", "")
                start_time_str = request.args.get("start_time", "")
                end_time_str = request.args.get("end_time", "")
                keyword = request.args.get("keyword", "")

                start_time = None
                end_time = None
                if start_time_str:
                    try:
                        start_time = int(start_time_str)
                    except (ValueError, TypeError):
                        pass
                if end_time_str:
                    try:
                        end_time = int(end_time_str)
                    except (ValueError, TypeError):
                        pass

                logs = log_module.get_logs(
                    level=level or None,
                    log_type=log_type or None,
                    start_time=start_time,
                    end_time=end_time,
                    keyword=keyword or None,
                )
                return jsonify({"status": "ok", "data": logs})

            if method == "POST":
                try:
                    payload = await request.get_json(silent=True) or {}
                except Exception:
                    payload = {}
                action = str(payload.get("action", "")).strip()
                if action == "clear_all":
                    count = log_module.clear_logs()
                    return jsonify({"status": "ok", "message": "日志已清空", "data": {"cleared": count}})
                return jsonify({"status": "error", "message": "无效的操作"}), 400

            if method == "DELETE":
                before_days_str = request.args.get("before_days", "")
                before_days = None
                if before_days_str:
                    try:
                        before_days = int(before_days_str)
                    except (ValueError, TypeError):
                        return jsonify({"status": "error", "message": "before_days 参数无效"}), 400
                count = log_module.clear_logs(before_days=before_days)
                return jsonify({"status": "ok", "message": "日志已清除", "data": {"cleared": count}})

            return jsonify({"status": "error", "message": "不支持的方法"}), 405
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 日志API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    async def api_logs_config(self):
        from quart import request, jsonify

        try:
            method = request.method
            log_module = self.plugin.log_manager_module

            if method == "GET":
                config = log_module.get_log_config()
                stats = log_module.get_log_stats()
                return jsonify({"status": "ok", "data": {"config": config, "stats": stats}})

            if method == "POST":
                try:
                    payload = await request.get_json(silent=True) or {}
                except Exception:
                    payload = {}
                updates = payload.get("updates", {})
                if not isinstance(updates, dict):
                    return jsonify({"status": "error", "message": "参数错误"}), 400
                changes = log_module.update_log_config(updates)
                return jsonify({"status": "ok", "data": changes})

            return jsonify({"status": "error", "message": "不支持的方法"}), 405
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 日志配置API异常: {e}", exc_info=True)
            return jsonify({"status": "error", "message": f"服务器错误: {str(e)}"}), 500

    async def api_logs_export(self):
        from quart import request, Response
        import json as json_mod

        try:
            log_module = self.plugin.log_manager_module
            level = request.args.get("level", "")
            log_type = request.args.get("type", "")
            start_time_str = request.args.get("start_time", "")
            end_time_str = request.args.get("end_time", "")
            keyword = request.args.get("keyword", "")

            start_time = None
            end_time = None
            if start_time_str:
                try:
                    start_time = int(start_time_str)
                except (ValueError, TypeError):
                    pass
            if end_time_str:
                try:
                    end_time = int(end_time_str)
                except (ValueError, TypeError):
                    pass

            filters = {
                "level": level or None,
                "log_type": log_type or None,
                "start_time": start_time,
                "end_time": end_time,
                "keyword": keyword or None,
            }
            export_data = log_module.export_logs(filters)
            content = json_mod.dumps(export_data, ensure_ascii=False, indent=2)
            filename = f"logs_{int(time.time())}.json"
            return Response(
                content,
                status=200,
                content_type="application/json; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "Content-Length": str(len(content.encode("utf-8"))),
                },
            )
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 日志导出异常: {e}", exc_info=True)
            from quart import jsonify
            return jsonify({"status": "error", "message": f"导出失败: {str(e)}"}), 500
