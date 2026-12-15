import tempfile
import unittest
import zipfile
from pathlib import Path

from Yuan_Note.tools.pack import PackError, pack_skill


ROOT = Path(__file__).resolve().parents[1]


class PackTest(unittest.TestCase):
    def test_one_yuan_note_skill_builds_q1_and_t1_packages(self):
        targets = (
            ("Yuan_Note_Q1.rpk", "q1"),
            ("Yuan_Note_T1_Pro.rpk", "t1"),
        )
        with tempfile.TemporaryDirectory() as temporary:
            output_dir = Path(temporary)
            for archive_name, robot_model in targets:
                output = pack_skill(
                    ROOT / "skills" / "Yuan_Note",
                    output_dir / archive_name,
                    robot_model=robot_model,
                )
                with zipfile.ZipFile(output) as archive:
                    names = archive.namelist()
                    self.assertEqual(
                        names,
                        [
                            "cfg/pkg.yaml",
                            "readme.md",
                            "resource/index.html",
                            "skill.md",
                            "src/main.py",
                            "src/yuan_note_core/__init__.py",
                            "src/yuan_note_core/llm.py",
                            "src/yuan_note_core/parser.py",
                            "src/yuan_note_core/runtime.py",
                            "src/yuan_note_core/server.py",
                            "src/yuan_note_core/settings.py",
                            "src/yuan_note_core/store.py",
                        ],
                    )
                    manifest = archive.read("cfg/pkg.yaml").decode("utf-8")
                    self.assertIn("package_name: Yuan_Note", manifest)
                    self.assertIn(f"robot_model: {robot_model}", manifest)
                    self.assertIn('version: "0.2.0"', manifest)
                    self.assertIn("pkg_type: skill", manifest)
                    skill_md = archive.read("skill.md").decode("utf-8")
                    self.assertIn("name: Yuan_Note", skill_md)
                    main_py = archive.read("src/main.py").decode("utf-8")
                    self.assertRegex(main_py, r"robot\.capture_utterance\s*\(")
                    self.assertIn('robot.motion.preset("挥手")', main_py)
                    self.assertIn('robot.motion.preset("右手挥手")', main_py)
                    self.assertIn("LocalRuntime", main_py)
                    self.assertNotIn("DEF_BACKEND_URL", main_py)
                    server_py = archive.read(
                        "src/yuan_note_core/server.py"
                    ).decode("utf-8")
                    self.assertIn("/api/settings/llm", server_py)
                    self.assertIn("/api/settings/llm/test", server_py)
                    html = archive.read("resource/index.html").decode("utf-8")
                    self.assertIn("小元语音备忘", html)
                    self.assertNotIn("__pycache__", "".join(names))

    def test_archive_is_deterministic(self):
        skill_dir = ROOT / "skills" / "Yuan_Note"
        with tempfile.TemporaryDirectory() as temporary:
            first = pack_skill(
                skill_dir, Path(temporary) / "one.rpk", robot_model="t1"
            )
            second = pack_skill(
                skill_dir, Path(temporary) / "two.rpk", robot_model="t1"
            )
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_missing_manifest_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            empty = Path(temporary) / "empty"
            empty.mkdir()
            with self.assertRaises(PackError):
                pack_skill(empty, Path(temporary) / "bad.rpk")


if __name__ == "__main__":
    unittest.main()
