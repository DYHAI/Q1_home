#!/usr/bin/env python3
"""T1 Pro biped-only live demo."""

import time
from datetime import datetime


PAUSE_SECONDS = 2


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


def play_stage_motion(stage):
    try:
        if stage == "stretch":
            accepted = robot.motion.preset("双手开心")
        elif stage == "shoulder":
            accepted = robot.motion.preset("右手挥手")
        elif stage == "neck":
            accepted = robot.motion.preset("双手讲解")
        else:
            accepted = robot.motion.preset("双手比心")
    except Exception:
        fallback_ids = {
            "stretch": 43,
            "shoulder": 1,
            "neck": 26,
            "finish": 31,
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
    print(f"[{stamp()}] FINAL_BIPED_DEMO_START", flush=True)
    say("T1 Pro 双足专用现场演示开始。接下来依次展示三项核心功能。")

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
        "功能三，起身操。现场依次演示双手开心、右手挥手、"
        "双手讲解和双手比心。"
    )
    say("先伸展身体。")
    play_stage_motion("stretch")
    say("活动右侧手臂。")
    play_stage_motion("shoulder")
    say("做一次双手讲解动作。")
    play_stage_motion("neck")
    say("最后双手比心，完成本次演示。")
    play_stage_motion("finish")
    say("三项核心功能演示完成。")
    print(f"[{stamp()}] FINAL_BIPED_DEMO_DONE", flush=True)


if __name__ == "__main__":
    main()

