#!/usr/bin/env python3
"""Office wellness companion for T1 Pro.

The runtime injects a global ``robot`` object. Animation IDs are selected
from the T1 action set after checking the current robot form.
"""

import os
import time
from datetime import datetime


# Production defaults. Environment overrides exist for fast local testing.
STAND_INTERVAL_MINUTES = 120
WATER_INTERVAL_MINUTES = 60
EYE_INTERVAL_MINUTES = 45
EYE_REST_SECONDS = 20
SESSION_HOURS = 8
MAX_STAND_REMINDERS = 0  # 0 means no explicit limit
MAX_WATER_REMINDERS = 0
MAX_EYE_REMINDERS = 0

STARTUP_MESSAGE = (
    "办公守护者 T1 Pro 已启动。我会每小时提醒你喝水，每两小时带你做一分钟起身操，"
    "每四十五分钟提醒你看一次远处。"
)
STAND_INTRO = (
    "你已经连续工作一段时间了。请站起来，双脚与肩同宽，"
    "离开桌面，和我一起活动一下。"
)
STRETCH_MESSAGE = (
    "先伸个懒腰。双手向上，吸气，保持三秒，然后慢慢放下。"
    "动作不舒服时请立即停止。"
)
SHOULDER_MESSAGE = (
    "现在放松肩膀，向前慢慢画五圈，再向后画五圈。不要耸肩，也不要快速甩动。"
)
NECK_MESSAGE = (
    "最后轻轻向左转头，停三秒，再向右转头，停三秒。"
    "保持肩膀放松，不要用力扳头。"
)
STAND_FINISH = (
    "一分钟起身操完成。喝几口水，活动一下手腕，再继续工作。"
)
WATER_MESSAGE = (
    "已经工作一段时间了，请喝几口水。"
    "水杯不在手边的话，先起身去接一杯。"
)
EYE_MESSAGE = (
    "护眼提醒。请把视线从屏幕移开，看向大约六米外的地方。"
    "眼睛放松，保持二十秒，也可以轻轻眨眼。"
)
EYE_FINISH = "二十秒到了，可以继续工作。"
CLOSING_MESSAGE = "本次办公守护结束。站起来活动一下，我们下次继续。"


def _env_number(name, default, minimum=0.1):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return max(minimum, float(raw))
    except ValueError:
        print(f"WARN invalid {name}={raw!r}; using {default}", flush=True)
        return default


def _env_count(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        print(f"WARN invalid {name}={raw!r}; using {default}", flush=True)
        return default


STAND_INTERVAL_SECONDS = _env_number(
    "WELLNESS_STAND_SECONDS", STAND_INTERVAL_MINUTES * 60
)
WATER_INTERVAL_SECONDS = _env_number(
    "WELLNESS_WATER_SECONDS", WATER_INTERVAL_MINUTES * 60
)
EYE_INTERVAL_SECONDS = _env_number(
    "WELLNESS_EYE_SECONDS", EYE_INTERVAL_MINUTES * 60
)
EYE_REST_WAIT_SECONDS = _env_number(
    "WELLNESS_EYE_REST_SECONDS", EYE_REST_SECONDS
)
SESSION_SECONDS = _env_number(
    "WELLNESS_SESSION_SECONDS", SESSION_HOURS * 60 * 60
)
STAND_REMINDER_LIMIT = _env_count(
    "WELLNESS_MAX_STAND_REMINDERS", MAX_STAND_REMINDERS
)
WATER_REMINDER_LIMIT = _env_count(
    "WELLNESS_MAX_WATER_REMINDERS", MAX_WATER_REMINDERS
)
EYE_REMINDER_LIMIT = _env_count(
    "WELLNESS_MAX_EYE_REMINDERS", MAX_EYE_REMINDERS
)
def current_t1_form():
    try:
        value = robot.get_t1_robot_form()
    except Exception:
        return "biped"
    text = str(value).lower()
    return "quadruped" if "quadruped" in text else "biped"


def play_stage_motion(form, stage):
    """Prefer the modern named-motion API and retain ID fallback."""
    try:
        if form == "quadruped":
            if stage == "stretch":
                accepted = robot.motion.preset("四足伸展")
            elif stage == "shoulder":
                accepted = robot.motion.preset("右手挥手")
            elif stage == "neck":
                accepted = robot.motion.preset("左手挥手")
            else:
                accepted = robot.motion.preset("四足舞蹈")
        else:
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
            "quadruped": {
                "stretch": 43,
                "shoulder": 1,
                "neck": 26,
                "finish": 7,
            },
            "biped": {
                "stretch": 43,
                "shoulder": 1,
                "neck": 26,
                "finish": 31,
            },
        }
        accepted = robot.play_animation(
            fallback_ids[form][stage],
            interrupt=True,
        )
    print(
        f"[{stamp()}] MOTION {form}/{stage} accepted={bool(accepted)}",
        flush=True,
    )


def stamp():
    return datetime.now().strftime("%H:%M:%S")


