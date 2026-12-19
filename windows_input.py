"""Pointer input on Windows: the device's touches become mouse input on its virtual monitor."""

from __future__ import annotations

MOVE, LEFTDOWN, LEFTUP, RIGHTDOWN, RIGHTUP = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
VIRTUALDESK, ABSOLUTE = 0x4000, 0x8000
MOVE_TO = MOVE | VIRTUALDESK | ABSOLUTE
DOWN, UP, RIGHT_DOWN, RIGHT_UP, POINTER_MOVE = 5, 6, 8, 9, 10  # the device's event codes


class WindowsPointer:
    """mode() -> the monitor's {x, y, width, height} or None; metrics() -> the virtual desktop's
    (left, top, width, height); send(inputs) injects [(dx, dy, flags), ...] in one call."""

    def __init__(self, mode, metrics, send) -> None:
        self._mode, self._metrics, self._send = mode, metrics, send

    def handle(self, code: int, x: int, y: int) -> None:
        buttons = {DOWN: [LEFTDOWN], UP: [LEFTUP], RIGHT_DOWN: [RIGHTDOWN], RIGHT_UP: [RIGHTUP], POINTER_MOVE: []}
        mode = self._mode()
        if mode is None or code not in buttons:
            return
        left, top, width, height = self._metrics()
        x = min(max(x, 0), mode["width"] - 1)
        y = min(max(y, 0), mode["height"] - 1)
        # Absolute coordinates span the whole virtual desktop as 0..65535.
        ax = int((x + mode["x"] - left) / width * 65535)
        ay = int((y + mode["y"] - top) / height * 65535)
        self._send([(ax, ay, MOVE_TO)] + [(0, 0, flag) for flag in buttons[code]])


def desktop_metrics() -> tuple[int, int, int, int]:
    import ctypes

    metric = ctypes.windll.user32.GetSystemMetrics
    return metric(76), metric(77), metric(78), metric(79)  # SM_[XY]VIRTUALSCREEN, SM_CX/CYVIRTUALSCREEN


def send_input(inputs) -> None:
    import ctypes
    from ctypes import wintypes

    class MouseInput(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class KeyboardInput(ctypes.Structure):  # in the union only so INPUT has Windows' size
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class Union(ctypes.Union):
        _fields_ = [("mi", MouseInput), ("ki", KeyboardInput)]

    class Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", Union)]

    array = (Input * len(inputs))()
    for slot, (dx, dy, flags) in zip(array, inputs):
        slot.type = 0  # INPUT_MOUSE
        slot.u.mi = MouseInput(dx, dy, 0, flags, 0, 0)
    if ctypes.windll.user32.SendInput(len(inputs), array, ctypes.sizeof(Input)) != len(inputs):
        raise OSError("SendInput was refused (a higher-privilege window has focus?)")
