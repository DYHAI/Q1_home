#!/usr/bin/env python3
"""Pack an Office Wellness skill into an .rpk archive."""

import sys
import tempfile
import zipfile
from pathlib import Path


def pack(skill_dir: Path, out_dir: Path) -> Path:
    manifest = skill_dir / "cfg" / "pkg.yaml"
    source = skill_dir / "src"
    required = (manifest, source / "main.py")
    for path in required:
        if not path.is_file():
            raise ValueError(f"{skill_dir} missing {path.relative_to(skill_dir)}")

    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"{skill_dir.name}.rpk"
    files = []
    for optional in (skill_dir / "skill.md", skill_dir / "readme.md"):
        if optional.is_file():
            files.append(optional)
    files.append(manifest)
    files.extend(sorted(source.glob("*.py")))

    with tempfile.NamedTemporaryFile(
        dir=out_dir, suffix=".tmp", delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)

    try:
        with zipfile.ZipFile(temporary_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, path.relative_to(skill_dir).as_posix())
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)

    print(f"OK {output}")
    return output


if __name__ == "__main__":
    skill_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "office_wellness_q1")
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
    try:
        pack(skill_dir, out_dir)
    except (OSError, ValueError) as error:
        sys.exit(f"pack failed: {error}")

