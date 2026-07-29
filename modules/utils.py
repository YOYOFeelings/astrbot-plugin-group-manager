import re
from datetime import datetime


def _strip_at_mentions(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"@\S+", "", text)
    text = re.sub(r"^\[回复\][\s\S]*?(?=\w|$)", "", text)
    text = re.sub(r"^回复[:：][\s\S]*?(?=\w|$)", "", text)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if lines:
        text = lines[-1]
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _format_time(timestamp: int) -> str:
    if not timestamp:
        return "暂无记录"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def _parse_config_value(value_str: str, value_type: str):
    if value_type == "bool":
        if value_str in ["开", "开启", "启用", "true", "True", "1", "是"]:
            return True
        elif value_str in ["关", "关闭", "禁用", "false", "False", "0", "否"]:
            return False
        else:
            raise ValueError("布尔值请使用 开/关 或 是/否")
    elif value_type == "int":
        try:
            return int(value_str)
        except ValueError:
            raise ValueError("请输入数字")
    elif value_type == "notify_method":
        mapping = {
            "私信": "private",
            "邮箱": "email",
            "两者": "both",
            "private": "private",
            "email": "email",
            "both": "both",
        }
        if value_str in mapping:
            return mapping[value_str]
        else:
            raise ValueError("通知方式请使用：私信/邮箱/两者")
    else:
        return value_str


def _display_width(s: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in s)


def _pad_to_width(s: str, width: int) -> str:
    pad_width = max(0, width - _display_width(s))
    pad_count = pad_width // 2 + (1 if pad_width % 2 else 0)
    return s + "　" * pad_count


def _extract_at_user(event) -> tuple:
    try:
        messages = event.get_messages() or []
        for msg in messages:
            user_id = None
            for attr in ("qq", "target", "uid", "user_id", "id"):
                val = getattr(msg, attr, None)
                if val and str(val).strip():
                    user_id = str(val).strip()
                    break
            if user_id:
                name = getattr(msg, "name", "") or getattr(msg, "display", "") or user_id
                return user_id, str(name)
    except Exception:
        pass
    return "", ""


def _extract_reply_target(event) -> tuple:
    try:
        messages = event.get_messages() or []
        for msg in messages:
            msg_type = getattr(msg, "type", None)
            type_str = str(msg_type) if msg_type is not None else ""
            if "reply" not in type_str.lower() and not hasattr(msg, "sender_id"):
                continue
            sender_id = getattr(msg, "sender_id", None) or getattr(msg, "user_id", None)
            if sender_id and str(sender_id).strip():
                uid = str(sender_id).strip()
                name = getattr(msg, "sender_name", "") or getattr(msg, "nickname", "") or uid
                return uid, str(name)
    except Exception:
        pass
    return "", ""


def _extract_at_target(event):
    try:
        messages = event.get_messages()
        for msg in messages:
            if hasattr(msg, "qq") and str(getattr(msg, "qq", "")):
                return str(msg.qq)
            if hasattr(msg, "target") and str(getattr(msg, "target", "")):
                return str(msg.target)
            if hasattr(msg, "uid") and str(getattr(msg, "uid", "")):
                return str(msg.uid)
    except Exception:
        pass
    return None


def _notify_method_text(method: str) -> str:
    mapping = {
        "private": "私信",
        "email": "邮箱",
        "both": "两者",
    }
    return mapping.get(method, method)
