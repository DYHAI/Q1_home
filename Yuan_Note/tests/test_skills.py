import json
import os
import runpy
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from Yuan_Note.backend.server import (
    YuanNoteApplication,
    YuanNoteRequestHandler,
    create_server,
)
from Yuan_Note.backend.store import YuanNoteStore


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "Yuan_Note" / "src" / "main.py"
CST = timezone(timedelta(hours=8))


class MutableClock:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return self.value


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
        if kind == "asr":
            return None
        return None


@contextmanager
def isolated_yuan_note_env(values):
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


def run_skill(skill_path, robot, env):
    with isolated_yuan_note_env(env):
        runpy.run_path(
            str(skill_path), run_name="__main__", init_globals={"robot": robot}
        )


@contextmanager
def running_backend(app):
    with mock.patch.object(YuanNoteRequestHandler, "log_message", lambda *args: None):
        server = create_server(app, "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}", server
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


def get_json(base, path, token=None):
    headers = {"X-Yuan-Note-Token": token} if token else {}
    request = urllib.request.Request(base + path, headers=headers)
    with urllib.request.urlopen(request, timeout=3) as response:
        return json.loads(response.read().decode("utf-8"))


def unused_local_url():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return f"http://127.0.0.1:{port}"


class SkillFlowTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.outbox = str(Path(self.temp_dir.name) / "outbox.jsonl")
        self.clock = MutableClock(datetime(2026, 12, 15, 10, 0, tzinfo=CST))
        self.app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            timezone_name="Asia/Shanghai",
            clock=self.clock,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def base_env(self, base, mode):
        return {
            "YUAN_NOTE_BACKEND_URL": base,
            "YUAN_NOTE_MODE": mode,
            "YUAN_NOTE_OUTBOX_PATH": self.outbox,
            "YUAN_NOTE_CAPTURE_TIMEOUT": "0.05",
            "YUAN_NOTE_REMINDER_POLL_SECONDS": "0.03",
            "YUAN_NOTE_HTTP_TIMEOUT": "0.5",
        }

    def test_q1_note_is_persisted_and_uses_q1_confirmation_motion(self):
        with running_backend(self.app) as (base, _):
            robot = FakeRobot(
                captures=[
                    {
                        "text": "小元小元，提醒我下午三点钟去健身。",
                        "speaker": "主人",
                    }
                ]
            )
            run_skill(SKILL, robot, self.base_env(base, "note"))

        items = get_json_from_app(self.app)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "去健身")
        self.assertEqual(items[0]["speaker"], "主人")
        self.assertEqual(items[0]["due_display"], "今天 15:00")
        self.assertIn("已记录：去健身", robot.tts[-1])
        self.assertEqual(robot.motions, ["挥手"])

    def test_t1_pro_note_uses_t1_confirmation_motion(self):
        with running_backend(self.app) as (base, _):
            robot = FakeRobot(
                captures=["小元小元，提醒我等会在京东上进行买菜。"],
                t1_form="biped",
            )
            run_skill(SKILL, robot, self.base_env(base, "note"))

        items = get_json_from_app(self.app)
        self.assertEqual(items[0]["task"], "在京东上进行买菜")
        self.assertEqual(items[0]["due_display"], "今天 10:30")
        self.assertEqual(robot.motions, ["右手挥手"])

    def test_meeting_mode_collects_labeled_speakers_and_summarizes(self):
        with running_backend(self.app) as (base, _):
            robot = FakeRobot(
                captures=[
                    "小王：决定周五前完成原型",
                    "小李：我负责联系供应商",
                    "结束会议",
                ]
            )
            run_skill(SKILL, robot, self.base_env(base, "meeting"))

        meetings = self.app.list_meetings()["items"]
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
        self.assertEqual(robot.motions, ["挥手"])

    def test_reminder_mode_speaks_due_note_and_marks_it_reminded(self):
        self.clock.value = datetime(2026, 12, 15, 9, 59, tzinfo=CST)
        self.app.create_note({"text": "提醒我上午十点吃药"})
        self.clock.value = datetime(2026, 12, 15, 10, 0, tzinfo=CST)
        with running_backend(self.app) as (base, _):
            robot = FakeRobot()
            env = self.base_env(base, "reminder")
            env["YUAN_NOTE_REMINDER_SESSION_SECONDS"] = "0.18"
            run_skill(SKILL, robot, env)

        self.assertTrue(any("提醒时间到了：吃药" in line for line in robot.tts))
        note = self.app.list_notes("pending")["items"][0]
        self.assertIsNotNone(note["reminded_at"])
        self.assertEqual(robot.motions, ["挥手"])

    def test_optional_approach_bridge_is_called_before_reminder_tts(self):
        received = []

        class BridgeHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                body = json.dumps({"arrived": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        class QuietHTTPServer(ThreadingHTTPServer):
            daemon_threads = True

            def server_bind(self):
                import socketserver

                socketserver.TCPServer.server_bind(self)
                host, port = self.server_address[:2]
                self.server_name = host
                self.server_port = port

        bridge = QuietHTTPServer(("127.0.0.1", 0), BridgeHandler)
        bridge_thread = threading.Thread(target=bridge.serve_forever, daemon=True)
        bridge_thread.start()
        bridge_url = f"http://127.0.0.1:{bridge.server_address[1]}/approach"

        self.clock.value = datetime(2026, 12, 15, 9, 59, tzinfo=CST)
        self.app.create_note({"text": "提醒我上午十点吃药"})
        self.clock.value = datetime(2026, 12, 15, 10, 0, tzinfo=CST)
        try:
            with running_backend(self.app) as (base, _):
                robot = FakeRobot(t1_form="quadruped")
                env = self.base_env(base, "reminder")
                env["YUAN_NOTE_REMINDER_SESSION_SECONDS"] = "0.18"
                env["YUAN_NOTE_APPROACH_URL"] = bridge_url
                run_skill(SKILL, robot, env)
        finally:
            bridge.shutdown()
            bridge.server_close()
            bridge_thread.join(timeout=2)

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["event"], "yuan_note.reminder.approach")
        self.assertEqual(received[0]["task"], "吃药")
        self.assertEqual(received[0]["target"], "主人")
        self.assertTrue(any("我来提醒你：吃药" in line for line in robot.tts))

    def test_offline_outbox_queues_text_and_syncs_on_next_run(self):
        offline = unused_local_url()
        robot = FakeRobot(
            captures=["小元小元，提醒我下午三点去健身。"]
        )
        run_skill(SKILL, robot, self.base_env(offline, "note"))
        self.assertTrue(any("本地" in line for line in robot.tts[-1:]))
        queued = Path(self.outbox).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(queued), 1)
        record = json.loads(queued[0])
        self.assertEqual(record["path"], "/api/notes")
        self.assertIn("下午三点", record["payload"]["text"])

        with running_backend(self.app) as (base, _):
            run_skill(
                SKILL,
                FakeRobot(),
                self.base_env(base, "overview"),
            )
        self.assertFalse(Path(self.outbox).exists())
        items = get_json_from_app(self.app)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "去健身")

    def test_default_companion_loop_records_then_exits(self):
        with running_backend(self.app) as (base, _):
            robot = FakeRobot(
                captures=[
                    "小元小元，明天上午九点给老师交作业。",
                    "退出",
                ]
            )
            env = self.base_env(base, "menu")
            env["YUAN_NOTE_HOME_SESSION_SECONDS"] = "3"
            run_skill(SKILL, robot, env)

        items = get_json_from_app(self.app)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "给老师交作业")
        self.assertTrue(any("已记录：给老师交作业" in line for line in robot.tts))
        self.assertTrue(any("本次运行结束" in line for line in robot.tts))

    def test_skill_sends_bearer_token_and_supports_zero_argument_capture(self):
        app = YuanNoteApplication(
            YuanNoteStore(":memory:"),
            timezone_name="Asia/Shanghai",
            token="skill-secret",
            clock=self.clock,
        )

        class ZeroArgumentRobot(FakeRobot):
            def capture_utterance(self):
                return self.captures.pop(0) if self.captures else None

        with running_backend(app) as (base, _):
            robot = ZeroArgumentRobot(
                captures=["小元小元，提醒我下午三点去健身。"]
            )
            env = self.base_env(base, "note")
            env["YUAN_NOTE_API_TOKEN"] = "skill-secret"
            run_skill(SKILL, robot, env)
        items = get_json_from_app(app)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "去健身")

    def test_skill_can_fallback_to_wait_asr(self):
        with running_backend(self.app) as (base, _):
            robot = FakeRobot()
            robot.capture_utterance = None
            pending = ["小元小元，提醒我下午三点去健身。"]
            robot.wait = lambda kind, seconds: (
                pending.pop(0) if kind == "asr" and pending else None
            )
            run_skill(SKILL, robot, self.base_env(base, "note"))
        items = get_json_from_app(self.app)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["task"], "去健身")


def get_json_from_app(app):
    return app.list_notes("all")["items"]


if __name__ == "__main__":
    unittest.main()
