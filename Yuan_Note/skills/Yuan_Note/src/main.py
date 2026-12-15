#!/usr/bin/env python3
"""Yuan_Note robot runtime for Q1 and T1 Pro.

The robot runtime injects a global ``robot`` object. This file is
self-contained so it can run directly from an imported RPK.
"""

import inspect
import json
import os
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest


# Deployment defaults. On a real robot, edit BACKEND_URL to the LAN address of
# the computer running Yuan_Note/backend/server.py before packing the RPK.
DEF_BACKEND_URL = "http://192.168.1.100:8765"
DEF_API_TOKEN = ""
DEF_MODE = "menu"
DEF_OUTBOX_PATH = "/tmp/yuan_note_outbox.jsonl"
DEF_APPROACH_URL = ""
DEF_APPROACH_TOKEN = ""
DEF_APPROACH_TARGET = "主人"
DEF_CAPTURE_TIMEOUT = 8
DEF_POLL_SECONDS = 20
DEF_HOME_SESSION_SECONDS = 8 * 60 * 60
DEF_MEETING_SESSION_SECONDS = 60 * 60
DEF_MEETING_MAX_SEGMENTS = 200
DEF_HTTP_TIMEOUT = 6

WAKE_RE = re.compile(
    r"^\s*(?:你好[，,、\s]*)?(?:小元小元|小元|启元机器人|启元)[，,、：:\s]*"
)
STOP_RE = re.compile(
    r"^(?:退出|结束|关闭|取消|停止|再见)(?:\s*(?:yuan[_ ]?note|笔记|备忘录))?[。.!！]*$",
    re.IGNORECASE,
)
OVERVIEW_RE = re.compile(
    r"^(?:查看|看看|打开|念一下)?(?:我的|今天的|今天的|全部)?"
    r"(?:清单|待办|备忘|备忘录|提醒事项|提醒列表|事项列表)(?:列表)?[。.!！]*$"
)
MEETING_RE = re.compile(
    r"^(?:开始|进入|启动|记录|打开|开启)?\s*(?:会议记录|会议模式|会议|开会)"
    r"(?:[，,：:\s]+(?P<title>.+))?$"
)
GUARD_RE = re.compile(r"^(?:进入|开启|打开|启动)?提醒守护(?:模式)?[。.!！]*$")
RECORD_ONLY_RE = re.compile(
    r"^(?:请)?(?:记一下|记录一下|帮我记一下|帮我记录|备忘一下|记个备忘)[。.!！]*$"
)
NOTE_CUE_RE = re.compile(
    r"提醒我|提醒一下|记一下|记录一下|帮我记|帮我记录|备忘|别忘了|别忘记|记得"
)
SMALL_TALK_RE = re.compile(
    r"^(?:你好|嗨|在吗|你是谁|你能做什么|现在几点|打开|播放|关闭)"
)
SPEAKER_RE = re.compile(
    r"^\s*(?:发言人是|我是)?(?P<name>[\u4e00-\u9fffA-Za-z·]{1,8})"
    r"(?:说|表示|提出|认为|：|:)\s*[，,：:]?\s*(?P<text>.+)$"
)
NON_NAMES = {
    "我", "我们", "大家", "这个", "那个", "然后", "关于", "今天", "明天",
    "下面", "最后", "总之", "所以", "但是", "另外", "现在", "刚才",
}


def env_text(name, default):
    value = os.environ.get(name)
    return default if value is None else value.strip()


def env_number(name, default, minimum=0.05):
    raw = os.environ.get(name)
    if raw is None:
        return float(default)
    try:
        return max(minimum, float(raw))
    except ValueError:
        print(f"WARN invalid {name}; using default", flush=True)
        return float(default)


