import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from Yuan_Note.backend.llm import LLMError
from Yuan_Note.backend.settings import RobotSettingsStore
from Yuan_Note.backend.server import (
    YuanNoteApplication,
    YuanNoteRequestHandler,
    create_server,
)
from Yuan_Note.backend.store import YuanNoteStore


CST = timezone(timedelta(hours=8))


class MutableClock:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return self.value


@contextmanager
def running_server(app):
    with mock.patch.object(YuanNoteRequestHandler, "log_message", lambda *args: None):
        server = create_server(app, "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


def http_json(base, path, method="GET", payload=None, token=None):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-Yuan-Note-Token"] = token
    request = urllib.request.Request(
        base + path, data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        status = error.code
        try:
            payload = json.loads(error.read().decode("utf-8"))
        finally:
            error.close()
        return status, payload


class ApplicationTest(unittest.TestCase):
    def setUp(self):
        self.clock = MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST))
        self.app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            timezone_name="Asia/Shanghai",
            clock=self.clock,
        )

    def test_create_dedupe_complete_and_due_lifecycle(self):
        first = self.app.create_note(
            {
                "text": "小元小元，提醒我下午三点钟去健身。",
                "speaker": "主人",
                "client_id": "client-1",
            }
        )
        self.assertTrue(first["created"])
        self.assertEqual(first["note"]["task"], "去健身")
        self.assertEqual(first["note"]["due_at"], "2026-12-15T07:00:00+00:00")
        self.assertEqual(first["feedback"], "已记录：去健身。我会在今天 15:00 提醒你。")

        duplicate = self.app.create_note(
            {
                "text": "重复请求不应创建第二条",
                "client_id": "client-1",
            }
        )
        self.assertFalse(duplicate["created"])
        self.assertEqual(duplicate["note"]["id"], first["note"]["id"])
        self.assertEqual(duplicate["parsed_by"], "deduplicated")

        self.assertEqual(self.app.due_notes("2026-12-15T06:59:59Z")["count"], 0)
        self.assertEqual(self.app.due_notes("2026-12-15T07:00:00Z")["count"], 1)

        reminded = self.app.mark_reminded(first["note"]["id"])
        self.assertTrue(reminded["marked"])
        self.assertEqual(self.app.due_notes("2026-12-15T08:00:00Z")["count"], 0)

        completed = self.app.complete_note(
            first["note"]["id"], {"completed": True}
        )
        self.assertEqual(completed["note"]["status"], "completed")
        overview = self.app.overview()
        self.assertEqual(overview["pending"], 0)
        self.assertEqual(overview["completed"], 1)
        self.assertEqual(overview["meetings"], 0)

    def test_checklist_without_time_and_invalid_input(self):
        result = self.app.create_note({"text": "记一下要买牛奶和鸡蛋"})
        self.assertIsNone(result["note"]["due_at"])
        self.assertEqual(result["note"]["due_display"], "未设置时间")
        self.assertEqual(result["note"]["task"], "要买牛奶和鸡蛋")
        self.assertEqual(self.app.due_notes("2030-01-01T00:00:00Z")["count"], 0)

        with self.assertRaisesRegex(Exception, "具体事项"):
            self.app.create_note({"text": "提醒我下午三点"})
        with self.assertRaisesRegex(Exception, "不能为空"):
            self.app.create_note({"text": "   "})

    def test_meeting_fallback_and_dedupe(self):
        payload = {
            "title": "周一产品会",
            "lines": [
                {"speaker": "小王", "text": "决定周五前完成原型"},
                {"speaker": "小李", "text": "我负责联系供应商"},
            ],
            "client_id": "meeting-1",
        }
        created = self.app.create_meeting(payload)
        self.assertTrue(created["created"])
        meeting = created["meeting"]
        self.assertEqual(meeting["participants"], ["小王", "小李"])
        self.assertIn("决定周五前完成原型", meeting["decisions"])
        self.assertEqual(len(meeting["action_items"]), 2)
        self.assertEqual(meeting["action_items"][1]["owner"], "小李")
        self.assertEqual(len(meeting["transcript"]), 2)

        duplicate = self.app.create_meeting(payload)
        self.assertFalse(duplicate["created"])
        self.assertEqual(duplicate["meeting"]["id"], meeting["id"])
        self.assertEqual(len(self.app.list_meetings()["items"]), 1)

    def test_overview_tracks_overdue(self):
        self.app.create_note({"text": "提醒我下午三点去健身"})
        self.clock.value = datetime(2026, 12, 15, 16, 0, tzinfo=CST)
        overview = self.app.overview()
        self.assertEqual(overview["pending"], 1)
        self.assertEqual(overview["overdue"], 1)


class HttpApiTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "yuan_note.db"
        self.clock = MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST))
        self.app = YuanNoteApplication(
            YuanNoteStore(self.db_path),
            timezone_name="Asia/Shanghai",
            clock=self.clock,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_full_http_flow(self):
        with running_server(self.app) as base:
            status, health = http_json(base, "/api/health")
            self.assertEqual(status, 200)
            self.assertTrue(health["ok"])
            self.assertEqual(health["service"], "yuan-note-service")

            status, created = http_json(
                base,
                "/api/notes",
                "POST",
                {"text": "小元小元，提醒我下午三点钟去健身。", "source": "robot"},
            )
            self.assertEqual(status, 201)
            note_id = created["note"]["id"]

            status, listed = http_json(base, "/api/notes?status=pending")
            self.assertEqual(status, 200)
            self.assertEqual(listed["count"], 1)
            self.assertEqual(listed["items"][0]["task"], "去健身")

            status, due = http_json(base, "/api/due?at=2026-12-15T07:01:00Z")
            self.assertEqual(status, 200)
            self.assertEqual(due["count"], 1)

            status, reminded = http_json(
                base, f"/api/notes/{note_id}/reminded", "POST", {}
            )
            self.assertEqual(status, 200)
            self.assertTrue(reminded["marked"])

            status, completed = http_json(
                base,
                f"/api/notes/{note_id}/complete",
                "POST",
                {"completed": True},
            )
            self.assertEqual(status, 200)
            self.assertEqual(completed["note"]["status"], "completed")

            status, overview = http_json(base, "/api/overview")
            self.assertEqual(status, 200)
            self.assertEqual(overview["completed"], 1)
            self.assertEqual(overview["pending"], 0)

            status, meeting = http_json(
                base,
                "/api/meetings",
                "POST",
                {
                    "title": "复盘会",
                    "lines": [
                        {"speaker": "小王", "text": "决定周五发布"},
                        {"speaker": "小李", "text": "我负责准备说明"},
                    ],
                },
            )
            self.assertEqual(status, 201)
            self.assertEqual(meeting["meeting"]["title"], "复盘会")
            status, meetings = http_json(base, "/api/meetings")
            self.assertEqual(meetings["count"], 1)

    def test_authentication_and_static_page(self):
        app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            timezone_name="Asia/Shanghai",
            token="secret-token",
            clock=self.clock,
        )
        with running_server(app) as base:
            with urllib.request.urlopen(base + "/", timeout=3) as response:
                page = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertIn("小元语音备忘", page)
                self.assertIn("Content-Security-Policy", response.headers)

            status, health = http_json(base, "/api/health")
            self.assertEqual(status, 200)
            self.assertTrue(health["auth_enabled"])

            status, unauthorized = http_json(base, "/api/overview")
            self.assertEqual(status, 401)
            self.assertEqual(unauthorized["error"]["code"], "unauthorized")

            status, overview = http_json(base, "/api/overview", token="secret-token")
            self.assertEqual(status, 200)
            self.assertIn("pending", overview)

    def test_errors_and_non_json_rejected(self):
        with running_server(self.app) as base:
            status, error = http_json(
                base, "/api/notes", "POST", {"text": "提醒我下午三点"}
            )
            self.assertEqual(status, 400)
            self.assertEqual(error["error"]["code"], "unparseable_note")

            request = urllib.request.Request(
                base + "/api/notes",
                data=b"not-json",
                headers={"Content-Type": "text/plain"},
                method="POST",
            )
            try:
                urllib.request.urlopen(request, timeout=3)
            except urllib.error.HTTPError as error:
                self.assertEqual(error.code, 400)
                error.close()
            else:
                self.fail("non-JSON request should fail with HTTP 400")


class FakeLLM:
    available = True

    def __init__(self, fail=False):
        self.fail = fail

    def parse_note(self, text, now, timezone_name):
        if self.fail:
            raise LLMError("offline")
        return {
            "task": "去健身房锻炼",
            "due_at": "2026-12-15T15:00:00+08:00",
            "priority": "high",
            "tags": ["健康", "计划"],
        }

    def summarize_meeting(self, title, lines, now, timezone_name):
        if self.fail:
            raise LLMError("offline")
        return {
            "title": title or "AI 会议纪要",
            "summary": "团队确认了周五发布计划。",
            "decisions": ["周五发布"],
            "action_items": [
                {
                    "task": "准备发布说明",
                    "owner": "小王",
                    "due_at": "2026-12-18T10:00:00+08:00",
                }
            ],
        }

    def test_connection(self):
        if self.fail:
            raise LLMError("offline")
        return {"ok": True, "model": "fake-model", "latency_ms": 3, "reply": "OK"}


