import json
import os
import runpy
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from Yuan_Note.backend.settings import RobotSettingsStore
from Yuan_Note.skills.Yuan_Note.src.yuan_note_core.runtime import LocalRuntime
from Yuan_Note.skills.Yuan_Note.src.yuan_note_core.store import YuanNoteStore


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "Yuan_Note" / "src" / "main.py"
PAIR_CODE = "246810"


class FakeRobot:
    def __init__(self, captures=(), t1_form=None):
        self.captures = list(captures)
        self.tts = []
        self.motions = []
        self.animations = []
        self.motion = self
        self._play_state = 2
        if t1_form is not None:
            self.get_t1_robot_form = lambda: t1_form

    def preset(self, name):
        self.motions.append(name)
        return True

    def play_animation(self, anim_id, interrupt=True):
        self.animations.append(anim_id)
        return True

    def play_tts(self, text):
        self.tts.append(text)
        self._play_state = 1

    def get_audio_play_state(self):
        if self._play_state == 1:
            self._play_state = 2
            return {"state": {"value": 1}}
        return {"state": {"value": 2}}

    def capture_utterance(self, timeout):
        if not self.captures:
            return None
        item = self.captures.pop(0)
        if callable(item):
            return item(timeout)
        return item

    def wait(self, kind, seconds):
        if kind == "time":
            time.sleep(min(float(seconds), 0.02))
        return None


@contextmanager
def isolated_env(values):
    previous = {
        key: value for key, value in os.environ.items() if key.startswith("YUAN_NOTE_")
    }
    for key in list(os.environ):
        if key.startswith("YUAN_NOTE_"):
            del os.environ[key]
    os.environ.update(values)
    try:
        yield
    finally:
        for key in list(os.environ):
            if key.startswith("YUAN_NOTE_"):
                del os.environ[key]
        os.environ.update(previous)


def run_skill(robot, env):
    with isolated_env(env):
        runpy.run_path(
            str(SKILL), run_name="__main__", init_globals={"robot": robot}
        )


class QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self):
        import socketserver

        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


class FakeLLMState:
    def __init__(self):
        self.fail = False
        self.requests = []
        self.paths = []
        self.authorization = []


