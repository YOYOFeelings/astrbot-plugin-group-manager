import json
import os
import time
from pathlib import Path

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from .base import BaseModule, PLUGIN_NAME, DATA_DIR


class SensitiveModule(BaseModule):
    """敏感词检测模块"""

    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self.sensitive_data = self._load_sensitive_data()
        self._save_dirty = False
        self._last_save_time = time.time()
        self._save_interval = 30

    def _get_sensitive_file(self):
        """获取敏感词数据文件路径"""
        return os.path.join(DATA_DIR, "sensitive.json")

    def _load_sensitive_data(self):
        """加载敏感词数据"""
        sensitive_file = self._get_sensitive_file()
        if os.path.exists(sensitive_file):
            try:
                with open(sensitive_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "group_words" not in data:
                        data["group_words"] = {}
                    if "violations" not in data:
                        data["violations"] = {}
                    if "group_overrides" not in data:
                        data["group_overrides"] = {}
                    if "whitelist_groups" not in data:
                        data["whitelist_groups"] = []
                    if "whitelist_users" not in data:
                        data["whitelist_users"] = []
                    if "blacklist_groups" not in data:
                        data["blacklist_groups"] = []
                    if "blacklist_users" not in data:
                        data["blacklist_users"] = []
                    return data
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 加载敏感词数据失败: {e}")
        return {
            "group_words": {},
            "violations": {},
            "group_overrides": {},
            "whitelist_groups": [],
            "whitelist_users": [],
            "blacklist_groups": [],
            "blacklist_users": [],
        }

    def _save_sensitive_data(self, force: bool = False):
        """保存敏感词数据（带节流）"""
        now = time.time()
        if not force:
            if now - self._last_save_time < self._save_interval:
                self._save_dirty = True
                return
        sensitive_file = self._get_sensitive_file()
        try:
            with open(sensitive_file, "w", encoding="utf-8") as f:
                json.dump(self.sensitive_data, f, ensure_ascii=False, indent=2)
            self._save_dirty = False
            self._last_save_time = now
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 保存敏感词数据失败: {e}")

    def _maybe_flush_sensitive_data(self):
        """检查是否需要刷盘"""
        if self._save_dirty and time.time() - self._last_save_time >= self._save_interval:
            self._save_sensitive_data(force=True)

    def _get_config(self, group_id: str = ""):
        """获取群配置（分群覆盖 + 全局默认）"""
        sensitive_config = self.config.get("sensitive_config", {}) or {}
        base_config = {
            "enabled": sensitive_config.get("enabled", False),
            "enable_recall": sensitive_config.get("enable_recall", True),
            "enable_warn": sensitive_config.get("enable_warn", True),
            "enable_notify": sensitive_config.get("enable_notify", False),
            "enable_mute": sensitive_config.get("enable_mute", False),
            "warn_template": sensitive_config.get("warn_template", "您发送的消息包含敏感词，请遵守群规。"),
            "notify_template": sensitive_config.get("notify_template", "群 {group_id} 检测到敏感词，用户 {user_id}，敏感词：{word}"),
            "mute_seconds_1st": sensitive_config.get("mute_seconds_1st", 60),
            "mute_seconds_2nd": sensitive_config.get("mute_seconds_2nd", 300),
            "mute_seconds_3rd": sensitive_config.get("mute_seconds_3rd", 3600),
            "violation_reset_hour": sensitive_config.get("violation_reset_hour", 24),
            "whitelist_enabled": sensitive_config.get("whitelist_enabled", False),
            "blacklist_enabled": sensitive_config.get("blacklist_enabled", False),
        }

        if group_id and group_id in self.sensitive_data.get("group_overrides", {}):
            override = self.sensitive_data["group_overrides"][group_id]
            for key in base_config:
                if key in override:
                    base_config[key] = override[key]

        return base_config

    def _get_word_list(self, group_id: str = ""):
        """获取有效词库（全局 + 分群）"""
        sensitive_config = self.config.get("sensitive_config", {}) or {}
        global_words = sensitive_config.get("word_list", []) or []
        words = list(global_words)

        if group_id and group_id in self.sensitive_data.get("group_words", {}):
            group_words = self.sensitive_data["group_words"][group_id]
            for w in group_words:
                if w not in words:
                    words.append(w)

        return words

    def _check_sensitive(self, text: str, group_id: str = ""):
        """检测消息中是否包含敏感词，返回匹配到的词列表"""
        if not text:
            return []
        words = self._get_word_list(group_id)
        if not words:
            return []
        matched = []
        for word in words:
            if word and word in text:
                matched.append(word)
        return matched

    def _is_whitelisted(self, group_id: str, user_id: str):
        """检查是否在白名单中"""
        config = self._get_config(group_id)
        if not config.get("whitelist_enabled", False):
            return False
        if group_id in self.sensitive_data.get("whitelist_groups", []):
            return True
        if user_id in self.sensitive_data.get("whitelist_users", []):
            return True
        return False

    def _is_blacklisted(self, group_id: str, user_id: str):
        """检查是否在黑名单中"""
        config = self._get_config(group_id)
        if not config.get("blacklist_enabled", False):
            return False
        if group_id in self.sensitive_data.get("blacklist_groups", []):
            return True
        if user_id in self.sensitive_data.get("blacklist_users", []):
            return True
        return False

    def get_user_mute_count(self, group_id: str, user_id: str) -> int:
        """获取用户违规/禁言总次数（供个人信息页面调用）"""
        group_violations = self.sensitive_data.get("violations", {}).get(group_id, {})
        user_data = group_violations.get(user_id, {})
        return user_data.get("total_count", 0) or user_data.get("count", 0)

    def _get_violation_count(self, group_id: str, user_id: str):
        """获取用户违规次数（自动过期重置）"""
        config = self._get_config(group_id)
        reset_hours = config.get("violation_reset_hour", 24)
        now = time.time()

        group_violations = self.sensitive_data.setdefault("violations", {}).setdefault(group_id, {})
        user_data = group_violations.get(user_id, {"count": 0, "last_time": 0})

        if reset_hours > 0:
            reset_seconds = reset_hours * 3600
            if now - user_data.get("last_time", 0) > reset_seconds:
                user_data["count"] = 0

        return user_data.get("count", 0)

    def _increment_violation(self, group_id: str, user_id: str):
        """增加违规次数"""
        group_violations = self.sensitive_data.setdefault("violations", {}).setdefault(group_id, {})
        user_data = group_violations.setdefault(user_id, {"count": 0, "last_time": 0})
        user_data["count"] = user_data.get("count", 0) + 1
        user_data["last_time"] = time.time()
        self._save_sensitive_data()
        return user_data["count"]

    def _get_mute_seconds(self, group_id: str, violation_count: int):
        """根据违规次数获取禁言时长"""
        config = self._get_config(group_id)
        if violation_count <= 1:
            return config.get("mute_seconds_1st", 60)
        elif violation_count == 2:
            return config.get("mute_seconds_2nd", 300)
        else:
            return config.get("mute_seconds_3rd", 3600)

    def _parse_group_id_from_umo(self, umo_str: str) -> str:
        """从 unified_msg_origin 解析出 group_id"""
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
        """获取 aiocqhttp 客户端"""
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

    async def _recall_message(self, umo_str: str, message_id: int) -> bool:
        """撤回消息"""
        try:
            client = self._get_aiocqhttp_client()
            if not client:
                logger.warning(f"[{PLUGIN_NAME}] 撤回失败：未找到 aiocqhttp 客户端")
                return False
            await client.call_action("delete_msg", message_id=int(message_id))
            logger.info(f"[{PLUGIN_NAME}] 已撤回消息 {message_id}")
            return True
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 撤回消息失败: {e}")
            return False

    async def _mute_user(self, umo_str: str, user_id: str, seconds: int) -> bool:
        """禁言用户"""
        try:
            group_id = self._parse_group_id_from_umo(umo_str)
            if not group_id:
                return False
            client = self._get_aiocqhttp_client()
            if not client:
                return False
            await client.call_action(
                "set_group_ban",
                group_id=int(group_id),
                user_id=int(user_id),
                duration=max(0, int(seconds)),
            )
            logger.info(f"[{PLUGIN_NAME}] 已禁言用户 {user_id} {seconds} 秒（群 {group_id}）")
            return True
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 禁言用户失败: {e}")
            return False

    async def _send_warn(self, user_id: str, group_id: str, matched_words: list):
        """发送警告消息"""
        config = self._get_config(group_id)
        template = config.get("warn_template", "您发送的消息包含敏感词，请遵守群规。")
        word_str = "、".join(matched_words)
        msg = template.replace("{word}", word_str).replace("{words}", word_str)

        try:
            await self._send_private_message(str(user_id), msg)
            return True
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 发送敏感词警告私信失败: {e}")
            return False

    async def _notify_admins(self, group_id: str, user_id: str, matched_words: list, message_text: str):
        """通知管理员"""
        config = self._get_config(group_id)
        template = config.get("notify_template", "群 {group_id} 检测到敏感词，用户 {user_id}，敏感词：{word}")
        word_str = "、".join(matched_words)
        msg = template.replace("{group_id}", group_id).replace("{user_id}", user_id).replace("{word}", word_str).replace("{words}", word_str)
        msg += f"\n消息内容：{message_text[:100]}"

        try:
            await self._broadcast_to_admins(msg)
            return True
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 通知管理员失败: {e}")
            return False

    async def handle_group_message(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str, message_str: str):
        """处理群消息，检测敏感词"""
        config = self._get_config(group_id)

        if not config.get("enabled", False):
            return False

        if self._is_admin_user(event):
            return False

        if self._is_whitelisted(group_id, user_id):
            return False

        if self._is_blacklisted(group_id, user_id):
            violation_count = self._increment_violation(group_id, user_id)
            if config.get("enable_mute", False):
                mute_seconds = self._get_mute_seconds(group_id, violation_count)
                if mute_seconds > 0 and event.unified_msg_origin:
                    await self._mute_user(event.unified_msg_origin, user_id, mute_seconds)
            return True

        matched = self._check_sensitive(message_str, group_id)
        if not matched:
            return False

        violation_count = self._increment_violation(group_id, user_id)
        self._log_event(
            "INFO",
            f"敏感词命中 group={group_id} user={user_id} 词={','.join(matched)} 累计={violation_count}次",
            "sensitive",
            "sensitive",
        )

        raw_msg = getattr(event, 'raw_message', None)
        message_id = None
        if isinstance(raw_msg, dict):
            message_id = raw_msg.get("message_id")

        if config.get("enable_recall", False) and message_id and event.unified_msg_origin:
            await self._recall_message(event.unified_msg_origin, message_id)

        if config.get("enable_warn", False):
            await self._send_warn(user_id, group_id, matched)

        if config.get("enable_notify", False):
            await self._notify_admins(group_id, user_id, matched, message_str)

        if config.get("enable_mute", False):
            mute_seconds = self._get_mute_seconds(group_id, violation_count)
            if mute_seconds > 0 and event.unified_msg_origin:
                await self._mute_user(event.unified_msg_origin, user_id, mute_seconds)

        return True

    def add_word(self, word: str, group_id: str = "") -> bool:
        """添加敏感词"""
        word = word.strip()
        if not word:
            return False
        if not group_id:
            sensitive_config = self.config.get("sensitive_config", {}) or {}
            word_list = sensitive_config.get("word_list", []) or []
            if word in word_list:
                return False
            word_list.append(word)
            sensitive_config["word_list"] = word_list
            try:
                self.config.set("sensitive_config", sensitive_config)
                self.config.save_config()
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 保存全局敏感词配置失败: {e}")
                return False
            return True
        else:
            group_words = self.sensitive_data.setdefault("group_words", {}).setdefault(group_id, [])
            if word in group_words:
                return False
            group_words.append(word)
            self._save_sensitive_data()
            return True

    def remove_word(self, word: str, group_id: str = "") -> bool:
        """删除敏感词"""
        word = word.strip()
        if not word:
            return False
        if not group_id:
            sensitive_config = self.config.get("sensitive_config", {}) or {}
            word_list = sensitive_config.get("word_list", []) or []
            if word not in word_list:
                return False
            word_list.remove(word)
            sensitive_config["word_list"] = word_list
            try:
                self.config.set("sensitive_config", sensitive_config)
                self.config.save_config()
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 保存全局敏感词配置失败: {e}")
                return False
            return True
        else:
            group_words = self.sensitive_data.get("group_words", {}).get(group_id, [])
            if word not in group_words:
                return False
            group_words.remove(word)
            self._save_sensitive_data()
            return True

    def list_words(self, group_id: str = "") -> dict:
        """列出敏感词"""
        sensitive_config = self.config.get("sensitive_config", {}) or {}
        global_words = sensitive_config.get("word_list", []) or []
        result = {"global": list(global_words), "group": []}
        if group_id:
            result["group"] = list(self.sensitive_data.get("group_words", {}).get(group_id, []))
        return result

    def get_status(self, group_id: str = "") -> dict:
        """获取状态信息"""
        config = self._get_config(group_id)
        words = self._get_word_list(group_id)
        return {
            "enabled": config.get("enabled", False),
            "word_count": len(words),
            "global_word_count": len(self.config.get("sensitive_config", {}).get("word_list", []) or []),
            "group_word_count": len(self.sensitive_data.get("group_words", {}).get(group_id, [])) if group_id else 0,
            "enable_recall": config.get("enable_recall", False),
            "enable_warn": config.get("enable_warn", False),
            "enable_notify": config.get("enable_notify", False),
            "enable_mute": config.get("enable_mute", False),
        }

    def set_group_config(self, group_id: str, config_updates: dict) -> bool:
        """设置分群配置覆盖"""
        if not group_id:
            return False
        overrides = self.sensitive_data.setdefault("group_overrides", {})
        if group_id not in overrides:
            overrides[group_id] = {}
        for key, value in config_updates.items():
            overrides[group_id][key] = value
        self._save_sensitive_data()
        return True

    def add_whitelist(self, target_type: str, target_id: str) -> bool:
        """添加白名单"""
        key = f"whitelist_{target_type}s"
        if key not in self.sensitive_data:
            self.sensitive_data[key] = []
        if target_id in self.sensitive_data[key]:
            return False
        self.sensitive_data[key].append(target_id)
        self._save_sensitive_data()
        return True

    def remove_whitelist(self, target_type: str, target_id: str) -> bool:
        """移除白名单"""
        key = f"whitelist_{target_type}s"
        if key not in self.sensitive_data:
            return False
        if target_id not in self.sensitive_data[key]:
            return False
        self.sensitive_data[key].remove(target_id)
        self._save_sensitive_data()
        return True

    def add_blacklist(self, target_type: str, target_id: str) -> bool:
        """添加黑名单"""
        key = f"blacklist_{target_type}s"
        if key not in self.sensitive_data:
            self.sensitive_data[key] = []
        if target_id in self.sensitive_data[key]:
            return False
        self.sensitive_data[key].append(target_id)
        self._save_sensitive_data()
        return True

    def remove_blacklist(self, target_type: str, target_id: str) -> bool:
        """移除黑名单"""
        key = f"blacklist_{target_type}s"
        if key not in self.sensitive_data:
            return False
        if target_id not in self.sensitive_data[key]:
            return False
        self.sensitive_data[key].remove(target_id)
        self._save_sensitive_data()
        return True

    def get_violation_stats(self, group_id: str = "") -> dict:
        """获取违规统计"""
        violations = self.sensitive_data.get("violations", {})
        if group_id:
            group_data = violations.get(group_id, {})
            total_users = len(group_data)
            total_violations = sum(v.get("count", 0) for v in group_data.values())
            return {
                "group_id": group_id,
                "total_users": total_users,
                "total_violations": total_violations,
                "users": sorted(
                    [{"user_id": uid, "count": v.get("count", 0), "last_time": v.get("last_time", 0)} for uid, v in group_data.items()],
                    key=lambda x: x["count"],
                    reverse=True,
                )[:50],
            }
        else:
            all_groups = {}
            total_violations = 0
            total_users = 0
            for gid, gdata in violations.items():
                g_users = len(gdata)
                g_violations = sum(v.get("count", 0) for v in gdata.values())
                all_groups[gid] = {"users": g_users, "violations": g_violations}
                total_users += g_users
                total_violations += g_violations
            return {
                "total_groups": len(all_groups),
                "total_users": total_users,
                "total_violations": total_violations,
                "groups": all_groups,
            }

    async def handle_admin_command(self, event: AstrMessageEvent, group_id: str, user_id: str, message_str: str) -> bool:
        """处理管理员命令"""
        if not self._is_admin_user(event):
            return False

        msg = message_str.strip()

        if msg == "敏感词 状态" or msg == "敏感词状态":
            status = self.get_status(group_id)
            lines = [
                "【敏感词检测状态】",
                f"总开关：{'开启' if status['enabled'] else '关闭'}",
                f"全局词库：{status['global_word_count']} 个",
                f"分群词库：{status['group_word_count']} 个",
                f"撤回：{'开启' if status['enable_recall'] else '关闭'}",
                f"警告：{'开启' if status['enable_warn'] else '关闭'}",
                f"通知管理员：{'开启' if status['enable_notify'] else '关闭'}",
                f"禁言：{'开启' if status['enable_mute'] else '关闭'}",
            ]
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        if msg == "敏感词 列表" or msg == "敏感词列表":
            words = self.list_words(group_id)
            lines = ["【全局敏感词】"]
            if words["global"]:
                lines.extend([f"  {i+1}. {w}" for i, w in enumerate(words["global"])])
            else:
                lines.append("  （空）")
            lines.append("")
            lines.append("【本分群敏感词】")
            if words["group"]:
                lines.extend([f"  {i+1}. {w}" for i, w in enumerate(words["group"])])
            else:
                lines.append("  （空）")
            await event.send(MessageChain().message("\n".join(lines)))
            return True

        if msg.startswith("敏感词 添加 ") or msg.startswith("敏感词添加 "):
            word = msg.replace("敏感词 添加 ", "", 1).replace("敏感词添加 ", "", 1).strip()
            if not word:
                await event.send(MessageChain().message("用法：敏感词 添加 关键词"))
                return True
            ok = self.add_word(word, group_id)
            await event.send(MessageChain().message(f"{'添加成功' if ok else '添加失败（可能已存在）'}：{word}"))
            return True

        if msg.startswith("敏感词 删除 ") or msg.startswith("敏感词删除 "):
            word = msg.replace("敏感词 删除 ", "", 1).replace("敏感词删除 ", "", 1).strip()
            if not word:
                await event.send(MessageChain().message("用法：敏感词 删除 关键词"))
                return True
            ok = self.remove_word(word, group_id)
            await event.send(MessageChain().message(f"{'删除成功' if ok else '删除失败（不存在）'}：{word}"))
            return True

        if msg.startswith("敏感词 设置 ") or msg.startswith("敏感词设置 "):
            rest = msg.replace("敏感词 设置 ", "", 1).replace("敏感词设置 ", "", 1).strip()
            parts = rest.split(" ", 1)
            if len(parts) < 2:
                await event.send(MessageChain().message("用法：敏感词 设置 选项 值\n选项：enabled/enable_recall/enable_warn/enable_notify/enable_mute"))
                return True
            key = parts[0].strip()
            value_str = parts[1].strip()
            valid_keys = ["enabled", "enable_recall", "enable_warn", "enable_notify", "enable_mute"]
            if key not in valid_keys:
                await event.send(MessageChain().message(f"无效选项，可选：{', '.join(valid_keys)}"))
                return True
            value = value_str.lower() in ("true", "1", "开", "开启", "on")
            self.set_group_config(group_id, {key: value})
            await event.send(MessageChain().message(f"已设置 {key} = {value}"))
            return True

        if msg.startswith("敏感词 白名单 ") or msg.startswith("敏感词白名单 "):
            rest = msg.replace("敏感词 白名单 ", "", 1).replace("敏感词白名单 ", "", 1).strip()
            parts = rest.split(" ", 1)
            if len(parts) < 2:
                await event.send(MessageChain().message("用法：敏感词 白名单 添加/删除 用户 QQ号"))
                return True
            action = parts[0].strip()
            target = parts[1].strip()
            if action == "添加":
                ok = self.add_whitelist("user", target)
                await event.send(MessageChain().message(f"{'添加成功' if ok else '添加失败'}：白名单用户 {target}"))
            elif action == "删除":
                ok = self.remove_whitelist("user", target)
                await event.send(MessageChain().message(f"{'删除成功' if ok else '删除失败'}：白名单用户 {target}"))
            else:
                await event.send(MessageChain().message("用法：敏感词 白名单 添加/删除 用户 QQ号"))
            return True

        if msg.startswith("敏感词 黑名单 ") or msg.startswith("敏感词黑名单 "):
            rest = msg.replace("敏感词 黑名单 ", "", 1).replace("敏感词黑名单 ", "", 1).strip()
            parts = rest.split(" ", 1)
            if len(parts) < 2:
                await event.send(MessageChain().message("用法：敏感词 黑名单 添加/删除 用户 QQ号"))
                return True
            action = parts[0].strip()
            target = parts[1].strip()
            if action == "添加":
                ok = self.add_blacklist("user", target)
                await event.send(MessageChain().message(f"{'添加成功' if ok else '添加失败'}：黑名单用户 {target}"))
            elif action == "删除":
                ok = self.remove_blacklist("user", target)
                await event.send(MessageChain().message(f"{'删除成功' if ok else '删除失败'}：黑名单用户 {target}"))
            else:
                await event.send(MessageChain().message("用法：敏感词 黑名单 添加/删除 用户 QQ号"))
            return True

        return False
