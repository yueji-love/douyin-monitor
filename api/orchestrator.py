import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional
from uuid import uuid4

from src.spider import get_douyin_stream_data

from api.storage import AppRepository, EventDeliveryRecord, EventRecord
from api.wecom import build_live_text, send_wecom_text_twice


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _map_status(stream_data: dict) -> str:
    if not isinstance(stream_data, dict) or not stream_data:
        return "unknown"
    status = stream_data.get("status")
    if status is None:
        return "unknown"
    if status in (2, 3):
        return "live"
    return "offline"


@dataclass
class MonitorRuntime:
    last_status: str
    next_check_at: float


class MonitorOrchestrator:
    def __init__(self, repo: AppRepository, check_interval_s: int = 30, concurrency: int = 3):
        self._repo = repo
        self._check_interval_s = max(5, int(check_interval_s))
        self._sem = asyncio.Semaphore(max(1, int(concurrency)))
        self._task: Optional[asyncio.Task] = None
        self._stop = asyncio.Event()
        self._runtime: Dict[str, MonitorRuntime] = {}

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=3)
            except Exception:
                pass

    async def _run_loop(self) -> None:
        while not self._stop.is_set():
            rooms = self._repo.list_rooms()
            now = asyncio.get_event_loop().time()
            pending = []
            for room in rooms:
                rt = self._runtime.get(room.id)
                if not rt:
                    rt = MonitorRuntime(last_status=room.status, next_check_at=0)
                    self._runtime[room.id] = rt

                if not room.enabled:
                    continue
                if now < rt.next_check_at:
                    continue

                rt.next_check_at = now + self._check_interval_s
                pending.append(self._check_room(room.id, room.room_key))

            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            await asyncio.sleep(1)

    async def _check_room(self, room_id: str, room_key: str) -> None:
        async with self._sem:
            checked_at = _now_iso()
            url = f"https://live.douyin.com/{room_key}"
            try:
                data = await get_douyin_stream_data(url)
            except Exception:
                data = {}
            raw_status = _map_status(data)
            rt = self._runtime.get(room_id)
            old_status = rt.last_status if rt else "unknown"
            new_status = raw_status
            if raw_status == "unknown" and old_status in ("live", "offline"):
                new_status = old_status
            anchor_name = data.get("anchor_name", "") if isinstance(data, dict) else ""
            avatar_url = None
            if isinstance(data, dict):
                owner = data.get("owner")
                if isinstance(owner, dict):
                    avatar_thumb = owner.get("avatar_thumb")
                    if isinstance(avatar_thumb, dict):
                        url_list = avatar_thumb.get("url_list")
                        if isinstance(url_list, list) and url_list:
                            avatar_url = str(url_list[0])
            if anchor_name or avatar_url:
                self._repo.set_room_profile(room_id, anchor_name or None, avatar_url)

            status_at = None
            if new_status != old_status and new_status in ("live", "offline"):
                status_at = checked_at
            self._repo.set_room_status(room_id, new_status, checked_at, status_at)
            if rt:
                rt.last_status = new_status

            if old_status == new_status:
                return
            if raw_status == "unknown":
                return

            if old_status != "live" and new_status == "live":
                await self._handle_event("live_start", room_id, room_key, data)
            elif old_status == "live" and new_status == "offline":
                await self._handle_event("live_end", room_id, room_key, data)

    async def _handle_event(self, event_type: str, room_id: str, room_key: str, data: dict) -> None:
        settings = self._repo.get_settings()
        if event_type == "live_start" and not settings.notification_rule.get("onLiveStart", True):
            return
        if event_type == "live_end" and not settings.notification_rule.get("onLiveEnd", True):
            return

        room = self._repo.get_room(room_id)
        room_title = room.title if room else ""
        anchor_name = data.get("anchor_name", "")

        deliveries = []

        if settings.wecom.get("enabled") and settings.wecom.get("webhookUrl"):
            status_text = "直播中" if event_type == "live_start" else "已下播"
            content = build_live_text(event_type, room_title or anchor_name or room_key, status_text, _now_iso())
            ok, msg = await send_wecom_text_twice(settings.wecom.get("webhookUrl", ""), content)
            deliveries.append(
                EventDeliveryRecord(channel="wecom", ok=ok, message=None if ok else msg, sent_at=_now_iso())
            )

        event = EventRecord(
            id=uuid4().hex,
            type=event_type,
            room_id=room_id,
            occurred_at=_now_iso(),
            payload={"roomKey": room_key, "anchorName": anchor_name, "roomTitle": room_title},
            deliveries=deliveries,
        )
        self._repo.append_event(event)
