import asyncio
import json
import os
import tempfile
import time
from datetime import datetime, timedelta

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


class CheckinModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._checkin_locks: dict = {}
        self._checkin_lock_timeout = 10
        self._checkin_dirty: bool = False
        self._checkin_last_save: float = time.time()
        self._checkin_save_interval = 30
        self._data_lock = asyncio.Lock()
        self.checkin_data = self._load_checkin_data()

    def _get_checkin_file(self):
        return os.path.join(DATA_DIR, "checkins.json")

    def _load_checkin_data(self):
        checkin_file = self._get_checkin_file()
        if os.path.exists(checkin_file):
            try:
                with open(checkin_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 加载打卡数据失败: {e}")
        return {"groups": {}}

    def _save_checkin_data(self, force: bool = False):
        now = time.time()
        if not force:
            if now - self._checkin_last_save < self._checkin_save_interval:
                self._checkin_dirty = True
                return
        checkin_file = self._get_checkin_file()
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=DATA_DIR,
                delete=False, suffix=".tmp"
            ) as tmp:
                json.dump(self.checkin_data, tmp, ensure_ascii=False, indent=2)
                tmp_path = tmp.name
            os.replace(tmp_path, checkin_file)
            self._checkin_dirty = False
            self._checkin_last_save = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存打卡数据失败: {e}")
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

    def _maybe_flush_checkin(self):
        if self._checkin_dirty and time.time() - self._checkin_last_save >= self._checkin_save_interval:
            self._save_checkin_data(force=True)

    def _get_group_checkin(self, group_id: str):
        if group_id not in self.checkin_data["groups"]:
            self.checkin_data["groups"][group_id] = {
                "users": {},
            }
        return self.checkin_data["groups"][group_id]

    def _do_checkin(self, group_id: str, user_id: str, user_name: str = ""):
        group_checkin = self._get_group_checkin(group_id)
        users = group_checkin["users"]
        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        checkin_config = self.config.get("checkin_config", {})
        base_coins = checkin_config.get("checkin_coins_reward", 10)
        streak_bonus = checkin_config.get("checkin_streak_bonus", 5)

        if user_id not in users:
            users[user_id] = {
                "count": 0,
                "streak": 0,
                "last_date": "",
                "last_time": 0,
                "user_name": user_name,
                "coins": 0,
            }

        user_info = users[user_id]
        if "coins" not in user_info:
            user_info["coins"] = 0

        if user_info["last_date"] == today:
            return False, user_info["streak"], user_info["count"], 0, user_info["coins"]

        if user_info["last_date"] == yesterday:
            user_info["streak"] += 1
        else:
            user_info["streak"] = 1

        user_info["count"] += 1
        user_info["last_date"] = today
        user_info["last_time"] = int(time.time())
        if user_name:
            user_info["user_name"] = user_name

        earned = base_coins
        if user_info["streak"] >= 7:
            earned += streak_bonus
        user_info["coins"] = user_info.get("coins", 0) + earned

        self._save_checkin_data()
        return True, user_info["streak"], user_info["count"], earned, user_info["coins"]

    async def _send_text_with_retry(self, event: AstrMessageEvent, lines: list, max_retries: int = 3) -> bool:
        last_exception = None
        for attempt in range(max_retries):
            try:
                await event.send(MessageChain().message("\n".join(lines)))
                return True
            except Exception as e:
                last_exception = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt
                    logger.warning(
                        f"[{PLUGIN_NAME}] 发送打卡消息第{attempt + 1}次失败，{wait}s后重试: {e}"
                    )
                    await asyncio.sleep(wait)
        logger.error(f"[{PLUGIN_NAME}] 发送打卡消息失败，已重试{max_retries}次: {last_exception}")
        return False

    async def _send_image_with_retry(self, event: AstrMessageEvent, image_data, max_retries: int = 3) -> bool:
        last_exception = None
        for attempt in range(max_retries):
            try:
                await self._send_image_no_quote(event, image_data)
                return True
            except Exception as e:
                last_exception = e
                if attempt < max_retries - 1:
                    wait = 2 ** attempt
                    logger.warning(
                        f"[{PLUGIN_NAME}] 发送打卡图片第{attempt + 1}次失败，{wait}s后重试: {e}"
                    )
                    await asyncio.sleep(wait)
        logger.error(f"[{PLUGIN_NAME}] 发送打卡图片失败，已重试{max_retries}次: {last_exception}")
        return False

    async def _send_failure_notice(self, event: AstrMessageEvent):
        try:
            await event.send(MessageChain().message("打卡服务暂时不可用，请稍后再试"))
        except Exception:
            pass

    async def _handle_checkin(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str) -> bool:
        lock_key = (group_id, user_id)
        if lock_key not in self._checkin_locks:
            self._checkin_locks[lock_key] = asyncio.Lock()
        lock = self._checkin_locks[lock_key]

        try:
            await asyncio.wait_for(lock.acquire(), timeout=self._checkin_lock_timeout)
        except asyncio.TimeoutError:
            logger.warning(f"[{PLUGIN_NAME}] 获取打卡锁超时，可能存在死锁: {lock_key}")
            self._log_event("WARNING", f"获取打卡锁超时 group={group_id} user={user_id}", "checkin", "checkin")
            await self._send_failure_notice(event)
            return True

        try:
            checkin_config = self.config.get("checkin_config", {})
            success, streak, total, coins_earned, total_coins = self._do_checkin(group_id, user_id, user_name)

            if success:
                self._log_event(
                    "INFO",
                    f"打卡成功 group={group_id} user={user_id} 连续={streak}天 累计={total}次 金币+{coins_earned}",
                    "checkin",
                    "checkin",
                )
            else:
                self._log_event(
                    "INFO",
                    f"重复打卡 group={group_id} user={user_id}",
                    "checkin",
                    "checkin",
                )

            group_stat = self.plugin.stat_module._get_group_stat(group_id)
            user_stat = group_stat["active_users"].get(user_id, {})
            custom_name = user_stat.get("custom_name", "")
            display_name = custom_name or user_name or user_id

            if success:
                status_text = checkin_config.get(
                    "checkin_success_msg",
                    "打卡成功！今日已打卡，继续保持哦"
                )
            else:
                status_text = checkin_config.get(
                    "checkin_repeat_msg",
                    "今天已经打过卡啦，明天再来吧"
                )

            template = self._load_checkin_template()
            has_html_render = hasattr(self.plugin, 'html_render') and callable(getattr(self.plugin, 'html_render'))

            lines = ["每日打卡", "", status_text, "", f"连续打卡：{streak} 天", f"累计打卡：{total} 次", f"获得金币：+{coins_earned}", f"总金币：{total_coins}"]

            if not template or not has_html_render:
                sent = await self._send_text_with_retry(event, lines)
                if not sent:
                    await self._send_failure_notice(event)
                return True

            plugin_data = {
                "name": display_name,
                "streak": str(streak),
                "total": str(total),
                "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "status": "success" if success else "fail",
                "coins_earned": str(coins_earned),
                "total_coins": str(total_coins),
            }
            tmpl_data = {"plugin_data": json.dumps(plugin_data, ensure_ascii=False)}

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
                            "omit_background": False,
                        },
                    ),
                    timeout=20,
                )
                sent = await self._send_image_with_retry(event, result)
                if not sent:
                    sent = await self._send_text_with_retry(event, lines)
                if not sent:
                    await self._send_failure_notice(event)
                return True
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 生成打卡图片失败: {e}")
                sent = await self._send_text_with_retry(event, lines)
                if not sent:
                    await self._send_failure_notice(event)
                return True
        finally:
            lock.release()

    async def _build_checkin_rank(self, event: AstrMessageEvent, group_id: str) -> bool:
        checkin_config = self.config.get("checkin_config", {})
        limit = checkin_config.get("checkin_rank_limit", 10)

        group_checkin = self.checkin_data.get("groups", {}).get(group_id, {})
        users = group_checkin.get("users", {})

        sorted_users = sorted(
            users.items(),
            key=lambda x: (x[1].get("streak", 0), x[1].get("count", 0)),
            reverse=True,
        )[:limit]

        if not sorted_users:
            sent = await self._send_text_with_retry(event, ["暂无打卡数据\n发送「打卡」开始你的第一次打卡吧"])
            if not sent:
                await self._send_failure_notice(event)
            return True

        group_stat = self.plugin.stat_module._get_group_stat(group_id)
        active_users = group_stat.get("active_users", {})
        user_list = []
        for uid, info in sorted_users:
            user_stat = active_users.get(uid, {})
            custom_name = user_stat.get("custom_name", "")
            display_name = custom_name or info.get("user_name", "") or uid
            user_list.append({
                "qq": str(uid),
                "name": display_name,
                "days": str(info.get("count", 0)),
                "streak": str(info.get("streak", 0)),
            })

        plugin_data = {"users": user_list}
        tmpl_data = {"plugin_data": json.dumps(plugin_data, ensure_ascii=False)}

        template = self._load_rank_template()
        has_html_render = hasattr(self.plugin, 'html_render') and callable(getattr(self.plugin, 'html_render'))

        if not template or not has_html_render:
            lines = ["打卡排行", ""]
            for idx, (uid, info) in enumerate(sorted_users, 1):
                name = info.get("user_name", "") or uid
                streak = info.get("streak", 0)
                total = info.get("count", 0)
                lines.append(f"{idx}. {name}　连续{streak}天　累计{total}次")
            lines.append("")
            lines.append("发送「打卡」参与每日打卡")
            sent = await self._send_text_with_retry(event, lines)
            if not sent:
                await self._send_failure_notice(event)
            return True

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
                        "omit_background": False,
                    },
                ),
                timeout=20,
            )
            sent = await self._send_image_with_retry(event, result)
            if not sent:
                lines = ["打卡排行", ""]
                for idx, (uid, info) in enumerate(sorted_users, 1):
                    name = info.get("user_name", "") or uid
                    streak = info.get("streak", 0)
                    total = info.get("count", 0)
                    lines.append(f"{idx}. {name}　连续{streak}天　累计{total}次")
                sent = await self._send_text_with_retry(event, lines)
            if not sent:
                await self._send_failure_notice(event)
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 生成排行榜图片失败: {e}")
            lines = ["打卡排行", ""]
            for idx, (uid, info) in enumerate(sorted_users, 1):
                name = info.get("user_name", "") or uid
                streak = info.get("streak", 0)
                total = info.get("count", 0)
                lines.append(f"{idx}. {name}　连续{streak}天　累计{total}次")
            sent = await self._send_text_with_retry(event, lines)
            if not sent:
                await self._send_failure_notice(event)
            return True
