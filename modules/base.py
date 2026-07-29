import asyncio
import json
import os
import smtplib
import time
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from pathlib import Path

from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, MessageChain
from astrbot.api.star import Context
from astrbot.api import logger

PLUGIN_NAME = "astrbot_plugin_group_manager"
DATA_DIR = f"data/{PLUGIN_NAME}"


class BaseModule:
    def __init__(self, plugin, context: Context, config: AstrBotConfig):
        self.plugin = plugin
        self.context = context
        self.config = config
        self.data_path = Path(DATA_DIR)
        self.admin_data = self._load_admin_data()

    def _check_user_admin(self, user_id: str, group_id: str = "") -> bool:
        access_config = self.config.get("access_config", {})
        admin_whitelist = access_config.get("admin_whitelist", [])
        if admin_whitelist and user_id in admin_whitelist:
            return True
        if group_id and user_id in self._get_group_admins(group_id):
            return True
        return False

    def _log_event(self, level: str, message: str, source: str = "", log_type: str = "system"):
        """便捷日志记录方法 - 失败时不影响主流程"""
        try:
            log_module = getattr(self.plugin, "log_manager_module", None)
            if log_module is None:
                return
            log_module.add_log(level, message, source or PLUGIN_NAME, log_type)
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 记录日志失败: {e}")

    def _is_group_allowed(self, group_id: str) -> bool:
        if not group_id:
            return False
        access_config = self.config.get("access_config", {})

        blacklist = access_config.get("group_blacklist", [])
        if group_id in blacklist:
            return False

        whitelist = access_config.get("group_whitelist", [])
        strict = access_config.get("strict_whitelist", False)

        if strict and not whitelist:
            return False

        if whitelist and group_id not in whitelist:
            return False

        return True

    def _is_admin_user(self, event: AstrMessageEvent) -> bool:
        if event.is_admin():
            return True

        user_id = event.get_sender_id()
        group_id = event.get_group_id()

        access_config = self.config.get("access_config", {})
        admin_whitelist = access_config.get("admin_whitelist", [])
        if admin_whitelist and user_id in admin_whitelist:
            return True

        if group_id and user_id in self._get_group_admins(group_id):
            return True

        return False

    def _get_group_admins(self, group_id: str):
        """获取群管理员列表（v1.2.0: 使用 SQLite）"""
        try:
            return self.plugin.db.admin_list(group_id)
        except Exception:
            return []

    def _add_group_admin(self, group_id: str, user_id: str, user_name: str = "") -> bool:
        """添加群管理员（v1.2.0: 使用 SQLite）"""
        try:
            if self.plugin.db.admin_add(group_id, user_id, user_name):
                # 同步更新内存缓存
                admins = self.plugin.admin_data.setdefault("groups", {}).setdefault(
                    group_id, {"admins": [], "admin_names": {}}
                )
                if user_id not in admins["admins"]:
                    admins["admins"].append(user_id)
                admins.setdefault("admin_names", {})[user_id] = user_name
                return True
            return False
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 添加管理员失败: {e}")
            return False

    def _remove_group_admin(self, group_id: str, user_id: str) -> bool:
        """移除群管理员（v1.2.0: 使用 SQLite）"""
        try:
            if self.plugin.db.admin_remove(group_id, user_id):
                admins = self.plugin.admin_data.get("groups", {}).get(group_id, {})
                if user_id in admins.get("admins", []):
                    admins["admins"].remove(user_id)
                admins.get("admin_names", {}).pop(user_id, None)
                return True
            return False
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 移除管理员失败: {e}")
            return False

    def _get_admin_file(self):
        return os.path.join(DATA_DIR, "admins.json")

    def _load_admin_data(self):
        """加载管理员数据（v1.2.0: 使用 SQLite）"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                # 兜底：返回空结构
                return {"groups": {}}
            groups = db.admin_all_groups()
            # 转为旧版格式以兼容老代码
            result: dict = {"groups": {}}
            for gid, users in groups.items():
                result["groups"][gid] = {
                    "admins": list(users.keys()),
                    "admin_names": dict(users),
                }
            return result
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载管理员数据失败: {e}")
            return {"groups": {}}

    def _save_admin_data(self):
        """保存管理员数据（v1.2.0: SQLite 自动保存，此方法保留为兼容接口）"""
        # SQLite 已自动持久化，无需显式保存
        pass

    def _load_admin_sessions(self):
        """加载管理员会话（v1.2.0: 使用 SQLite）"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return {}
            return db.session_all()
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载管理员会话失败: {e}")
            return {}

    def _save_admin_sessions(self, force: bool = False):
        """保存管理员会话（v1.2.0: 使用 SQLite）"""
        try:
            db = getattr(self.plugin, "db", None)
            if db is None:
                return
            now = time.time()
            if not force:
                if now - self.plugin._admin_sessions_last_save < self.plugin._admin_sessions_save_interval:
                    self.plugin._admin_sessions_dirty = True
                    return
            for uid, sess in self.plugin._admin_sessions.items():
                db.session_set(uid, sess)
            self.plugin._admin_sessions_dirty = False
            self.plugin._admin_sessions_last_save = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存管理员会话失败: {e}")

    def _maybe_flush_admin_sessions(self):
        if self.plugin._admin_sessions_dirty and time.time() - self.plugin._admin_sessions_last_save >= self.plugin._admin_sessions_save_interval:
            self._save_admin_sessions(force=True)

    async def _send_private_message(self, user_id: str, text: str) -> bool:
        session_info = self.plugin._admin_sessions.get(user_id)
        session_str = ""
        if session_info:
            if isinstance(session_info, dict):
                session_str = session_info.get("private", "")
            else:
                session_str = session_info

        if session_str:
            try:
                result = await self.context.send_message(session_str, MessageChain().message(text))
                if result:
                    logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过缓存会话）")
                    return True
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 通过缓存会话向用户 {user_id} 发送私信失败: {e}")

        try:
            if hasattr(self.context, 'send_private_message'):
                result = await self.context.send_private_message(user_id, MessageChain().message(text))
                if result:
                    logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过框架API）")
                    return True
        except Exception as e:
            logger.debug(f"[{PLUGIN_NAME}] 框架私信API不可用: {e}")

        try:
            platforms = getattr(self.context, 'platforms', None) or getattr(self.context, '_platforms', None)
            if platforms:
                for platform in platforms:
                    try:
                        if hasattr(platform, 'send_private_msg'):
                            result = await platform.send_private_msg(user_id=user_id, message=text)
                            if result:
                                logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过平台send_private_msg）")
                                return True
                    except Exception as e:
                        logger.debug(f"[{PLUGIN_NAME}] 平台send_private_msg失败: {e}")
                    
                    try:
                        if hasattr(platform, 'send_private_message'):
                            result = await platform.send_private_message(user_id, text)
                            if result:
                                logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过平台send_private_message）")
                                return True
                    except Exception as e:
                        logger.debug(f"[{PLUGIN_NAME}] 平台send_private_message失败: {e}")
                    
                    try:
                        if hasattr(platform, 'call_action'):
                            result = await platform.call_action(
                                'send_private_msg',
                                user_id=int(user_id),
                                message=text
                            )
                            if result:
                                logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过平台call_action）")
                                return True
                    except Exception as e:
                        logger.debug(f"[{PLUGIN_NAME}] 平台call_action发送私信失败: {e}")
        except Exception as e:
            logger.debug(f"[{PLUGIN_NAME}] 遍历平台发送私信时出错: {e}")

        try:
            for gid, gstat in self.plugin.stat_module.stat_data.get("groups", {}).items():
                group_clients = self.plugin._bot_group_sessions.get(gid, [])
                if group_clients:
                    for client in group_clients:
                        try:
                            if hasattr(client, 'call_action'):
                                result = await client.call_action(
                                    'send_private_msg',
                                    user_id=int(user_id),
                                    message=text
                                )
                                if result:
                                    logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 发送私信（通过群会话client）")
                                    return True
                        except Exception as e:
                            logger.debug(f"[{PLUGIN_NAME}] 群会话client发送私信失败: {e}")
        except Exception as e:
            logger.debug(f"[{PLUGIN_NAME}] 遍历群会话发送私信时出错: {e}")

        logger.warning(f"[{PLUGIN_NAME}] 无法向用户 {user_id} 发送私信：没有可用的发送方式")
        return False

    def _get_admin_ids(self) -> list[str]:
        result = set()
        for user_id, session_info in self.plugin._admin_sessions.items():
            if isinstance(session_info, dict):
                if session_info.get("private"):
                    result.add(user_id)
            else:
                result.add(user_id)
        access_config = self.config.get("access_config", {})
        admin_whitelist = access_config.get("admin_whitelist", [])
        for uid in admin_whitelist:
            result.add(str(uid))
        return list(result)

    async def _broadcast_to_admins(self, text: str) -> int:
        success_count = 0
        for user_id in self._get_admin_ids():
            if await self._send_private_message(user_id, text):
                success_count += 1
        return success_count

    async def _send_email(self, to_emails: list, subject: str, body: str) -> bool:
        email_config = self.config.get("email_config", {}) or {}
        smtp_host = email_config.get("smtp_host", "")
        smtp_port = email_config.get("smtp_port", 465)
        smtp_user = email_config.get("smtp_user", "")
        smtp_password = email_config.get("smtp_password", "")
        smtp_ssl = email_config.get("smtp_ssl", True)
        sender_name = email_config.get("sender_name", "群管理插件")

        if not smtp_host or not smtp_user:
            logger.warning(f"[{PLUGIN_NAME}] 邮箱配置不完整，跳过邮件发送")
            return False

        if not to_emails:
            return False

        def _send_sync():
            try:
                msg = MIMEText(body, "plain", "utf-8")
                msg["From"] = formataddr((str(Header(sender_name, "utf-8")), smtp_user))
                msg["To"] = ", ".join(to_emails)
                msg["Subject"] = Header(subject, "utf-8")

                if smtp_ssl:
                    server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30)
                else:
                    server = smtplib.SMTP(smtp_host, smtp_port, timeout=30)
                    server.starttls()

                server.login(smtp_user, smtp_password)
                server.sendmail(smtp_user, to_emails, msg.as_string())
                server.quit()
                return True
            except Exception as e:
                logger.error(f"[{PLUGIN_NAME}] 发送邮件失败: {e}")
                return False

        try:
            return await asyncio.to_thread(_send_sync)
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 发送邮件时出错: {e}")
            return False

    async def _notify_admins_by_email(self, subject: str, body: str) -> int:
        email_config = self.config.get("email_config", {}) or {}
        admin_emails = email_config.get("admin_emails", []) or []

        if not admin_emails:
            return 0

        success = await self._send_email(admin_emails, subject, body)
        return len(admin_emails) if success else 0

    def _record_admin_session(self, user_id: str, session_type: str, umo_str: str, group_id: str = ""):
        if user_id not in self.plugin._admin_sessions:
            self.plugin._admin_sessions[user_id] = {"private": "", "group": {}}
        session_info = self.plugin._admin_sessions[user_id]
        if not isinstance(session_info, dict):
            session_info = {"private": session_info, "group": {}}
            self.plugin._admin_sessions[user_id] = session_info
        if session_type == "private":
            if session_info.get("private") != umo_str:
                session_info["private"] = umo_str
                self.plugin._admin_sessions_dirty = True
                self._maybe_flush_admin_sessions()
        elif session_type == "group" and group_id:
            groups = session_info.setdefault("group", {})
            if groups.get(group_id) != umo_str:
                groups[group_id] = umo_str
                self.plugin._admin_sessions_dirty = True
                self._maybe_flush_admin_sessions()

    def _init_admin_whitelist_sessions(self):
        try:
            access_config = self.config.get("access_config", {})
            admin_whitelist = access_config.get("admin_whitelist", [])
            if not admin_whitelist:
                return
            updated = False
            for uid in admin_whitelist:
                uid_str = str(uid)
                if uid_str not in self.plugin._admin_sessions:
                    self.plugin._admin_sessions[uid_str] = {"private": "", "group": {}}
                    updated = True
            if updated:
                self._save_admin_sessions(force=True)
                logger.info(f"[{PLUGIN_NAME}] 已预注册 {len(admin_whitelist)} 位白名单管理员会话")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 初始化白名单管理员会话失败: {e}")

    def _load_template_cached(self, name: str, filename: str) -> str:
        cached = self.plugin._template_cache.get(name)
        if cached is not None:
            return cached
        template_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            filename,
        )
        try:
            with open(template_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.plugin._template_cache[name] = content
            return content
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 加载模板 {filename} 失败: {e}")
            return ""

    def _load_profile_template(self) -> str:
        return self._load_template_cached("profile", "profile.html")

    def _load_checkin_template(self) -> str:
        return self._load_template_cached("checkin", "checkin.html")

    def _load_rank_template(self) -> str:
        return self._load_template_cached("rank", "rank.html")

    async def _send_image_no_quote(self, event: AstrMessageEvent, url_or_path: str) -> bool:
        import asyncio
        for attempt in range(2):
            try:
                if url_or_path.startswith("http"):
                    chain = MessageChain().url_image(url_or_path)
                else:
                    chain = MessageChain().file_image(url_or_path)
                await event.send(chain)
                return True
            except Exception as e:
                if attempt == 0:
                    logger.warning(f"[{PLUGIN_NAME}] 发送图片失败，1秒后重试: {e}")
                    await asyncio.sleep(1)
                else:
                    logger.error(f"[{PLUGIN_NAME}] 发送图片失败（重试后仍失败）: {e}")
        return False
