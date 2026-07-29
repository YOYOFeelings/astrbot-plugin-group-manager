# ============================================================================
# ⚠️ AI 必读（下一个对话开始时必须先读取以下文件，否则不要修改本插件代码）：
#   1. /workspace/astrbot_plugin_group_manager/USER_PREFERENCES.md
#      - 用户偏好、命名规则、沟通风格、高优先级关注点
#   2. /workspace/astrbot_plugin_group_manager/BUG_RECORDS.md
#      - 历史踩坑记录，避免重复踩坑（重复函数、循环依赖、API 兼容等）
#   3. /workspace/astrbot_plugin_group_manager/PROJECT_STRUCTURE.md
#      - 模块化结构说明，改动前确认调用链
#
# 强制规则（违反会导致用户不满）：
#   - zip 必须命名为 astrbot_plugin_group_manager.zip，不加版本号后缀
#   - 根目录只允许存在这一个 zip，多余的必须删除
#   - 改完代码必须重新打包，否则用户拿不到修复
#   - 中文回复，代码注释中文
#   - 群管操作（禁言/踢人）必须走 aiocqhttp client.call_action，context 没有这些方法
#   - 私信回复用 event.send，不用 yield MessageEventResult
#   - 任何新增配置项必须在 _conf_schema.json 或 settings 页面同步加表单项
# ============================================================================

import asyncio
import os
import time
from pathlib import Path

from astrbot.api import AstrBotConfig
from astrbot.api.event import filter, AstrMessageEvent, MessageEventResult, MessageChain
from astrbot.api.star import Context, Star
from astrbot.api import logger

from .modules.base import PLUGIN_NAME, DATA_DIR
from .modules.utils import _strip_at_mentions
from .modules.db_manager import get_db
from .modules.migrate import migrate_all
from .modules.stat import StatModule
from .modules.checkin import CheckinModule
from .modules.report import ReportModule
from .modules.welcome import WelcomeModule
from .modules.menu import MenuModule
from .modules.private import PrivateModule
from .modules.data_manage import DataManageModule
from .modules.web_api import WebApiModule
from .modules.sensitive import SensitiveModule
from .modules.sleep import SleepModule
from .modules.log_manager import LogManager


class GroupManagerPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.context = context

        os.makedirs(DATA_DIR, exist_ok=True)

        # v1.2.0: 初始化 SQLite 数据库（自动建表、自动迁移 JSON 数据）
        self.db = get_db()
        try:
            migrate_all()
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 数据迁移失败: {e}")

        self._admin_sessions: dict = self.db.session_all()  # v1.2.0: 改为 SQLite
        self._bot_group_sessions: dict = {}

        self.data_path = Path(DATA_DIR)
        self._admin_sessions_dirty: bool = False
        self._admin_sessions_last_save: float = time.time()
        self._admin_sessions_save_interval = 30

        self._template_cache: dict[str, str] = {}
        self._menu_cache: dict[tuple, tuple] = {}
        self._menu_cache_ttl = 5

        self._checkin_lock: dict = {}
        self._checkin_lock_ttl = 3

        self.stat_module = StatModule(self, context, config)
        self.checkin_module = CheckinModule(self, context, config)
        self.report_module = ReportModule(self, context, config)
        self.welcome_module = WelcomeModule(self, context, config)
        self.menu_module = MenuModule(self, context, config)
        self.private_module = PrivateModule(self, context, config)
        self.data_manage_module = DataManageModule(self, context, config)
        self.web_api_module = WebApiModule(self, context, config)
        self.sensitive_module = SensitiveModule(self, context, config)
        self.sleep_module = SleepModule(self, context, config)
        self.log_manager_module = LogManager(self, context, config)

        # v1.2.0: 兼容属性 - 从 SQLite 重建内存缓存
        self.stat_data = self.stat_module.stat_data
        self.admin_data = self.menu_module.admin_data
        self.checkin_data = self.checkin_module.checkin_data
        self.report_data = self.report_module.report_data
        self.sleep_data = self.sleep_module.sleep_data

        self.standalone_webui = None
        logger.info(f"[{PLUGIN_NAME}] 插件 v1.2.0 (SQLite) 已加载")
        self.log_manager_module.add_log("INFO", "插件 v1.2.0 (SQLite) 已加载", PLUGIN_NAME, "system")

    async def initialize(self):
        self._admin_sessions = self._load_admin_sessions()
        self._init_admin_whitelist_sessions()
        webui_config = self.config.get("webui_config", {}) or {}
        if webui_config.get("webui_enabled", False):
            try:
                from .standalone_webui import StandaloneWebUIServer
                self.standalone_webui = StandaloneWebUIServer(self)
                await self.standalone_webui.start()
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 独立WebUI启动失败: {e}")
                self.standalone_webui = None

    def _init_admin_whitelist_sessions(self):
        try:
            access_config = self.config.get("access_config", {})
            admin_whitelist = access_config.get("admin_whitelist", [])
            if not admin_whitelist:
                return
            updated = False
            for uid in admin_whitelist:
                uid_str = str(uid)
                if uid_str not in self._admin_sessions:
                    self._admin_sessions[uid_str] = {"private": "", "group": {}}
                    updated = True
            if updated:
                self._save_admin_sessions(force=True)
                logger.info(f"[{PLUGIN_NAME}] 已预注册 {len(admin_whitelist)} 位白名单管理员会话")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 初始化白名单管理员会话失败: {e}")

    async def terminate(self):
        if self.standalone_webui is not None:
            try:
                await self.standalone_webui.stop()
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 停止WebUI失败: {e}")
            self.standalone_webui = None
        try:
            await self.welcome_module.terminate()
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 停止欢迎模块失败: {e}")
        try:
            self.stat_module._save_stat_data(force=True)
            self.checkin_module._save_checkin_data(force=True)
            self.report_module._save_report_data(force=True)
            self.sleep_module._save_sleep_data(force=True)
            self._save_admin_sessions(force=True)
            self.log_manager_module.save_logs(force=True)
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 卸载时保存数据失败: {e}")

    def _check_user_admin(self, user_id: str, group_id: str = "") -> bool:
        access_config = self.config.get("access_config", {})
        admin_whitelist = access_config.get("admin_whitelist", [])
        if admin_whitelist and user_id in admin_whitelist:
            return True
        if group_id and user_id in self._get_group_admins(group_id):
            return True
        return False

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
        return self.admin_data.get("groups", {}).get(group_id, {}).get("admins", [])

    def _add_group_admin(self, group_id: str, user_id: str, user_name: str = "") -> bool:
        if group_id not in self.admin_data["groups"]:
            self.admin_data["groups"][group_id] = {"admins": []}
        admins = self.admin_data["groups"][group_id]["admins"]
        if user_id in admins:
            return False
        admins.append(user_id)
        self.admin_data["groups"][group_id].setdefault("admin_names", {})[user_id] = user_name
        self.menu_module._save_admin_data()
        return True

    def _remove_group_admin(self, group_id: str, user_id: str) -> bool:
        if group_id not in self.admin_data["groups"]:
            return False
        admins = self.admin_data["groups"][group_id]["admins"]
        if user_id not in admins:
            return False
        admins.remove(user_id)
        self.admin_data["groups"][group_id].get("admin_names", {}).pop(user_id, None)
        self.menu_module._save_admin_data()
        return True

    def _load_admin_sessions(self):
        """v1.2.0: 从 SQLite 加载管理员会话"""
        try:
            return self.db.session_all()
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 加载管理员会话数据失败: {e}")
            return {}

    def _save_admin_sessions(self, force: bool = False):
        """v1.2.0: 将管理员会话持久化到 SQLite"""
        now = time.time()
        if not force:
            if now - self._admin_sessions_last_save < self._admin_sessions_save_interval:
                self._admin_sessions_dirty = True
                return
        try:
            for uid, sess in self._admin_sessions.items():
                self.db.session_set(uid, sess)
            self._admin_sessions_dirty = False
            self._admin_sessions_last_save = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存管理员会话数据失败: {e}")

    def _record_admin_session(self, user_id: str, channel: str, umo_str: str, group_id: str = ""):
        if not user_id or not umo_str:
            return
        if user_id not in self._admin_sessions:
            self._admin_sessions[user_id] = {"private": "", "group": {}}
        session_info = self._admin_sessions[user_id]
        if not isinstance(session_info, dict):
            session_info = {"private": session_info, "group": {}}
            self._admin_sessions[user_id] = session_info
        if channel == "private":
            session_info["private"] = umo_str
        elif channel == "group" and group_id:
            session_info.setdefault("group", {})[group_id] = umo_str
        self._save_admin_sessions()

    @staticmethod
    def _get_raw_message(event: AstrMessageEvent):
        raw = getattr(event, 'raw_message', None)
        if raw is None:
            msg_obj = getattr(event, 'message_obj', None)
            if msg_obj is not None:
                raw = getattr(msg_obj, 'raw_message', None)
        return raw

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def handle_all_event(self, event: AstrMessageEvent):
        raw = self._get_raw_message(event)
        if not raw:
            return
        if not isinstance(raw, dict):
            try:
                raw = dict(raw)
            except Exception:
                return
        post_type = raw.get("post_type")
        if post_type == "notice":
            notice_type = raw.get("notice_type")
            if notice_type == "group_increase":
                try:
                    handled = await self.welcome_module.handle_group_increase(event)
                    if handled:
                        event.stop_event()
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 处理入群事件异常: {e}")
                return
            elif notice_type == "group_decrease":
                try:
                    handled = await self.welcome_module.handle_group_decrease(event)
                    if handled:
                        event.stop_event()
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 处理退群事件异常: {e}")
                return

    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    async def on_group_message(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        user_id = event.get_sender_id()
        user_name = event.get_sender_name()

        if not group_id:
            return

        raw_text = event.message_str.strip()
        message_str = _strip_at_mentions(raw_text)

        verify_handled = await self.welcome_module.handle_verify_message(event, group_id, user_id, message_str)
        if verify_handled:
            event.stop_event()
            return

        if not self._is_group_allowed(group_id):
            return

        modules = self.config.get("menu_modules", {})
        if modules.get("report_module", True):
            report_config = self.config.get("report_config", {})
            if report_config.get("report_enabled", True):
                session_key = (group_id, user_id)
                if session_key in self.report_module._report_sessions:
                    handled = await self.report_module._handle_report_session(event, group_id, user_id, message_str)
                    if handled:
                        event.stop_event()
                        return

        stat_config = self.config.get("stat_config", {})
        if stat_config.get("stat_enabled", True):
            modules = self.config.get("menu_modules", {})
            if modules.get("stat_module", True) and user_id:
                self.stat_module._record_user_active(group_id, user_id, user_name)

        sensitive_handled = await self.sensitive_module.handle_group_message(event, group_id, user_id, user_name, message_str)
        if sensitive_handled:
            event.stop_event()
            return

        if event.is_admin():
            self._record_admin_session(user_id, "group", event.unified_msg_origin, group_id)

        if event.unified_msg_origin:
            self._bot_group_sessions[group_id] = event.unified_msg_origin

        menu_config = self.config.get("menu_config", {})
        trigger_words_str = menu_config.get("menu_trigger", "菜单")
        trigger_words = [w.strip() for w in trigger_words_str.split(",") if w.strip()]

        modules = self.config.get("menu_modules", {})

        if message_str in trigger_words:
            yield self.menu_module._build_menu(event)
            event.stop_event()
            return

        if message_str in ["基础功能"]:
            yield self.menu_module._build_category_menu(event, "base")
            event.stop_event()
            return

        if message_str in ["互动功能"]:
            yield self.menu_module._build_category_menu(event, "interact")
            event.stop_event()
            return

        if message_str in ["睡眠作息", "作息菜单"]:
            yield self.menu_module._build_category_menu(event, "sleep")
            event.stop_event()
            return

        if message_str in ["管理功能", "管理"]:
            if not self._is_admin_user(event):
                yield event.plain_result(
                    "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                )
                event.stop_event()
                return
            yield self.menu_module._build_category_menu(event, "admin")
            event.stop_event()
            return

        if message_str in ["入群欢迎", "欢迎"]:
            if modules.get("welcome_module", True):
                if not self._is_admin_user(event):
                    yield event.plain_result(
                        "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                    )
                    event.stop_event()
                    return
                yield self.menu_module._build_welcome_info(event)
                event.stop_event()
                return

        if message_str in ["数据统计", "统计"]:
            if modules.get("stat_module", True):
                yield self.stat_module._build_stat_info(event, group_id)
                event.stop_event()
                return

        if message_str in ["个人信息", "信息"]:
            if modules.get("personal_info_module", True):
                await self.stat_module._build_personal_info(event, group_id)
                event.stop_event()
                return

        if message_str in ["修改昵称", "改名", "设置昵称"] or message_str.startswith("修改昵称") or message_str.startswith("改名"):
            if modules.get("personal_info_module", True):
                yield self.stat_module._handle_set_nickname(event, group_id, user_id, user_name)
                event.stop_event()
                return

        if message_str in ["每日打卡", "打卡", "签到"]:
            if modules.get("checkin_module", True):
                checkin_config = self.config.get("checkin_config", {})
                if checkin_config.get("checkin_enabled", True):
                    try:
                        await self.checkin_module._handle_checkin(event, group_id, user_id, user_name)
                    except Exception as e:
                        logger.error(f"[{PLUGIN_NAME}] 处理打卡消息失败: {e}", exc_info=True)
                        try:
                            await event.send(MessageChain().message("打卡处理失败，请稍后重试"))
                        except Exception:
                            pass
                    event.stop_event()
                    return

        if message_str in ["打卡排行", "签到排行", "打卡排名"]:
            if modules.get("checkin_module", True):
                checkin_config = self.config.get("checkin_config", {})
                if checkin_config.get("checkin_enabled", True):
                    try:
                        await self.checkin_module._build_checkin_rank(event, group_id)
                    except Exception as e:
                        logger.error(f"[{PLUGIN_NAME}] 处理打卡排行失败: {e}", exc_info=True)
                        try:
                            await event.send(MessageChain().message("获取打卡排行失败，请稍后重试"))
                        except Exception:
                            pass
                    event.stop_event()
                    return

        sleep_config = self.config.get("sleep_config", {})
        if sleep_config.get("enabled", True):
            if message_str.startswith("作息") or message_str.startswith("/作息") or message_str.startswith("睡眠") or message_str.startswith("/睡眠"):
                cmd = message_str.lstrip("/")
                try:
                    handled = await self.sleep_module.handle_sleep_command(event, group_id, user_id, user_name, cmd)
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 处理睡眠命令失败: {e}", exc_info=True)
                    handled = False
                if handled:
                    event.stop_event()
                    return

            is_good_night = self.sleep_module._is_good_night(message_str)
            is_good_morning = self.sleep_module._is_good_morning(message_str)
            if is_good_night and not is_good_morning:
                try:
                    handled = await self.sleep_module.handle_good_night(event, group_id, user_id, user_name)
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 处理晚安消息失败: {e}", exc_info=True)
                    handled = False
                if handled:
                    event.stop_event()
                    return
            elif is_good_morning and not is_good_night:
                try:
                    handled = await self.sleep_module.handle_good_morning(event, group_id, user_id, user_name)
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 处理早安消息失败: {e}", exc_info=True)
                    handled = False
                if handled:
                    event.stop_event()
                    return

        if message_str.startswith("敏感词") or message_str.startswith("/敏感词"):
            sensitive_config = self.config.get("sensitive_config", {})
            if sensitive_config.get("enabled", False):
                cmd = message_str.lstrip("/")
                handled = await self.sensitive_module.handle_admin_command(event, group_id, user_id, cmd)
                if handled:
                    event.stop_event()
                    return

        if message_str in ["举报", "投诉"] or message_str.startswith("举报") or message_str.startswith("投诉"):
            if modules.get("report_module", True):
                report_config = self.config.get("report_config", {})
                if report_config.get("report_enabled", True):
                    quick_result = await self.report_module._try_quick_report(event, group_id, user_id, user_name, message_str)
                    if quick_result:
                        event.stop_event()
                        return
                    if message_str in ["举报", "投诉"]:
                        from .modules.utils import _extract_at_user, _extract_reply_target
                        at_id, at_name = _extract_at_user(event)
                        reply_id, reply_name = _extract_reply_target(event)
                        target_id = at_id or reply_id
                        target_name = at_name or reply_name
                        if target_id:
                            session_key = (group_id, user_id)
                            self.report_module._report_sessions[session_key] = {
                                "step": "reason",
                                "user_id": user_id,
                                "user_name": user_name,
                                "target_id": target_id,
                                "target_name": target_name,
                                "expire": time.time() + 300,
                            }
                            await event.send(MessageChain().message(
                                f"被举报人：{target_name}({target_id})\n"
                                f"请输入举报理由："
                            ))
                            event.stop_event()
                            return
                        await self.report_module._start_report_menu(event, group_id, user_id, user_name)
                        event.stop_event()
                        return

        if message_str in ["功能介绍", "介绍"]:
            if modules.get("func_intro_module", True):
                yield self.menu_module._build_func_intro(event)
                event.stop_event()
                return

        if message_str in ["举报列表", "举报记录"]:
            if self._is_admin_user(event):
                if modules.get("report_module", True):
                    report_config = self.config.get("report_config", {})
                    if report_config.get("report_enabled", True):
                        await self.report_module._handle_admin_report_list(event, group_id)
                        event.stop_event()
                        return
            return

        if not modules.get("admin_module", True):
            return

        if message_str in ["管理功能", "管理"]:
            if not self._is_admin_user(event):
                yield event.plain_result(
                    "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                )
                event.stop_event()
                return
            yield self.menu_module._build_admin_menu(event, group_id)
            event.stop_event()
            return

        if message_str.startswith("添加管理员"):
            if not self._is_admin_user(event):
                yield event.plain_result(
                    "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                )
                event.stop_event()
                return
            yield self.menu_module._handle_add_admin(event, group_id)
            event.stop_event()
            return

        if message_str.startswith("删除管理员"):
            if not self._is_admin_user(event):
                yield event.plain_result(
                    "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                )
                event.stop_event()
                return
            yield self.menu_module._handle_remove_admin(event, group_id)
            event.stop_event()
            return

        if message_str in ["管理员列表", "管理员"]:
            if not self._is_admin_user(event):
                yield event.plain_result(
                    "没有管理员权限，无法进行操作，请艾特管理员进行操作"
                )
                event.stop_event()
                return
            yield self.menu_module._build_admin_list(event, group_id)
            event.stop_event()
            return

    @filter.event_message_type(filter.EventMessageType.PRIVATE_MESSAGE)
    async def on_private_message(self, event: AstrMessageEvent):
        await self.private_module.on_private_message(event)

    async def api_get_stats(self):
        return await self.web_api_module.api_get_stats()

    async def api_get_groups(self):
        return await self.web_api_module.api_get_groups()

    async def api_get_checkin(self):
        return await self.web_api_module.api_get_checkin()

    async def api_profile(self):
        return await self.web_api_module.api_profile()

    async def api_profile_settings(self):
        return await self.web_api_module.api_profile_settings()

    async def api_reports(self):
        return await self.web_api_module.api_reports()

    async def api_report_stats(self):
        return await self.web_api_module.api_report_stats()

    async def api_config_get(self):
        return await self.web_api_module.api_config_get()

    async def api_config_save(self):
        return await self.web_api_module.api_config_save()

    async def api_data_manage(self):
        return await self.data_manage_module.api_data_manage()

    async def api_sleep(self):
        return await self.web_api_module.api_sleep()

    async def api_sensitive(self):
        return await self.web_api_module.api_sensitive()

    async def api_private_config(self):
        return await self.private_module.api_private_config()

    async def api_data_charts(self):
        return await self.web_api_module.api_data_charts()

    async def api_logs(self):
        return await self.web_api_module.api_logs()

    async def api_logs_config(self):
        return await self.web_api_module.api_logs_config()

    async def api_logs_export(self):
        return await self.web_api_module.api_logs_export()
