import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = ROOT / "office_wellness_t1_pro" / "src" / "main.py"
DEMO = ROOT / "office_wellness_t1_pro_demo" / "src" / "main.py"


def run_simulation(skill_path, *extra_args):
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "simulate.py"),
            "--skill-path",
            str(skill_path),
            *extra_args,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )


class T1ProSkillTest(unittest.TestCase):
    def test_quadruped_production_actions(self):
        result = run_simulation(
            PRODUCTION,
            "--t1-form",
            "quadruped",
            "--stand-seconds",
            "2",
            "--water-seconds",
            "1",
            "--eye-seconds",
            "1",
            "--session-seconds",
            "8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("T1_PRO_START form=quadruped", result.stdout)
        for action_name in ("四足伸展", "右手挥手", "左手挥手", "四足舞蹈"):
            self.assertIn(f"PRESET {action_name}", result.stdout)

    def test_biped_production_actions(self):
        result = run_simulation(
            PRODUCTION,
            "--t1-form",
            "biped",
            "--stand-seconds",
            "2",
            "--water-seconds",
            "1",
            "--eye-seconds",
            "1",
            "--session-seconds",
            "8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("T1_PRO_START form=biped", result.stdout)
        for action_name in ("双手开心", "右手挥手", "双手讲解", "双手比心"):
            self.assertIn(f"PRESET {action_name}", result.stdout)

    def test_live_demo_sequence(self):
        result = run_simulation(DEMO, "--t1-form", "biped")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("CORE_DEMO_1 EYE_REST", result.stdout)
        self.assertIn("CORE_DEMO_2 WATER", result.stdout)
        self.assertIn("CORE_DEMO_3 STAND_AND_MOVE", result.stdout)
        for action_name in ("双手开心", "右手挥手", "双手讲解", "双手比心"):
            self.assertIn(f"PRESET {action_name}", result.stdout)
        self.assertIn("DEMO_DONE", result.stdout)


if __name__ == "__main__":
    unittest.main()
