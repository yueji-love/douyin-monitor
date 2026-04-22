import unittest
from unittest.mock import AsyncMock, patch

from api.orchestrator import MonitorOrchestrator, MonitorRuntime, _map_status


class _DummySettings:
    def __init__(self):
        self.notification_rule = {"onLiveStart": True, "onLiveEnd": True}
        self.wecom = {"enabled": False, "webhookUrl": ""}


class _DummyRoom:
    def __init__(self):
        self.title = "测试主播"


class _DummyRepo:
    def __init__(self):
        self.events = []
        self.status_writes = []

    def set_room_status(self, room_id, status, checked_at, status_at):
        self.status_writes.append((room_id, status, status_at))

    def set_room_profile(self, room_id, title, avatar_url):
        return True

    def get_settings(self):
        return _DummySettings()

    def get_room(self, room_id):
        return _DummyRoom()

    def append_event(self, event):
        self.events.append(event)


class OrchestratorLiveEndTests(unittest.IsolatedAsyncioTestCase):
    def test_map_status_offline_without_anchor(self):
        self.assertEqual(_map_status({"status": 4, "anchor_name": ""}), "offline")

    async def test_live_end_still_triggers_after_unknown_blink(self):
        repo = _DummyRepo()
        orchestrator = MonitorOrchestrator(repo, check_interval_s=30, concurrency=1)
        orchestrator._runtime["r1"] = MonitorRuntime(last_status="live", next_check_at=0)

        mock_fetch = AsyncMock(side_effect=[{}, {"status": 4, "anchor_name": ""}])
        with patch("api.orchestrator.get_douyin_stream_data", new=mock_fetch):
            await orchestrator._check_room("r1", "123")
            await orchestrator._check_room("r1", "123")

        self.assertEqual(len(repo.events), 1)
        self.assertEqual(repo.events[0].type, "live_end")


if __name__ == "__main__":
    unittest.main()
