from datetime import datetime, timezone
from typing import Tuple

import httpx


def _now_local() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def build_live_text(event_type: str, room_title: str, status_text: str, event_time: str) -> str:
    title = "开播通知" if event_type == "live_start" else "下播通知"
    time_text = event_time
    try:
        time_text = datetime.fromisoformat(event_time).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        if "T" in event_time:
            time_text = event_time.replace("T", " ")[:19]
    return "\n".join([title, f"直播间名：{room_title}", f"直播状态：{status_text}", f"时间：{time_text}"])


async def _send_wecom_text_once(webhook_url: str, content: str, timeout_s: float = 10.0) -> Tuple[bool, str]:
    if not webhook_url:
        return False, "webhookUrl为空"
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(
                webhook_url,
                json={"msgtype": "text", "text": {"content": content}},
                headers={"Content-Type": "application/json"},
            )
            if resp.status_code != 200:
                return False, f"HTTP {resp.status_code}"
            data = resp.json()
            if data.get("errcode") == 0:
                return True, "ok"
            return False, f"errcode={data.get('errcode')} errmsg={data.get('errmsg')}"
    except Exception as e:
        return False, str(e)


async def send_wecom_text_twice(webhook_url: str, content: str, timeout_s: float = 10.0) -> Tuple[bool, str]:
    ok1, msg1 = await _send_wecom_text_once(webhook_url, content, timeout_s=timeout_s)
    ok2, msg2 = await _send_wecom_text_once(webhook_url, content, timeout_s=timeout_s)
    if ok1 and ok2:
        return True, "ok"
    if not ok1 and not ok2:
        return False, f"first:{msg1}; second:{msg2}"
    if not ok1:
        return False, f"first:{msg1}; second:ok"
    return False, f"first:ok; second:{msg2}"
