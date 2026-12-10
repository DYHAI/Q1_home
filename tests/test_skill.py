import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class OfficeWellnessSimulationTest(unittest.TestCase):
    def test_complete_reminder_flow(self):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "simulate.py"),
                "--stand-seconds",
                "4",
                "--water-seconds",
                "2",
                "--eye-seconds",
                "1",
                "--eye-rest-seconds",
                "1",
                "--session-seconds",
                "10",
                "--max-stand",
                "1",
                "--max-water",
                "1",
                "--max-eye",
                "1",
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout
        self.assertIn("办公守护者已启动", output)
        self.assertIn("WATER_REMINDER", output)
        self.assertIn("EYE_REMINDER", output)
        self.assertIn("STAND_REMINDER", output)
        self.assertIn("PRESET 伸懒腰", output)
        self.assertIn("PRESET 挥手", output)
        self.assertIn("PRESET 开心", output)
        self.assertIn("PRESET 任务完成", output)
        self.assertIn("WELLNESS_SESSION_DONE", output)


if __name__ == "__main__":
    unittest.main()

