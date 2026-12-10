#!/usr/bin/env python3
"""Install and run an RPK on a Q1 through the local lumina HTTP API.

Usage:
    python3 deploy_test.py <skill.rpk> [timeout_seconds]

The script must run on the robot host or over an SSH session to it.
"""

import json
import sys
import time
import urllib.request
import zipfile


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: deploy_test.py <skill.rpk> [timeout_seconds]")

    rpk_path = sys.argv[1]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 120

    with zipfile.ZipFile(rpk_path) as archive:
        source = archive.read("src/main.py").decode("utf-8")
        manifest = archive.read("cfg/pkg.yaml").decode("utf-8")

    metadata = {}
    for line in manifest.splitlines():
        if ":" in line and not line.startswith("#"):
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip()

    body = json.dumps(
        {
            "package_name": metadata["package_name"],
            "script": source,
            "version": metadata.get("version", "1.0.0"),
            "author": metadata.get("author", "workshop"),
            "description": metadata.get("description", ""),
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:58080/packages/script",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    response = json.loads(urllib.request.urlopen(request, timeout=15).read())
    print("install:", response.get("pkg_id"), response.get("version"))

    request = urllib.request.Request(
        "http://127.0.0.1:58080/tasks",
        data=json.dumps(
            {
                "pkg_id": metadata["package_name"],
                "timeout": timeout,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    task_id = json.loads(urllib.request.urlopen(request, timeout=15).read())["task_id"]
    print("task:", task_id)

    for _ in range(30):
        time.sleep(5)
        url = f"http://127.0.0.1:58080/tasks/{task_id}"
        result = json.loads(urllib.request.urlopen(url, timeout=10).read())
        if result["status"] != "running":
            print("final:", result["status"])
            print("stdout:", result["stdout"])
            print("error:", repr(result["error"])[:400])
            return
    print("still running after 150 seconds")
    print("task:", task_id)


if __name__ == "__main__":
    main()