BACKEND_URL = env_text("YUAN_NOTE_BACKEND_URL", DEF_BACKEND_URL).rstrip("/")
API_TOKEN = env_text("YUAN_NOTE_API_TOKEN", DEF_API_TOKEN)
MODE = env_text("YUAN_NOTE_MODE", DEF_MODE).lower()
OUTBOX_PATH = env_text("YUAN_NOTE_OUTBOX_PATH", DEF_OUTBOX_PATH)
APPROACH_URL = env_text("YUAN_NOTE_APPROACH_URL", DEF_APPROACH_URL)
APPROACH_TOKEN = env_text("YUAN_NOTE_APPROACH_TOKEN", DEF_APPROACH_TOKEN)
APPROACH_TARGET = env_text("YUAN_NOTE_APPROACH_TARGET", DEF_APPROACH_TARGET)
CAPTURE_TIMEOUT = env_number("YUAN_NOTE_CAPTURE_TIMEOUT", DEF_CAPTURE_TIMEOUT, 0.05)
POLL_SECONDS = env_number("YUAN_NOTE_REMINDER_POLL_SECONDS", DEF_POLL_SECONDS, 0.03)
HOME_SESSION_SECONDS = env_number(
    "YUAN_NOTE_HOME_SESSION_SECONDS", DEF_HOME_SESSION_SECONDS, 0.05
)
REMINDER_SESSION_SECONDS = env_number(
    "YUAN_NOTE_REMINDER_SESSION_SECONDS", DEF_HOME_SESSION_SECONDS, 0.05
)
MEETING_SESSION_SECONDS = env_number(
    "YUAN_NOTE_MEETING_SESSION_SECONDS", DEF_MEETING_SESSION_SECONDS, 0.05
)
MEETING_MAX_SEGMENTS = int(
    env_number("YUAN_NOTE_MEETING_MAX_SEGMENTS", DEF_MEETING_MAX_SEGMENTS, 1)
)
HTTP_TIMEOUT = env_number("YUAN_NOTE_HTTP_TIMEOUT", DEF_HTTP_TIMEOUT, 0.2)


def stamp():
    return datetime.now().strftime("%H:%M:%S")


def log_event(kind, **fields):
    suffix = " ".join(f"{key}={value}" for key, value in fields.items())
    print(f"[{stamp()}] {kind}" + (f" {suffix}" if suffix else ""), flush=True)


def safe_short(value, limit=24):
    text = str(value or "")
    return text[:limit] + ("…" if len(text) > limit else "")


def detect_robot_family():
    get_form = getattr(robot, "get_t1_robot_form", None)
    if callable(get_form):
        try:
            value = str(get_form()).lower()
        except Exception:
            value = ""
        if "q1" in value:
            return "q1"
        return "t1_pro"
    return "q1"


def wait_seconds(seconds):
    if seconds <= 0:
        return
    wait_fn = getattr(robot, "wait", None)
    if callable(wait_fn):
        try:
            wait_fn("time", seconds)
            return
        except Exception:
            pass
    time.sleep(min(float(seconds), 0.2))


def _wait_for_tts(text):
    started = time.monotonic()
    deadline = started + max(3.0, len(text) * 0.35) + 8.0
    saw_playing = False
    time.sleep(0.12)
    while time.monotonic() < deadline:
        try:
            state = robot.get_audio_play_state()
            value = state.get("state", {}).get("value", 0)
        except Exception:
            value = 0
        if value == 1:
            saw_playing = True
        elif saw_playing:
            return
        elif time.monotonic() - started >= 1.5:
            return
        time.sleep(0.12)


def say(text):
    """Speak text and wait for playback completion when the API reports it."""
    log_event("SAY", chars=len(text))
    play = getattr(robot, "play_tts", None)
    if callable(play):
        try:
            play(text)
            _wait_for_tts(text)
            return True
        except Exception as error:
            log_event("TTS_WARN", error=type(error).__name__)
    play_sync = getattr(robot, "play_tts_sync", None)
    if callable(play_sync):
        try:
            result = play_sync(text)
            if result is False:
                log_event("TTS_ERROR", reason="play_tts_sync_false")
                return False
            return True
        except Exception as error:
            log_event("TTS_ERROR", error=type(error).__name__)
            return False
    log_event("TTS_ERROR", reason="no_tts_api")
    return False


def play_confirm_motion(model):
    try:
        if model == "t1_pro":
            accepted = robot.motion.preset("右手挥手")
        else:
            accepted = robot.motion.preset("挥手")
        log_event("MOTION", model=model, accepted=bool(accepted))
        return bool(accepted)
    except Exception:
        pass
    try:
        if model == "t1_pro":
            accepted = robot.play_animation(1, interrupt=True)
        else:
            accepted = robot.play_animation(3004, interrupt=True)
        log_event("MOTION_FALLBACK", model=model, accepted=bool(accepted))
        return bool(accepted)
    except Exception as error:
        log_event("MOTION_UNAVAILABLE", model=model, error=type(error).__name__)
        return False


