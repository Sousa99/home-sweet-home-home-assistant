#!/usr/bin/env python3
"""Run ffmpeg with RTSP inputs forced over TCP.

The TP-Link integration asks ha-ffmpeg for camera stills, and FFmpeg defaults to
RTSP over UDP. The Tapo C225 only responds reliably to RTSP over TCP, so camera
snapshots time out. Point Home Assistant's ffmpeg component at this wrapper via
`ffmpeg: ffmpeg_bin: /config/scripts/ffmpeg-tcp.py`.
"""

from __future__ import annotations

import os
import sys

FFMPEG_BIN = "/usr/bin/ffmpeg"


def build_args(args: list[str]) -> list[str]:
    """Insert -rtsp_transport tcp before every RTSP input."""
    rewritten: list[str] = []
    index = 0
    while index < len(args):
        if (
            args[index] == "-i"
            and index + 1 < len(args)
            and args[index + 1].lower().startswith("rtsp://")
        ):
            rewritten.extend(["-rtsp_transport", "tcp", "-i", args[index + 1]])
            index += 2
        else:
            rewritten.append(args[index])
            index += 1
    return rewritten


def main() -> None:
    os.execv(FFMPEG_BIN, [FFMPEG_BIN, *build_args(sys.argv[1:])])


if __name__ == "__main__":
    main()