def say(text):
    """Speak one line and wait for it to finish when the runtime reports it."""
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
            # Short utterances can start and finish between polls.
            return
        time.sleep(0.12)


def wait_seconds(seconds):
    robot.wait("time", seconds)


def play_animation(anim_id, hold_seconds):
    accepted = robot.play_animation(anim_id, interrupt=True)
    print(
        f"[{stamp()}] MOVE {anim_id} accepted={bool(accepted)}",
        flush=True,
    )
    if hold_seconds:
        wait_seconds(hold_seconds)


def run_stand_reminder(round_number, include_eye=False, include_water=False):
    print(f"[{stamp()}] STAND_REMINDER round={round_number}", flush=True)
    form = current_t1_form()
    print(
        f"[{stamp()}] T1_PRO_FORM form={form}",
        flush=True,
    )
    say(STAND_INTRO)
    say(STRETCH_MESSAGE)
    play_stage_motion(form, "stretch")
    wait_seconds(6)
    say(SHOULDER_MESSAGE)
    play_stage_motion(form, "shoulder")
    wait_seconds(5)
    say(NECK_MESSAGE)
    play_stage_motion(form, "neck")
    wait_seconds(4)
    play_stage_motion(form, "finish")
    wait_seconds(4)
    if include_water:
        print(
            f"[{stamp()}] WATER_REMINDER bundled_with_stand=True",
            flush=True,
        )
    say(STAND_FINISH)
    if include_eye:
        print(
            f"[{stamp()}] EYE_REMINDER bundled_with_stand=True",
            flush=True,
        )
        say(EYE_MESSAGE)
        wait_seconds(EYE_REST_WAIT_SECONDS)
        say(EYE_FINISH)


def run_water_reminder(round_number):
    print(f"[{stamp()}] WATER_REMINDER round={round_number}", flush=True)
    say(WATER_MESSAGE)


def run_eye_reminder(round_number):
    print(f"[{stamp()}] EYE_REMINDER round={round_number}", flush=True)
    say(EYE_MESSAGE)
    wait_seconds(EYE_REST_WAIT_SECONDS)
    say(EYE_FINISH)


def max_reached(count, limit):
    return limit > 0 and count >= limit


def main():
    started = time.monotonic()
    session_deadline = started + SESSION_SECONDS
    next_stand = started + STAND_INTERVAL_SECONDS
    next_water = started + WATER_INTERVAL_SECONDS
    next_eye = started + EYE_INTERVAL_SECONDS
    stand_count = 0
    water_count = 0
    eye_count = 0

    print(
        f"[{stamp()}] T1_PRO_START form={current_t1_form()} "
        f"stand={STAND_INTERVAL_SECONDS:g}s "
        f"water={WATER_INTERVAL_SECONDS:g}s eye={EYE_INTERVAL_SECONDS:g}s "
        f"session={SESSION_SECONDS:g}s",
        flush=True,
    )
    say(STARTUP_MESSAGE)

    while time.monotonic() < session_deadline:
        if max_reached(stand_count, STAND_REMINDER_LIMIT) and max_reached(
            water_count, WATER_REMINDER_LIMIT
        ) and max_reached(eye_count, EYE_REMINDER_LIMIT):
            break

        now = time.monotonic()
        stand_due = (
            next_stand <= now
            and not max_reached(stand_count, STAND_REMINDER_LIMIT)
        )
        water_due = (
            next_water <= now
            and not max_reached(water_count, WATER_REMINDER_LIMIT)
        )
        eye_due = (
            next_eye <= now
            and not max_reached(eye_count, EYE_REMINDER_LIMIT)
        )

        if stand_due:
            stand_count += 1
            run_stand_reminder(
                stand_count,
                include_eye=eye_due,
                include_water=water_due,
            )
            next_stand += STAND_INTERVAL_SECONDS
            if water_due:
                water_count += 1
                next_water += WATER_INTERVAL_SECONDS
            if eye_due:
                eye_count += 1
                next_eye += EYE_INTERVAL_SECONDS
        elif eye_due:
            eye_count += 1
            run_eye_reminder(eye_count)
            next_eye += EYE_INTERVAL_SECONDS
        elif water_due:
            water_count += 1
            run_water_reminder(water_count)
            next_water += WATER_INTERVAL_SECONDS
        else:
            future_events = []
            if not max_reached(stand_count, STAND_REMINDER_LIMIT):
                future_events.append(next_stand)
            if not max_reached(water_count, WATER_REMINDER_LIMIT):
                future_events.append(next_water)
            if not max_reached(eye_count, EYE_REMINDER_LIMIT):
                future_events.append(next_eye)
            if not future_events:
                break
            sleep_for = min(
                1.0,
                max(0.01, min(future_events) - time.monotonic()),
                session_deadline - time.monotonic(),
            )
            time.sleep(sleep_for)

    say(CLOSING_MESSAGE)
    print(
        f"[{stamp()}] WELLNESS_SESSION_DONE "
        f"stand_reminders={stand_count} water_reminders={water_count} "
        f"eye_reminders={eye_count}",
        flush=True,
    )


if __name__ == "__main__":
    main()