class FakeLLMHandler(BaseHTTPRequestHandler):
    state: FakeLLMState

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        self.state.paths.append(self.path)
        self.state.authorization.append(self.headers.get("Authorization", ""))
        self.state.requests.append(payload)
        if self.state.fail:
            self.send_response(503)
            self.end_headers()
            return

        system = payload.get("messages", [{}])[0].get("content", "")
        if "连通性测试" in system:
            content = "OK"
        elif "语音备忘录解析器" in system:
            content = json.dumps(
                {
                    "task": "去健身房锻炼",
                    "due_at": "2026-12-15T15:00:00+08:00",
                    "priority": "high",
                    "tags": ["健康"],
                },
                ensure_ascii=False,
            )
        elif "会议纪要整理器" in system:
            content = json.dumps(
                {
                    "title": "AI 周会纪要",
                    "summary": "已确认本周五发布。",
                    "decisions": ["周五发布"],
                    "action_items": [
                        {
                            "task": "准备发布说明",
                            "owner": "小王",
                            "due_at": "2026-12-18T10:00:00+08:00",
                        }
                    ],
                },
                ensure_ascii=False,
            )
        else:
            content = "OK"
        body = json.dumps(
            {"choices": [{"message": {"content": content}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


@contextmanager
def fake_llm_server():
    state = FakeLLMState()

    class Handler(FakeLLMHandler):
        pass

    Handler.state = state
    server = QuietHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/v1", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request_json(base, path, method="GET", payload=None, token=None):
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
            body = json.loads(error.read().decode("utf-8"))
        finally:
            error.close()
        return status, body


class LocalRuntimeTest(unittest.TestCase):
    def test_embedded_service_settings_llm_notes_and_meetings(self):
        with tempfile.TemporaryDirectory() as temporary, fake_llm_server() as (
            llm_base,
            llm_state,
        ):
            data_dir = Path(temporary) / "robot-data"
            runtime = LocalRuntime(
                data_dir=data_dir,
                host="127.0.0.1",
                port=0,
                api_token=PAIR_CODE,
            )
            runtime.start_server()
            base = runtime.base_url()
            try:
                with urllib.request.urlopen(base + "/", timeout=3) as response:
                    page = response.read().decode("utf-8")
                    self.assertIn("Yuan_Note", page)

                status, health = request_json(base, "/api/health")
                self.assertEqual(status, 200)
                self.assertEqual(health["version"], "0.2.0")
                self.assertTrue(health["auth_enabled"])

                status, _ = request_json(base, "/api/settings")
                self.assertEqual(status, 401)
                status, settings = request_json(
                    base, "/api/settings", token=PAIR_CODE
                )
                self.assertEqual(status, 200)
                self.assertFalse(settings["llm"]["has_api_key"])

                status, saved = request_json(
                    base,
                    "/api/settings/llm",
                    "POST",
                    {
                        "base_url": llm_base,
                        "model": "fake-model",
                        "api_key": "sk-robot-secret",
                    },
                    token=PAIR_CODE,
                )
                self.assertEqual(status, 200)
                self.assertTrue(saved["llm"]["has_api_key"])
                self.assertNotIn("sk-robot-secret", json.dumps(saved))
                settings_file = data_dir / "settings.json"
                self.assertEqual(settings_file.stat().st_mode & 0o777, 0o600)

                status, tested = request_json(
                    base,
                    "/api/settings/llm/test",
                    "POST",
                    {},
                    token=PAIR_CODE,
                )
                self.assertEqual(status, 200)
                self.assertEqual(tested["result"]["reply"], "OK")
                self.assertIn("Bearer sk-robot-secret", llm_state.authorization)
                self.assertEqual(llm_state.paths[-1], "/v1/chat/completions")
                self.assertEqual(llm_state.requests[-1]["model"], "fake-model")

                status, created = request_json(
                    base,
                    "/api/notes",
                    "POST",
                    {"text": "下午去健身房", "speaker": "主人"},
                    token=PAIR_CODE,
                )
                self.assertEqual(status, 201)
                self.assertEqual(created["parsed_by"], "llm")
                self.assertEqual(created["note"]["task"], "去健身房锻炼")

                llm_state.fail = True
                status, fallback = request_json(
                    base,
                    "/api/notes",
                    "POST",
                    {"text": "提醒我下午三点去健身"},
                    token=PAIR_CODE,
                )
                self.assertEqual(status, 201)
                self.assertEqual(fallback["parsed_by"], "rules")
                self.assertEqual(fallback["note"]["task"], "去健身")

                llm_state.fail = False
                status, meeting = request_json(
                    base,
                    "/api/meetings",
                    "POST",
                    {
                        "title": "周会",
                        "lines": [{"speaker": "小王", "text": "周五发布"}],
                    },
                    token=PAIR_CODE,
                )
                self.assertEqual(status, 201)
                self.assertEqual(meeting["meeting"]["summary"], "已确认本周五发布。")
                self.assertEqual(meeting["meeting"]["participants"], ["小王"])

                status, listed = request_json(
                    base, "/api/notes?status=pending", token=PAIR_CODE
                )
                self.assertEqual(listed["count"], 2)
            finally:
                runtime.close()

            restored = RobotSettingsStore(data_dir)
            snapshot = restored.llm_snapshot()
            self.assertTrue(snapshot["has_api_key"])
            self.assertEqual(snapshot["model"], "fake-model")
            self.assertNotIn("api_key", snapshot)


class SkillStandaloneFlowTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name) / "robot-data"

    def tearDown(self):
        self.temp_dir.cleanup()

    def env(self, mode):
        return {
            "YUAN_NOTE_DATA_DIR": str(self.data_dir),
            "YUAN_NOTE_LOCAL_PORT": "0",
            "YUAN_NOTE_LOCAL_API_TOKEN": PAIR_CODE,
            "YUAN_NOTE_MODE": mode,
            "YUAN_NOTE_CAPTURE_TIMEOUT": "0.05",
            "YUAN_NOTE_REMINDER_POLL_SECONDS": "0.03",
            "YUAN_NOTE_HTTP_TIMEOUT": "0.5",
        }

    def load_store(self):
        return YuanNoteStore(self.data_dir / "yuan_note.db")

    def test_q1_note_is_saved_locally_without_computer_backend(self):
        robot = FakeRobot(
            captures=[
                {
                    "text": "小元小元，提醒我下午三点钟去健身。",
                    "speaker": "主人",
                }
            ]
        )
        run_skill(robot, self.env("note"))
        store = self.load_store()
        try:
            items = store.list_notes("all", datetime.now(timezone.utc))
        finally:
            store.close()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "去健身")
        self.assertEqual(items[0]["speaker"], "主人")
        self.assertIn("已记录：去健身", robot.tts[-1])
        self.assertEqual(robot.motions, ["挥手"])

    def test_t1_pro_note_uses_t1_action_and_local_database(self):
        robot = FakeRobot(
            captures=["小元小元，提醒我等会在京东上进行买菜。"],
            t1_form="biped",
        )
        run_skill(robot, self.env("note"))
        store = self.load_store()
        try:
            items = store.list_notes("all", datetime.now(timezone.utc))
        finally:
            store.close()
        self.assertEqual(items[0]["task"], "在京东上进行买菜")
        self.assertEqual(robot.motions, ["右手挥手"])

    def test_meeting_uses_embedded_summary_and_storage(self):
        robot = FakeRobot(
            captures=[
                "小王：决定周五前完成原型",
                "小李：我负责联系供应商",
                "结束会议",
            ]
        )
        run_skill(robot, self.env("meeting"))
        store = self.load_store()
        try:
            meetings = store.list_meetings()
        finally:
            store.close()
        self.assertEqual(len(meetings), 1)
        meeting = meetings[0]
        self.assertEqual(meeting["participants"], ["小王", "小李"])
        self.assertIn("决定周五前完成原型", meeting["decisions"])
        self.assertEqual(
            next(item for item in meeting["action_items"] if "供应商" in item["task"])[
                "owner"
            ],
            "小李",
        )
        self.assertIn("共 2 段发言", robot.tts[-1])

    def test_reminder_runs_from_robot_local_database(self):
        store = self.load_store()
        try:
            store.create_note(
                task="吃药",
                original_text="提醒我吃药",
                due_at_utc="2020-01-01T00:00:00+00:00",
                due_display="今天 10:00",
                priority="normal",
                tags=[],
                source="robot",
                speaker="主人",
                client_id="due-note",
                now=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        finally:
            store.close()
        robot = FakeRobot()
        env = self.env("reminder")
        env["YUAN_NOTE_REMINDER_SESSION_SECONDS"] = "0.16"
        run_skill(robot, env)
        self.assertTrue(any("主人，请你吃药好不好。" in line for line in robot.tts))
        store = self.load_store()
        try:
            note = store.list_notes("pending", datetime.now(timezone.utc))[0]
        finally:
            store.close()
        self.assertIsNotNone(note["reminded_at"])
        self.assertEqual(robot.motions, ["挥手"])

    def test_robot_reads_llm_settings_and_calls_provider_directly(self):
        with fake_llm_server() as (llm_base, llm_state):
            settings = RobotSettingsStore(self.data_dir)
            settings.update_llm(
                base_url=llm_base,
                model="fake-model",
                api_key="sk-from-ipad",
            )
            robot = FakeRobot(captures=["下午去健身房"])
            run_skill(robot, self.env("note"))
            self.assertTrue(llm_state.requests)
            self.assertIn("Bearer sk-from-ipad", llm_state.authorization)
        store = self.load_store()
        try:
            note = store.list_notes("all", datetime.now(timezone.utc))[0]
        finally:
            store.close()
        self.assertEqual(note["task"], "去健身房锻炼")
        self.assertIn("已记录：去健身房锻炼", robot.tts[-1])

    def test_default_companion_loop_records_then_exits(self):
        robot = FakeRobot(
            captures=[
                "小元小元，明天上午九点给老师交作业。",
                "退出",
            ]
        )
        env = self.env("menu")
        env["YUAN_NOTE_HOME_SESSION_SECONDS"] = "3"
        run_skill(robot, env)
        store = self.load_store()
        try:
            items = store.list_notes("all", datetime.now(timezone.utc))
        finally:
            store.close()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "给老师交作业")
        self.assertTrue(any("已记录：给老师交作业" in line for line in robot.tts))
        self.assertTrue(any("本次运行结束" in line for line in robot.tts))

    def test_zero_argument_capture_and_wait_asr_fallback(self):
        class ZeroArgumentRobot(FakeRobot):
            def capture_utterance(self):
                return self.captures.pop(0) if self.captures else None

        run_skill(
            ZeroArgumentRobot(captures=["提醒我下午三点去健身。"]),
            self.env("note"),
        )

        robot = FakeRobot()
        robot.capture_utterance = None
        pending = ["记一下，要买牛奶和鸡蛋。"]
        robot.wait = lambda kind, seconds: bool(
            kind == "asr_heard" and pending
        )
        robot.get_asr_result = lambda: {
            "text": pending.pop(0),
            "is_final": True,
        }
        run_skill(robot, self.env("note"))
        store = self.load_store()
        try:
            items = store.list_notes("all", datetime.now(timezone.utc))
        finally:
            store.close()
        self.assertEqual(len(items), 2)
        self.assertIn("要买牛奶和鸡蛋", {item["task"] for item in items})


if __name__ == "__main__":
    unittest.main()
