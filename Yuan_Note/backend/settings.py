"""Persistent local runtime settings for Yuan_Note."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .llm import LLMClient


class SettingsError(ValueError):
    """Raised when runtime model settings are invalid."""


class RobotSettingsStore:
    """Store LLM configuration in a permission-restricted JSON file."""

    def __init__(
        self,
        data_dir: str | Path,
        default_llm_timeout: float = 15.0,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.data_dir, 0o700)
        except OSError:
            pass
        self.path = self.data_dir / "settings.json"
        self.default_llm_timeout = max(1.0, float(default_llm_timeout))
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {}
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _save(self, payload: dict[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.data_dir,
            prefix="settings-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            temporary = Path(handle.name)
        try:
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _clean_text(value: Any, field: str, max_length: int) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise SettingsError(f"{field} 必须是字符串")
        cleaned = value.strip()
        if len(cleaned) > max_length:
            raise SettingsError(f"{field} 不能超过 {max_length} 个字符")
        return cleaned

    @staticmethod
    def _validate_base_url(value: str) -> str:
        if not value:
            return ""
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise SettingsError("Base URL 必须是有效的 http:// 或 https:// 地址")
        if parsed.username or parsed.password:
            raise SettingsError("Base URL 不能包含用户名或密码")
        return value.rstrip("/")

    def llm_snapshot(self) -> dict[str, Any]:
        with self._lock:
            llm = self._load().get("llm", {})
            if not isinstance(llm, dict):
                llm = {}
            return {
                "base_url": str(llm.get("base_url") or ""),
                "model": str(llm.get("model") or ""),
                "has_api_key": bool(str(llm.get("api_key") or "")),
                "updated_at": llm.get("updated_at"),
            }

    def llm_values(self) -> dict[str, Any]:
        with self._lock:
            llm = self._load().get("llm", {})
            if not isinstance(llm, dict):
                llm = {}
            return {
                "base_url": str(llm.get("base_url") or ""),
                "model": str(llm.get("model") or ""),
                "api_key": str(llm.get("api_key") or ""),
                "updated_at": llm.get("updated_at"),
            }

    def update_llm(
        self,
        *,
        base_url: Any,
        model: Any,
        api_key: Any,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        clean_base_url = self._validate_base_url(
            self._clean_text(base_url, "Base URL", 500)
        )
        clean_model = self._clean_text(model, "模型名称", 200)
        if bool(clean_base_url) != bool(clean_model):
            raise SettingsError("Base URL 和模型名称必须同时填写，或同时留空")
        clean_key = self._clean_text(api_key, "API Key", 1000)
        if not isinstance(clear_api_key, bool):
            raise SettingsError("clear_api_key 必须是布尔值")

        with self._lock:
            payload = self._load()
            previous = payload.get("llm", {})
            if not isinstance(previous, dict):
                previous = {}
            stored_key = "" if clear_api_key else str(previous.get("api_key") or "")
            if clean_key:
                stored_key = clean_key
            updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            payload["llm"] = {
                "base_url": clean_base_url,
                "model": clean_model,
                "api_key": stored_key,
                "updated_at": updated_at,
            }
            self._save(payload)
            return self.llm_snapshot()

    def build_llm_client(self) -> LLMClient | None:
        values = self.llm_values()
        if not values["base_url"] or not values["model"]:
            return None
        return LLMClient(
            base_url=values["base_url"],
            api_key=values["api_key"],
            model=values["model"],
            timeout=self.default_llm_timeout,
        )
