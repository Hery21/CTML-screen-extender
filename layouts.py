"""Where CTML keeps its log and each device's remembered screen layout (any platform)."""

from __future__ import annotations

import json
import os
import sys

# Where the log and remembered layout go. An installed (frozen) copy sits in Program Files, read-only.
DATA_DIR = (os.path.join(os.environ["LOCALAPPDATA"], "iDeviceScreenExtender") if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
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
