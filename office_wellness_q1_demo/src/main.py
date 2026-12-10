#!/usr/bin/env python3
"""Sequential live-demo version of the office guardian skill."""

import os
import time
from datetime import datetime


DEMO_PAUSE_SECONDS = 2
STRETCH_ANIMATION = 3010
SHOULDER_ANIMATION = 3004
NECK_ANIMATION = 3001
ENCOURAGE_ANIMATION = 3008


def _env_number(name, default, minimum=0.1):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return max(minimum, float(raw))
    except ValueError:
        print(f"WARN invalid {name}={raw!r}; using {default}", flush=True)
        return default


PAUSE_SECONDS = _env_number(
    "WELLNESS_DEMO_PAUSE_SECONDS", DEMO_PAUSE_SECONDS
)


def stamp():
    return datetime.now().strftime("%H:%M:%S")


def say(text):
    print(f"[{stamp()}] SAY {text}", flush=True)
    robot.play_tts(text)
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


def wait_seconds(seconds):
    robot.wait("time", seconds)


def play_stage_motion(stage):
    try:
        if stage == "stretch":
            accepted = robot.motion.preset("伸懒腰")
        elif stage == "shoulder":
            accepted = robot.motion.preset("挥手")
        elif stage == "neck":
            accepted = robot.motion.preset("开心")
        else:
            accepted = robot.motion.preset("任务完成")
    except Exception:
        fallback_ids = {
            "stretch": STRETCH_ANIMATION,
            "shoulder": SHOULDER_ANIMATION,
            "neck": NECK_ANIMATION,
            "finish": ENCOURAGE_ANIMATION,
        }
        accepted = robot.play_animation(
            fallback_ids[stage],
            interrupt=True,
        )
    print(
        f"[{stamp()}] MOTION {stage} accepted={bool(accepted)}",
        flush=True,
    )
    wait_seconds(PAUSE_SECONDS)


def main():
    print(f"[{stamp()}] DEMO_START", flush=True)
    say("办公守护者现场演示开始。接下来依次展示三项核心功能。")

    print(f"[{stamp()}] CORE_DEMO_1 EYE_REST", flush=True)
    say(
        "功能一，护眼提醒。正式使用时，每四十五分钟提醒一次，"
        "请把视线移开屏幕，看向大约六米外，保持二十秒。"
    )
    wait_seconds(PAUSE_SECONDS)

    print(f"[{stamp()}] CORE_DEMO_2 WATER", flush=True)
    say(
        "功能二，喝水提醒。正式使用时每小时提醒一次，"
        "水杯由使用者自行拿取和倒水。"
    )
    wait_seconds(PAUSE_SECONDS)

    print(f"[{stamp()}] CORE_DEMO_3 STAND_AND_MOVE", flush=True)
    say(
        "功能三，起身操。正式使用时每两小时提醒一次，"
        "现场快速演示伸懒腰、肩部活动、颈部放松和完成反馈。"
    )
    say("先伸个懒腰。双手向上，慢慢伸展。")
    play_stage_motion("stretch")
    say("现在放松肩膀，向前和向后做肩部绕环。")
    play_stage_motion("shoulder")
    say("最后轻轻向左、向右转头，放松颈部。")
    play_stage_motion("neck")
    play_stage_motion("finish")
    say("三项核心功能演示完成。")
    print(f"[{stamp()}] DEMO_DONE", flush=True)


if __name__ == "__main__":
    main()

