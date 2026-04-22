from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.orchestrator import MonitorOrchestrator
from api.parser import ParseError, parse_input_to_room_key, resolve_room_profile
from api.storage import AppRepository, JsonStateStore, RoomRecord, SettingsRecord
from api.wecom import build_live_text, send_wecom_text_twice


class ParseShareLinkIn(BaseModel):
    url: str


class ParseShareLinkOut(BaseModel):
    roomKey: str
    normalizedLiveUrl: str


class CreateRoomIn(BaseModel):
    input: str
    title: Optional[str] = None
    enabled: bool = True


class RoomOut(BaseModel):
    id: str
    title: Optional[str]
    avatarUrl: Optional[str]
    source: str
    sourceValue: str
    roomKey: str
    enabled: bool
    status: str
    lastCheckedAt: Optional[str]
    lastStatusAt: Optional[str]
    createdAt: str


class UpdateRoomIn(BaseModel):
    title: Optional[str] = None


class ToggleRoomIn(BaseModel):
    enabled: bool


class ToggleAllIn(BaseModel):
    enabled: bool


class SettingsIn(BaseModel):
    notificationRule: Dict[str, bool] = Field(default_factory=lambda: {"onLiveStart": True, "onLiveEnd": True})
    wecom: Dict[str, Any] = Field(default_factory=lambda: {"enabled": False, "webhookUrl": ""})
    customWebhook: Dict[str, Any] = Field(default_factory=lambda: {"enabled": False, "url": "", "method": "POST"})


class EventsOut(BaseModel):
    events: List[Dict[str, Any]]


def _room_to_out(r: RoomRecord) -> RoomOut:
    return RoomOut(
        id=r.id,
        title=r.title,
        avatarUrl=r.avatar_url,
        source="share_link",
        sourceValue=r.source_value,
        roomKey=r.room_key,
        enabled=r.enabled,
        status=r.status,
        lastCheckedAt=_format_dt(r.last_checked_at),
        lastStatusAt=_format_dt(r.last_status_at),
        createdAt=_format_dt(r.created_at),
    )


def _format_dt(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return value.replace("T", " ")[:19] if "T" in value else value


def _format_event(event: Dict[str, Any]) -> Dict[str, Any]:
    copied = dict(event)
    copied["occurredAt"] = _format_dt(copied.get("occurredAt"))
    deliveries = copied.get("deliveries") or []
    new_deliveries = []
    for d in deliveries:
        x = dict(d)
        x["sentAt"] = _format_dt(x.get("sentAt"))
        new_deliveries.append(x)
    copied["deliveries"] = new_deliveries
    return copied


def create_app() -> FastAPI:
    app = FastAPI()

    state_file = str(Path(__file__).resolve().parents[1] / "data" / "app_state.json")
    repo = AppRepository(JsonStateStore(state_file))
    orchestrator = MonitorOrchestrator(repo)

    app.state.repo = repo
    app.state.orchestrator = orchestrator

    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.on_event("startup")
    async def _startup() -> None:
        await orchestrator.start()

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await orchestrator.stop()

    @app.post("/api/rooms/parse-share-link", response_model=ParseShareLinkOut)
    async def parse_share_link(body: ParseShareLinkIn) -> ParseShareLinkOut:
        try:
            r = await parse_input_to_room_key(body.url)
            return ParseShareLinkOut(roomKey=r.room_key, normalizedLiveUrl=r.normalized_live_url)
        except ParseError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/api/rooms", response_model=List[RoomOut])
    async def list_rooms() -> List[RoomOut]:
        rooms = repo.list_rooms()
        return [_room_to_out(r) for r in rooms]

    @app.post("/api/rooms", response_model=RoomOut)
    async def create_room(body: CreateRoomIn) -> RoomOut:
        try:
            parsed = await parse_input_to_room_key(body.input)
        except ParseError as e:
            raise HTTPException(status_code=400, detail=str(e))

        room = RoomRecord(
            id=uuid4().hex,
            title=None,
            avatar_url=None,
            source_value=parsed.source_url,
            room_key=parsed.room_key,
            enabled=bool(body.enabled),
            status="unknown",
            last_checked_at=None,
            last_status_at=None,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        profile = await resolve_room_profile(parsed.room_key)
        display_title = (body.title or "").strip() or (profile.get("anchorName") or "").strip() or parsed.room_key
        room.title = display_title
        room.avatar_url = profile.get("avatarUrl")
        repo.upsert_room(room)
        return _room_to_out(room)

    @app.patch("/api/rooms/{room_id}")
    async def update_room(room_id: str, body: UpdateRoomIn) -> Dict[str, Any]:
        ok = repo.update_room_meta(room_id, body.title)
        if not ok:
            raise HTTPException(status_code=404, detail="room not found")
        return {"ok": True}

    @app.delete("/api/rooms/{room_id}")
    async def delete_room(room_id: str) -> Dict[str, Any]:
        ok = repo.delete_room(room_id)
        if not ok:
            raise HTTPException(status_code=404, detail="room not found")
        return {"ok": True}

    @app.post("/api/rooms/{room_id}/toggle")
    async def toggle_room(room_id: str, body: ToggleRoomIn) -> Dict[str, Any]:
        ok = repo.set_room_enabled(room_id, body.enabled)
        if not ok:
            raise HTTPException(status_code=404, detail="room not found")
        return {"ok": True}

    @app.post("/api/rooms/toggle-all")
    async def toggle_all(body: ToggleAllIn) -> Dict[str, Any]:
        n = repo.set_all_rooms_enabled(body.enabled)
        return {"ok": True, "count": n}

    @app.get("/api/settings")
    async def get_settings() -> Dict[str, Any]:
        s = repo.get_settings()
        return {
            "notificationRule": s.notification_rule,
            "wecom": s.wecom,
            "customWebhook": s.custom_webhook,
        }

    @app.put("/api/settings")
    async def put_settings(body: SettingsIn) -> Dict[str, Any]:
        settings = SettingsRecord(
            notification_rule=body.notificationRule,
            wecom=body.wecom,
            custom_webhook=body.customWebhook,
        )
        repo.set_settings(settings)
        return {"ok": True}

    @app.post("/api/settings/test-wecom")
    async def test_wecom() -> Dict[str, Any]:
        s = repo.get_settings()
        if not s.wecom.get("webhookUrl"):
            raise HTTPException(status_code=400, detail="webhookUrl为空")
        content = build_live_text("live_start", "测试直播间", "live", datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"))
        ok, msg = await send_wecom_text_twice(s.wecom.get("webhookUrl", ""), content)
        return {"ok": ok, "message": msg}

    @app.get("/api/events", response_model=EventsOut)
    async def get_events(limit: int = 50) -> EventsOut:
        return EventsOut(events=[_format_event(e) for e in repo.list_events(limit=limit)])

    @app.get("/api/rooms/{room_id}/events", response_model=EventsOut)
    async def get_room_events(room_id: str, limit: int = 50) -> EventsOut:
        room = repo.get_room(room_id)
        if not room:
            raise HTTPException(status_code=404, detail="room not found")
        return EventsOut(events=[_format_event(e) for e in repo.list_room_events(room_id, limit=limit)])

    index_file = static_dir / "index.html"

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(str(index_file))

    @app.get("/{path:path}")
    async def spa_fallback(path: str) -> FileResponse:
        if path.startswith("api/") or path.startswith("static/"):
            raise HTTPException(status_code=404)
        return FileResponse(str(index_file))

    return app


app = create_app()
