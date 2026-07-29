import asyncio
import random
import re
import time
from datetime import datetime

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain, MessageEventResult

from .base import BaseModule, PLUGIN_NAME


class WelcomeModule(BaseModule):
    def __init__(self, plugin, context, config):
        super().__init__(plugin, context, config)
        self._pending = {}
        self._lock = asyncio.Lock()
        self._welcome_sent = {}
        self._welcome_sent_ttl = 60
        self._whitelist = self._load_whitelist()

    def _load_whitelist(self) -> list:
        welcome_config = self.config.get("welcome_config", {})
        raw = welcome_config.get("whitelist_groups", [])
        return [str(g) for g in raw]

    def _save_whitelist(self):
        welcome_config = self.config.get("welcome_config", {})
        welcome_config["whitelist_groups"] = list(self._whitelist)
        self.config.set("welcome_config", welcome_config)
        self.config.save_config()

    def add_whitelist_group(self, group_id: str):
        group_id = str(group_id)
        if group_id not in self._whitelist:
            self._whitelist.append(group_id)
            self._save_whitelist()
            logger.info(f"[{PLUGIN_NAME}] 群 {group_id} 已添加到入群验证白名单。")

    def remove_whitelist_group(self, group_id: str):
        group_id = str(group_id)
        if group_id in self._whitelist:
            self._whitelist.remove(group_id)
            self._save_whitelist()
            logger.info(f"[{PLUGIN_NAME}] 群 {group_id} 已从入群验证白名单移除。")

    def is_whitelisted(self, group_id: str) -> bool:
        return str(group_id) in self._whitelist

    def get_whitelist(self) -> list:
        return list(self._whitelist)

    async def terminate(self):
        async with self._lock:
            for key, info in self._pending.items():
                task = info.get("task")
                if task and not task.done():
                    task.cancel()
            self._pending.clear()
            self._welcome_sent.clear()

    def _clean_welcome_sent(self):
        now = time.time()
        keys_to_remove = []
        for key, ts in self._welcome_sent.items():
            if now - ts > self._welcome_sent_ttl:
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del self._welcome_sent[key]

    def _check_and_mark_welcome_sent(self, user_id: str, group_id: str) -> bool:
        key = f"{user_id}_{group_id}"
        now = time.time()
        self._clean_welcome_sent()
        if key in self._welcome_sent:
            return False
        self._welcome_sent[key] = now
        return True

    @staticmethod
    def _get_raw_message(event):
        raw = getattr(event, 'raw_message', None)
        if raw is None:
            msg_obj = getattr(event, 'message_obj', None)
            if msg_obj is not None:
                raw = getattr(msg_obj, 'raw_message', None)
        return raw

    @staticmethod
    def _make_pending_key(uid: str, gid: str) -> str:
        return f"{uid}_{gid}"

    def _get_template_vars(self, group_id: str = "", user_id: str = "", user_name: str = "", at_user: str = "", question: str = "", timeout: int = 0, countdown: int = 0) -> dict:
        now = datetime.now()
        vars = {
            "{username}": user_name or user_id or "",
            "{user_id}": user_id or "",
            "{userid}": user_id or "",
            "{group_id}": group_id or "",
            "{groupid}": group_id or "",
            "{group_name}": "",
            "{at_user}": at_user or "",
            "{at}": at_user or "",
            "{question}": question or "",
            "{timeout}": str(timeout // 60) if timeout else "",
            "{countdown}": str(countdown) if countdown else "",
            "{date}": now.strftime("%Y-%m-%d"),
            "{time}": now.strftime("%H:%M:%S"),
            "{datetime}": now.strftime("%Y-%m-%d %H:%M:%S"),
            "{year}": now.strftime("%Y"),
            "{month}": now.strftime("%m"),
            "{day}": now.strftime("%d"),
            "{hour}": now.strftime("%H"),
            "{minute}": now.strftime("%M"),
            "{weekday}": ["一", "二", "三", "四", "五", "六", "日"][now.weekday()],
        }
        return vars

    def _apply_template(self, template: str, vars: dict) -> str:
        if not template:
            return ""
        result = template
        for key, value in vars.items():
            if key in result:
                result = result.replace(key, str(value))
        return result

    def _is_group_verify_enabled(self, gid: str) -> bool:
        welcome_config = self.config.get("welcome_config", {})
        if not welcome_config.get("verify_enabled", False):
            return False
        enabled_groups = welcome_config.get("enabled_groups", [])
        if not enabled_groups:
            return True
        return str(gid) in [str(g) for g in enabled_groups]

    @staticmethod
    def _generate_math_problem():
        op_type = random.choice(["add", "sub"])
        if op_type == "add":
            num1 = random.randint(0, 100)
            num2 = random.randint(0, 100 - num1)
            answer = num1 + num2
            question = f"{num1} + {num2} = ?"
        else:
            num1 = random.randint(1, 100)
            num2 = random.randint(0, num1)
            answer = num1 - num2
            question = f"{num1} - {num2} = ?"
        return question, answer

    def _get_client(self, event: AstrMessageEvent):
        try:
            if hasattr(event, 'bot') and event.bot:
                return event.bot
        except Exception:
            pass
        try:
            platforms = self.context.get_platforms()
            if platforms:
                for p in platforms:
                    if hasattr(p, 'get_client'):
                        return p.get_client()
                    if hasattr(p, 'api'):
                        return p.api
        except Exception:
            pass
        return None

    async def _call_action(self, client, action: str, **kwargs):
        try:
            if hasattr(client, 'call_action'):
                return await client.call_action(action, **kwargs)
            if hasattr(client, 'api') and hasattr(client.api, 'call_action'):
                return await client.api.call_action(action, **kwargs)
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] call_action {action} 失败: {e}")
        return None

    async def handle_group_increase(self, event: AstrMessageEvent):
        raw = self._get_raw_message(event)
        if not raw:
            return False
        if not isinstance(raw, dict):
            try:
                raw = dict(raw)
            except Exception:
                return False
        if raw.get("notice_type") != "group_increase":
            return False

        group_id = str(raw.get("group_id", ""))
        user_id = str(raw.get("user_id", ""))

        try:
            self_id = str(event.get_self_id())
            if user_id == self_id:
                logger.info(f"[{PLUGIN_NAME}] 检测到机器人自身入群 {group_id}，忽略。")
                return True
        except Exception:
            pass

        if not group_id or not user_id:
            return False

        if not self.plugin._is_group_allowed(group_id):
            return False

        modules = self.config.get("menu_modules", {})
        if not modules.get("welcome_module", True):
            return False

        logger.info(f"[{PLUGIN_NAME}] 检测到用户 {user_id} 入群 {group_id}，开始处理。")

        user_name = user_id
        try:
            client = self._get_client(event)
            if client:
                info = await self._call_action(
                    client, "get_group_member_info",
                    group_id=int(group_id), user_id=int(user_id)
                )
                if info and isinstance(info, dict):
                    user_name = info.get("card", "") or info.get("nickname", user_id)
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 获取新成员昵称失败: {e}")

        try:
            self.plugin.stat_module._record_join(group_id, user_id, user_name)
        except Exception as e:
            logger.warning(f"[{PLUGIN_NAME}] 记录入群统计失败: {e}")

        if self.is_whitelisted(group_id):
            logger.info(f"[{PLUGIN_NAME}] 群 {group_id} 在验证白名单中，跳过验证流程，直接为用户 {user_id} 发送入群欢迎。")
            self._log_event("INFO", f"白名单跳过验证 group={group_id} user={user_id}", "welcome", "welcome")
            await self._send_welcome(event, group_id, user_id, user_name)
        elif self._is_group_verify_enabled(group_id):
            logger.info(f"[{PLUGIN_NAME}] 群 {group_id} 已开启验证，为用户 {user_id} 启动验证流程。")
            self._log_event("INFO", f"启动入群验证 group={group_id} user={user_id}", "welcome", "welcome")
            await self._start_verification(event, group_id, user_id, user_name, is_new=True)
        else:
            logger.info(f"[{PLUGIN_NAME}] 群 {group_id} 未开启验证，为用户 {user_id} 发送入群欢迎。")
            await self._send_welcome(event, group_id, user_id, user_name)

        return True

    async def handle_group_decrease(self, event: AstrMessageEvent):
        raw = self._get_raw_message(event)
        if not raw:
            return False
        if not isinstance(raw, dict):
            try:
                raw = dict(raw)
            except Exception:
                return False
        if raw.get("notice_type") != "group_decrease":
            return False
        group_id = str(raw.get("group_id", ""))
        user_id = str(raw.get("user_id", ""))
        if not group_id or not user_id:
            return False

        try:
            self_id = str(event.get_self_id())
            if user_id == self_id:
                logger.info(f"[{PLUGIN_NAME}] 检测到机器人自身退群 {group_id}，清理该群所有验证状态。")
                async with self._lock:
                    keys_to_remove = [k for k in self._pending.keys() if k.endswith(f"_{group_id}")]
                    for key in keys_to_remove:
                        info = self._pending.pop(key, None)
                        if info:
                            task = info.get("task")
                            if task and not task.done():
                                task.cancel()
                return True
        except Exception:
            pass

        key = self._make_pending_key(user_id, group_id)
        async with self._lock:
            info = self._pending.pop(key, None)
        if info:
            task = info.get("task")
            if task and not task.done():
                task.cancel()
            logger.info(f"[{PLUGIN_NAME}] 待验证用户 {user_id} 已离开群 {group_id}，清理验证状态。")
        else:
            logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 已离开群 {group_id}，无待验证状态。")
        return True

    async def _send_welcome(self, event: AstrMessageEvent, group_id: str, user_id: str, user_name: str):
        welcome_config = self.config.get("welcome_config", {})
        if not welcome_config.get("welcome_enabled", True):
            return

        if not self._check_and_mark_welcome_sent(user_id, group_id):
            logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 在群 {group_id} 的欢迎消息近期已发送，跳过重复发送。")
            return

        welcome_msg_template = welcome_config.get(
            "welcome_message",
            "欢迎 {username} 加入本群！"
        )
        send_group = welcome_config.get("welcome_group", True)
        send_private = welcome_config.get("welcome_private", False)

        group_name = ""
        try:
            group_obj = event.get_group()
            if group_obj and hasattr(group_obj, 'group_name'):
                group_name = group_obj.group_name
        except Exception:
            pass

        vars = self._get_template_vars(
            group_id=group_id,
            user_id=user_id,
            user_name=user_name,
        )
        vars["{group_name}"] = group_name or ""
        welcome_msg = self._apply_template(welcome_msg_template, vars)

        if send_group:
            try:
                await event.send(MessageChain().message(welcome_msg))
                logger.info(f"[{PLUGIN_NAME}] 已在群 {group_id} 内向用户 {user_id} 发送入群欢迎。")
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 群内发送欢迎消息失败: {e}")

        if send_private:
            try:
                ok = await self._send_private_message(user_id, welcome_msg)
                if ok:
                    logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 私信发送入群欢迎。")
                else:
                    logger.warning(f"[{PLUGIN_NAME}] 私信发送欢迎消息失败，尝试备用方式。")
                    try:
                        client = self._get_client(event)
                        if client:
                            await self._call_action(
                                client, "send_private_msg",
                                user_id=int(user_id), message=welcome_msg
                            )
                            logger.info(f"[{PLUGIN_NAME}] 已通过备用方式向用户 {user_id} 私信发送入群欢迎。")
                    except Exception as e2:
                        logger.warning(f"[{PLUGIN_NAME}] 备用方式私信发送欢迎消息失败: {e2}")
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 私信发送欢迎消息异常: {e}")

    async def _start_verification(self, event, group_id: str, user_id: str, user_name: str, is_new: bool):
        key = self._make_pending_key(user_id, group_id)
        welcome_config = self.config.get("welcome_config", {})
        verify_mode = welcome_config.get("verify_mode", "math")
        timeout = welcome_config.get("verify_timeout", 300)
        verify_send_private = welcome_config.get("verify_send_private", True)
        verify_send_group = welcome_config.get("verify_send_group", True)

        if verify_mode == "math":
            question, answer = self._generate_math_problem()
        else:
            question = welcome_config.get("verify_question", "请回答验证问题")
            answer_raw = welcome_config.get("verify_answer", "")
            answer = [a.strip() for a in answer_raw.split(",") if a.strip()]

        if is_new:
            async with self._lock:
                old_info = self._pending.pop(key, None)
            if old_info:
                old_task = old_info.get("task")
                if old_task and not old_task.done():
                    old_task.cancel()

        at_user = f"[CQ:at,qq={user_id}]"
        client = self._get_client(event)

        base_vars = self._get_template_vars(
            group_id=group_id,
            user_id=user_id,
            user_name=user_name,
            at_user=at_user,
            question=question,
            timeout=timeout,
        )

        if is_new:
            task = asyncio.create_task(
                self._verify_timeout(key, group_id, user_id, user_name, client)
            )
            async with self._lock:
                self._pending[key] = {
                    "gid": group_id,
                    "uid": user_id,
                    "user_name": user_name,
                    "answer": answer,
                    "retries": 0,
                    "task": task,
                    "client": client,
                    "verify_mode": verify_mode,
                    "event": event,
                }
            prompt_template = welcome_config.get(
                "new_member_prompt",
                "{at_user} 欢迎加入本群！请在 {timeout} 分钟内 @我 并回答下面的问题以完成验证：\n{question}"
            )
            prompt = self._apply_template(prompt_template, base_vars)

            private_prompt_template = welcome_config.get(
                "new_member_prompt_private",
                "欢迎加入 {group_name}！\n请在 {timeout} 分钟内直接回复答案完成验证：\n{question}"
            )
            private_prompt = self._apply_template(private_prompt_template, base_vars)
        else:
            async with self._lock:
                if key in self._pending:
                    self._pending[key]["answer"] = answer
                    self._pending[key]["event"] = event
            prompt_template = welcome_config.get(
                "wrong_answer_prompt",
                "{at_user} 答案错误，请重新回答验证。这是你的新问题：\n{question}"
            )
            prompt = self._apply_template(prompt_template, base_vars)

            private_prompt_template = welcome_config.get(
                "wrong_answer_prompt_private",
                "答案错误，请重新回答验证。这是你的新问题：\n{question}"
            )
            private_prompt = self._apply_template(private_prompt_template, base_vars)

        if verify_send_group:
            try:
                await self._call_action(
                    client, "send_group_msg",
                    group_id=int(group_id), message=prompt
                )
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 群内发送验证消息失败: {e}")

        if verify_send_private:
            try:
                ok = await self._send_private_message(user_id, private_prompt)
                if ok:
                    logger.info(f"[{PLUGIN_NAME}] 已向用户 {user_id} 私信发送验证消息。")
                else:
                    logger.warning(f"[{PLUGIN_NAME}] 私信发送验证消息失败。")
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 私信发送验证消息异常: {e}")

    async def _verify_timeout(self, key: str, group_id: str, user_id: str, user_name: str, client):
        try:
            welcome_config = self.config.get("welcome_config", {})
            timeout = welcome_config.get("verify_timeout", 300)
            warning_time = welcome_config.get("verify_warning_time", 60)
            kick_delay = welcome_config.get("verify_kick_delay", 5)
            fail_action = welcome_config.get("verify_fail_action", "kick")
            mute_duration = welcome_config.get("verify_mute_duration", 60)

            wait_before_warning = timeout - warning_time
            if wait_before_warning > 0:
                await asyncio.sleep(wait_before_warning)
            async with self._lock:
                if key not in self._pending:
                    return

            at_user = f"[CQ:at,qq={user_id}]"
            base_vars = self._get_template_vars(
                group_id=group_id,
                user_id=user_id,
                user_name=user_name,
                at_user=at_user,
                countdown=kick_delay,
            )

            if warning_time > 0:
                warning_template = welcome_config.get(
                    "countdown_warning_prompt",
                    "{at_user} 验证即将超时，请尽快查看我（BOT）的验证消息进行人机验证！"
                )
                warning_msg = self._apply_template(warning_template, base_vars)
                try:
                    await self._call_action(
                        client, "send_group_msg",
                        group_id=int(group_id), message=warning_msg
                    )
                except Exception as e:
                    logger.warning(f"[{PLUGIN_NAME}] 发送超时警告失败: {e}")
                await asyncio.sleep(warning_time)

            async with self._lock:
                if key not in self._pending:
                    return

            if fail_action == "warn":
                failure_template = welcome_config.get(
                    "failure_message",
                    "{at_user} 验证超时，请下次及时完成验证。"
                )
                failure_msg = self._apply_template(failure_template, base_vars)
                try:
                    await self._call_action(
                        client, "send_group_msg",
                        group_id=int(group_id), message=failure_msg
                    )
                except Exception:
                    pass
                return

            failure_template = welcome_config.get(
                "failure_message",
                "{at_user} 验证超时，你将在 {countdown} 秒后被请出本群。"
            )
            failure_msg = self._apply_template(failure_template, base_vars)
            try:
                await self._call_action(
                    client, "send_group_msg",
                    group_id=int(group_id), message=failure_msg
                )
            except Exception:
                pass

            await asyncio.sleep(kick_delay)

            async with self._lock:
                if key not in self._pending:
                    return

            if fail_action == "kick":
                try:
                    await self._call_action(
                        client, "set_group_kick",
                        group_id=int(group_id), user_id=int(user_id),
                        reject_add_request=False
                    )
                    logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} ({user_name}) 验证超时，已从群 {group_id} 踢出。")
                    kick_template = welcome_config.get(
                        "kick_message",
                        "{at_user} 因未在规定时间内完成验证，已被请出本群。"
                    )
                    kick_msg = self._apply_template(kick_template, base_vars)
                    try:
                        await self._call_action(
                            client, "send_group_msg",
                            group_id=int(group_id), message=kick_msg
                        )
                    except Exception:
                        pass
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 踢人失败 (权限不足?): {e}")
            elif fail_action == "mute":
                try:
                    await self._call_action(
                        client, "set_group_ban",
                        group_id=int(group_id), user_id=int(user_id),
                        duration=mute_duration * 60
                    )
                    logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} ({user_name}) 验证超时，已在群 {group_id} 禁言 {mute_duration} 分钟。")
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 禁言失败 (权限不足?): {e}")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 验证超时流程异常 (用户 {user_id}, 群 {group_id}): {e}")
        finally:
            async with self._lock:
                self._pending.pop(key, None)

    async def handle_verify_message(self, event: AstrMessageEvent, group_id: str, user_id: str, message_str: str) -> bool:
        key = self._make_pending_key(user_id, group_id)
        async with self._lock:
            info = self._pending.get(key)
        if not info:
            return False

        raw = self._get_raw_message(event)
        bot_id = ""
        try:
            bot_id = str(event.get_self_id())
        except Exception:
            pass

        at_me = False
        if raw:
            if not isinstance(raw, dict):
                try:
                    raw = dict(raw)
                except Exception:
                    raw = None
            if raw and isinstance(raw, dict):
                msg_segments = raw.get("message", [])
                if isinstance(msg_segments, list):
                    for seg in msg_segments:
                        if seg.get("type") == "at" and str(seg.get("data", {}).get("qq")) == bot_id:
                            at_me = True
                            break

        if not at_me:
            return False

        welcome_config = self.config.get("welcome_config", {})
        verify_mode = info.get("verify_mode", "math")
        correct_answer = info.get("answer")
        max_retries = welcome_config.get("verify_max_retries", 3)

        is_correct = False
        if verify_mode == "math":
            matches = re.findall(r"-?\d+", message_str)
            if matches:
                try:
                    user_answer = int(matches[-1])
                    if user_answer == correct_answer:
                        is_correct = True
                except (ValueError, TypeError):
                    pass
        else:
            user_text = message_str.strip()
            if isinstance(correct_answer, list):
                for ans in correct_answer:
                    if ans and ans in user_text:
                        is_correct = True
                        break
            else:
                if str(correct_answer) in user_text:
                    is_correct = True

        if is_correct:
            async with self._lock:
                removed = self._pending.pop(key, None)
            if removed:
                task = removed.get("task")
                if task and not task.done():
                    task.cancel()
            logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 在群 {group_id} 验证成功。")

            at_user = f"[CQ:at,qq={user_id}]"
            success_vars = self._get_template_vars(
                group_id=group_id,
                user_id=user_id,
                user_name=info.get("user_name", user_id),
                at_user=at_user,
            )
            success_template = welcome_config.get(
                "verify_success_msg",
                "{at_user} 验证成功，欢迎你的加入！"
            )
            success_msg = self._apply_template(success_template, success_vars)
            client = info.get("client") or self._get_client(event)
            try:
                await self._call_action(
                    client, "send_group_msg",
                    group_id=int(group_id), message=success_msg
                )
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 发送验证成功消息失败: {e}")

            await self._send_welcome(event, group_id, user_id, info.get("user_name", user_id))
            return True
        else:
            async with self._lock:
                info["retries"] = info.get("retries", 0) + 1
                retries = info["retries"]

            if max_retries > 0 and retries >= max_retries:
                async with self._lock:
                    removed = self._pending.pop(key, None)
                if removed:
                    task = removed.get("task")
                    if task and not task.done():
                        task.cancel()
                logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 在群 {group_id} 答错超过 {max_retries} 次，执行踢出。")

                at_user = f"[CQ:at,qq={user_id}]"
                kick_delay = welcome_config.get("verify_kick_delay", 5)
                fail_action = welcome_config.get("verify_fail_action", "kick")
                mute_duration = welcome_config.get("verify_mute_duration", 60)
                client = info.get("client") or self._get_client(event)

                try:
                    await self._call_action(
                        client, "send_group_msg",
                        group_id=int(group_id),
                        message=f"{at_user} 答错次数过多，你将被请出本群。"
                    )
                    await asyncio.sleep(kick_delay)
                    if fail_action == "kick":
                        await self._call_action(
                            client, "set_group_kick",
                            group_id=int(group_id), user_id=int(user_id),
                            reject_add_request=False
                        )
                    elif fail_action == "mute":
                        await self._call_action(
                            client, "set_group_ban",
                            group_id=int(group_id), user_id=int(user_id),
                            duration=mute_duration * 60
                        )
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 重试上限处理失败: {e}")
                return True
            else:
                logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 在群 {group_id} 回答错误 (第 {retries} 次)，重新出题。")
                await self._start_verification(
                    event, group_id, user_id, info.get("user_name", user_id), is_new=False
                )
                return True

    async def handle_private_verify_message(self, event: AstrMessageEvent, user_id: str, message_str: str) -> bool:
        target_key = None
        target_info = None
        async with self._lock:
            for key, info in self._pending.items():
                if info.get("uid") == user_id:
                    target_key = key
                    target_info = info
                    break
        if not target_key or not target_info:
            return False

        group_id = target_info.get("gid", "")
        if not group_id:
            return False

        welcome_config = self.config.get("welcome_config", {})
        verify_mode = target_info.get("verify_mode", "math")
        correct_answer = target_info.get("answer")
        max_retries = welcome_config.get("verify_max_retries", 3)

        is_correct = False
        if verify_mode == "math":
            matches = re.findall(r"-?\d+", message_str)
            if matches:
                try:
                    user_answer = int(matches[-1])
                    if user_answer == correct_answer:
                        is_correct = True
                except (ValueError, TypeError):
                    pass
        else:
            user_text = message_str.strip()
            if isinstance(correct_answer, list):
                for ans in correct_answer:
                    if ans and ans in user_text:
                        is_correct = True
                        break
            else:
                if str(correct_answer) in user_text:
                    is_correct = True

        stored_event = target_info.get("event") or event

        if is_correct:
            async with self._lock:
                removed = self._pending.pop(target_key, None)
            if removed:
                task = removed.get("task")
                if task and not task.done():
                    task.cancel()
            logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 通过私信在群 {group_id} 验证成功。")

            at_user = f"[CQ:at,qq={user_id}]"
            success_vars = self._get_template_vars(
                group_id=group_id,
                user_id=user_id,
                user_name=target_info.get("user_name", user_id),
                at_user=at_user,
            )
            success_template = welcome_config.get(
                "verify_success_msg",
                "{at_user} 验证成功，欢迎你的加入！"
            )
            success_msg = self._apply_template(success_template, success_vars)
            client = target_info.get("client") or self._get_client(stored_event)
            try:
                await self._call_action(
                    client, "send_group_msg",
                    group_id=int(group_id), message=success_msg
                )
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 群内发送验证成功消息失败: {e}")

            private_success_template = welcome_config.get(
                "verify_success_msg_private",
                "验证成功！欢迎加入 {group_name}！"
            )
            private_success_msg = self._apply_template(private_success_template, success_vars)
            try:
                await self._send_private_message(user_id, private_success_msg)
            except Exception as e:
                logger.warning(f"[{PLUGIN_NAME}] 私信发送验证成功消息失败: {e}")

            await self._send_welcome(stored_event, group_id, user_id, target_info.get("user_name", user_id))
            return True
        else:
            async with self._lock:
                if target_key in self._pending:
                    self._pending[target_key]["retries"] = self._pending[target_key].get("retries", 0) + 1
                    retries = self._pending[target_key]["retries"]
                else:
                    retries = 1

            if max_retries > 0 and retries >= max_retries:
                async with self._lock:
                    removed = self._pending.pop(target_key, None)
                if removed:
                    task = removed.get("task")
                    if task and not task.done():
                        task.cancel()
                logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 在群 {group_id} 答错超过 {max_retries} 次，执行踢出。")

                at_user = f"[CQ:at,qq={user_id}]"
                kick_delay = welcome_config.get("verify_kick_delay", 5)
                fail_action = welcome_config.get("verify_fail_action", "kick")
                mute_duration = welcome_config.get("verify_mute_duration", 60)
                client = target_info.get("client") or self._get_client(stored_event)

                try:
                    await self._call_action(
                        client, "send_group_msg",
                        group_id=int(group_id),
                        message=f"{at_user} 答错次数过多，你将被请出本群。"
                    )
                    await asyncio.sleep(kick_delay)
                    if fail_action == "kick":
                        await self._call_action(
                            client, "set_group_kick",
                            group_id=int(group_id), user_id=int(user_id),
                            reject_add_request=False
                        )
                    elif fail_action == "mute":
                        await self._call_action(
                            client, "set_group_ban",
                            group_id=int(group_id), user_id=int(user_id),
                            duration=mute_duration * 60
                        )
                except Exception as e:
                    logger.error(f"[{PLUGIN_NAME}] 重试上限处理失败: {e}")

                private_fail_template = welcome_config.get(
                    "verify_fail_msg_private",
                    "验证失败，你已被请出本群。"
                )
                private_fail_msg = self._apply_template(private_fail_template, self._get_template_vars(
                    group_id=group_id, user_id=user_id,
                    user_name=target_info.get("user_name", user_id), at_user=at_user
                ))
                try:
                    await self._send_private_message(user_id, private_fail_msg)
                except Exception as e:
                    logger.warning(f"[{PLUGIN_NAME}] 私信发送验证失败消息失败: {e}")

                return True
            else:
                logger.info(f"[{PLUGIN_NAME}] 用户 {user_id} 通过私信在群 {group_id} 回答错误 (第 {retries} 次)，重新出题。")
                await self._start_verification(
                    stored_event, group_id, user_id, target_info.get("user_name", user_id), is_new=False
                )
                return True

    def _build_welcome_info(self, event: AstrMessageEvent) -> MessageEventResult:
        welcome_config = self.config.get("welcome_config", {})
        welcome_msg = welcome_config.get("welcome_message", "欢迎入群！")
        send_group = welcome_config.get("welcome_group", True)
        send_private = welcome_config.get("welcome_private", False)
        verify_enabled = welcome_config.get("verify_enabled", False)
        verify_mode = welcome_config.get("verify_mode", "math")

        lines = [
            "入群管理（管理员设置）",
            "",
            f"入群欢迎：{'已开启' if welcome_config.get('welcome_enabled', True) else '已关闭'}",
            f"群内发送：{'已开启' if send_group else '已关闭'}",
            f"私聊发送：{'已开启' if send_private else '已关闭'}",
            f"入群验证：{'已开启' if verify_enabled else '已关闭'}",
        ]
        if verify_enabled:
            lines.append(f"验证模式：{'动态数学题' if verify_mode == 'math' else '自定义问答'}")
            timeout = welcome_config.get("verify_timeout", 300)
            lines.append(f"超时时间：{timeout} 秒")
            max_retries = welcome_config.get("verify_max_retries", 3)
            lines.append(f"最大答错次数：{max_retries} 次（0表示不限制）")
            fail_action = welcome_config.get("verify_fail_action", "kick")
            action_map = {"kick": "踢出", "mute": "禁言", "warn": "仅警告"}
            lines.append(f"失败动作：{action_map.get(fail_action, fail_action)}")
        whitelist = self.get_whitelist()
        if whitelist:
            lines.extend(["", f"验证白名单（共 {len(whitelist)} 个群）：", "、".join(whitelist)])
        else:
            lines.extend(["", "验证白名单：暂无（所有启用验证的群均需通过验证）"])
        lines.extend(["", "欢迎消息预览：", welcome_msg])
        return event.plain_result("\n".join(lines))