class LLMIntegrationTest(unittest.TestCase):
    def test_llm_result_is_normalized(self):
        clock = MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST))
        app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            llm=FakeLLM(),
            timezone_name="Asia/Shanghai",
            clock=clock,
        )
        result = app.create_note({"text": "下午去健身房"})
        self.assertEqual(result["parsed_by"], "llm")
        self.assertEqual(result["note"]["task"], "去健身房锻炼")
        self.assertEqual(result["note"]["priority"], "high")
        self.assertEqual(result["note"]["due_display"], "今天 15:00")

        meeting = app.create_meeting(
            {
                "title": "周会",
                "lines": [{"speaker": "小王", "text": "周五发布"}],
            }
        )
        self.assertEqual(meeting["parsed_by"], "llm")
        self.assertEqual(meeting["meeting"]["summary"], "团队确认了周五发布计划。")
        self.assertEqual(meeting["meeting"]["participants"], ["小王"])

    def test_llm_failure_falls_back_to_local_rules(self):
        clock = MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST))
        app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            llm=FakeLLM(fail=True),
            timezone_name="Asia/Shanghai",
            clock=clock,
        )
        result = app.create_note({"text": "提醒我下午三点去健身"})
        self.assertEqual(result["parsed_by"], "rules")
        self.assertEqual(result["note"]["task"], "去健身")
        meeting = app.create_meeting(
            {
                "title": "周会",
                "lines": [{"speaker": "小王", "text": "决定周五发布"}],
            }
        )
        self.assertEqual(meeting["parsed_by"], "rules")
        self.assertIn("决定周五发布", meeting["meeting"]["decisions"])


class SettingsApiTest(unittest.TestCase):
    def test_llm_settings_are_persisted_masked_and_updated(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary) / "data"
            settings_store = RobotSettingsStore(data_dir)
            app = NotesApplicationForSettings(
                YuanNoteStore(":memory:"),
                settings_store=settings_store,
                token="pair-code",
                clock=MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST)),
            )
            with running_server(app) as base:
                status, _ = http_json(base, "/api/settings")
                self.assertEqual(status, 401)

                status, settings = http_json(
                    base, "/api/settings", token="pair-code"
                )
                self.assertEqual(status, 200)
                self.assertEqual(settings["version"], "0.2.0")
                self.assertFalse(settings["llm"]["has_api_key"])

                status, saved = http_json(
                    base,
                    "/api/settings/llm",
                    "POST",
                    {
                        "base_url": "https://llm.example.com/v1/",
                        "model": "demo-model",
                        "api_key": "secret-key",
                    },
                    token="pair-code",
                )
                self.assertEqual(status, 200)
                self.assertEqual(saved["llm"]["base_url"], "https://llm.example.com/v1")
                self.assertTrue(saved["llm"]["has_api_key"])
                self.assertNotIn("api_key", saved["llm"])
                self.assertNotIn("secret-key", json.dumps(saved))

                settings_file = data_dir / "settings.json"
                self.assertTrue(settings_file.is_file())
                self.assertEqual(settings_file.stat().st_mode & 0o777, 0o600)
                stored = json.loads(settings_file.read_text(encoding="utf-8"))
                self.assertEqual(stored["llm"]["api_key"], "secret-key")

                status, updated = http_json(
                    base,
                    "/api/settings/llm",
                    "POST",
                    {
                        "base_url": "https://llm.example.com/v1",
                        "model": "demo-model-2",
                        "clear_api_key": False,
                    },
                    token="pair-code",
                )
                self.assertEqual(status, 200)
                self.assertTrue(updated["llm"]["has_api_key"])
                stored = json.loads(settings_file.read_text(encoding="utf-8"))
                self.assertEqual(stored["llm"]["api_key"], "secret-key")
                self.assertEqual(stored["llm"]["model"], "demo-model-2")

                app.llm = FakeLLM()
                status, tested = http_json(
                    base,
                    "/api/settings/llm/test",
                    "POST",
                    {},
                    token="pair-code",
                )
                self.assertEqual(status, 200)
                self.assertEqual(tested["result"]["reply"], "OK")

                status, error = http_json(
                    base,
                    "/api/settings/llm",
                    "POST",
                    {
                        "base_url": "file:///tmp/model",
                        "model": "bad",
                    },
                    token="pair-code",
                )
                self.assertEqual(status, 400)
                self.assertEqual(error["error"]["code"], "invalid_llm_settings")

                status, cleared = http_json(
                    base,
                    "/api/settings/llm",
                    "POST",
                    {
                        "base_url": "",
                        "model": "",
                        "clear_api_key": True,
                    },
                    token="pair-code",
                )
                self.assertEqual(status, 200)
                self.assertFalse(cleared["llm"]["has_api_key"])

            reloaded = RobotSettingsStore(data_dir)
            self.assertFalse(reloaded.llm_snapshot()["has_api_key"])


# Alias keeps the long application class readable in the settings test.
NotesApplicationForSettings = YuanNoteApplication


if __name__ == "__main__":
    unittest.main()
