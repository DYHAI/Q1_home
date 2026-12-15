#!/usr/bin/env python3
"""HTTP backend and mobile summary page for Yuan_Note."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import socket
import socketserver
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from .llm import LLMClient, LLMError
from .parser import (
    DEFAULT_TIMEZONE,
    ParseError,
    format_note_feedback,
    get_timezone,
    normalize_llm_meeting,
    normalize_llm_note,
    now_in_timezone,
    parse_iso_datetime,
    parse_note,
    summarize_meeting_fallback,
)
from .settings import RobotSettingsStore, SettingsError
from .store import YuanNoteStore, to_utc_iso


APP_VERSION = "0.2.0"
MAX_JSON_BYTES = 512 * 1024
_SOURCE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


class ValidationError(ValueError):
    """Input failed request validation."""

    def __init__(self, message: str, code: str = "invalid_request") -> None:
        super().__init__(message)
        self.code = code


class NotFoundError(LookupError):
    """Requested resource does not exist."""


def _clean_optional_text(
    value: Any,
    field: str,
    max_length: int,
    default: str = "",
) -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValidationError(f"{field} 必须是字符串")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{field} 不能超过 {max_length} 个字符")
    return cleaned


def _clean_required_text(value: Any, field: str, max_length: int) -> str:
    cleaned = _clean_optional_text(value, field, max_length)
    if not cleaned:
        raise ValidationError(f"{field} 不能为空")
    return cleaned


def _clean_source(value: Any) -> str:
    if value is None:
        return "robot"
    if not isinstance(value, str):
        raise ValidationError("source 必须是字符串")
    cleaned = value.strip().lower()
    if not _SOURCE_RE.fullmatch(cleaned):
        raise ValidationError("source 只能包含字母、数字、下划线和短横线")
    return cleaned


def _clean_client_id(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError("client_id 必须是字符串")
    cleaned = value.strip()
    if not cleaned:
        return None
    if not _CLIENT_ID_RE.fullmatch(cleaned):
        raise ValidationError("client_id 格式不正确")
    return cleaned


class YuanNoteApplication:
    """Business logic independent from the HTTP transport."""

    def __init__(
        self,
        store: YuanNoteStore,
        llm: LLMClient | None = None,
        timezone_name: str = DEFAULT_TIMEZONE,
        token: str = "",
        clock: Callable[[], datetime] | None = None,
        settings_store: RobotSettingsStore | None = None,
    ) -> None:
        self.store = store
        self.llm = llm
        self.timezone_name = timezone_name
        self.token = token.strip()
        self._clock = clock
        self.settings_store = settings_store

    def now(self) -> datetime:
        if self._clock is None:
            return datetime.now(get_timezone(self.timezone_name))
        value = self._clock()
        if value.tzinfo is None:
            return value.replace(tzinfo=get_timezone(self.timezone_name))
        return value.astimezone(get_timezone(self.timezone_name))

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "service": "yuan-note-service",
            "version": APP_VERSION,
            "time": self.now().isoformat(timespec="seconds"),
            "timezone": self.timezone_name,
            "llm_enabled": bool(self.llm and getattr(self.llm, "available", False)),
            "auth_enabled": bool(self.token),
        }

    def _parse_note_with_optional_llm(
        self, raw_text: str, local_now: datetime
    ) -> dict[str, Any]:
        if self.llm is not None and getattr(self.llm, "available", False):
            try:
                candidate = self.llm.parse_note(
                    raw_text, local_now, self.timezone_name
                )
                return normalize_llm_note(
                    raw_text, candidate, local_now, self.timezone_name
                )
            except (LLMError, ParseError, ValueError, TypeError) as error:
                print(
                    f"[yuan_note] LLM note parse unavailable ({type(error).__name__}); "
                    "falling back to local rules",
                    file=sys.stderr,
                )
        return parse_note(raw_text, local_now, self.timezone_name)

    def create_note(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_text = _clean_required_text(
            payload.get("text") or payload.get("utterance") or payload.get("transcript"),
            "text",
            2000,
        )
        source = _clean_source(payload.get("source", "robot"))
        speaker = _clean_optional_text(payload.get("speaker"), "speaker", 80)
        client_id = _clean_client_id(payload.get("client_id"))
        local_now = self.now()

        if client_id:
            existing = self.store.get_note_by_client_id(client_id)
            if existing is not None:
                refreshed = self.store.get_note(existing["id"], local_now) or existing
                return {
                    "note": refreshed,
                    "created": False,
                    "parsed_by": "deduplicated",
                    "feedback": format_note_feedback(refreshed),
                }

        try:
            parsed = self._parse_note_with_optional_llm(raw_text, local_now)
        except ParseError as error:
            raise ValidationError(str(error), "unparseable_note") from error

        due_at_utc: str | None = None
        if parsed.get("due_at"):
            due_dt = parse_iso_datetime(parsed["due_at"], self.timezone_name)
            due_at_utc = to_utc_iso(due_dt)

        note, created = self.store.create_note(
            task=str(parsed["task"]).strip(),
            original_text=raw_text,
            due_at_utc=due_at_utc,
            due_display=str(parsed.get("due_display") or "未设置时间"),
            priority=str(parsed.get("priority") or "normal"),
            tags=list(parsed.get("tags") or []),
            source=source,
            speaker=speaker,
            client_id=client_id,
            now=local_now,
        )
        return {
            "note": note,
            "created": created,
            "parsed_by": "deduplicated" if not created else parsed.get("parser", "rules"),
            "feedback": format_note_feedback(note),
        }

    def list_notes(self, status: str) -> dict[str, Any]:
        if status not in ("all", "pending", "completed", "due"):
            raise ValidationError("status 只能是 all、pending、completed 或 due")
        items = self.store.list_notes(status, self.now())
        return {"items": items, "count": len(items)}

    def get_note(self, note_id: int) -> dict[str, Any]:
        note = self.store.get_note(note_id, self.now())
        if note is None:
            raise NotFoundError("事项不存在")
        return {"note": note}

    def complete_note(self, note_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        completed = payload.get("completed", True)
        if not isinstance(completed, bool):
            raise ValidationError("completed 必须是布尔值")
        note = self.store.complete_note(note_id, completed, self.now())
        if note is None:
            raise NotFoundError("事项不存在")
        feedback = (
            f"已完成：{note['task']}。"
            if completed
            else f"已恢复为待办：{note['task']}。"
        )
        return {"note": note, "feedback": feedback}

    def mark_reminded(self, note_id: int) -> dict[str, Any]:
        note, changed = self.store.mark_reminded(note_id, self.now())
        if note is None:
            raise NotFoundError("事项不存在")
        return {"note": note, "marked": changed}

    def due_notes(self, at_value: str | None) -> dict[str, Any]:
        if at_value:
            try:
                at = parse_iso_datetime(at_value, self.timezone_name)
            except ValueError as error:
                raise ValidationError("at 必须是有效的 ISO 8601 时间") from error
        else:
            at = self.now()
        items = self.store.due_notes(at.astimezone(timezone.utc))
        return {
            "items": items,
            "count": len(items),
            "at": to_utc_iso(at),
        }

    def overview(self) -> dict[str, Any]:
        local_now = self.now()
        data = self.store.overview(local_now)
        data["server_time"] = local_now.isoformat(timespec="seconds")
        data["timezone"] = self.timezone_name
        return data

    def settings_snapshot(self) -> dict[str, Any]:
        if self.settings_store is None:
            raise NotFoundError("当前服务未启用机器人本地设置")
        return {
            "ok": True,
            "robot_name": socket.gethostname(),
            "version": APP_VERSION,
            "timezone": self.timezone_name,
            "auth_enabled": bool(self.token),
            "llm": self.settings_store.llm_snapshot(),
        }

    def update_llm_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.settings_store is None:
            raise NotFoundError("当前服务未启用机器人本地设置")
        try:
            snapshot = self.settings_store.update_llm(
                base_url=payload.get("base_url", ""),
                model=payload.get("model", ""),
                api_key=payload.get("api_key"),
                clear_api_key=payload.get("clear_api_key", False),
            )
        except SettingsError as error:
            raise ValidationError(str(error), "invalid_llm_settings") from error
        self.llm = self.settings_store.build_llm_client()
        return {
            "ok": True,
            "llm": snapshot,
            "message": "大模型配置已保存",
        }

    def test_llm_connection(self) -> dict[str, Any]:
        if self.settings_store is None:
            raise NotFoundError("当前服务未启用机器人本地设置")
        if self.llm is None or not getattr(self.llm, "available", False):
            raise ValidationError("尚未配置大模型 Base URL 和模型名称", "llm_not_configured")
        try:
            result = self.llm.test_connection()
        except (LLMError, ValueError, TypeError) as error:
            raise ValidationError(
                f"大模型连接测试失败：{error}", "llm_test_failed"
            ) from error
        return {"ok": True, "result": result}

    def _summarize_with_optional_llm(
        self,
        title: str,
        lines: list[dict[str, str]],
        local_now: datetime,
    ) -> dict[str, Any]:
        if self.llm is not None and getattr(self.llm, "available", False):
            try:
                candidate = self.llm.summarize_meeting(
                    title, lines, local_now, self.timezone_name
                )
                return normalize_llm_meeting(
                    title, lines, candidate, local_now, self.timezone_name
                )
            except (LLMError, ParseError, ValueError, TypeError) as error:
                print(
                    f"[yuan_note] LLM meeting summary unavailable ({type(error).__name__}); "
                    "falling back to local rules",
                    file=sys.stderr,
                )
        return summarize_meeting_fallback(
            title, lines, local_now, self.timezone_name
        )

    def create_meeting(self, payload: dict[str, Any]) -> dict[str, Any]:
        title = _clean_optional_text(payload.get("title"), "title", 120)
        source = _clean_source(payload.get("source", "robot"))
        client_id = _clean_client_id(payload.get("client_id"))
        raw_lines = payload.get("lines")
        if not isinstance(raw_lines, list) or not raw_lines:
            raise ValidationError("lines 必须是非空发言数组")
        if len(raw_lines) > 300:
            raise ValidationError("单次会议最多提交 300 段发言")

        lines: list[dict[str, str]] = []
        total_chars = 0
        for index, item in enumerate(raw_lines, start=1):
            if isinstance(item, str):
                speaker = ""
                text = item.strip()
            elif isinstance(item, dict):
                speaker = _clean_optional_text(
                    item.get("speaker"), f"lines[{index}].speaker", 60
                )
                text = _clean_optional_text(
                    item.get("text"), f"lines[{index}].text", 2000
                )
            else:
                raise ValidationError(f"lines[{index}] 格式不正确")
            if not text:
                continue
            total_chars += len(text)
            if total_chars > 60000:
                raise ValidationError("会议文本总长度不能超过 60000 个字符")
            lines.append({"speaker": speaker, "text": text})
        if not lines:
            raise ValidationError("会议中没有有效发言")

        local_now = self.now()
        if client_id:
            existing = self.store.get_meeting_by_client_id(client_id)
            if existing is not None:
                return {
                    "meeting": existing,
                    "created": False,
                    "parsed_by": "deduplicated",
                }

        summary = self._summarize_with_optional_llm(title, lines, local_now)
        meeting, created = self.store.create_meeting(
            title=str(summary["title"]),
            summary=str(summary["summary"]),
            decisions=list(summary.get("decisions") or []),
            action_items=list(summary.get("action_items") or []),
            participants=list(summary.get("participants") or []),
            transcript=list(summary.get("transcript") or lines),
            source=source,
            client_id=client_id,
            now=local_now,
        )
        return {
            "meeting": meeting,
            "created": created,
            "parsed_by": "deduplicated" if not created else summary.get("parser", "rules"),
        }

    def list_meetings(self) -> dict[str, Any]:
        items = self.store.list_meetings()
        return {"items": items, "count": len(items)}


class YuanNoteHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler: type[BaseHTTPRequestHandler],
        app: YuanNoteApplication,
    ) -> None:
        self.app = app
        super().__init__(server_address, request_handler)

    def server_bind(self) -> None:
        # HTTPServer.server_bind performs a reverse-DNS lookup via
        # socket.getfqdn(). That lookup can stall for seconds on an isolated
        # home Wi-Fi network, so bind the TCP socket without blocking on DNS.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


class YuanNoteRequestHandler(BaseHTTPRequestHandler):
    server_version = "YuanNoteService/0.2"
    sys_version = ""

    @property
    def app(self) -> YuanNoteApplication:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        stamp = time.strftime("%H:%M:%S")
        print(f"[{stamp}] {format % args}", file=sys.stderr, flush=True)

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_error(
        self, status: int, code: str, message: str, headers: dict[str, str] | None = None
    ) -> None:
        if status == 204:
            self.send_response(204)
            self._security_headers()
            self.end_headers()
            return
        body = json.dumps(
            {"error": {"code": code, "message": message}},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_static_index(self) -> None:
        candidates = (
            Path(__file__).resolve().parent / "static" / "index.html",
            Path(__file__).resolve().parent.parent / "resource" / "index.html",
            Path(__file__).resolve().parent.parent.parent / "resource" / "index.html",
        )
        body = None
        for index_file in candidates:
            try:
                body = index_file.read_bytes()
                break
            except OSError:
                continue
        if body is None:
            self._send_error(500, "static_missing", "手机页面文件缺失")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        )
        self._security_headers()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _is_authorized(self) -> bool:
        expected = self.app.token
        if not expected:
            return True
        supplied = self.headers.get("X-Yuan-Note-Token", "").strip()
        authorization = self.headers.get("Authorization", "").strip()
        if not supplied and authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        return bool(supplied) and hmac.compare_digest(supplied, expected)

    def _require_auth(self) -> bool:
        if self._is_authorized():
            return True
        self._send_error(
            401,
            "unauthorized",
            "需要 Yuan_Note 访问令牌",
            {"WWW-Authenticate": 'Bearer realm="yuan-note"'},
        )
        return False

    def _read_json(self) -> dict[str, Any]:
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip()
        if content_type and content_type.lower() != "application/json":
            raise ValidationError("Content-Type 必须是 application/json", "unsupported_media")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return {}
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValidationError("Content-Length 无效") from error
        if length < 0 or length > MAX_JSON_BYTES:
            raise ValidationError("请求体过大", "payload_too_large")
        if length == 0:
            return {}
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValidationError("请求体不是有效的 UTF-8 JSON") from error
        if not isinstance(payload, dict):
            raise ValidationError("JSON 请求体必须是对象")
        return payload

    def _handle_exception(self, error: Exception) -> None:
        if isinstance(error, ValidationError):
            status = 413 if error.code == "payload_too_large" else 400
            self._send_error(status, error.code, str(error))
        elif isinstance(error, NotFoundError):
            self._send_error(404, "not_found", str(error))
        else:
            print(f"[yuan_note] unexpected request error ({type(error).__name__})", file=sys.stderr)
            self._send_error(500, "internal_error", "服务内部错误，请查看服务端日志")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        try:
            if path in ("/", "/index.html"):
                self._send_static_index()
                return
            if path == "/favicon.ico":
                self._send_error(204, "no_content", "")
                return
            if path == "/api/health":
                self._send_json(200, self.app.health())
                return
            if path.startswith("/api/") and not self._require_auth():
                return
            if path == "/api/settings":
                self._send_json(200, self.app.settings_snapshot())
                return
            if path == "/api/overview":
                self._send_json(200, self.app.overview())
                return
            if path == "/api/notes":
                status = (query.get("status") or ["pending"])[0].strip().lower()
                self._send_json(200, self.app.list_notes(status))
                return
            note_match = re.fullmatch(r"/api/notes/(\d+)", path)
            if note_match:
                self._send_json(200, self.app.get_note(int(note_match.group(1))))
                return
            if path == "/api/due":
                at_value = (query.get("at") or [""])[0].strip() or None
                self._send_json(200, self.app.due_notes(at_value))
                return
            if path == "/api/meetings":
                self._send_json(200, self.app.list_meetings())
                return
            self._send_error(404, "not_found", "接口不存在")
        except Exception as error:  # noqa: BLE001
            self._handle_exception(error)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        try:
            if path.startswith("/api/") and not self._require_auth():
                return
            payload = self._read_json()
            if path == "/api/notes":
                result = self.app.create_note(payload)
                self._send_json(201 if result.get("created") else 200, result)
                return
            complete_match = re.fullmatch(
                r"/api/notes/(\d+)/complete", path
            )
            if complete_match:
                result = self.app.complete_note(int(complete_match.group(1)), payload)
                self._send_json(200, result)
                return
            reminded_match = re.fullmatch(
                r"/api/notes/(\d+)/reminded", path
            )
            if reminded_match:
                result = self.app.mark_reminded(int(reminded_match.group(1)))
                self._send_json(200, result)
                return
            if path == "/api/meetings":
                result = self.app.create_meeting(payload)
                self._send_json(201 if result.get("created") else 200, result)
                return
            if path == "/api/settings/llm":
                result = self.app.update_llm_settings(payload)
                self._send_json(200, result)
                return
            if path == "/api/settings/llm/test":
                result = self.app.test_llm_connection()
                self._send_json(200, result)
                return
            self._send_error(404, "not_found", "接口不存在")
        except Exception as error:  # noqa: BLE001
            self._handle_exception(error)


def create_server(
    app: YuanNoteApplication, host: str = "127.0.0.1", port: int = 0
) -> YuanNoteHTTPServer:
    return YuanNoteHTTPServer((host, port), YuanNoteRequestHandler, app)


def _default_db_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "yuan_note.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--db", type=Path, default=_default_db_path(), help="SQLite 数据库路径")
    parser.add_argument(
        "--timezone",
        default=os.environ.get("YUAN_NOTE_TIMEZONE", DEFAULT_TIMEZONE),
        help="IANA 时区名称",
    )
    parser.add_argument("--token", default="", help="访问令牌；建议改用 YUAN_NOTE_API_TOKEN")
    parser.add_argument("--no-llm", action="store_true", help="强制只使用本地规则解析")
    args = parser.parse_args(argv)

    store = YuanNoteStore(args.db)
    settings_store = RobotSettingsStore(args.db.parent)
    llm = None if args.no_llm else (
        settings_store.build_llm_client() or LLMClient.from_env()
    )
    app = YuanNoteApplication(
        store=store,
        llm=llm,
        timezone_name=args.timezone,
        token=args.token or os.environ.get("YUAN_NOTE_API_TOKEN", ""),
        settings_store=None if args.no_llm else settings_store,
    )
    server = create_server(app, args.host, args.port)
    host, port = server.server_address[:2]
    print(f"Yuan_Note backend listening on http://{host}:{port}/", flush=True)
    print(f"Database: {args.db}", flush=True)
    print(
        f"Timezone: {args.timezone} | LLM: "
        f"{'on' if llm and llm.available else 'local rules'} | "
        f"Access token: {'on' if app.token else 'off'}",
        flush=True,
    )
    print(
        "Phone: open http://<this-computer-LAN-IP>:"
        f"{port}/ on the same Wi-Fi network.",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        print("\nStopping Yuan_Note backend...", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
