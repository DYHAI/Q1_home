import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class OfficeWellnessDemoTest(unittest.TestCase):
    def test_sequential_core_demo(self):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "simulate.py"),
                "--skill-path",
                str(ROOT / "office_wellness_q1_demo" / "src" / "main.py"),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout
        self.assertIn("CORE_DEMO_1 EYE_REST", output)
        self.assertIn("CORE_DEMO_2 WATER", output)
        self.assertIn("CORE_DEMO_3 STAND_AND_MOVE", output)
        self.assertIn("PRESET 伸懒腰", output)
        self.assertIn("PRESET 挥手", output)
        self.assertIn("PRESET 开心", output)
        self.assertIn("PRESET 任务完成", output)
        self.assertIn("DEMO_DONE", output)


if __name__ == "__main__":
    unittest.main()

