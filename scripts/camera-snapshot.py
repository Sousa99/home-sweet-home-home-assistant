#!/usr/bin/env python3
"""Capture a JPEG snapshot from the Tapo camera's RTSP stream over TCP.

The TP-Link integration's still image path is both UDP-first and cached for five
minutes, so motion alerts use this helper instead of `camera.snapshot`. The RTSP
URL (including credentials) is read from `/config/secrets.yaml` at runtime.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
import subprocess
import sys

import yaml

FFMPEG_BIN = "/usr/bin/ffmpeg"
SECRETS_PATH = Path("/config/secrets.yaml")


def load_rtsp_url() -> str:
    """Read the camera RTSP URL from the private secrets file."""
    with SECRETS_PATH.open(encoding="utf-8") as secrets_file:
        secrets = yaml.safe_load(secrets_file) or {}
    url = secrets.get("camera_rtsp_url")
    if not isinstance(url, str) or not url.startswith("rtsp://"):
        raise SystemExit("camera_rtsp_url is missing or invalid in /config/secrets.yaml")
    return url


def main() -> int:
    """Capture one JPEG frame to the requested path."""
    if len(sys.argv) != 2:
        print("usage: camera-snapshot.py OUTPUT.jpg", file=sys.stderr)
        return 2

    output = Path(sys.argv[1])
    output.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        output.unlink()

    try:
        result = subprocess.run(
            [
                FFMPEG_BIN,
                "-hide_banner",
                "-loglevel",
                "error",
                "-rtsp_transport",
                "tcp",
                "-y",
                "-i",
                load_rtsp_url(),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(output),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=25,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print("camera snapshot timed out", file=sys.stderr)
        return 1

    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        with contextlib.suppress(FileNotFoundError):
            output.unlink()
        print(f"camera snapshot failed with exit code {result.returncode}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
