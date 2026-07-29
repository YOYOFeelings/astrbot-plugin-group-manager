import time

from astrbot.api.event import AstrMessageEvent, MessageEventResult

from .base import BaseModule
from .utils import _display_width, _pad_to_width, _notify_method_text, _parse_config_value


class MenuModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._menu_cache: dict[tuple, tuple] = {}
        self._menu_cache_ttl = 5

    def _get_categories(self, event: AstrMessageEvent):
        modules = self.config.get("menu_modules", {})
        categories = []

        base_items = []
        if modules.get("welcome_module", True):
            base_items.append("入群欢迎")
        if modules.get("stat_module", True):
            base_items.append("数据统计")
        if modules.get("personal_info_module", True):
            base_items.append("个人信息")
            base_items.append("修改昵称")
        if base_items:
            categories.append(("基础功能", base_items))

        interact_items = []
        if modules.get("checkin_module", True):
            checkin_config = self.config.get("checkin_config", {})
            if checkin_config.get("checkin_enabled", True):
                interact_items.append("每日打卡")
                interact_items.append("打卡排行")
        if modules.get("report_module", True):
            report_config = self.config.get("report_config", {})
            if report_config.get("report_enabled", True):
                interact_items.append("举报")
        if modules.get("func_intro_module", True):
            interact_items.append("功能介绍")
        if interact_items:
            categories.append(("互动功能", interact_items))

        sleep_items = []
        sleep_config = self.config.get("sleep_config", {})
        if sleep_config.get("enabled", True):
            sleep_items.append("作息状态")
            sleep_items.append("作息统计")
            sleep_items.append("晚安")
            sleep_items.append("早安")
        if sleep_items:
            categories.append(("睡眠作息", sleep_items))

        if self._is_admin_user(event) and modules.get("admin_module", True):
            admin_items = ["添加管理员", "删除管理员", "管理员列表"]
            if modules.get("report_module", True):
                report_config = self.config.get("report_config", {})
                if report_config.get("report_enabled", True):
                    admin_items.append("举报列表")
            sensitive_config = self.config.get("sensitive_config", {})
            if sensitive_config.get("enabled", False):
                admin_items.append("敏感词列表")
                admin_items.append("敏感词状态")
                admin_items.append("敏感词添加")
                admin_items.append("敏感词删除")
            categories.append(("管理功能", admin_items))

        return categories

    def _build_menu(self, event: AstrMessageEvent) -> MessageEventResult:
        is_admin = self._is_admin_user(event)
        cache_key = ("main", is_admin)
        cached = self._menu_cache.get(cache_key)
        if cached is not None:
            text, ts = cached
            if time.time() - ts < self._menu_cache_ttl:
                return event.plain_result(text)

        menu_config = self.config.get("menu_config", {})
        menu_title = menu_config.get("menu_title", "群管理专属菜单")
        menu_hint = menu_config.get("menu_hint", "请回复分类名称查看详情")
        menu_footer = menu_config.get("menu_footer", "发送菜单可重新调出本菜单")
        categories = self._get_categories(event)

        pad_char = "　"
        col_width = 8
        gap_spaces = "　　"

        cat_names = [cat[0] for cat in categories]
        content_lines = []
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

        title_pad = max(0, (max_width - title_w) // 2)
        title_line = pad_char * title_pad + menu_title

        hint_w = _display_width(menu_hint)
        hint_pad = max(0, (max_width - hint_w) // 2)
        hint_line = pad_char * hint_pad + menu_hint

        footer_w = _display_width(menu_footer)
        footer_pad = max(0, (max_width - footer_w) // 2)
        footer_line = pad_char * footer_pad + menu_footer

        lines = [title_line, divider]
        lines.extend(content_lines)
        lines.extend([divider, hint_line, footer_line])

        menu_text = "\n".join(lines)
        self._menu_cache[cache_key] = (menu_text, time.time())
        return event.plain_result(menu_text)

    def _build_category_menu(self, event: AstrMessageEvent, category: str) -> MessageEventResult:
        is_admin = self._is_admin_user(event)
        cache_key = ("cat", category, is_admin)
        cached = self._menu_cache.get(cache_key)
        if cached is not None:
            text, ts = cached
            if time.time() - ts < self._menu_cache_ttl:
                return event.plain_result(text)

        categories = self._get_categories(event)
        cat_items = []
        cat_name = ""
        for name, items in categories:
            if (category == "base" and name == "基础功能") or \
               (category == "interact" and name == "互动功能") or \
               (category == "admin" and name == "管理功能") or \
               (category == "sleep" and name == "睡眠作息"):
                cat_items = items
                cat_name = name
                break

        if not cat_items:
            return event.plain_result("该分类暂无可用功能")

        menu_config = self.config.get("menu_config", {})
        menu_footer = menu_config.get("menu_footer", "发送菜单可重新调出主菜单")
        pad_char = "　"
        col_width = 8
        gap_spaces = "　　"

        title_line = f"【{cat_name}】"
        hint_line = "回复对应关键词使用功能"

        content_lines = []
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

        footer_w = _display_width(menu_footer)
        footer_pad = max(0, (max_width - footer_w) // 2)
        footer_line = pad_char * footer_pad + menu_footer

        lines = [title_line, divider]
        lines.extend(content_lines)
        lines.extend([divider, hint_line, footer_line])

        menu_text = "\n".join(lines)
        self._menu_cache[cache_key] = (menu_text, time.time())
        return event.plain_result(menu_text)

    def _build_settings_help(self) -> str:
        lines = [
            "【配置修改帮助】",
            "",
            "查看配置：",
            "  设置          查看主要配置摘要",
            "  设置 举报      查看举报相关配置",
            "  设置 打卡      查看打卡相关配置",
            "  设置 通知      查看通知相关配置",
            "  设置 菜单      查看菜单相关配置",
            "  设置 统计      查看统计相关配置",
            "  设置 欢迎      查看欢迎相关配置",
            "",
            "修改配置：",
            "  设置 举报开关 开/关",
            "  设置 打卡开关 开/关",
            "  设置 统计开关 开/关",
            "  设置 欢迎开关 开/关",
            "  设置 打卡金币 数字",
            "  设置 连续奖励 数字",
            "  设置 排行数量 数字",
            "  设置 默认禁言 数字(分钟)",
            "  设置 默认警告 开/关",
            "  设置 举报冷却 数字(秒)",
            "  设置 每日举报上限 数字",
            "  设置 通知方式 私信/邮箱/两者",
            "  设置 通知管理员 开/关",
            "  设置 通知举报人 开/关",
            "  设置 日活时段 数字(小时)",
            "",
            "示例：",
            "  设置 举报开关 关",
            "  设置 打卡金币 20",
            "  设置 默认禁言 60",
            "  设置 通知方式 两者",
        ]
        return "\n".join(lines)

    def _build_config_summary(self) -> str:
        modules = self.config.get("menu_modules", {})
        report_config = self.config.get("report_config", {})
        checkin_config = self.config.get("checkin_config", {})
        stat_config = self.config.get("stat_config", {})

        lines = [
            "【配置摘要】",
            "",
            "【模块开关】",
            f"  举报模块：{'开启' if modules.get('report_module', True) else '关闭'}",
            f"  打卡模块：{'开启' if modules.get('checkin_module', True) else '关闭'}",
            f"  统计模块：{'开启' if modules.get('stat_module', True) else '关闭'}",
            f"  欢迎模块：{'开启' if modules.get('welcome_module', True) else '关闭'}",
            f"  个人信息：{'开启' if modules.get('personal_info_module', True) else '关闭'}",
            f"  功能介绍：{'开启' if modules.get('func_intro_module', True) else '关闭'}",
            f"  管理功能：{'开启' if modules.get('admin_module', True) else '关闭'}",
            "",
            "【举报设置】",
            f"  举报功能：{'开启' if report_config.get('report_enabled', True) else '关闭'}",
            f"  默认禁言：{report_config.get('default_mute_minutes', 30)} 分钟",
            f"  默认警告：{'开启' if report_config.get('default_warn', True) else '关闭'}",
            f"  通知方式：{_notify_method_text(report_config.get('notify_method', 'private'))}",
            "",
            "【打卡设置】",
            f"  打卡功能：{'开启' if checkin_config.get('checkin_enabled', True) else '关闭'}",
            f"  基础金币：{checkin_config.get('checkin_coins_reward', 10)}",
            f"  连续奖励：{checkin_config.get('checkin_streak_bonus', 5)}",
            f"  排行数量：{checkin_config.get('checkin_rank_limit', 10)}",
            "",
            "【统计设置】",
            f"  统计功能：{'开启' if stat_config.get('stat_enabled', True) else '关闭'}",
            f"  日活时段：{stat_config.get('daily_active_hours', 24)} 小时",
            "",
            "发送「设置帮助」查看完整命令列表",
        ]
        return "\n".join(lines)

    def _build_report_config(self) -> str:
        report_config = self.config.get("report_config", {})
        lines = [
            "【举报配置】",
            "",
            f"  举报功能：{'开启' if report_config.get('report_enabled', True) else '关闭'}",
            f"  举报冷却：{report_config.get('report_cooldown_seconds', 60)} 秒",
            f"  每日上限：{report_config.get('max_reports_per_day', 5)} 次",
            f"  默认禁言：{report_config.get('default_mute_minutes', 30)} 分钟",
            f"  默认警告：{'开启' if report_config.get('default_warn', True) else '关闭'}",
            f"  通知管理员：{'开启' if report_config.get('notify_admins_on_report', True) else '关闭'}",
            f"  通知举报人：{'开启' if report_config.get('notify_reporter_on_handle', True) else '关闭'}",
            f"  通知方式：{_notify_method_text(report_config.get('notify_method', 'private'))}",
            "",
            "修改示例：",
            "  设置 举报开关 开",
            "  设置 默认禁言 30",
            "  设置 举报冷却 60",
            "  设置 通知方式 私信",
        ]
        return "\n".join(lines)

    def _build_checkin_config(self) -> str:
        checkin_config = self.config.get("checkin_config", {})
        lines = [
            "【打卡配置】",
            "",
            f"  打卡功能：{'开启' if checkin_config.get('checkin_enabled', True) else '关闭'}",
            f"  基础金币：{checkin_config.get('checkin_coins_reward', 10)}",
            f"  连续奖励：{checkin_config.get('checkin_streak_bonus', 5)}",
            f"  排行数量：{checkin_config.get('checkin_rank_limit', 10)}",
            "",
            "修改示例：",
            "  设置 打卡开关 开",
            "  设置 打卡金币 10",
            "  设置 连续奖励 5",
            "  设置 排行数量 10",
        ]
        return "\n".join(lines)

    def _build_notify_config(self) -> str:
        report_config = self.config.get("report_config", {})
        email_config = self.config.get("email_config", {})
        lines = [
            "【通知配置】",
            "",
            f"  通知管理员：{'开启' if report_config.get('notify_admins_on_report', True) else '关闭'}",
            f"  通知举报人：{'开启' if report_config.get('notify_reporter_on_handle', True) else '关闭'}",
            f"  通知方式：{_notify_method_text(report_config.get('notify_method', 'private'))}",
            "",
            "【邮箱配置】",
            f"  SMTP服务器：{email_config.get('smtp_host', '未设置') or '未设置'}",
            f"  SMTP端口：{email_config.get('smtp_port', 465)}",
            f"  SMTP用户名：{email_config.get('smtp_user', '未设置') or '未设置'}",
            f"  SMTP密码：{'***' if email_config.get('smtp_password', '') else '未设置'}",
            f"  SSL加密：{'开启' if email_config.get('smtp_ssl', True) else '关闭'}",
            f"  管理员邮箱：{len(email_config.get('admin_emails', []))} 个",
            f"  发件人名称：{email_config.get('sender_name', '群管理插件')}",
            "",
            "修改示例：",
            "  设置 通知方式 私信",
            "  设置 通知管理员 开",
            "  设置 通知举报人 开",
        ]
        return "\n".join(lines)

    def _build_menu_config(self) -> str:
        menu_config = self.config.get("menu_config", {})
        lines = [
            "【菜单配置】",
            "",
            f"  触发词：{menu_config.get('menu_trigger', '菜单')}",
            f"  菜单标题：{menu_config.get('menu_title', '群管理专属菜单')}",
            f"  底部提示：{menu_config.get('menu_footer', '发送菜单可重新调出本菜单')}",
            f"  功能提示：{menu_config.get('menu_hint', '请回复对应关键词查看详情')}",
            f"  分类显示：{'开启' if menu_config.get('show_category', True) else '关闭'}",
        ]
        return "\n".join(lines)

    def _build_stat_config(self) -> str:
        stat_config = self.config.get("stat_config", {})
        lines = [
            "【统计配置】",
            "",
            f"  统计功能：{'开启' if stat_config.get('stat_enabled', True) else '关闭'}",
            f"  日活时段：{stat_config.get('daily_active_hours', 24)} 小时",
            f"  数据保留：{stat_config.get('record_retention_days', 30)} 天",
            "",
            "修改示例：",
            "  设置 统计开关 开",
            "  设置 日活时段 24",
        ]
        return "\n".join(lines)

    def _build_welcome_config(self) -> str:
        welcome_config = self.config.get("welcome_config", {})
        modules = self.config.get("menu_modules", {})
        lines = [
            "【欢迎配置】",
            "",
            f"  欢迎模块：{'开启' if modules.get('welcome_module', True) else '关闭'}",
            f"  群内欢迎：{'开启' if welcome_config.get('welcome_group', True) else '关闭'}",
            f"  私聊欢迎：{'开启' if welcome_config.get('welcome_private', False) else '关闭'}",
            f"  欢迎消息：{welcome_config.get('welcome_message', '')[:50]}...",
        ]
        return "\n".join(lines)

    def _handle_config_command(self, arg_str: str) -> str:
        arg_str = arg_str.strip()
        if not arg_str:
            return self._build_config_summary()

        args = arg_str.split(maxsplit=1)
        keyword = args[0]
        value_str = args[1] if len(args) > 1 else ""

        category_keywords = {
            "举报": "report",
            "打卡": "checkin",
            "通知": "notify",
            "菜单": "menu",
            "统计": "stat",
            "欢迎": "welcome",
        }

        if keyword in category_keywords and not value_str:
            category = category_keywords[keyword]
            if category == "report":
                return self._build_report_config()
            elif category == "checkin":
                return self._build_checkin_config()
            elif category == "notify":
                return self._build_notify_config()
            elif category == "menu":
                return self._build_menu_config()
            elif category == "stat":
                return self._build_stat_config()
            elif category == "welcome":
                return self._build_welcome_config()

        return self._update_config_by_keyword("all", keyword, value_str)

    def _update_config_by_keyword(self, category: str, key: str, value_str: str) -> str:
        key = key.strip()
        value_str = value_str.strip()

        if not value_str:
            return "请提供要设置的值"

        config_keys = {
            "举报开关": ("report_config", "report_enabled", "bool"),
            "打卡开关": ("checkin_config", "checkin_enabled", "bool"),
            "统计开关": ("stat_config", "stat_enabled", "bool"),
            "欢迎开关": ("menu_modules", "welcome_module", "bool"),
            "打卡金币": ("checkin_config", "checkin_coins_reward", "int"),
            "连续奖励": ("checkin_config", "checkin_streak_bonus", "int"),
            "排行数量": ("checkin_config", "checkin_rank_limit", "int"),
            "默认禁言": ("report_config", "default_mute_minutes", "int"),
            "默认警告": ("report_config", "default_warn", "bool"),
            "举报冷却": ("report_config", "report_cooldown_seconds", "int"),
            "每日举报上限": ("report_config", "max_reports_per_day", "int"),
            "通知方式": ("report_config", "notify_method", "notify_method"),
            "通知管理员": ("report_config", "notify_admins_on_report", "bool"),
            "通知举报人": ("report_config", "notify_reporter_on_handle", "bool"),
            "日活时段": ("stat_config", "daily_active_hours", "int"),
        }

        if key not in config_keys:
            return f"未知配置项：{key}\n发送「设置帮助」查看可用配置"

        section, config_key, value_type = config_keys[key]

        try:
            parsed_value = _parse_config_value(value_str, value_type)
        except ValueError as e:
            return str(e)

        current_section = self.config.get(section, {})
        current_section[config_key] = parsed_value
        self.config.set(section, current_section)

        return f"已设置 {key} = {value_str}"

    def _build_stat_info(self, event: AstrMessageEvent, group_id: str) -> MessageEventResult:
        group_stat = self.plugin.stat_module._get_group_stat(group_id)
        stat_config = self.config.get("stat_config", {})
        daily_hours = stat_config.get("daily_active_hours", 24)

        total_users = len(group_stat["active_users"])
        daily_active = self.plugin.stat_module._get_daily_active_count(group_id, daily_hours)
        today_join = self.plugin.stat_module._get_today_join_count(group_id)
        yesterday_join = self.plugin.stat_module._get_yesterday_join_count(group_id)
        today_msgs = self.plugin.stat_module._get_today_message_count(group_id)
        total_join = group_stat.get("join_count", 0)

        lines = [
            "群数据统计",
            "",
            f"累计活跃成员：{total_users} 人",
            f"日活用户（近{daily_hours}小时）：{daily_active} 人",
            f"今日入群：{today_join} 人",
            f"昨日入群：{yesterday_join} 人",
            f"今日消息数：{today_msgs} 条",
            f"累计入群统计：{total_join} 人",
            "",
            "更多详细数据请查看插件 WebUI 页面",
        ]

        return event.plain_result("\n".join(lines))

    def _build_admin_menu(self, event: AstrMessageEvent, group_id: str) -> MessageEventResult:
        admin_count = len(self._get_group_admins(group_id))
        access_config = self.config.get("access_config", {})
        global_admin_count = len(access_config.get("admin_whitelist", []))

        lines = [
            "管理功能",
            "",
            "可用命令：",
            "  添加管理员 @用户    添加群管理员",
            "  删除管理员 用户ID  移除群管理员",
            "  管理员列表          查看本群管理员",
            "",
            f"本群管理员：{admin_count} 人",
            f"全局管理员：{global_admin_count} 人",
            "",
            "提示：平台管理员和全局管理员拥有最高权限",
        ]
        return event.plain_result("\n".join(lines))

    def _build_admin_list(self, event: AstrMessageEvent, group_id: str) -> MessageEventResult:
        admins = self._get_group_admins(group_id)
        admin_names = self.plugin.admin_data.get("groups", {}).get(group_id, {}).get("admin_names", {})
        access_config = self.config.get("access_config", {})
        global_admins = access_config.get("admin_whitelist", [])

        lines = ["管理员列表", ""]

        if global_admins:
            lines.append("全局管理员：")
            for uid in global_admins:
                lines.append(f"  {uid}")
            lines.append("")

        lines.append(f"群管理员（共 {len(admins)} 人）：")
        if not admins:
            lines.append("  暂无群管理员")
        else:
            for idx, uid in enumerate(admins, 1):
                name = admin_names.get(uid, "")
                if name:
                    lines.append(f"  {idx}. {name}({uid})")
                else:
                    lines.append(f"  {idx}. {uid}")

        return event.plain_result("\n".join(lines))
