"""Start the embedded Yuan_Note HTTP service inside a robot Skill."""

from __future__ import annotations

import argparse
import os
import threading
import time
from pathlib import Path
from typing import Callable

from .parser import DEFAULT_TIMEZONE
from .server import YuanNoteApplication, create_server
from .settings import RobotSettingsStore
from .store import YuanNoteStore


def _writable_directory(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
        return True
    except OSError:
        return False


def choose_data_dir(explicit: str | Path | None = None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_value = os.environ.get("YUAN_NOTE_DATA_DIR", "").strip()
    if env_value:
        candidates.append(Path(env_value).expanduser())
    candidates.extend(
        [
            Path.home() / ".yuan_note",
            Path("/tmp/yuan_note"),
        ]
    )
    for candidate in candidates:
        if _writable_directory(candidate):
            return candidate.resolve()
    raise OSError("无法创建 Yuan_Note 本地数据目录")


class LocalRuntime:
    """Owns the embedded database, settings, HTTP API and server thread."""

    def __init__(
        self,
        *,
        data_dir: str | Path | None = None,
        host: str = "0.0.0.0",
        port: int = 8787,
        api_token: str = "",
        timezone_name: str = DEFAULT_TIMEZONE,
        default_llm_timeout: float = 15.0,
        clock: Callable | None = None,
    ) -> None:
        self.data_dir = choose_data_dir(data_dir)
        self.host = host
        self.requested_port = int(port)
        self.settings_store = RobotSettingsStore(
            self.data_dir, default_llm_timeout=default_llm_timeout
        )
        self.store = YuanNoteStore(self.data_dir / "yuan_note.db")
        self.app = YuanNoteApplication(
            store=self.store,
            llm=self.settings_store.build_llm_client(),
            timezone_name=timezone_name,
            token=api_token,
            clock=clock,
            settings_store=self.settings_store,
        )
        self.server = None
        self.thread: threading.Thread | None = None
        self.port = self.requested_port

    def start_server(self) -> int:
        if self.server is not None:
            return self.port
        self.server = create_server(self.app, self.host, self.requested_port)
        _, self.port = self.server.server_address[:2]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.3},
            name="yuan-note-http",
            daemon=True,
        )
        self.thread.start()
        return self.port

    def stop_server(self) -> None:
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        self.server = None
        self.thread = None

    def base_url(self, host: str = "127.0.0.1") -> str:
        return f"http://{host}:{self.port}"

    def close(self) -> None:
        self.stop_server()
        self.store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the embedded Yuan_Note service locally for development."
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--data-dir", default="")
    parser.add_argument(
        "--token",
        default=os.environ.get("YUAN_NOTE_LOCAL_API_TOKEN", "246810"),
    )
    parser.add_argument(
        "--timezone",
        default=os.environ.get("YUAN_NOTE_TIMEZONE", DEFAULT_TIMEZONE),
    )
    args = parser.parse_args(argv)
    runtime = LocalRuntime(
        data_dir=args.data_dir or None,
        host=args.host,
        port=args.port,
        api_token=args.token,
        timezone_name=args.timezone,
    )
    actual_port = runtime.start_server()
    print(f"Yuan_Note local service listening on http://{args.host}:{actual_port}/")
    print(f"Data directory: {runtime.data_dir}")
    print(f"Pairing code required: {'yes' if args.token else 'no'}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping Yuan_Note local service...")
    finally:
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
