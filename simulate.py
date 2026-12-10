#!/usr/bin/env python3
"""Run the robot skill locally with an accelerated fake robot."""

import argparse
import os
import runpy
import time
from datetime import datetime
from pathlib import Path


class SimRobot:
    """Small implementation of the robot API used by the Skill."""

    def __init__(self, t1_form="quadruped") -> None:
        self.tts_active_checks = 0
        self.tts_count = 0
        self.animations = []
        self.motion_names = []
        self.t1_form = t1_form
        self.motion = SimMotionAPI(self)

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%H:%M:%S")

    def play_tts(self, text: str) -> None:
        self.tts_count += 1
        self.tts_active_checks = 1

    def play_animation(self, anim_id: int, interrupt: bool) -> bool:
        self.animations.append(anim_id)
        print(
            f"[{self._stamp()}] MOVE {anim_id} "
            f"(interrupt={interrupt}) accepted=True",
            flush=True,
        )
        return True

    def get_audio_play_state(self):
        if self.tts_active_checks:
            self.tts_active_checks -= 1
            return {"state": {"value": 1}}
        return {"state": {"value": 2}}

    def get_t1_robot_form(self):
        return self.t1_form

    def wait(self, kind: str, seconds: float) -> None:
        if kind != "time":
            raise ValueError(f"unsupported wait kind: {kind}")
        # The local simulator verifies control flow instead of real motion timing.
        time.sleep(min(0.02, max(0.0, seconds)))


class SimMotionAPI:
    def __init__(self, owner):
        self.owner = owner

    def preset(self, name):
        self.owner.motion_names.append(name)
        print(f"PRESET {name} accepted=True", flush=True)
        return True


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skill-path",
        type=Path,
        default=Path(__file__).parent / "office_wellness_q1" / "src" / "main.py",
    )
    parser.add_argument(
        "--t1-form",
        choices=("quadruped", "biped"),
        default="quadruped",
    )
    parser.add_argument("--stand-seconds", type=int, default=2)
    parser.add_argument("--water-seconds", type=int, default=1)
    parser.add_argument("--eye-seconds", type=int, default=1)
    parser.add_argument("--eye-rest-seconds", type=int, default=1)
    parser.add_argument("--session-seconds", type=int, default=5)
    parser.add_argument("--max-stand", type=int, default=1)
    parser.add_argument("--max-water", type=int, default=1)
    parser.add_argument("--max-eye", type=int, default=1)
    return parser.parse_args()


def main():
    args = parse_args()
    os.environ.update(
        {
            "WELLNESS_STAND_SECONDS": str(args.stand_seconds),
            "WELLNESS_WATER_SECONDS": str(args.water_seconds),
            "WELLNESS_EYE_SECONDS": str(args.eye_seconds),
            "WELLNESS_EYE_REST_SECONDS": str(args.eye_rest_seconds),
            "WELLNESS_SESSION_SECONDS": str(args.session_seconds),
            "WELLNESS_MAX_STAND_REMINDERS": str(args.max_stand),
            "WELLNESS_MAX_WATER_REMINDERS": str(args.max_water),
            "WELLNESS_MAX_EYE_REMINDERS": str(args.max_eye),
        }
    )

    robot = SimRobot(t1_form=args.t1_form)
    main_file = args.skill_path
    print("=== Office Wellness simulation ===", flush=True)
    runpy.run_path(str(main_file), run_name="__main__", init_globals={"robot": robot})
    print(
        f"=== Simulation summary: {robot.tts_count} lines, "
        f"motions={robot.motion_names} animations={robot.animations} ===",
        flush=True,
    )


if __name__ == "__main__":
    main()