def _invoke_capture(fn, timeout):
    try:
        signature = inspect.signature(fn)
        positional = [
            parameter
            for parameter in signature.parameters.values()
            if parameter.kind
            in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(
            parameter.kind == parameter.VAR_POSITIONAL
            for parameter in signature.parameters.values()
        )
        if has_varargs or positional:
            return fn(timeout)
        return fn()
    except (TypeError, ValueError):
        try:
            return fn(timeout)
        except TypeError:
            return fn()


def _normalize_capture(result, fallback_speaker=""):
    if not result:
        return None
    if isinstance(result, bytes):
        result = result.decode("utf-8", errors="replace")
    if isinstance(result, str):
        text = result.strip()
        return (
            {"text": text[:2000], "speaker": fallback_speaker}
            if text
            else None
        )
    if not isinstance(result, dict):
        text = getattr(result, "text", None) or getattr(result, "utterance", None)
        speaker = (
            getattr(result, "speaker", None)
            or getattr(result, "speaker_name", None)
            or fallback_speaker
        )
        if text:
            return _normalize_capture({"text": text, "speaker": speaker}, fallback_speaker)
        return None

    speaker = (
        result.get("speaker")
        or result.get("speaker_name")
        or result.get("speaker_id")
        or result.get("user")
        or fallback_speaker
        or ""
    )
    for key in ("text", "utterance", "transcript", "content", "query", "asr_text"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return {"text": value.strip()[:2000], "speaker": str(speaker).strip()[:80]}
        if isinstance(value, dict):
            nested = _normalize_capture(value, str(speaker))
            if nested:
                return nested
    nested_data = result.get("data")
    if isinstance(nested_data, (dict, str)):
        return _normalize_capture(nested_data, str(speaker))
    return None


def capture_utterance(timeout):
    fn = getattr(robot, "capture_utterance", None)
    try:
        if callable(fn):
            result = _invoke_capture(fn, timeout)
        else:
            wait_fn = getattr(robot, "wait", None)
            if not callable(wait_fn):
                log_event("ASR_UNAVAILABLE", reason="no_capture_api")
                return None
            result = wait_fn("asr", timeout)
    except Exception as error:
        log_event("ASR_ERROR", error=type(error).__name__)
        return None
    return _normalize_capture(result)


class ApiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status

    @property
    def permanent(self):
        return self.status is not None and 400 <= self.status < 500 and self.status != 429


def api_request(method, path, payload=None, timeout=None):
    url = BACKEND_URL + path
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if API_TOKEN:
        headers["Authorization"] = "Bearer " + API_TOKEN
    request = urlrequest.Request(url, data=body, headers=headers, method=method)
    try:
        with urlrequest.urlopen(
            request, timeout=timeout if timeout is not None else HTTP_TIMEOUT
        ) as response:
            raw = response.read(2_000_000).decode("utf-8", errors="replace")
    except urlerror.HTTPError as error:
        message = f"HTTP {error.code}"
        try:
            data = json.loads(error.read(100_000).decode("utf-8", errors="replace"))
            message = data.get("error", {}).get("message") or message
        except Exception:
            pass
        raise ApiError(message, status=error.code) from error
    except (urlerror.URLError, TimeoutError, OSError) as error:
        raise ApiError("无法连接 Yuan Note 后端", status=None) from error
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ApiError("Yuan Note 后端返回了无效数据") from error
    if not isinstance(data, dict):
        raise ApiError("Yuan Note 后端返回格式不正确")
    return data


def queue_outbox(method, path, payload):
    record = {
        "method": method,
        "path": path,
        "payload": payload or {},
        "queued_at": datetime.now().isoformat(timespec="seconds"),
    }
    outbox = Path(OUTBOX_PATH)
    try:
        outbox.parent.mkdir(parents=True, exist_ok=True)
        with outbox.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        try:
            os.chmod(outbox, 0o600)
        except OSError:
            pass
        log_event("OUTBOX_QUEUED", method=method, path=path)
        return True
    except OSError as error:
        log_event("OUTBOX_ERROR", error=type(error).__name__)
        return False


def flush_outbox():
    outbox = Path(OUTBOX_PATH)
    if not outbox.is_file():
        return 0
    try:
        lines = outbox.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        log_event("OUTBOX_READ_ERROR", error=type(error).__name__)
        return 0
    if not lines:
        return 0
    remaining = []
    flushed = 0
    stop = False
    for raw_line in lines:
        if stop:
            remaining.append(raw_line)
            continue
        try:
            record = json.loads(raw_line)
            method = record["method"]
            path = record["path"]
            payload = record.get("payload") or {}
        except (json.JSONDecodeError, KeyError, TypeError):
            log_event("OUTBOX_DROP", reason="invalid_line")
            continue
        try:
            api_request(method, path, payload if method != "GET" else None)
            flushed += 1
        except ApiError as error:
            if error.permanent:
                log_event("OUTBOX_DROP", status=error.status, path=path)
            else:
                remaining.append(raw_line)
                stop = True
        except Exception:
            remaining.append(raw_line)
            stop = True
    try:
        if remaining:
            temporary = outbox.with_suffix(outbox.suffix + ".tmp")
            temporary.write_text("\n".join(remaining) + "\n", encoding="utf-8")
            os.replace(temporary, outbox)
            try:
                os.chmod(outbox, 0o600)
            except OSError:
                pass
        else:
            outbox.unlink(missing_ok=True)
    except OSError as error:
        log_event("OUTBOX_WRITE_ERROR", error=type(error).__name__)
    if flushed:
        log_event("OUTBOX_FLUSHED", count=flushed)
    return flushed


def post_note(text, speaker="", source="robot"):
    payload = {
        "text": text,
        "speaker": speaker,
        "source": source,
        "client_id": uuid.uuid4().hex,
    }
    try:
        data = api_request("POST", "/api/notes", payload)
        return {"ok": True, "queued": False, "data": data}
    except ApiError as error:
        if error.permanent:
            return {"ok": False, "error": error.message if hasattr(error, "message") else str(error)}
        if queue_outbox("POST", "/api/notes", payload):
            return {
                "ok": True,
                "queued": True,
                "feedback": "网络暂时不可用，这条记录已先保存在机器人本地，稍后会自动同步。",
            }
        return {"ok": False, "error": "网络不可用，而且本地暂存失败，请稍后再试。"}


def post_meeting(title, lines, source="robot"):
    payload = {
        "title": title,
        "lines": lines,
        "source": source,
        "client_id": uuid.uuid4().hex,
    }
    try:
        data = api_request("POST", "/api/meetings", payload)
        return {"ok": True, "queued": False, "data": data}
    except ApiError as error:
        if error.permanent:
            return {"ok": False, "error": str(error)}
        if queue_outbox("POST", "/api/meetings", payload):
            return {
                "ok": True,
                "queued": True,
                "feedback": "网络暂时不可用，本次会议已保存在机器人本地，稍后会自动同步。",
            }
        return {"ok": False, "error": "网络不可用，而且本地暂存失败，请稍后再试。"}


def get_due_notes():
    try:
        data = api_request("GET", "/api/due")
        return data.get("items") or []
    except ApiError:
        return None


def mark_reminded(note_id):
    path = f"/api/notes/{int(note_id)}/reminded"
    try:
        api_request("POST", path, {})
    except ApiError as error:
        if not error.permanent:
            queue_outbox("POST", path, {})


def request_approach(note):
    """Ask an optional external navigation bridge to approach before speaking."""
    if not APPROACH_URL:
        return False
    payload = {
        "event": "yuan_note.reminder.approach",
        "note_id": note.get("id"),
        "task": note.get("task", ""),
        "due_at": note.get("due_at"),
        "due_display": note.get("due_display", ""),
        "target": APPROACH_TARGET,
        "speaker": note.get("speaker", ""),
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if APPROACH_TOKEN:
        headers["Authorization"] = "Bearer " + APPROACH_TOKEN
    request = urlrequest.Request(
        APPROACH_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlrequest.urlopen(request, timeout=min(HTTP_TIMEOUT, 8.0)) as response:
            raw = response.read(100_000).decode("utf-8", errors="replace")
        try:
            result = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            result = {}
        arrived = bool(result.get("arrived")) if isinstance(result, dict) else False
        log_event("APPROACH", accepted=True, arrived=arrived)
        return arrived
    except Exception as error:
        log_event("APPROACH_UNAVAILABLE", error=type(error).__name__)
        return False


def process_due_notes(notes, announced_ids, model):
    spoken_any = False
    for note in notes:
        note_id = note.get("id")
        if note_id is None or note_id in announced_ids:
            continue
        task = str(note.get("task") or "").strip()
        if not task:
            continue
        arrived = request_approach(note)
        if arrived:
            text = f"提醒时间到了，我来提醒你：{task}。完成后可以在手机上勾选。"
        else:
            text = f"提醒时间到了：{task}。完成后可以在手机上勾选。"
        spoken = say(text)
        announced_ids.add(note_id)
        if spoken:
            mark_reminded(note_id)
            spoken_any = True
        log_event("REMINDER", note_id=note_id, spoken=bool(spoken))
    if spoken_any:
        play_confirm_motion(model)
    return spoken_any


def show_overview():
    try:
        overview = api_request("GET", "/api/overview")
        notes = api_request("GET", "/api/notes?status=pending").get("items") or []
    except ApiError as error:
        say("暂时无法连接 Yuan Note 服务，请检查网络。")
        log_event("OVERVIEW_FAILED", status=error.status)
        return False
    pending = int(overview.get("pending") or 0)
    overdue = int(overview.get("overdue") or 0)
    if pending == 0:
        say("当前没有待办事项。")
        return True
    message = f"当前共有 {pending} 项待办"
    if overdue:
        message += f"，其中 {overdue} 项已经到时间"
    message += "。"
    for note in notes[:3]:
        task = str(note.get("task") or "").strip()
        if task:
            due = note.get("due_display") or ""
            message += f"{task}"
            if due and note.get("due_at"):
                message += f"，{due}"
            message += "；"
    say(message)
    return True


def strip_wake(text):
    cleaned = text.strip()
    while True:
        updated = WAKE_RE.sub("", cleaned, count=1).strip()
        if updated == cleaned:
            return cleaned
        cleaned = updated


def split_speaker(captured):
    speaker = str(captured.get("speaker") or "").strip()
    text = str(captured.get("text") or "").strip()
    if speaker or not text:
        return speaker[:60], text
    match = SPEAKER_RE.match(text)
    if match:
        name = match.group("name").strip()
        content = match.group("text").strip()
        if name not in NON_NAMES and content:
            return name[:60], content
    return "", text


def is_stop_command(text):
    normalized = strip_wake(text)
    return bool(
        STOP_RE.match(normalized)
        or normalized in ("结束会议", "会议结束", "停止记录", "退出会议")
    )


def run_note_flow(model, initial_text=None, initial_speaker=""):
    if initial_text is None:
        say("请说需要记录的事项，例如，提醒我下午三点去健身。")
        captured = capture_utterance(CAPTURE_TIMEOUT)
        if not captured:
            say("没有听清，请稍后再试。")
            return False
        text = captured["text"]
        speaker = captured.get("speaker", "")
    else:
        text = initial_text
        speaker = initial_speaker

    if RECORD_ONLY_RE.match(strip_wake(text)):
        say("请说具体要记录的事情。")
        captured = capture_utterance(CAPTURE_TIMEOUT)
        if not captured:
            say("没有听清，本次没有记录。")
            return False
        text = captured["text"]
        speaker = captured.get("speaker", "")

    result = post_note(text, speaker)
    if not result.get("ok"):
        say(result.get("error") or "记录失败，请稍后重试。")
        return False
    if result.get("queued"):
        say(result["feedback"])
    else:
        say(result.get("data", {}).get("feedback") or "已记录。")
    play_confirm_motion(model)
    return True


def run_meeting_flow(model, initial_title=""):
    title = re.sub(r"^(?:主题是|主题为)[，,\s]*", "", initial_title.strip())
    say("会议记录已开始。请逐段发言，结束时说，结束会议。")
    if title:
        say(f"本次会议主题是，{title}。")
    lines = []
    started = time.monotonic()
    deadline = started + MEETING_SESSION_SECONDS
    empty_rounds = 0
    while (
        time.monotonic() < deadline
        and len(lines) < MEETING_MAX_SEGMENTS
    ):
        remaining = max(0.05, deadline - time.monotonic())
        captured = capture_utterance(min(CAPTURE_TIMEOUT, remaining))
        if not captured:
            empty_rounds += 1
            if empty_rounds >= 3 and not lines:
                break
            wait_seconds(min(1.0, max(0.02, deadline - time.monotonic())))
            continue
        empty_rounds = 0
        raw_text = str(captured.get("text") or "").strip()
        if not raw_text:
            continue
        if is_stop_command(raw_text):
            break
        speaker, text = split_speaker(captured)
        if not text:
            continue
        lines.append({"speaker": speaker, "text": text})
        log_event(
            "MEETING_LINE",
            index=len(lines),
            speaker=bool(speaker),
            chars=len(text),
        )
    if not lines:
        say("本次会议没有记录到发言。")
        return False
    if not title:
        title = f"会议记录 {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    result = post_meeting(title, lines)
    if not result.get("ok"):
        say(result.get("error") or "会议保存失败，请稍后重试。")
        return False
    if result.get("queued"):
        say(result["feedback"])
    else:
        say(f"会议记录已保存，共 {len(lines)} 段发言。手机端已生成会议文档。")
    play_confirm_motion(model)
    return True


def handle_command(captured, model, announced_ids):
    raw_text = str(captured.get("text") or "").strip()
    speaker = str(captured.get("speaker") or "").strip()
    if not raw_text:
        return None
    has_wake_word = bool(WAKE_RE.match(raw_text))
    normalized = strip_wake(raw_text)
    if is_stop_command(normalized):
        return "exit"
    if OVERVIEW_RE.match(normalized) or normalized in ("今天有什么", "有什么提醒"):
        show_overview()
        return "ok"
    meeting_match = MEETING_RE.match(normalized)
    if meeting_match:
        title = (meeting_match.group("title") or "").strip()
        run_meeting_flow(model, title)
        return "ok"
    if GUARD_RE.match(normalized) or normalized in ("守护模式", "提醒守护"):
        say("提醒守护正在进行中。我会在事项到期时提醒你。")
        return "ok"
    if RECORD_ONLY_RE.match(normalized):
        run_note_flow(model, initial_text=raw_text, initial_speaker=speaker)
        return "ok"
    if NOTE_CUE_RE.search(normalized):
        run_note_flow(model, initial_text=raw_text, initial_speaker=speaker)
        return "ok"
    if (
        has_wake_word
        and len(normalized) >= 2
        and not SMALL_TALK_RE.match(normalized)
        and not normalized.endswith(("?", "？"))
    ):
        # A wake-word utterance inside the Yuan_Note menu is treated as dictated
        # note content even if the user omits "记一下".
        run_note_flow(model, initial_text=raw_text, initial_speaker=speaker)
        return "ok"
    return None


def run_companion(model):
    say("Yuan Note 已启动。可以让我记录提醒、开始会议、查看清单，或者进入提醒守护。")
    started = time.monotonic()
    deadline = started + HOME_SESSION_SECONDS
    announced_ids = set()
    next_due_check = started
    warned = False
    while time.monotonic() < deadline:
        now = time.monotonic()
        if now >= next_due_check:
            due = get_due_notes()
            if due is None:
                if not warned:
                    say("暂时无法连接 Yuan Note 服务，我会继续重试。")
                    warned = True
            else:
                warned = False
                process_due_notes(due, announced_ids, model)
            next_due_check = time.monotonic() + POLL_SECONDS
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        captured = capture_utterance(min(CAPTURE_TIMEOUT, remaining))
        if captured:
            action = handle_command(captured, model, announced_ids)
            if action == "exit":
                break
        else:
            wait_seconds(min(POLL_SECONDS, max(0.03, deadline - time.monotonic())))
    say("Yuan Note 本次运行结束。")


def run_reminder_mode(model):
    say("提醒守护已启动。我会在事项到期时进行语音提醒。")
    deadline = time.monotonic() + REMINDER_SESSION_SECONDS
    announced_ids = set()
    warned = False
    while time.monotonic() < deadline:
        due = get_due_notes()
        if due is None:
            if not warned:
                say("暂时无法连接 Yuan Note 服务，我会继续重试。")
                warned = True
        else:
            warned = False
            process_due_notes(due, announced_ids, model)
        wait_seconds(min(POLL_SECONDS, max(0.02, deadline - time.monotonic())))
    say("本次提醒守护结束。")


def main():
    model = detect_robot_family()
    log_event("YUAN_NOTE_START", mode=MODE, model=model)
    if not BACKEND_URL or "192.168.1.100" in BACKEND_URL:
        log_event("CONFIG_WARN", reason="edit_DEF_BACKEND_URL_for_real_robot")
    flush_outbox()
    if MODE == "note":
        run_note_flow(model)
    elif MODE == "meeting":
        run_meeting_flow(model, "")
    elif MODE == "reminder":
        run_reminder_mode(model)
    elif MODE == "overview":
        show_overview()
    elif MODE in ("menu", "companion", "home"):
        run_companion(model)
    else:
        log_event("MODE_WARN", value=safe_short(MODE))
        run_companion(model)
    log_event("YUAN_NOTE_DONE", model=model)


if __name__ == "__main__":
    main()
