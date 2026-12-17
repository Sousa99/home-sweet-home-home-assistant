#!/usr/bin/env python3
"""Manage PTZ presets for the main area TP-Link C225 camera.

Uses the TP-Link integration's stored device entry (host, connection parameters,
and credentials hash) so no second copy of the camera credentials is stored.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys

from kasa import Device, DeviceConfig, KasaException, Module

STORAGE_PATH = Path("/config/.storage/core.config_entries")
PRESET_NAME = "motion"


def load_camera_config() -> DeviceConfig:
    """Build the kasa device config from the TP-Link config entry."""
    entries = json.loads(STORAGE_PATH.read_text(encoding="utf-8"))["data"]["entries"]
    entry = next(
        (
            item
            for item in entries
            if item.get("domain") == "tplink" and "C225" in item.get("title", "")
        ),
        None,
    )
    if entry is None:
        raise SystemExit("TP-Link C225 config entry not found")

    data = entry["data"]
    connection = Device.ConnectionParameters.from_dict(data["connection_parameters"])
    config = DeviceConfig(
        data["host"],
        timeout=10,
        credentials_hash=data.get("credentials_hash"),
    )
    config.connection_type = connection
    return config


async def connect_device() -> Device:
    """Connect to the camera, retrying briefly while it wakes up."""
    last_error: Exception | None = None
    for _ in range(3):
        try:
            return await Device.connect(config=load_camera_config())
        except KasaException as err:
            last_error = err
            await asyncio.sleep(2)
    error_name = type(last_error).__name__ if last_error else "UnknownError"
    raise SystemExit(f"failed to connect to camera: {error_name}")


async def run(action: str, name: str) -> int:
    """List, save, or move to a PTZ preset."""
    device = await connect_device()
    try:
        module = device.modules.get(Module.PanTilt)
        if module is None:
            print("camera has no pan/tilt module", file=sys.stderr)
            return 1

        if action == "list":
            print(json.dumps(module.presets, sort_keys=True))
            return 0

        if not device.is_on:
            print("camera is off; turn it on first", file=sys.stderr)
            return 1

        if action == "save":
            await module.save_preset(name)
            await device.update()
            print(f"saved PTZ preset: {name}")
            return 0

        if action == "goto":
            if name not in module.presets and name not in module.presets.values():
                print(f"PTZ preset not found: {name}", file=sys.stderr)
                return 1
            await module.set_preset(name)
            print(f"moved to PTZ preset: {name}")
            return 0

        print("usage: camera-preset.py save|goto|list [name]", file=sys.stderr)
        return 2
    finally:
        await device.disconnect()


def main() -> int:
    """Parse arguments and run the requested preset operation."""
    if len(sys.argv) < 2:
        print("usage: camera-preset.py save|goto|list [name]", file=sys.stderr)
        return 2
    action = sys.argv[1].lower()
    name = sys.argv[2] if len(sys.argv) > 2 else PRESET_NAME
    if action in {"save", "goto"} and not name:
        print("preset name is required", file=sys.stderr)
        return 2
    return asyncio.run(run(action, name))


if __name__ == "__main__":
    raise SystemExit(main())
