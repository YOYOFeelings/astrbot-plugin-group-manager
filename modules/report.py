import asyncio
import json
import os
import time
from datetime import datetime

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME, DATA_DIR
from .utils import _extract_at_user, _extract_reply_target


class ReportModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._report_sessions: dict[tuple, dict] = {}
        self._report_dirty: bool = False
        self._report_last_save: float = time.time()
        self._report_save_interval = 30
        self.report_data = self._load_report_data()

    def _get_report_file(self):
        """兼容旧代码（v1.2.0 实际使用 SQLite）"""
        return os.path.join(DATA_DIR, "reports.json")

    def _load_report_data(self):
        """v1.2.0: 从 SQLite 加载举报数据，结构保持与旧版一致"""
        data = {"groups": {}, "next_id": 1}
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return data
            blob = db.ns_get("plugin_blob", "report_data", None)
            if blob and isinstance(blob, dict):
                data = blob
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载举报数据失败: {e}")
        data.setdefault("groups", {})
        data.setdefault("next_id", 1)
        return data

    def _save_report_data(self, force: bool = False):
        """v1.2.0: 将举报数据持久化到 SQLite（整体 JSON blob）"""
        if not force:
            self._report_dirty = True
            if time.time() - self._report_last_save < self._report_save_interval:
                return
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            db.ns_set("plugin_blob", "report_data", self.report_data)
            self._report_dirty = False
            self._report_last_save = time.time()
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存举报数据失败: {e}")

    def _get_group_reports(self, group_id: str):
        if group_id not in self.report_data["groups"]:
            self.report_data["groups"][group_id] = {
                "records": [],
            }
        return self.report_data["groups"][group_id]

    def _check_report_limit(self, group_id: str, reporter_id: str) -> tuple:
        report_config = self.config.get("report_config", {})
        cooldown = report_config.get("report_cooldown_seconds", 60)
        max_per_day = report_config.get("max_reports_per_day", 5)

        group_reports = self.report_data.get("groups", {}).get(group_id, {})
        records = group_reports.get("records", [])
        my_records = [r for r in records if r.get("reporter_id") == reporter_id]

        if cooldown > 0 and my_records:
            last_time = max(r.get("created_at", 0) for r in my_records)
            remain = cooldown - (int(time.time()) - last_time)
            if remain > 0:
                return False, f"举报太频繁了，请 {remain} 秒后再试"

        if max_per_day > 0:
            today_start = int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
            today_count = sum(1 for r in my_records if r.get("created_at", 0) >= today_start)
            if today_count >= max_per_day:
                return False, f"今日举报次数已达上限（{max_per_day}次），请明天再试"

        return True, ""

    def _add_report(self, group_id: str, reporter_id: str, reporter_name: str,
                    target_id: str, target_name: str, reason: str) -> dict:
        group_reports = self._get_group_reports(group_id)
        record = {
            "id": self.report_data["next_id"],
            "reporter_id": reporter_id,
            "reporter_name": reporter_name,
            "target_id": target_id,
            "target_name": target_name,
            "reason": reason,
            "status": "pending",
            "created_at": int(time.time()),
            "handled_at": 0,
            "handler": "",
            "warned": False,
            "mute_minutes": 0,
            "mute_until": 0,
            "handle_note": "",
            "reporter_notified": False,
        }
        group_reports["records"].append(record)
        self.report_data["next_id"] += 1
        self._save_report_data()

        self._notify_admins_new_report(group_id, record)

        return record

    def _notify_admins_new_report(self, group_id: str, record: dict):
        report_config = self.config.get("report_config", {})
        if not report_config.get("notify_admins_on_report", True):
            return
        notify_method = report_config.get("notify_method", "private")
        if notify_method in ("private", "both"):
            asyncio.create_task(self._notify_admins_new_report_private(group_id, record))
        if notify_method in ("email", "both"):
            asyncio.create_task(self._notify_admins_new_report_email(group_id, record))

    async def _notify_admins_new_report_private(self, group_id: str, record: dict):
        try:
            created_at_str = datetime.fromtimestamp(record.get("created_at", 0)).strftime("%Y-%m-%d %H:%M:%S")
            text = (
                "【新举报提醒】\n"
                f"群号：{group_id}\n"
                f"举报人：{record.get('reporter_name', '')}({record.get('reporter_id', '')})\n"
                f"被举报人：{record.get('target_name', '')}({record.get('target_id', '')})\n"
                f"举报理由：{record.get('reason', '')}\n"
                f"举报时间：{created_at_str}\n"
                "请前往WebUI处理"
            )
            success_count = await self._broadcast_to_admins(text)
            logger.info(f"[{PLUGIN_NAME}] 新举报 #{record['id']} 已通知 {success_count} 位管理员")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 通知管理员新举报时出错: {e}")

    async def _notify_admins_new_report_email(self, group_id: str, record: dict):
        try:
            created_at_str = datetime.fromtimestamp(record.get("created_at", 0)).strftime("%Y-%m-%d %H:%M:%S")
            subject = f"【新举报提醒】#{record['id']} - {record.get('reason', '')[:30]}"
            body = (
                "新举报提醒\n"
                "================\n"
                f"群号：{group_id}\n"
                f"举报编号：#{record['id']}\n"
                f"举报人：{record.get('reporter_name', '')}({record.get('reporter_id', '')})\n"
                f"被举报人：{record.get('target_name', '')}({record.get('target_id', '')})\n"
                f"举报理由：{record.get('reason', '')}\n"
                f"举报时间：{created_at_str}\n"
                "\n"
                "请前往WebUI进行处理。"
            )
            success_count = await self._notify_admins_by_email(subject, body)
            if success_count > 0:
                logger.info(f"[{PLUGIN_NAME}] 新举报 #{record['id']} 已通过邮件通知 {success_count} 位管理员")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 邮件通知管理员新举报时出错: {e}")

    def _notify_reporter_on_handle(self, record: dict):
        report_config = self.config.get("report_config", {})
        if not report_config.get("notify_reporter_on_handle", True):
            return
        reporter_id = record.get("reporter_id", "")
        if not reporter_id:
            return
        asyncio.create_task(self._notify_reporter_on_handle_private(record))

    async def _notify_reporter_on_handle_private(self, record: dict):
        try:
            reporter_id = record.get("reporter_id", "")
            if not reporter_id:
                return
            session_info = self.plugin._admin_sessions.get(reporter_id)
            has_private_session = False
            if session_info:
                if isinstance(session_info, dict):
                    has_private_session = bool(session_info.get("private"))
                else:
                    has_private_session = True
            if not has_private_session:
                logger.info(f"[{PLUGIN_NAME}] 举报人 {reporter_id} 无私信会话，跳过通知")
                return

            status = record.get("status", "")
            target_name = record.get("target_name", "")
            target_id = record.get("target_id", "")
            handle_note = record.get("handle_note", "") or "无"

            if status == "resolved":
                warned = "是" if record.get("warned", False) else "否"
                mute_minutes = record.get("mute_minutes", 0)
                text = (
                    "【举报处理结果】\n"
                    f"您举报的用户 {target_name}({target_id}) 已处理\n"
                    "处理结果：已处理\n"
                    f"是否警告：{warned}\n"
                    f"禁言时长：{mute_minutes}分钟\n"
                    f"处理备注：{handle_note}"
                )
            elif status == "rejected":
                text = (
                    "【举报处理结果】\n"
                    f"您举报的用户 {target_name}({target_id}) 已处理\n"
                    "处理结果：已驳回\n"
                    f"处理备注：{handle_note}"
                )
            else:
                return

            await self._send_private_message(reporter_id, text)
            logger.info(f"[{PLUGIN_NAME}] 已通知举报人 {reporter_id} 举报 #{record.get('id')} 的处理结果")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 通知举报人处理结果时出错: {e}")

    def _get_user_report_count(self, group_id: str, user_id: str) -> int:
        group_reports = self.report_data.get("groups", {}).get(group_id, {})
        records = group_reports.get("records", [])
        return sum(1 for r in records if r.get("target_id") == user_id)

    def _get_pending_report_count(self, group_id: str):
        group_reports = self.report_data.get("groups", {}).get(group_id, {})
        records = group_reports.get("records", [])
        return sum(1 for r in records if r.get("status") == "pending")

    async def _try_quick_report(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str, message_str: str) -> bool:
        target_id, target_name = "", ""

        at_id, at_name = _extract_at_user(event)
        if at_id:
            target_id, target_name = at_id, at_name

        if not target_id:
            reply_id, reply_name = _extract_reply_target(event)
            if reply_id:
                target_id, target_name = reply_id, reply_name

        reason = ""
        for prefix in ("举报", "投诉"):
            if message_str.startswith(prefix):
                reason = message_str[len(prefix):].strip()
                break

        if target_id and not reason:
            return False

        if not target_id and not reason:
            return False

        if reason and not target_id:
            parts = reason.split(maxsplit=1)
            if parts and parts[0].isdigit() and len(parts[0]) >= 5:
                target_id = parts[0]
                target_name = parts[0]
                reason = parts[1] if len(parts) > 1 else "未说明"
            else:
                await event.send(MessageChain().message(
                    "请艾特被举报人，或带上对方QQ号\n"
                    "用法：举报 @用户 理由\n"
                    "或：回复对方消息 举报 理由\n"
                    "或：举报 QQ号 理由"
                ))
                return True

        if not reason:
            reason = "未说明"

        if len(reason) > 200:
            await event.send(MessageChain().message("举报理由过长，请控制在200字以内"))
            return True

        if target_id == user_id:
            await event.send(MessageChain().message("不能举报自己哦"))
            return True

        allowed, msg = self._check_report_limit(group_id, user_id)
        if not allowed:
            await event.send(MessageChain().message(msg))
            return True

        record = self._add_report(
            group_id=group_id,
            reporter_id=user_id,
            reporter_name=user_name,
            target_id=target_id,
            target_name=target_name,
            reason=reason,
        )
        await event.send(MessageChain().message(
            f"举报已提交（编号：#{record['id']}）\n"
            f"被举报人：{target_name}({target_id})\n"
            f"举报理由：{reason}\n"
            f"管理员会尽快处理，请耐心等待"
        ))
        return True

    async def _start_report_menu(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str):
        lines = [
            "举报中心",
            "",
            "请选择操作：",
            "1. 举报用户",
            "2. 我的举报记录",
            "3. 取消",
            "",
            "回复数字选择操作",
        ]
        session_key = (group_id, user_id)
        self._report_sessions[session_key] = {
            "step": "menu",
            "user_id": user_id,
            "user_name": user_name,
            "target_id": "",
            "target_name": "",
            "reason": "",
            "expire": time.time() + 300,
        }
        await event.send(MessageChain().message("\n".join(lines)))

    async def _handle_report_session(self, event: AstrMessageEvent, group_id: str, user_id: str, message_str: str) -> bool:
        session_key = (group_id, user_id)
        session = self._report_sessions.get(session_key)
        if not session:
            return False

        if time.time() > session.get("expire", 0):
            del self._report_sessions[session_key]
            return False

        if message_str in ["取消", "退出", "q", "Q", "0"]:
            del self._report_sessions[session_key]
            await event.send(MessageChain().message("已退出举报"))
            return True

        step = session.get("step", "menu")

        if step == "menu":
            if message_str in ["1", "举报用户", "举报"]:
                session["step"] = "select_target"
                session["expire"] = time.time() + 300
                await event.send(MessageChain().message(
                    "请选择举报方式：\n"
                    "1. 艾特被举报人\n"
                    "2. 输入对方QQ号\n"
                    "回复数字选择，或直接艾特对方"
                ))
                return True
            elif message_str in ["2", "我的举报", "我的举报记录"]:
                await self._show_my_reports(event, group_id, user_id)
                del self._report_sessions[session_key]
                return True
            elif message_str in ["3", "取消"]:
                del self._report_sessions[session_key]
                await event.send(MessageChain().message("已取消举报"))
                return True
            else:
                await event.send(MessageChain().message("请输入正确的数字（1/2/3）"))
                return True

        if step == "select_target":
            target_id, target_name = _extract_at_user(event)
            if target_id:
                session["target_id"] = target_id
                session["target_name"] = target_name
                session["step"] = "reason"
                session["expire"] = time.time() + 300
                await event.send(MessageChain().message(
                    f"被举报人：{target_name}({target_id})\n"
                    f"请输入举报理由："
                ))
                return True
            if message_str.isdigit() and len(message_str) >= 5:
                session["target_id"] = message_str
                session["target_name"] = message_str
                session["step"] = "reason"
                session["expire"] = time.time() + 300
                await event.send(MessageChain().message(
                    f"被举报人：{message_str}\n"
                    f"请输入举报理由："
                ))
                return True
            await event.send(MessageChain().message("请艾特被举报人，或输入对方QQ号"))
            return True

        if step == "reason":
            reason = message_str.strip()
            if not reason:
                await event.send(MessageChain().message("举报理由不能为空，请重新输入"))
                return True
            if len(reason) > 200:
                await event.send(MessageChain().message("举报理由过长，请控制在200字以内"))
                return True

            session["reason"] = reason
            session["step"] = "confirm"
            session["expire"] = time.time() + 300

            confirm_lines = [
                "请确认举报信息：",
                f"被举报人：{session['target_name']}({session['target_id']})",
                f"举报理由：{reason}",
                "",
                "回复「确认」提交举报",
                "回复「取消」取消举报",
            ]
            await event.send(MessageChain().message("\n".join(confirm_lines)))
            return True

        if step == "confirm":
            if message_str in ["确认", "确定", "提交", "是", "y", "Y"]:
                allowed, msg = self._check_report_limit(group_id, user_id)
                if not allowed:
                    del self._report_sessions[session_key]
                    await event.send(MessageChain().message(msg))
                    return True
                if session["target_id"] == user_id:
                    await event.send(MessageChain().message("不能举报自己哦"))
                    return True
                record = self._add_report(
                    group_id=group_id,
                    reporter_id=session["user_id"],
                    reporter_name=session["user_name"],
                    target_id=session["target_id"],
                    target_name=session["target_name"],
                    reason=session["reason"],
                )
                del self._report_sessions[session_key]
                self._log_event(
                    "INFO",
                    f"新举报 #{record['id']} group={group_id} target={session['target_id']} reporter={session['user_id']}",
                    "report",
                    "report",
                )
                await event.send(MessageChain().message(
                    f"举报已提交（编号：#{record['id']}）\n"
                    f"管理员会尽快处理，请耐心等待"
                ))
                return True
            elif message_str in ["取消", "否", "n", "N"]:
                del self._report_sessions[session_key]
                await event.send(MessageChain().message("已取消举报"))
                return True
            else:
                await event.send(MessageChain().message("请回复「确认」或「取消」"))
                return True

        return False

    async def _show_my_reports(self, event: AstrMessageEvent, group_id: str, user_id: str):
        group_reports = self.report_data.get("groups", {}).get(group_id, {})
        records = group_reports.get("records", [])
        my_records = [r for r in records if r.get("reporter_id") == user_id]
        my_records.sort(key=lambda x: x.get("created_at", 0), reverse=True)

        if not my_records:
            await event.send(MessageChain().message("你暂无举报记录"))
            return

        status_map = {"pending": "待处理", "resolved": "已处理", "rejected": "已驳回"}
        lines = [f"我的举报记录（共 {len(my_records)} 条）", ""]
        for r in my_records[:10]:
            status_text = status_map.get(r.get("status", "pending"), "未知")
            t = datetime.fromtimestamp(r.get("created_at", 0)).strftime("%m-%d %H:%M")
            lines.append(f"#{r['id']} {r['target_name']} [{status_text}]")
            lines.append(f"  理由：{r['reason'][:30]}")
            lines.append(f"  时间：{t}")
            lines.append("")
        if len(my_records) > 10:
            lines.append(f"仅显示最近10条，完整记录请查看Web管理后台")

        await event.send(MessageChain().message("\n".join(lines)))

    async def _handle_admin_report_list(self, event: AstrMessageEvent, group_id: str):
        group_reports = self._get_group_reports(group_id)
        records = group_reports.get("records", [])
        records.sort(key=lambda x: x.get("created_at", 0), reverse=True)

        pending = [r for r in records if r.get("status") == "pending"]

        if not records:
            await event.send(MessageChain().message("暂无举报记录"))
            return

        status_map = {"pending": "待处理", "resolved": "已处理", "rejected": "已驳回"}
        lines = [
            f"举报列表（共 {len(records)} 条，待处理 {len(pending)} 条）",
            "",
        ]
        for r in records[:15]:
            status_text = status_map.get(r.get("status", "pending"), "未知")
            t = datetime.fromtimestamp(r.get("created_at", 0)).strftime("%m-%d %H:%M")
            lines.append(f"#{r['id']} [{status_text}] {t}")
            lines.append(f"  举报人：{r['reporter_name']}({r['reporter_id']})")
            lines.append(f"  被举报：{r['target_name']}({r['target_id']})")
            lines.append(f"  理由：{r['reason'][:50]}")
            lines.append("")
        if len(records) > 15:
            lines.append("仅显示最近15条，完整记录请查看Web管理后台")

        await event.send(MessageChain().message("\n".join(lines)))
