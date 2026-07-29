from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME
from .utils import _display_width, _pad_to_width
from .config_manager import ConfigManager, DEFAULT_PRIVATE_CONFIG


class PrivateModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        # v1.2.0: 传入 plugin 以便 ConfigManager 访问 SQLite
        self._config_manager = ConfigManager(plugin=plugin)

    def get_private_config(self, group_id: str = "") -> dict:
        return self._config_manager.get_effective_config(group_id if group_id else None)

    def set_group_private_config(self, group_id: str, config: dict) -> dict:
        try:
            self._config_manager.set_group_override(group_id, config)
            logger.info(f"[{PLUGIN_NAME}] 已设置群 {group_id} 的私信配置")
            return {"status": "ok", "message": "设置成功", "data": self.get_private_config(group_id)}
        except ValueError as e:
            return {"status": "error", "message": str(e)}
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 设置群私信配置失败: {e}")
            return {"status": "error", "message": f"设置失败: {e}"}

    def reset_group_private_config(self, group_id: str) -> dict:
        try:
            self._config_manager.reset_group_override(group_id)
            return {"status": "ok", "message": "已重置为全局默认", "data": self.get_private_config(group_id)}
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 重置群私信配置失败: {e}")
            return {"status": "error", "message": f"重置失败: {e}"}

    def get_private_config_inheritance(self, group_id: str = "") -> dict:
        return self._config_manager.get_inheritance_info(group_id if group_id else None)

    def list_group_private_configs(self) -> dict:
        return {
            "status": "ok",
            "data": {
                "global_defaults": self._config_manager.get_global_defaults(),
                "group_overrides": self._config_manager.list_group_overrides(),
            }
        }

    async def api_private_config(self):
        from quart import request, jsonify

        try:
            method = request.method

            if method == "GET":
                action = request.args.get("action", "config")
                group_id = request.args.get("group_id", "")

                if action == "config":
                    config = self.get_private_config(group_id)
                    return jsonify({"status": "ok", "data": config})

                elif action == "inheritance":
                    info = self.get_private_config_inheritance(group_id)
                    return jsonify({"status": "ok", "data": info})

                elif action == "list":
                    return jsonify(self.list_group_private_configs())

                elif action == "groups":
                    overrides = self._config_manager.list_group_overrides()
                    return jsonify({"status": "ok", "data": list(overrides.keys())})

                else:
                    return jsonify({"status": "error", "message": "未知操作"}), 400

            elif method == "POST":
                try:
                    payload = await request.get_json(silent=True) or {}
                except Exception:
                    payload = {}
                action = payload.get("action", "")

                if action == "set_group":
                    group_id = payload.get("group_id", "")
                    config = payload.get("config", {})
                    if not group_id:
                        return jsonify({"status": "error", "message": "缺少 group_id"}), 400
                    if not config or not isinstance(config, dict):
                        return jsonify({"status": "error", "message": "config 必须是对象"}), 400
                    result = self.set_group_private_config(group_id, config)
                    if result.get("status") == "ok":
                        return jsonify(result)
                    return jsonify(result), 400

                elif action == "reset_group":
                    group_id = payload.get("group_id", "")
                    if not group_id:
                        return jsonify({"status": "error", "message": "缺少 group_id"}), 400
                    result = self.reset_group_private_config(group_id)
                    return jsonify(result)

                elif action == "set_global":
                    config = payload.get("config", {})
                    if not config or not isinstance(config, dict):
                        return jsonify({"status": "error", "message": "config 必须是对象"}), 400
                    try:
                        self._config_manager.set_global_defaults(config)
                        return jsonify({
                            "status": "ok",
                            "message": "全局默认配置已更新",
                            "data": self._config_manager.get_global_defaults(),
                        })
                    except ValueError as e:
                        return jsonify({"status": "error", "message": str(e)}), 400
                    except Exception as e:
                        return jsonify({"status": "error", "message": str(e)}), 500

                elif action == "reset_global":
                    self._config_manager.set_global_defaults({})
                    return jsonify({
                        "status": "ok",
                        "message": "全局默认配置已重置为内置默认值",
                        "data": self._config_manager.get_global_defaults(),
                    })

                else:
                    return jsonify({"status": "error", "message": "未知操作"}), 400

            return jsonify({"status": "error", "message": "不支持的方法"}), 405
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 私信配置 API 出错: {e}")
            return jsonify({"status": "error", "message": f"服务器错误: {e}"}), 500

    def _is_admin_user_private(self, user_id: str, event: AstrMessageEvent = None) -> bool:
        if event and event.is_admin():
            return True
        access_config = self.config.get("access_config", {})
        admin_whitelist = access_config.get("admin_whitelist", [])
        if admin_whitelist and user_id in admin_whitelist:
            return True
        return False

    def _build_menu_private_text(self, event: AstrMessageEvent) -> str:
        is_admin = self._is_admin_user_private(event.get_sender_id(), event)
        menu_config = self.config.get("menu_config", {})
        menu_title = menu_config.get("menu_title", "群管理专属菜单")
        menu_footer = menu_config.get("menu_footer", "发送 /菜单 可重新调出本菜单")
        modules = self.config.get("menu_modules", {})

        categories = []

        base_items = []
        if modules.get("welcome_module", True):
            base_items.append("入群欢迎")
        if modules.get("stat_module", True):
            base_items.append("数据统计")
        if base_items:
            categories.append(("基础功能", base_items))

        interact_items = []
        if modules.get("checkin_module", True):
            checkin_config = self.config.get("checkin_config", {})
            if checkin_config.get("checkin_enabled", True):
                interact_items.append("每日打卡")
        if modules.get("report_module", True):
            report_config = self.config.get("report_config", {})
            if report_config.get("report_enabled", True):
                interact_items.append("举报")
        if interact_items:
            categories.append(("互动功能", interact_items))

        if is_admin and modules.get("admin_module", True):
            admin_items = ["禁言", "解禁", "踢人", "警告", "设置"]
            categories.append(("管理功能", admin_items))

        cat_names = [cat[0] for cat in categories]
        content_lines = []
        col_width = 8
        gap_spaces = "　　"
        for i in range(0, len(cat_names), 2):
            left = cat_names[i]
            right = cat_names[i + 1] if i + 1 < len(cat_names) else ""
            left_padded = _pad_to_width(left, col_width)
            if right:
                line = left_padded + gap_spaces + right
            else:
                line = left_padded
            content_lines.append(line)

        max_width = max(
            (_display_width(line) for line in content_lines),
            default=20,
        )
        title_w = _display_width(menu_title)
        if title_w > max_width:
            max_width = title_w
        divider = "-" * max_width

        hint_text = "回复 /分类名 查看详情"
        hint_w = _display_width(hint_text)
        hint_pad = max(0, (max_width - hint_w) // 2)
        hint_line = "　" * hint_pad + hint_text

        footer_w = _display_width(menu_footer)
        footer_pad = max(0, (max_width - footer_w) // 2)
        footer_line = "　" * footer_pad + menu_footer

        lines = [menu_title, divider]
        lines.extend(content_lines)
        lines.extend([divider, hint_line, footer_line])

        return "\n".join(lines)

    def _build_category_menu_private_text(self, event: AstrMessageEvent, category: str) -> str:
        is_admin = self._is_admin_user_private(event.get_sender_id(), event)
        modules = self.config.get("menu_modules", {})

        cat_items = []
        cat_name = ""

        if category == "base":
            cat_name = "基础功能"
            if modules.get("welcome_module", True):
                cat_items.append("入群欢迎")
            if modules.get("stat_module", True):
                cat_items.append("数据统计")
        elif category == "interact":
            cat_name = "互动功能"
            if modules.get("checkin_module", True):
                checkin_config = self.config.get("checkin_config", {})
                if checkin_config.get("checkin_enabled", True):
                    cat_items.append("每日打卡")
            if modules.get("report_module", True):
                report_config = self.config.get("report_config", {})
                if report_config.get("report_enabled", True):
                    cat_items.append("举报")
        elif category == "admin":
            cat_name = "管理功能"
            if is_admin and modules.get("admin_module", True):
                cat_items = ["禁言", "解禁", "踢人", "警告", "设置"]

        if not cat_items:
            return "该分类暂无可用功能"

        menu_config = self.config.get("menu_config", {})
        menu_footer = menu_config.get("menu_footer", "发送 /菜单 可重新调出主菜单")

        title_line = f"【{cat_name}】"
        hint_line = "回复 /功能名 使用功能"

        content_lines = []
        col_width = 8
        gap_spaces = "　　"
        for i in range(0, len(cat_items), 2):
            left = cat_items[i]
            right = cat_items[i + 1] if i + 1 < len(cat_items) else ""
            left_padded = _pad_to_width(left, col_width)
            if right:
                line = left_padded + gap_spaces + right
            else:
                line = left_padded
            content_lines.append(line)

        max_width = max(
            (_display_width(line) for line in content_lines),
            default=20,
        )
        title_w = _display_width(title_line)
        if title_w > max_width:
            max_width = title_w
        divider = "-" * max_width

        hint_w = _display_width(hint_line)
        hint_pad = max(0, (max_width - hint_w) // 2)
        hint_centered = "　" * hint_pad + hint_line

        footer_w = _display_width(menu_footer)
        footer_pad = max(0, (max_width - footer_w) // 2)
        footer_line = "　" * footer_pad + menu_footer

        lines = [title_line, divider]
        lines.extend(content_lines)
        lines.extend([divider, hint_centered, footer_line])

        return "\n".join(lines)

    def _build_welcome_info_private_text(self, event: AstrMessageEvent, arg: str = "") -> str:
        welcome_config = self.config.get("welcome_config", {})
        lines = [
            "【入群欢迎设置】",
            "",
            f"  功能状态：{'开启' if welcome_config.get('welcome_enabled', True) else '关闭'}",
            f"  发送渠道：{welcome_config.get('welcome_channel', 'group')}",
            "",
            "提示：发送 /设置 欢迎 查看完整配置",
        ]
        return "\n".join(lines)

    def _build_checkin_info_private_text(self, event: AstrMessageEvent, arg: str = "") -> str:
        checkin_config = self.config.get("checkin_config", {})
        lines = [
            "【每日打卡】",
            "",
            f"  功能状态：{'开启' if checkin_config.get('checkin_enabled', True) else '关闭'}",
            f"  金币奖励：{checkin_config.get('checkin_coins_reward', 10)}",
            f"  连续奖励：{checkin_config.get('checkin_streak_bonus', 5)}",
            "",
            "群内发送「打卡」即可参与每日打卡",
        ]
        return "\n".join(lines)

    def _build_stat_info_private_text(self, event: AstrMessageEvent, arg: str = "") -> str:
        lines = [
            "【数据统计】",
            "",
            "  请在群内发送「统计」查看群聊数据",
            "  或前往WebUI数据看板查看详细数据",
        ]
        return "\n".join(lines)

    def _build_report_help_private_text(self, event: AstrMessageEvent) -> str:
        report_config = self.config.get("report_config", {})
        lines = [
            "【举报功能】",
            "",
            f"  功能状态：{'开启' if report_config.get('report_enabled', True) else '关闭'}",
            "",
            "  使用方式：",
            "  在群内回复被举报人的消息并发送「举报」",
            "  或发送「举报 @用户 理由」",
            "",
            "  冷却时间：{} 秒".format(report_config.get("report_cooldown_seconds", 60)),
            "  每日上限：{} 次".format(report_config.get("max_reports_per_day", 5)),
        ]
        return "\n".join(lines)

    async def _handle_admin_command_private(self, event: AstrMessageEvent, cmd: str, arg: str) -> str:
        user_id = event.get_sender_id()
        if not self._is_admin_user_private(user_id, event):
            return "你没有权限执行此操作"

        parts = arg.split(maxsplit=1)
        if not parts:
            if cmd == "mute":
                return "用法：/禁言 群号 用户ID 分钟数"
            elif cmd == "unmute":
                return "用法：/解禁 群号 用户ID"
            elif cmd == "kick":
                return "用法：/踢人 群号 用户ID"
            elif cmd == "warn":
                return "用法：/警告 群号 用户ID 原因"

        if len(parts) < 2:
            return "参数不足，请提供群号和用户ID"

        group_id = parts[0]
        rest = parts[1] if len(parts) > 1 else ""

        if cmd == "mute":
            rest_parts = rest.split(maxsplit=1)
            target_id = rest_parts[0] if rest_parts else ""
            minutes = int(rest_parts[1]) if len(rest_parts) > 1 else 30
            if not target_id:
                return "请指定用户ID"
            session_info = self.plugin._admin_sessions.get(user_id, {})
            if isinstance(session_info, dict):
                group_sessions = session_info.get("group", {})
                if group_id in group_sessions:
                    try:
                        success = await self._mute_user(group_sessions[group_id], target_id, minutes)
                        if success:
                            return f"已在群 {group_id} 禁言用户 {target_id} {minutes} 分钟"
                        else:
                            return "禁言失败，请检查权限或用户是否存在"
                    except Exception as e:
                        return f"禁言出错：{e}"
            return f"未找到群 {group_id} 的会话，请先在群内发消息激活"

        elif cmd == "unmute":
            target_id = rest
            if not target_id:
                return "请指定用户ID"
            session_info = self.plugin._admin_sessions.get(user_id, {})
            if isinstance(session_info, dict):
                group_sessions = session_info.get("group", {})
                if group_id in group_sessions:
                    try:
                        success = await self._unmute_user(group_sessions[group_id], target_id)
                        if success:
                            return f"已在群 {group_id} 解除用户 {target_id} 的禁言"
                        else:
                            return "解禁失败，请检查权限或用户是否存在"
                    except Exception as e:
                        return f"解禁出错：{e}"
            return f"未找到群 {group_id} 的会话，请先在群内发消息激活"

        elif cmd == "kick":
            target_id = rest
            if not target_id:
                return "请指定用户ID"
            session_info = self.plugin._admin_sessions.get(user_id, {})
            if isinstance(session_info, dict):
                group_sessions = session_info.get("group", {})
                if group_id in group_sessions:
                    try:
                        success = await self._kick_user(group_sessions[group_id], target_id)
                        if success:
                            return f"已在群 {group_id} 踢出用户 {target_id}"
                        else:
                            return "踢人失败，请检查权限或用户是否存在"
                    except Exception as e:
                        return f"踢人出错：{e}"
            return f"未找到群 {group_id} 的会话，请先在群内发消息激活"

        elif cmd == "warn":
            rest_parts = rest.split(maxsplit=1)
            target_id = rest_parts[0] if rest_parts else ""
            reason = rest_parts[1] if len(rest_parts) > 1 else "违规行为"
            if not target_id:
                return "请指定用户ID"
            session_info = self.plugin._admin_sessions.get(user_id, {})
            if isinstance(session_info, dict):
                group_sessions = session_info.get("group", {})
                if group_id in group_sessions:
                    try:
                        success = await self._warn_user(group_sessions[group_id], target_id, reason)
                        if success:
                            return f"已在群 {group_id} 警告用户 {target_id}，原因：{reason}"
                        else:
                            return "警告失败，请检查权限或用户是否存在"
                    except Exception as e:
                        return f"警告出错：{e}"
            return f"未找到群 {group_id} 的会话，请先在群内发消息激活"

        return "未知命令"

    async def _mute_user(self, umo_str: str, user_id: str, minutes: int) -> bool:
        try:
            group_id = self._parse_group_id_from_umo(umo_str)
            if not group_id:
                logger.error(f"[{PLUGIN_NAME}] 禁言失败：无法从 umo_str 解析群号: {umo_str}")
                return False
            client = self._get_aiocqhttp_client()
            if not client:
                logger.error(f"[{PLUGIN_NAME}] 禁言失败：未找到 aiocqhttp 客户端")
                return False
            duration = max(0, int(minutes) * 60)
            await client.call_action(
                "set_group_ban",
                group_id=int(group_id),
                user_id=int(user_id),
                duration=duration,
            )
            logger.info(f"[{PLUGIN_NAME}] 已禁言用户 {user_id} {minutes} 分钟（群 {group_id}）")
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 禁言用户失败: {e}")
            return False

    async def _unmute_user(self, umo_str: str, user_id: str) -> bool:
        try:
            group_id = self._parse_group_id_from_umo(umo_str)
            if not group_id:
                logger.error(f"[{PLUGIN_NAME}] 解禁失败：无法从 umo_str 解析群号: {umo_str}")
                return False
            client = self._get_aiocqhttp_client()
            if not client:
                logger.error(f"[{PLUGIN_NAME}] 解禁失败：未找到 aiocqhttp 客户端")
                return False
            await client.call_action(
                "set_group_ban",
                group_id=int(group_id),
                user_id=int(user_id),
                duration=0,
            )
            logger.info(f"[{PLUGIN_NAME}] 已解除用户 {user_id} 的禁言（群 {group_id}）")
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 解禁用户失败: {e}")
            return False

    async def _kick_user(self, umo_str: str, user_id: str) -> bool:
        try:
            group_id = self._parse_group_id_from_umo(umo_str)
            if not group_id:
                logger.error(f"[{PLUGIN_NAME}] 踢人失败：无法从 umo_str 解析群号: {umo_str}")
                return False
            client = self._get_aiocqhttp_client()
            if not client:
                logger.error(f"[{PLUGIN_NAME}] 踢人失败：未找到 aiocqhttp 客户端")
                return False
            await client.call_action(
                "set_group_kick",
                group_id=int(group_id),
                user_id=int(user_id),
                reject_add_request=False,
            )
            logger.info(f"[{PLUGIN_NAME}] 已踢出用户 {user_id}（群 {group_id}）")
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 踢用户失败: {e}")
            return False

    async def _warn_user(self, umo_str: str, user_id: str, reason: str) -> bool:
        try:
            msg = (
                "【警告通知】\n"
                f"你因「{reason}」被管理员警告，请遵守群规。\n"
                "如继续违规，可能会被禁言或踢出群聊。"
            )
            report_config = self.config.get("report_config", {}) or {}
            warn_method = report_config.get("warn_method", "private")

            ok_any = False

            if warn_method in ("private", "both"):
                ok_pm = await self._send_private_message(str(user_id), msg)
                if ok_pm:
                    logger.info(f"[{PLUGIN_NAME}] 已通过私信警告用户 {user_id}")
                else:
                    logger.warning(f"[{PLUGIN_NAME}] 私信警告用户 {user_id} 失败")
                ok_any = ok_any or ok_pm

            if warn_method in ("group", "both") and umo_str:
                try:
                    result = await self.context.send_message(umo_str, MessageChain().message(msg))
                    if result:
                        logger.info(f"[{PLUGIN_NAME}] 已通过群内警告用户 {user_id}")
                        ok_any = True
                    else:
                        logger.warning(f"[{PLUGIN_NAME}] 群内警告用户 {user_id} 失败")
                except Exception as e:
                    logger.warning(f"[{PLUGIN_NAME}] 群内发送警告失败: {e}")

            return ok_any
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 警告用户失败: {e}")
            return False

    def _parse_group_id_from_umo(self, umo_str: str) -> str:
        """从 unified_msg_origin 解析出 group_id。
        格式形如 'aiocqhttp:GroupMessage:123456789'，取最后一段。"""
        if not umo_str:
            return ""
        parts = str(umo_str).split(":")
        for part in reversed(parts):
            part = part.strip()
            if part and part.isdigit():
                return part
        for part in reversed(parts):
            part = part.strip()
            if part:
                return part
        return ""

    def _get_aiocqhttp_client(self):
        """通过 platform_manager 拿到 aiocqhttp 平台实例的 client。"""
        try:
            platform_manager = getattr(self.context, "platform_manager", None)
            if not platform_manager:
                return None
            insts = platform_manager.get_insts() or []
            for inst in insts:
                meta = inst.meta() if hasattr(inst, "meta") else None
                name = getattr(meta, "name", "") if meta else ""
                if name == "aiocqhttp":
                    if hasattr(inst, "get_client"):
                        return inst.get_client()
                    if hasattr(inst, "client"):
                        return inst.client
            return None
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 获取 aiocqhttp client 失败: {e}")
            return None

    def _get_group_session_any_admin(self, group_id: str) -> str:
        if group_id in self.plugin._bot_group_sessions and self.plugin._bot_group_sessions[group_id]:
            return self.plugin._bot_group_sessions[group_id]
        for user_id, session_info in self.plugin._admin_sessions.items():
            if not isinstance(session_info, dict):
                continue
            group_sessions = session_info.get("group", {})
            if group_id in group_sessions:
                umo = group_sessions[group_id]
                if umo:
                    return umo
        return ""

    async def _notify_target_on_handle(self, record: dict, group_id: str = ""):
        try:
            target_id = record.get("target_id", "")
            if not target_id:
                return

            status = record.get("status", "")
            if status != "resolved":
                return

            target_name = record.get("target_name", "")
            reason = record.get("reason", "")
            warn = record.get("warned", False)
            mute_minutes = record.get("mute_minutes", 0)
            handle_note = record.get("handle_note", "") or "无"

            text_lines = ["【违规处理通知】"]
            text_lines.append(f"被举报原因：{reason}")
            if warn:
                text_lines.append("处理结果：已警告")
            if mute_minutes > 0:
                text_lines.append(f"处理结果：禁言 {mute_minutes} 分钟")
            if not warn and mute_minutes == 0:
                text_lines.append("处理结果：已记录")
            text_lines.append(f"处理备注：{handle_note}")
            text_lines.append("请遵守群规，共同维护良好的群聊环境。")

            report_config = self.config.get("report_config", {}) or {}
            notify_method = report_config.get("mute_notify_method", "both")

            text = "\n".join(text_lines)
            ok_any = False

            if notify_method in ("private", "both"):
                ok_pm = await self._send_private_message(str(target_id), text)
                if ok_pm:
                    logger.info(f"[{PLUGIN_NAME}] 已通过私信通知被举报人 {target_id} 处理结果")
                else:
                    logger.warning(f"[{PLUGIN_NAME}] 私信通知被举报人 {target_id} 失败")
                ok_any = ok_any or ok_pm

            if notify_method in ("group", "both") and group_id:
                group_umo = self._get_group_session_any_admin(group_id)
                if group_umo:
                    try:
                        group_msg = f"【违规处理通知】\n用户 {target_name}({target_id}) 因「{reason}」被处理："
                        if mute_minutes > 0:
                            group_msg += f"\n禁言 {mute_minutes} 分钟"
                        if warn:
                            group_msg += "\n已警告"
                        if not warn and mute_minutes == 0:
                            group_msg += "\n已记录"
                        result = await self.context.send_message(group_umo, MessageChain().message(group_msg))
                        if result:
                            logger.info(f"[{PLUGIN_NAME}] 已通过群内通知被举报人 {target_id} 处理结果")
                            ok_any = True
                    except Exception as e:
                        logger.warning(f"[{PLUGIN_NAME}] 群内通知被举报人失败: {e}")

            if not ok_any:
                logger.warning(f"[{PLUGIN_NAME}] 无法通知被举报人 {target_id} 处理结果")
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 通知被举报人处理结果时出错: {e}")

    async def _send_text(self, event: AstrMessageEvent, text: str) -> bool:
        """统一发送文本，确保消息能送达。"""
        try:
            if not text:
                return False
            await event.send(MessageChain().message(text))
            return True
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 私聊发送消息失败: {e}")
            return False

    async def on_private_message(self, event: AstrMessageEvent):
        """私聊消息入口。使用 event.send 直接发送，不依赖 yield。"""
        try:
            user_id = event.get_sender_id()
            message_str = event.message_str.strip()

            if not user_id:
                return

            verify_handled = await self.plugin.welcome_module.handle_private_verify_message(
                event, user_id, message_str
            )
            if verify_handled:
                event.stop_event()
                return

            is_admin = self._is_admin_user_private(user_id, event)

            if is_admin:
                self._record_admin_session(user_id, "private", event.unified_msg_origin)

            private_cfg = self._config_manager.get_effective_config()
            if not private_cfg.get("enabled", True):
                return

            menu_config = self.config.get("menu_config", {})
            modules_config = self.config.get("menu_modules", {})
            trigger_words_str = menu_config.get("menu_trigger", "菜单")
            trigger_words = [w.strip() for w in trigger_words_str.split(",") if w.strip()]

            private_trigger_words = private_cfg.get("trigger_words", [])
            if private_trigger_words:
                trigger_words.extend(private_trigger_words)

            has_slash = message_str.startswith("/")
            cmd_str = message_str[1:].strip() if has_slash else message_str
            if not cmd_str:
                if not has_slash and private_cfg.get("auto_reply"):
                    auto_reply = private_cfg["auto_reply"]
                    await self._send_text(event, auto_reply)
                    event.stop_event()
                return

            cmd_parts = cmd_str.split(maxsplit=1)
            cmd = cmd_parts[0]
            arg = cmd_parts[1] if len(cmd_parts) > 1 else ""

            sent = False

            if cmd in trigger_words or cmd in ("菜单", "help", "帮助", "？", "?"):
                text = self._build_menu_private_text(event)
                sent = await self._send_text(event, text)

            elif cmd in ["基础功能"]:
                text = self._build_category_menu_private_text(event, "base")
                sent = await self._send_text(event, text)

            elif cmd in ["互动功能"]:
                text = self._build_category_menu_private_text(event, "interact")
                sent = await self._send_text(event, text)

            elif cmd in ["管理功能", "管理"]:
                if not is_admin:
                    sent = await self._send_text(event, "你没有权限使用管理功能。")
                else:
                    text = self._build_category_menu_private_text(event, "admin")
                    sent = await self._send_text(event, text)

            elif cmd in ["入群欢迎", "欢迎"]:
                if modules_config.get("welcome_module", True):
                    text = self._build_welcome_info_private_text(event, arg)
                    sent = await self._send_text(event, text)
                else:
                    sent = await self._send_text(event, "入群欢迎功能已关闭。")

            elif cmd in ["打卡", "签到"]:
                if modules_config.get("checkin_module", True):
                    text = self._build_checkin_info_private_text(event, arg)
                    sent = await self._send_text(event, text)
                else:
                    sent = await self._send_text(event, "打卡功能已关闭。")

            elif cmd in ["举报"]:
                if modules_config.get("report_module", True):
                    text = self._build_report_help_private_text(event)
                    sent = await self._send_text(event, text)
                else:
                    sent = await self._send_text(event, "举报功能已关闭。")

            else:
                admin_cmds = ["统计", "数据统计", "设置", "配置", "设置帮助", "配置帮助",
                              "禁言", "mute", "解禁", "unmute", "踢人", "kick", "警告", "warn"]
                if cmd in admin_cmds:
                    if not is_admin:
                        sent = await self._send_text(event, "你没有权限执行此操作。")
                    elif cmd in ["统计", "数据统计"]:
                        if modules_config.get("stat_module", True):
                            text = self._build_stat_info_private_text(event, arg)
                            sent = await self._send_text(event, text)
                    elif cmd in ["设置", "配置"]:
                        if not arg:
                            text = self.plugin.menu_module._build_config_summary()
                            sent = await self._send_text(event, text)
                        else:
                            result = self.plugin.menu_module._handle_config_command(arg)
                            if result:
                                sent = await self._send_text(event, result)
                    elif cmd in ["设置帮助", "配置帮助"]:
                        text = self.plugin.menu_module._build_settings_help()
                        sent = await self._send_text(event, text)
                    elif cmd in ["禁言", "mute"]:
                        result = await self._handle_admin_command_private(event, "mute", arg)
                        if result:
                            sent = await self._send_text(event, result)
                    elif cmd in ["解禁", "unmute"]:
                        result = await self._handle_admin_command_private(event, "unmute", arg)
                        if result:
                            sent = await self._send_text(event, result)
                    elif cmd in ["踢人", "kick"]:
                        result = await self._handle_admin_command_private(event, "kick", arg)
                        if result:
                            sent = await self._send_text(event, result)
                    elif cmd in ["警告", "warn"]:
                        result = await self._handle_admin_command_private(event, "warn", arg)
                        if result:
                            sent = await self._send_text(event, result)
                elif has_slash:
                    sent = await self._send_text(
                        event,
                        f"未知命令：/{cmd}\n发送 /菜单 查看可用功能。"
                    )
                elif private_cfg.get("auto_reply"):
                    sent = await self._send_text(event, private_cfg["auto_reply"])

            if sent:
                event.stop_event()

        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 处理私聊消息时出错: {e}")
            try:
                await self._send_text(event, "处理消息时出错，请稍后重试或发送「菜单」查看可用功能。")
                event.stop_event()
            except Exception:
                pass
