import json
import os
import time
from datetime import datetime, timedelta

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


class StatModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._stat_dirty: bool = False
        self._stat_last_save: float = time.time()
        self._stat_save_interval = 30
        self.stat_data = self._load_stat_data()

    def _get_stat_file(self):
        """兼容旧代码（v1.2.0 实际使用 SQLite）"""
        return os.path.join(DATA_DIR, "stats.json")

    def _load_stat_data(self):
        """v1.2.0: 从 SQLite 加载统计数据，结构保持与旧版一致"""
        data = {"groups": {}, "join_records": {}}
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return data
            blob = db.ns_get("plugin_blob", "stat_data", None)
            if blob and isinstance(blob, dict):
                data = blob
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载统计数据失败: {e}")
        data.setdefault("groups", {})
        data.setdefault("join_records", {})
        return data

    def _save_stat_data(self, force: bool = False):
        """v1.2.0: 将统计数据持久化到 SQLite（整体 JSON blob）"""
        now = time.time()
        if not force:
            if now - self._stat_last_save < self._stat_save_interval:
                self._stat_dirty = True
                return
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            db.ns_set("plugin_blob", "stat_data", self.stat_data)
            self._stat_dirty = False
            self._stat_last_save = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存统计数据失败: {e}")

    def _maybe_flush_stat(self):
        if self._stat_dirty and time.time() - self._stat_last_save >= self._stat_save_interval:
            self._save_stat_data(force=True)

    def _get_group_stat(self, group_id: str):
        if group_id not in self.stat_data["groups"]:
            self.stat_data["groups"][group_id] = {
                "group_name": "",
                "member_count": 0,
                "join_count": 0,
                "active_users": {},
                "messages": {},
                "first_seen": int(time.time()),
            }
        return self.stat_data["groups"][group_id]

    def _record_user_active(self, group_id: str, user_id: str, user_name: str = ""):
        group_stat = self._get_group_stat(group_id)
        now = int(time.time())
        date_str = datetime.now().strftime("%Y-%m-%d")

        if user_id not in group_stat["active_users"]:
            group_stat["active_users"][user_id] = {
                "user_name": user_name,
                "first_seen": now,
                "last_seen": now,
                "message_count": 0,
                "daily_active": {},
            }

        user_stat = group_stat["active_users"][user_id]
        user_stat["last_seen"] = now
        user_stat["message_count"] += 1
        if user_name:
            user_stat["user_name"] = user_name

        if date_str not in user_stat["daily_active"]:
            user_stat["daily_active"][date_str] = 0
        user_stat["daily_active"][date_str] += 1

        if date_str not in group_stat["messages"]:
            group_stat["messages"][date_str] = 0
        group_stat["messages"][date_str] += 1

        self._save_stat_data(force=False)
        self._maybe_flush_stat()

    def _record_join(self, group_id: str, user_id: str, user_name: str = ""):
        date_str = datetime.now().strftime("%Y-%m-%d")
        if group_id not in self.stat_data["join_records"]:
            self.stat_data["join_records"][group_id] = {}
        if date_str not in self.stat_data["join_records"][group_id]:
            self.stat_data["join_records"][group_id][date_str] = []

        self.stat_data["join_records"][group_id][date_str].append({
            "user_id": user_id,
            "user_name": user_name,
            "time": int(time.time()),
        })

        group_stat = self._get_group_stat(group_id)
        group_stat["join_count"] += 1

        self._save_stat_data()

    def _get_daily_active_count(self, group_id: str, hours: int = 24):
        group_stat = self._get_group_stat(group_id)
        cutoff = int(time.time()) - hours * 3600
        count = 0
        for user_id, user_stat in group_stat["active_users"].items():
            if user_stat["last_seen"] >= cutoff:
                count += 1
        return count

    def _get_today_join_count(self, group_id: str):
        date_str = datetime.now().strftime("%Y-%m-%d")
        if group_id not in self.stat_data["join_records"]:
            return 0
        if date_str not in self.stat_data["join_records"][group_id]:
            return 0
        return len(self.stat_data["join_records"][group_id][date_str])

    def _get_yesterday_join_count(self, group_id: str):
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        if group_id not in self.stat_data["join_records"]:
            return 0
        if yesterday not in self.stat_data["join_records"][group_id]:
            return 0
        return len(self.stat_data["join_records"][group_id][yesterday])

    def _get_today_message_count(self, group_id: str):
        group_stat = self._get_group_stat(group_id)
        date_str = datetime.now().strftime("%Y-%m-%d")
        return group_stat["messages"].get(date_str, 0)

    def _get_night_owl_count(self, group_id: str):
        group_stat = self._get_group_stat(group_id)
        now = time.time()
        cutoff_24h = now - 24 * 3600
        count = 0
        for user_stat in group_stat["active_users"].values():
            last_seen = user_stat.get("last_seen", 0)
            if last_seen < cutoff_24h:
                continue
            hour = datetime.fromtimestamp(last_seen).hour
            if 0 <= hour < 6:
                count += 1
        return count

    def _get_avg_messages_per_user(self, group_id: str):
        group_stat = self._get_group_stat(group_id)
        daily_active = self._get_daily_active_count(group_id, 24)
        if daily_active == 0:
            return 0
        today_msgs = self._get_today_message_count(group_id)
        return round(today_msgs / daily_active, 1)

    def _get_hourly_distribution(self, group_id: str) -> list:
        group_stat = self._get_group_stat(group_id)
        hours = [0] * 24
        now = time.time()
        cutoff_24h = now - 24 * 3600
        for user_stat in group_stat["active_users"].values():
            last_seen = user_stat.get("last_seen", 0)
            if last_seen < cutoff_24h:
                continue
            hour = datetime.fromtimestamp(last_seen).hour
            hours[hour] += 1
        return hours

    def _build_stat_info(self, event: AstrMessageEvent, group_id: str) -> str:
        """数据统计文字版（被 yield 出去）。"""
        try:
            today_join = self._get_today_join_count(group_id)
            yesterday_join = self._get_yesterday_join_count(group_id)
            daily_active = self._get_daily_active_count(group_id)
            today_msgs = self._get_today_message_count(group_id)
            night_owl = self._get_night_owl_count(group_id)
            avg_msgs = self._get_avg_messages_per_user(group_id)

            lines = [
                "【群数据统计】",
                "",
                f"今日入群：{today_join} 人",
                f"昨日入群：{yesterday_join} 人",
                f"近24小时活跃：{daily_active} 人",
                f"今日消息数：{today_msgs} 条",
                f"人均消息：{avg_msgs} 条",
                f"夜猫子成员：{night_owl} 人",
                "",
                "发送「个人信息」查看自己的数据",
            ]
            return "\n".join(lines)
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 构建统计信息失败: {e}")
            return "统计数据加载失败，请稍后重试"

    async def _build_personal_info(self, event: AstrMessageEvent, group_id: str):
        """个人信息图片版（直接发送，不 yield）。"""
        import asyncio

        user_id = event.get_sender_id()
        if not user_id:
            await event.send(MessageChain().message("无法获取用户信息"))
            return

        group_stat = self._get_group_stat(group_id)
        user_stat = group_stat["active_users"].get(user_id, {})

        checkin_info = (
            self.plugin.checkin_module.checkin_data
            .get("groups", {}).get(group_id, {})
            .get("users", {}).get(user_id, {})
        )
        report_count = self.plugin.report_module._get_user_report_count(group_id, user_id)
        is_admin = self.plugin.private_module._check_user_admin(user_id, group_id)
        role_text = "管理员" if is_admin else "普通成员"

        custom_name = user_stat.get("custom_name", "")
        user_name = user_stat.get("user_name", "") or user_id
        display_name = custom_name or user_name

        template = self._load_profile_template()
        if not template:
            lines = [
                "【个人信息】",
                "",
                f"昵称：{display_name}",
                f"角色：{role_text}",
                f"消息数：{user_stat.get('message_count', 0)}",
                f"打卡次数：{checkin_info.get('count', 0)}",
                f"连续打卡：{checkin_info.get('streak', 0)} 天",
                f"金币：{checkin_info.get('coins', 0)}",
                f"被举报：{report_count} 次",
                f"首次活跃：{datetime.fromtimestamp(user_stat.get('first_seen', 0)).strftime('%Y-%m-%d') if user_stat.get('first_seen') else '-'}",
                f"最后活跃：{datetime.fromtimestamp(user_stat.get('last_seen', 0)).strftime('%Y-%m-%d %H:%M') if user_stat.get('last_seen') else '-'}",
                "",
                "发送「修改昵称 新昵称」可修改昵称",
            ]
            await event.send(MessageChain().message("\n".join(lines)))
            return

        mute_count = 0
        try:
            if hasattr(self.plugin, "sensitive_module") and self.plugin.sensitive_module:
                mute_count = self.plugin.sensitive_module.get_user_mute_count(group_id, user_id)
        except Exception:
            pass

        avg_sleep = "0"
        try:
            if hasattr(self.plugin, "sleep_module") and self.plugin.sleep_module:
                avg = self.plugin.sleep_module.get_user_avg_sleep_hours(group_id, user_id)
                avg_sleep = str(round(avg, 1)) if avg else "0"
        except Exception:
            pass

        plugin_data = {
            "name": display_name,
            "checkin": str(checkin_info.get("count", 0)),
            "coins": str(checkin_info.get("coins", 0)),
            "role": role_text,
            "reported": str(report_count),
            "muted": str(mute_count),
            "messages": str(user_stat.get("message_count", 0)),
            "sleep": avg_sleep,
            "streak": str(checkin_info.get("streak", 0)),
        }
        import json as _json
        tmpl_data = {"plugin_data": _json.dumps(plugin_data, ensure_ascii=False)}

        try:
            result = await asyncio.wait_for(
                self.plugin.html_render(
                    template,
                    tmpl_data,
                    return_url=False,
                    options={
                        "quality": 95,
                        "type": "jpeg",
                        "device_scale_factor": 2,
                        "full_page": False,
                        "wait_for_timeout": 0,
                        "disable_animations": True,
                    },
                ),
                timeout=20,
            )
            ok = await self._send_image_no_quote(event, result)
            if not ok:
                await event.send(MessageChain().message("个人信息图片发送失败，请稍后重试"))
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 生成个人信息图片失败: {e}")
            await event.send(MessageChain().message("个人信息加载失败，请稍后重试"))

    async def _handle_set_nickname(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str):
        """修改昵称：支持「修改昵称 XXX」「改名 XXX」两种格式。"""
        message_str = event.message_str.strip()

        new_name = ""
        for prefix in ("修改昵称", "改名", "设置昵称"):
            if message_str.startswith(prefix):
                new_name = message_str[len(prefix):].strip()
                break

        if not new_name:
            yield MessageChain().message(
                "请提供新昵称\n"
                "用法：修改昵称 新昵称\n"
                "或：改名 新昵称"
            )
            return

        if len(new_name) > 20:
            yield MessageChain().message("昵称过长，最多20个字符")
            return

        group_stat = self._get_group_stat(group_id)
        if user_id not in group_stat["active_users"]:
            self._record_user_active(group_id, user_id, user_name)

        group_stat["active_users"][user_id]["custom_name"] = new_name
        self._save_stat_data()

        yield MessageChain().message(f"昵称修改成功：{new_name}")
