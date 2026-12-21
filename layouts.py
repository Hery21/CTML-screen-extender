"""Where CTML keeps its log and each device's remembered screen layout (any platform)."""

from __future__ import annotations

import json
import os
import sys

def data_dir(frozen: bool, here: str, env, writable=lambda p: os.access(p, os.W_OK)) -> str:
    """Where the log and remembered layouts go: an installed Windows copy is read-only, and so is the
    Linux package's folder; a source folder you can write to keeps them next to the code."""
    if frozen:
        return os.path.join(env["LOCALAPPDATA"], "iDeviceScreenExtender")
    if writable(here):
        return here
    state = env.get("XDG_STATE_HOME") or os.path.join(env["HOME"], ".local", "state")
    return os.path.join(state, "ctml")


DATA_DIR = data_dir(getattr(sys, "frozen", False), os.path.dirname(os.path.abspath(__file__)), os.environ)
os.makedirs(DATA_DIR, exist_ok=True)
_MODE_FILE = os.path.join(DATA_DIR, "vdd_mode.json")


def load_layouts() -> dict[str, dict]:
    """Device serial -> {x, y, width, height, hz}. A pre-multi-device file is one layout under ""."""
    try:
        with open(_MODE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if "x" in data:
        data = {"": data}
    return {serial: layout for serial, layout in data.items() if _is_layout(layout)}


def _is_layout(layout) -> bool:
    return (isinstance(layout, dict)
            and all(isinstance(layout.get(key), int) for key in ("x", "y", "width", "height"))
            and isinstance(layout.get("hz"), (int, type(None))))


def save_layouts(layouts: dict[str, dict]) -> None:
    with open(_MODE_FILE, "w", encoding="utf-8") as f:
        json.dump(layouts, f)
