#!/usr/bin/env python3
"""Sequential live-demo version of the T1 Pro office guardian skill."""

import os
import time
from datetime import datetime


DEMO_PAUSE_SECONDS = 2


def _env_number(name, default, minimum=0.1):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return max(minimum, float(raw))
    except ValueError:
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
            value = robot.get_audio_play_state().get("state", {}).get("value", 0)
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


def current_t1_form():
    try:
        value = robot.get_t1_robot_form()
    except Exception:
        return "biped"
    return "quadruped" if "quadruped" in str(value).lower() else "biped"


def animation_plan(form):
    if form == "quadruped":
        return [43, 1, 26, 7]
    return [43, 1, 26, 31]


def play_animation(anim_id):
    accepted = robot.play_animation(anim_id, interrupt=True)
    print(
        f"[{stamp()}] MOVE {anim_id} accepted={bool(accepted)}",
        flush=True,
    )
    wait_seconds(PAUSE_SECONDS)


def main():
    form = current_t1_form()
    actions = animation_plan(form)
    print(f"[{stamp()}] T1_PRO_FINAL_DEMO_START form={form}", flush=True)
    say("办公守护者 T1 Pro 现场演示开始。接下来依次展示三项核心功能。")

    print(f"[{stamp()}] CORE_DEMO_1 EYE_REST", flush=True)
    say(
        "功能一，护眼提醒。正式使用时每四十五分钟一次，"
        "请看向大约六米外，保持二十秒。"
    )
    wait_seconds(PAUSE_SECONDS)

    print(f"[{stamp()}] CORE_DEMO_2 WATER", flush=True)
    say(
        "功能二，喝水提醒。正式使用时每小时一次，"
        "水杯由使用者自行拿取和倒水。"
    )
    wait_seconds(PAUSE_SECONDS)

    print(f"[{stamp()}] CORE_DEMO_3 STAND_AND_MOVE", flush=True)
    say(
        "功能三，起身操。现场依次演示伸懒腰、肩部活动、颈部放松和完成反馈。"
    )
    say("先伸个懒腰，慢慢伸展身体。")
    play_animation(actions[0])
    say("现在放松肩膀，做肩部活动。")
    play_animation(actions[1])
    say("最后轻轻向左、向右转头，放松颈部。")
    play_animation(actions[2])
    play_animation(actions[3])
    say("三项核心功能演示完成。")
    print(f"[{stamp()}] DEMO_DONE", flush=True)


if __name__ == "__main__":
    main()

