import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


class SleepModule(BaseModule):
    """睡眠作息模块 - 记录群成员早晚安，统计作息数据"""

    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._sleep_dirty: bool = False
        self._sleep_last_save: float = time.time()
        self._sleep_save_interval = 30
        self.sleep_data = self._load_sleep_data()

    def _get_sleep_file(self):
        """兼容旧代码（v1.2.0 实际使用 SQLite）"""
        return os.path.join(DATA_DIR, "sleep.json")

    def _load_sleep_data(self):
        """v1.2.0: 从 SQLite 加载睡眠数据，结构保持与旧版一致"""
        data = {"groups": {}, "next_id": 1}
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return data
            blob = db.ns_get("plugin_blob", "sleep_data", None)
            if blob:
                if isinstance(blob, dict):
                    data = blob
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载睡眠数据失败: {e}")
        data.setdefault("groups", {})
        data.setdefault("next_id", 1)
        return data

    def _save_sleep_data(self, force: bool = False):
        """v1.2.0: 将睡眠数据持久化到 SQLite（以整体 JSON blob 形式）"""
        now = time.time()
        if not force:
            if now - self._sleep_last_save < self._sleep_save_interval:
                self._sleep_dirty = True
                return
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            db.ns_set("plugin_blob", "sleep_data", self.sleep_data)
            self._sleep_dirty = False
            self._sleep_last_save = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存睡眠数据失败: {e}")

    def _get_group_sleep(self, group_id: str):
        if group_id not in self.sleep_data["groups"]:
            self.sleep_data["groups"][group_id] = {
                "sessions": [],
                "users": {},
            }
        return self.sleep_data["groups"][group_id]

    def _get_user_sleep(self, group_id: str, user_id: str):
        group_sleep = self._get_group_sleep(group_id)
        if user_id not in group_sleep["users"]:
            group_sleep["users"][user_id] = {
                "user_id": user_id,
                "user_name": "",
                "total_sessions": 0,
                "total_sleep_hours": 0.0,
                "avg_sleep_hours": 0.0,
                "avg_bedtime": "--:--",
                "avg_waketime": "--:--",
                "streak": 0,
                "last_sleep_date": "",
            }
        return group_sleep["users"][user_id]

    def _save_sleep_data_old(self):
        """v1.2.0: 已废弃，保留为空方法以防外部调用"""
        pass

    def _maybe_flush_sleep(self):
        if self._sleep_dirty and time.time() - self._sleep_last_save >= self._sleep_save_interval:
            self._save_sleep_data(force=True)

    @staticmethod
    def _normalize_width(text: str) -> str:
        return unicodedata.normalize("NFKC", text)

    def _compile_patterns(self, patterns: list) -> list:
        sleep_config = self.config.get("sleep_config", {})
        ignore_case = sleep_config.get("ignore_case", True)
        flags = re.IGNORECASE if ignore_case else 0
        compiled = []
        for p in patterns:
            if not p:
                continue
            try:
                compiled.append(re.compile(p, flags))
            except re.error:
                logger.warning(f"[{PLUGIN_NAME}] 无效正则: {p}")
        return compiled

    def _match_pattern(self, message: str, patterns_key: str) -> bool:
        sleep_config = self.config.get("sleep_config", {})
        patterns = sleep_config.get(patterns_key, [])
        if not patterns:
            return False

        text = message.strip()
        if sleep_config.get("normalize_width", True):
            text = self._normalize_width(text)

        compiled = self._compile_patterns(patterns)
        for pat in compiled:
            if pat.search(text):
                return True
        return False

    def _is_good_night(self, message: str) -> bool:
        return self._match_pattern(message, "good_night_patterns")

    def _is_good_morning(self, message: str) -> bool:
        return self._match_pattern(message, "good_morning_patterns")

    def _cleanup_abandoned_sessions(self, group_id: str, user_id: str):
        sleep_config = self.config.get("sleep_config", {})
        max_open_hours = sleep_config.get("max_open_session_hours", 24)
        now = time.time()
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep["sessions"]
        for session in sessions:
            if (session["user_id"] == user_id
                    and session["status"] == "open"
                    and now - session["sleep_time"] > max_open_hours * 3600):
                session["status"] = "abandoned"
                session["abandoned_at"] = int(now)

    def _find_open_session(self, group_id: str, user_id: str):
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep["sessions"]
        for session in reversed(sessions):
            if session["user_id"] == user_id and session["status"] == "open":
                return session
        return None

    def _create_sleep_session(self, group_id: str, user_id: str, user_name: str):
        group_sleep = self._get_group_sleep(group_id)
        session_id = self.sleep_data["next_id"]
        self.sleep_data["next_id"] += 1
        now = int(time.time())
        session = {
            "id": session_id,
            "user_id": user_id,
            "user_name": user_name,
            "sleep_time": now,
            "wake_time": 0,
            "duration_hours": 0.0,
            "status": "open",
            "created_at": now,
            "updated_at": now,
        }
        group_sleep["sessions"].append(session)
        user_sleep = self._get_user_sleep(group_id, user_id)
        if user_name:
            user_sleep["user_name"] = user_name
        self._save_sleep_data()
        return session

    def _close_sleep_session(self, group_id: str, user_id: str, user_name: str = ""):
        session = self._find_open_session(group_id, user_id)
        if not session:
            return None
        now = int(time.time())
        session["wake_time"] = now
        duration = (now - session["sleep_time"]) / 3600.0
        session["duration_hours"] = round(duration, 2)
        session["status"] = "closed"
        session["updated_at"] = now

        user_sleep = self._get_user_sleep(group_id, user_id)
        if user_name:
            user_sleep["user_name"] = user_name
        user_sleep["total_sessions"] += 1
        user_sleep["total_sleep_hours"] = round(
            user_sleep["total_sleep_hours"] + duration, 2
        )
        user_sleep["avg_sleep_hours"] = round(
            user_sleep["total_sleep_hours"] / user_sleep["total_sessions"], 2
        )

        sleep_date = datetime.fromtimestamp(session["sleep_time"]).strftime("%Y-%m-%d")
        if user_sleep["last_sleep_date"]:
            last_date = datetime.strptime(user_sleep["last_sleep_date"], "%Y-%m-%d")
            current_date = datetime.strptime(sleep_date, "%Y-%m-%d")
            diff = (current_date - last_date).days
            if diff == 1:
                user_sleep["streak"] += 1
            elif diff > 1:
                user_sleep["streak"] = 1
        else:
            user_sleep["streak"] = 1
        user_sleep["last_sleep_date"] = sleep_date

        self._update_avg_times(group_id, user_id)
        self._save_sleep_data()
        return session

    def _update_avg_times(self, group_id: str, user_id: str):
        user_sleep = self._get_user_sleep(group_id, user_id)
        group_sleep = self._get_group_sleep(group_id)
        closed_sessions = [
            s for s in group_sleep["sessions"]
            if s["user_id"] == user_id and s["status"] == "closed"
        ]
        if not closed_sessions:
            return

        recent = closed_sessions[-7:]
        sleep_minutes_sum = 0
        wake_minutes_sum = 0
        count = 0

        for s in recent:
            sleep_dt = datetime.fromtimestamp(s["sleep_time"])
            wake_dt = datetime.fromtimestamp(s["wake_time"])

            sleep_hour = sleep_dt.hour
            if sleep_hour < 12:
                sleep_hour += 24
            sleep_minutes_sum += sleep_hour * 60 + sleep_dt.minute

            wake_hour = wake_dt.hour
            if wake_hour < 12:
                wake_minutes_sum += (wake_hour + 24) * 60 + wake_dt.minute
            else:
                wake_minutes_sum += wake_hour * 60 + wake_dt.minute
            count += 1

        if count > 0:
            avg_sleep_minutes = int(sleep_minutes_sum / count) % (24 * 60)
            avg_wake_minutes = int(wake_minutes_sum / count) % (24 * 60)
            user_sleep["avg_bedtime"] = f"{avg_sleep_minutes // 60:02d}:{avg_sleep_minutes % 60:02d}"
            user_sleep["avg_waketime"] = f"{avg_wake_minutes // 60:02d}:{avg_wake_minutes % 60:02d}"

    async def handle_good_night(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str):
        sleep_config = self.config.get("sleep_config", {})
        if not sleep_config.get("enabled", True):
            return False

        self._cleanup_abandoned_sessions(group_id, user_id)

        existing = self._find_open_session(group_id, user_id)
        duplicate_policy = sleep_config.get("duplicate_night_policy", "ignore")

        if existing:
            if duplicate_policy == "ignore":
                return False
            elif duplicate_policy == "update_open":
                now = int(time.time())
                existing["sleep_time"] = now
                existing["updated_at"] = now
                self._save_sleep_data()
                sleep_time_str = datetime.fromtimestamp(now).strftime("%H:%M")
                reply = sleep_config.get("good_night_reply", "晚安～{username}\n入睡时间：{sleep_time}\n明早记得说早安记录作息哦")
                reply = reply.format(username=user_name, sleep_time=sleep_time_str)
                await event.send(MessageChain().message(reply))
                return True
            elif duplicate_policy == "create_new":
                existing["status"] = "abandoned"
                existing["abandoned_at"] = int(time.time())
            else:
                return False

        session = self._create_sleep_session(group_id, user_id, user_name)
        sleep_time_str = datetime.fromtimestamp(session["sleep_time"]).strftime("%H:%M")
        reply_template = sleep_config.get(
            "good_night_reply",
            "晚安～{username}\n入睡时间：{sleep_time}\n明早记得说早安记录作息哦"
        )
        reply = reply_template.format(username=user_name, sleep_time=sleep_time_str)
        await event.send(MessageChain().message(reply))
        self._log_event("INFO", f"晚安记录 group={group_id} user={user_id}", "sleep", "sleep")
        return True

    async def handle_good_morning(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str):
        sleep_config = self.config.get("sleep_config", {})
        if not sleep_config.get("enabled", True):
            return False

        self._cleanup_abandoned_sessions(group_id, user_id)

        session = self._close_sleep_session(group_id, user_id, user_name)

        if not session:
            orphan_policy = sleep_config.get("orphan_morning_policy", "warn_only")
            if orphan_policy == "create_closed_session":
                default_hours = sleep_config.get("auto_fill_default_hours", 8)
                now = int(time.time())
                sleep_ts = now - default_hours * 3600
                group_sleep = self._get_group_sleep(group_id)
                session_id = self.sleep_data["next_id"]
                self.sleep_data["next_id"] += 1
                session = {
                    "id": session_id,
                    "user_id": user_id,
                    "user_name": user_name,
                    "sleep_time": sleep_ts,
                    "wake_time": now,
                    "duration_hours": float(default_hours),
                    "status": "closed",
                    "created_at": sleep_ts,
                    "updated_at": now,
                    "auto_filled": True,
                }
                group_sleep["sessions"].append(session)
                user_sleep = self._get_user_sleep(group_id, user_id)
                if user_name:
                    user_sleep["user_name"] = user_name
                user_sleep["total_sessions"] += 1
                user_sleep["total_sleep_hours"] = round(
                    user_sleep["total_sleep_hours"] + default_hours, 2
                )
                user_sleep["avg_sleep_hours"] = round(
                    user_sleep["total_sleep_hours"] / user_sleep["total_sessions"], 2
                )
                sleep_date = datetime.fromtimestamp(sleep_ts).strftime("%Y-%m-%d")
                if user_sleep["last_sleep_date"]:
                    last_date = datetime.strptime(user_sleep["last_sleep_date"], "%Y-%m-%d")
                    current_date = datetime.strptime(sleep_date, "%Y-%m-%d")
                    diff = (current_date - last_date).days
                    if diff == 1:
                        user_sleep["streak"] += 1
                    elif diff > 1:
                        user_sleep["streak"] = 1
                else:
                    user_sleep["streak"] = 1
                user_sleep["last_sleep_date"] = sleep_date
                self._update_avg_times(group_id, user_id)
                self._save_sleep_data()
            else:
                return False

        wake_time_str = datetime.fromtimestamp(session["wake_time"]).strftime("%H:%M")
        sleep_time_str = datetime.fromtimestamp(session["sleep_time"]).strftime("%H:%M")
        duration = session["duration_hours"]

        user_sleep = self._get_user_sleep(group_id, user_id)
        streak = user_sleep["streak"]

        reply_template = sleep_config.get(
            "good_morning_reply",
            "早安～{username}\n入睡：{sleep_time}  起床：{wake_time}\n睡眠时长：{duration} 小时\n连续打卡：{streak} 天"
        )
        reply = reply_template.format(
            username=user_name,
            sleep_time=sleep_time_str,
            wake_time=wake_time_str,
            duration=duration,
            streak=streak,
        )
        await event.send(MessageChain().message(reply))
        self._log_event("INFO", f"早安记录 group={group_id} user={user_id} 时长={duration}h", "sleep", "sleep")
        return True

    def get_user_avg_sleep_hours(self, group_id: str, user_id: str) -> float:
        """获取用户平均睡眠时长（小时，供个人信息页面调用）"""
        group_sleep = self._get_group_sleep(group_id)
        user_sleep = group_sleep.get("users", {}).get(user_id, {})
        return user_sleep.get("avg_sleep_hours", 0.0)

    def get_sleep_status(self, group_id: str, user_id: str) -> dict:
        """获取用户睡眠状态"""
        user_sleep = self._get_user_sleep(group_id, user_id)
        open_session = self._find_open_session(group_id, user_id)
        return {
            "user_id": user_id,
            "user_name": user_sleep.get("user_name", user_id),
            "total_sessions": user_sleep.get("total_sessions", 0),
            "total_sleep_hours": user_sleep.get("total_sleep_hours", 0.0),
            "avg_sleep_hours": user_sleep.get("avg_sleep_hours", 0.0),
            "avg_bedtime": user_sleep.get("avg_bedtime", "--:--"),
            "avg_waketime": user_sleep.get("avg_waketime", "--:--"),
            "streak": user_sleep.get("streak", 0),
            "is_sleeping": open_session is not None,
            "current_sleep_time": open_session["sleep_time"] if open_session else 0,
        }

    def get_user_sessions(self, group_id: str, user_id: str, limit: int = 20) -> list:
        group_sleep = self._get_group_sleep(group_id)
        sessions = [s for s in group_sleep["sessions"] if s["user_id"] == user_id]
        sessions.sort(key=lambda x: x["created_at"], reverse=True)
        return sessions[:limit]

    def get_group_sleep_stats(self, group_id: str) -> dict:
        group_sleep = self._get_group_sleep(group_id)
        users = group_sleep.get("users", {})
        sessions = group_sleep.get("sessions", [])

        closed_sessions = [s for s in sessions if s["status"] == "closed"]
        open_sessions = [s for s in sessions if s["status"] == "open"]
        abandoned_sessions = [s for s in sessions if s["status"] == "abandoned"]

        total_sleep_hours = sum(u.get("total_sleep_hours", 0) for u in users.values())
        avg_sleep_hours = 0.0
        if users:
            avg_sleep_hours = round(
                sum(u.get("avg_sleep_hours", 0) for u in users.values()) / len(users), 2
            )

        best_streak = max((u.get("streak", 0) for u in users.values()), default=0)

        return {
            "group_id": group_id,
            "total_users": len(users),
            "active_users": len(users),
            "total_sessions": len(closed_sessions),
            "open_sessions": len(open_sessions),
            "abandoned_sessions": len(abandoned_sessions),
            "total_sleep_hours": round(total_sleep_hours, 2),
            "avg_sleep_hours": avg_sleep_hours,
            "avg_hours": avg_sleep_hours,
            "best_streak": best_streak,
        }

    def get_sleep_rank(self, group_id: str, limit: int = 20, sort_by: str = "streak") -> list:
        group_sleep = self._get_group_sleep(group_id)
        users = group_sleep.get("users", {})
        user_list = []
        for uid, info in users.items():
            user_list.append({
                "user_id": uid,
                "user_name": info.get("user_name", uid),
                "total_sessions": info.get("total_sessions", 0),
                "total_sleep_hours": info.get("total_sleep_hours", 0.0),
                "avg_sleep_hours": info.get("avg_sleep_hours", 0.0),
                "avg_hours": info.get("avg_sleep_hours", 0.0),
                "avg_bedtime": info.get("avg_bedtime", "--:--"),
                "avg_waketime": info.get("avg_waketime", "--:--"),
                "streak": info.get("streak", 0),
                "last_sleep_date": info.get("last_sleep_date", ""),
            })

        if sort_by == "streak":
            user_list.sort(key=lambda x: x["streak"], reverse=True)
        elif sort_by == "total_sessions":
            user_list.sort(key=lambda x: x["total_sessions"], reverse=True)
        elif sort_by == "total_sleep_hours":
            user_list.sort(key=lambda x: x["total_sleep_hours"], reverse=True)
        elif sort_by == "avg_sleep_hours":
            user_list.sort(key=lambda x: x["avg_sleep_hours"], reverse=True)

        return user_list[:limit]

    def get_recent_sessions(self, group_id: str, limit: int = 50) -> list:
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep.get("sessions", [])
        sorted_sessions = sorted(sessions, key=lambda x: x["created_at"], reverse=True)
        return sorted_sessions[:limit]

    def update_session(self, group_id: str, session_id: int, sleep_time: int = None, wake_time: int = None) -> bool:
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep["sessions"]
        for session in sessions:
            if session["id"] == session_id:
                if sleep_time is not None:
                    session["sleep_time"] = sleep_time
                if wake_time is not None:
                    session["wake_time"] = wake_time
                if sleep_time is not None and wake_time is not None:
                    duration = (wake_time - sleep_time) / 3600.0
                    session["duration_hours"] = round(duration, 2)
                    if session["status"] == "open":
                        session["status"] = "closed"
                session["updated_at"] = int(time.time())
                self._recalculate_user_stats(group_id, session["user_id"])
                self._save_sleep_data(force=True)
                return True
        return False

    def delete_session(self, group_id: str, session_id: int) -> bool:
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep["sessions"]
        user_id = None
        for i, session in enumerate(sessions):
            if session["id"] == session_id:
                user_id = session["user_id"]
                del sessions[i]
                break
        if user_id:
            self._recalculate_user_stats(group_id, user_id)
            self._save_sleep_data(force=True)
            return True
        return False

    def _recalculate_user_stats(self, group_id: str, user_id: str):
        group_sleep = self._get_group_sleep(group_id)
        sessions = group_sleep["sessions"]
        user_sessions = [s for s in sessions if s["user_id"] == user_id and s["status"] == "closed"]

        user_sleep = self._get_user_sleep(group_id, user_id)
        user_sleep["total_sessions"] = len(user_sessions)

        if user_sessions:
            total_hours = sum(s["duration_hours"] for s in user_sessions)
            user_sleep["total_sleep_hours"] = round(total_hours, 2)
            user_sleep["avg_sleep_hours"] = round(total_hours / len(user_sessions), 2)
        else:
            user_sleep["total_sleep_hours"] = 0.0
            user_sleep["avg_sleep_hours"] = 0.0

        self._update_avg_times(group_id, user_id)

        if user_sessions:
            user_sessions_sorted = sorted(user_sessions, key=lambda x: x["sleep_time"])
            streak = 0
            max_streak = 0
            prev_date = None
            for s in user_sessions_sorted:
                sleep_date = datetime.fromtimestamp(s["sleep_time"]).strftime("%Y-%m-%d")
                if prev_date:
                    diff = (datetime.strptime(sleep_date, "%Y-%m-%d") - datetime.strptime(prev_date, "%Y-%m-%d")).days
                    if diff == 1:
                        streak += 1
                    elif diff > 1:
                        streak = 1
                else:
                    streak = 1
                max_streak = max(max_streak, streak)
                prev_date = sleep_date
            user_sleep["streak"] = max_streak
            last_session = user_sessions_sorted[-1]
            user_sleep["last_sleep_date"] = datetime.fromtimestamp(last_session["sleep_time"]).strftime("%Y-%m-%d")
        else:
            user_sleep["streak"] = 0
            user_sleep["last_sleep_date"] = ""

    async def handle_sleep_command(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str, message_str: str):
        parts = message_str.split()
        if len(parts) < 2:
            status = self.get_sleep_status(group_id, user_id)
            status_text = "睡眠中" if status["is_sleeping"] else "清醒中"
            if status["is_sleeping"]:
                sleep_start = datetime.fromtimestamp(status["current_sleep_time"]).strftime("%H:%M")
                status_text += f"（{sleep_start} 入睡）"

            lines = [
                f"作息状态 - {user_name}",
                "",
                f"当前状态：{status_text}",
                f"累计记录：{status['total_sessions']} 次",
                f"累计睡眠：{status['total_sleep_hours']} 小时",
                f"平均睡眠：{status['avg_sleep_hours']} 小时/天",
                f"平均入睡：{status['avg_bedtime']}",
                f"平均起床：{status['avg_waketime']}",
                f"连续打卡：{status['streak']} 天",
                "",
                "命令：",
                "  /作息 状态 - 查看当前状态",
                "  /作息 统计 - 查看统计数据",
                "  /作息 列表 - 查看最近会话",
                "  /作息 修正 <id> <入睡> <起床> - 修正会话时间",
            ]
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        sub_cmd = parts[1]

        if sub_cmd == "状态":
            status = self.get_sleep_status(group_id, user_id)
            status_text = "睡眠中" if status["is_sleeping"] else "清醒中"
            if status["is_sleeping"]:
                sleep_start = datetime.fromtimestamp(status["current_sleep_time"]).strftime("%H:%M")
                status_text += f"（{sleep_start} 入睡）"
            lines = [
                f"作息状态 - {user_name}",
                "",
                f"当前状态：{status_text}",
                f"累计记录：{status['total_sessions']} 次",
                f"累计睡眠：{status['total_sleep_hours']} 小时",
                f"平均睡眠：{status['avg_sleep_hours']} 小时/天",
                f"平均入睡：{status['avg_bedtime']}",
                f"平均起床：{status['avg_waketime']}",
                f"连续打卡：{status['streak']} 天",
            ]
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        if sub_cmd == "统计":
            stats = self.get_group_sleep_stats(group_id)
            rank = self.get_sleep_rank(group_id, limit=5, sort_by="streak")
            lines = [
                "群作息统计",
                "",
                f"参与人数：{stats['total_users']} 人",
                f"总记录数：{stats['total_sessions']} 次",
                f"进行中：{stats['open_sessions']} 人",
                f"平均睡眠：{stats['avg_sleep_hours']} 小时/人",
                "",
                "连续打卡榜（前5）：",
            ]
            for i, u in enumerate(rank, 1):
                lines.append(f"  {i}. {u['user_name']} - 连续{u['streak']}天")
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        if sub_cmd == "列表":
            sessions = self.get_user_sessions(group_id, user_id, limit=10)
            if not sessions:
                await event.send(MessageChain().message("暂无作息记录\n发晚安开始记录吧~"))
                return True
            lines = [f"最近作息记录 - {user_name}", ""]
            for i, s in enumerate(sessions, 1):
                sleep_str = datetime.fromtimestamp(s["sleep_time"]).strftime("%m-%d %H:%M")
                if s["status"] == "closed":
                    wake_str = datetime.fromtimestamp(s["wake_time"]).strftime("%H:%M")
                    lines.append(f"{i}. #{s['id']} {sleep_str} → {wake_str} ({s['duration_hours']}h)")
                elif s["status"] == "open":
                    lines.append(f"{i}. #{s['id']} {sleep_str} → 进行中")
                else:
                    lines.append(f"{i}. #{s['id']} {sleep_str} → 已超时")
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        if sub_cmd == "修正":
            if len(parts) < 5:
                await event.send(MessageChain().message(
                    "用法：/作息 修正 <会话ID> <入睡时间> <起床时间>\n"
                    "时间格式：HH:MM，如 23:00 07:00"
                ))
                return True
            try:
                session_id = int(parts[2])
                sleep_time_str = parts[3]
                wake_time_str = parts[4]

                sleep_h, sleep_m = map(int, sleep_time_str.split(":"))
                wake_h, wake_m = map(int, wake_time_str.split(":"))

                now = datetime.now()
                sleep_dt = now.replace(hour=sleep_h, minute=sleep_m, second=0, microsecond=0)
                wake_dt = now.replace(hour=wake_h, minute=wake_m, second=0, microsecond=0)

                if sleep_h >= 12:
                    if wake_h < 12 or (wake_h == 12 and wake_m == 0):
                        wake_dt += timedelta(days=1)
                else:
                    if wake_h < sleep_h:
                        wake_dt += timedelta(days=1)

                sleep_ts = int(sleep_dt.timestamp())
                wake_ts = int(wake_dt.timestamp())

                success = self.update_session(group_id, session_id, sleep_ts, wake_ts)
                if success:
                    duration = round((wake_ts - sleep_ts) / 3600.0, 2)
                    await event.send(MessageChain().message(
                        f"修正成功！\n"
                        f"会话 #{session_id}\n"
                        f"入睡：{sleep_time_str}  起床：{wake_time_str}\n"
                        f"时长：{duration} 小时"
                    ))
                else:
                    await event.send(MessageChain().message("未找到该会话，请检查会话ID"))
            except (ValueError, IndexError):
                await event.send(MessageChain().message(
                    "时间格式错误，请使用 HH:MM 格式，如 23:00 07:00"
                ))
            return True

        return False
