import json
import os
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RoomRecord:
    id: str
    title: Optional[str]
    avatar_url: Optional[str]
    source_value: str
    room_key: str
    enabled: bool
    status: str
    last_checked_at: Optional[str]
    last_status_at: Optional[str]
    created_at: str


@dataclass
class SettingsRecord:
    notification_rule: Dict[str, bool]
    wecom: Dict[str, Any]
    custom_webhook: Dict[str, Any]


@dataclass
class EventDeliveryRecord:
    channel: str
    ok: bool
    message: Optional[str]
    sent_at: str


@dataclass
class EventRecord:
    id: str
    type: str
    room_id: str
    occurred_at: str
    payload: Dict[str, Any]
    deliveries: List[EventDeliveryRecord]


class JsonStateStore:
    def __init__(self, file_path: str):
        self._file_path = file_path
        self._lock = threading.RLock()

    def _ensure_dir(self) -> None:
        d = os.path.dirname(os.path.abspath(self._file_path))
        if d and not os.path.exists(d):
            os.makedirs(d, exist_ok=True)

    def read_state(self) -> Dict[str, Any]:
        with self._lock:
            if not os.path.exists(self._file_path):
                return {
                    "version": 1,
                    "rooms": [],
                    "settings": {
                        "notification_rule": {"onLiveStart": True, "onLiveEnd": True},
                        "wecom": {"enabled": False, "webhookUrl": ""},
                        "custom_webhook": {"enabled": False, "url": "", "method": "POST", "headers": {}},
                    },
                    "events": [],
                    "updated_at": _now_iso(),
                }

            with open(self._file_path, "r", encoding="utf-8") as f:
                return json.load(f)

    def write_state(self, state: Dict[str, Any]) -> None:
        with self._lock:
            self._ensure_dir()
            state["updated_at"] = _now_iso()
            tmp = self._file_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._file_path)


class AppRepository:
    def __init__(self, store: JsonStateStore):
        self._store = store
        self._lock = threading.RLock()

    def list_rooms(self) -> List[RoomRecord]:
        state = self._store.read_state()
        rooms = []
        for r in state.get("rooms", []):
            rooms.append(
                RoomRecord(
                    id=r["id"],
                    title=r.get("title"),
                    avatar_url=r.get("avatarUrl"),
                    source_value=r.get("sourceValue", ""),
                    room_key=r["roomKey"],
                    enabled=bool(r.get("enabled", False)),
                    status=r.get("status", "unknown"),
                    last_checked_at=r.get("lastCheckedAt"),
                    last_status_at=r.get("lastStatusAt"),
                    created_at=r.get("createdAt", _now_iso()),
                )
            )
        return rooms

    def get_room(self, room_id: str) -> Optional[RoomRecord]:
        for r in self.list_rooms():
            if r.id == room_id:
                return r
        return None

    def upsert_room(self, room: RoomRecord) -> None:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            found = False
            for i, r in enumerate(rooms):
                if r.get("id") == room.id:
                    rooms[i] = {
                        "id": room.id,
                        "title": room.title,
                        "avatarUrl": room.avatar_url,
                        "source": "share_link",
                        "sourceValue": room.source_value,
                        "roomKey": room.room_key,
                        "enabled": room.enabled,
                        "status": room.status,
                        "lastCheckedAt": room.last_checked_at,
                        "lastStatusAt": room.last_status_at,
                        "createdAt": room.created_at,
                    }
                    found = True
                    break
            if not found:
                rooms.append(
                    {
                        "id": room.id,
                        "title": room.title,
                        "avatarUrl": room.avatar_url,
                        "source": "share_link",
                        "sourceValue": room.source_value,
                        "roomKey": room.room_key,
                        "enabled": room.enabled,
                        "status": room.status,
                        "lastCheckedAt": room.last_checked_at,
                        "lastStatusAt": room.last_status_at,
                        "createdAt": room.created_at,
                    }
                )
            state["rooms"] = rooms
            self._store.write_state(state)

    def delete_room(self, room_id: str) -> bool:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            new_rooms = [r for r in rooms if r.get("id") != room_id]
            if len(new_rooms) == len(rooms):
                return False
            state["rooms"] = new_rooms
            self._store.write_state(state)
            return True

    def set_room_enabled(self, room_id: str, enabled: bool) -> bool:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            changed = False
            for r in rooms:
                if r.get("id") == room_id:
                    r["enabled"] = bool(enabled)
                    changed = True
                    break
            if changed:
                state["rooms"] = rooms
                self._store.write_state(state)
            return changed

    def set_all_rooms_enabled(self, enabled: bool) -> int:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            for r in rooms:
                r["enabled"] = bool(enabled)
            state["rooms"] = rooms
            self._store.write_state(state)
            return len(rooms)

    def update_room_meta(self, room_id: str, title: Optional[str]) -> bool:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            changed = False
            for r in rooms:
                if r.get("id") == room_id:
                    r["title"] = title
                    changed = True
                    break
            if changed:
                state["rooms"] = rooms
                self._store.write_state(state)
            return changed

    def set_room_profile(self, room_id: str, title: Optional[str], avatar_url: Optional[str]) -> bool:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            changed = False
            for r in rooms:
                if r.get("id") == room_id:
                    if title:
                        r["title"] = title
                    if avatar_url:
                        r["avatarUrl"] = avatar_url
                    changed = True
                    break
            if changed:
                state["rooms"] = rooms
                self._store.write_state(state)
            return changed

    def set_room_status(self, room_id: str, status: str, checked_at: str, status_at: Optional[str]) -> None:
        with self._lock:
            state = self._store.read_state()
            rooms = state.get("rooms", [])
            for r in rooms:
                if r.get("id") == room_id:
                    r["status"] = status
                    r["lastCheckedAt"] = checked_at
                    if status_at:
                        r["lastStatusAt"] = status_at
                    break
            state["rooms"] = rooms
            self._store.write_state(state)

    def get_settings(self) -> SettingsRecord:
        state = self._store.read_state()
        s = state.get("settings", {})
        return SettingsRecord(
            notification_rule=s.get("notification_rule", {"onLiveStart": True, "onLiveEnd": True}),
            wecom=s.get("wecom", {"enabled": False, "webhookUrl": ""}),
            custom_webhook=s.get(
                "custom_webhook", {"enabled": False, "url": "", "method": "POST", "headers": {}}
            ),
        )

    def set_settings(self, settings: SettingsRecord) -> None:
        with self._lock:
            state = self._store.read_state()
            state["settings"] = asdict(settings)
            self._store.write_state(state)

    def append_event(self, event: EventRecord, max_events: int = 500) -> None:
        with self._lock:
            state = self._store.read_state()
            events = state.get("events", [])
            events.append(
                {
                    "id": event.id,
                    "type": event.type,
                    "roomId": event.room_id,
                    "occurredAt": event.occurred_at,
                    "payload": event.payload,
                    "deliveries": [asdict(d) for d in event.deliveries],
                }
            )
            if len(events) > max_events:
                events = events[-max_events:]
            state["events"] = events
            self._store.write_state(state)

    def list_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        state = self._store.read_state()
        events = state.get("events", [])
        return list(reversed(events[-max(0, limit):]))

    def list_room_events(self, room_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        state = self._store.read_state()
        events = [e for e in state.get("events", []) if e.get("roomId") == room_id]
        return list(reversed(events[-max(0, limit):]))
