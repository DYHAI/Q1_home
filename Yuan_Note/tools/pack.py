#!/usr/bin/env python3
"""Create deterministic Yuan_Note RPK archives."""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import zipfile
from pathlib import Path


YUAN_NOTE_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = Path("skills") / "Yuan_Note"
RELEASE_TARGETS = (
    (
        "Yuan_Note_Q1.rpk",
        "q1",
        "Yuan_Note，Q1 家庭语音备忘录、待办清单与到期提醒、可选大模型解析、会议纪要。",
    ),
    (
        "Yuan_Note_T1_Pro.rpk",
        "t1",
        "Yuan_Note，T1 Pro 家庭语音备忘录、待办清单与到期提醒、可选大模型解析、会议纪要。",
    ),
)
_FIXED_ZIP_TIME = (2026, 12, 15, 0, 0, 0)


class PackError(ValueError):
    """Raised when a skill directory does not match the RPK structure."""


def _validate_manifest(manifest_text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in manifest_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip().strip("\"'")
    for required in ("package_name", "version", "sdk_version", "pkg_type", "robot_model"):
        if not values.get(required):
            raise PackError(f"cfg/pkg.yaml 缺少 {required}")
    if values["pkg_type"] != "skill":
        raise PackError("首版 Yuan_Note 包只支持 pkg_type: skill")
    return values


def _skill_files(skill_dir: Path) -> list[Path]:
    required = (
        skill_dir / "skill.md",
        skill_dir / "cfg" / "pkg.yaml",
        skill_dir / "resource" / "index.html",
        skill_dir / "src" / "main.py",
    )
    for path in required:
        if not path.is_file():
            raise PackError(f"{skill_dir} 缺少 {path.relative_to(skill_dir)}")

    files = [
        skill_dir / "skill.md",
        skill_dir / "cfg" / "pkg.yaml",
        skill_dir / "resource" / "index.html",
        skill_dir / "src" / "main.py",
    ]
    readme = skill_dir / "readme.md"
    if readme.is_file():
        files.append(readme)
    for path in sorted((skill_dir / "src").rglob("*")):
        if not path.is_file() or path == skill_dir / "src" / "main.py":
            continue
        if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
            continue
        files.append(path)
    for path in sorted((skill_dir / "resource").rglob("*")):
        if not path.is_file() or path == skill_dir / "resource" / "index.html":
            continue
        if "__pycache__" in path.parts or path.name == ".DS_Store":
            continue
        files.append(path)
    # Stable order makes archives reproducible across machines.
    return sorted(set(files), key=lambda path: path.relative_to(skill_dir).as_posix())


def _override_manifest(
    manifest_text: str,
    robot_model: str | None = None,
    description: str | None = None,
) -> str:
    lines = manifest_text.splitlines()
    output: list[str] = []
    seen_model = False
    seen_description = False
    for line in lines:
        if robot_model and line.startswith("robot_model:"):
            output.append(f"robot_model: {robot_model}")
            seen_model = True
        elif description and line.startswith("description:"):
            output.append(f"description: {description}")
            seen_description = True
        else:
            output.append(line)
    if robot_model and not seen_model:
        output.append(f"robot_model: {robot_model}")
    if description and not seen_description:
        lines_with_description = [f"description: {description}", *output]
        output = lines_with_description
    return "\n".join(output) + "\n"


def pack_skill(
    skill_dir: Path,
    output: Path,
    robot_model: str | None = None,
    description: str | None = None,
) -> Path:
    skill_dir = skill_dir.resolve()
    output = output.resolve()
    if not (skill_dir / "cfg" / "pkg.yaml").is_file():
        raise PackError(f"找不到 Skill 目录结构：{skill_dir}")
    manifest_text = _override_manifest(
        (skill_dir / "cfg" / "pkg.yaml").read_text(encoding="utf-8"),
        robot_model=robot_model,
        description=description,
    )
    _validate_manifest(manifest_text)
    files = _skill_files(skill_dir)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=output.parent, suffix=".tmp", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(
            temporary_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            for path in files:
                archive_name = path.relative_to(skill_dir).as_posix()
                if archive_name.startswith("/") or ".." in Path(archive_name).parts:
                    raise PackError(f"非法归档路径：{archive_name}")
                info = zipfile.ZipInfo(archive_name, date_time=_FIXED_ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                content = (
                    manifest_text.encode("utf-8")
                    if archive_name == "cfg/pkg.yaml"
                    else path.read_bytes()
                )
                archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
        temporary_path.replace(output)
        try:
            output.chmod(0o644)
        except OSError:
            pass
    finally:
        temporary_path.unlink(missing_ok=True)
    return output


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_release(project_root: Path = YUAN_NOTE_ROOT) -> list[Path]:
    release_dir = project_root / "release"
    outputs: list[Path] = []
    checksum_lines: list[str] = []
    for archive_name, robot_model, description in RELEASE_TARGETS:
        output = pack_skill(
            project_root / SKILL_DIR,
            release_dir / archive_name,
            robot_model=robot_model,
            description=description,
        )
        outputs.append(output)
        checksum_lines.append(f"{_sha256(output)}  {archive_name}")
    (release_dir / "SHA256SUMS.txt").write_text(
        "\n".join(checksum_lines) + "\n", encoding="utf-8"
    )
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, help="单个 Skill 源码目录")
    parser.add_argument("--output", type=Path, help="单个 RPK 输出路径")
    parser.add_argument("--robot-model", choices=("q1", "t1"), help="覆盖 pkg.yaml 的 robot_model")
    parser.add_argument("--description", help="覆盖 pkg.yaml 的 description")
    args = parser.parse_args(argv)
    if bool(args.skill_dir) != bool(args.output):
        parser.error("--skill-dir 和 --output 必须同时提供")
    try:
        if args.skill_dir and args.output:
            output = pack_skill(
                args.skill_dir,
                args.output,
                robot_model=args.robot_model,
                description=args.description,
            )
            print(f"OK {output}")
        else:
            outputs = build_release()
            for output in outputs:
                print(f"OK {output}")
    except (OSError, PackError) as error:
        print(f"pack failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
