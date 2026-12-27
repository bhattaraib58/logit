"""Keyboard controls for setup and manual entry selection."""

import os
import sys

from rich.text import Text


def enabled():
    """Allow prompts only when both input and output are interactive."""
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def key():
    """Read one key or arrow sequence and restore terminal settings even on interruption."""
    if os.name == "nt":
        import msvcrt

        value = msvcrt.getwch()
        if value in ("\x00", "\xe0"):
            return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(msvcrt.getwch(), "")
        return value.lower()
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        value = os.read(fd, 1)
        if value == b"\x1b":
            sequence = b""
            while len(sequence) < 2 and select.select([fd], [], [], 0.08)[0]:
                byte = os.read(fd, 1)
                if not byte:
                    break
                sequence += byte
            return {b"[A": "up", b"[B": "down", b"[C": "right", b"[D": "left"}.get(sequence, "escape")
        return value.decode("ascii", errors="replace").lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def checklist(title, choices, selected, *, single=False, optional=False):
    """Return selected values in display order or interrupt setup on cancellation."""
    from rich.live import Live

    selected = set(selected)
    cursor = next((i for i, v in enumerate(choices) if single and v in selected), 0)
    with Live(auto_refresh=False, transient=True) as live:
        while True:
            view = Text(title + "\n", style="bold cyan")
            for i, (value, label) in enumerate(choices.items()):
                mark = "✓" if value in selected else " "
                prefix = "❯ " if i == cursor else "  "
                view.append(f"{prefix}[{mark}] {label}\n", style="bold green" if i == cursor else "white")
            view.append("↑/↓ Move   Space Select   Enter Confirm   q Cancel", style="dim")
            live.update(view, refresh=True)
            pressed = key()
            values = list(choices)
            if pressed in ("q", "\x04", "\x03", ""):
                raise KeyboardInterrupt
            if pressed in ("up", "k", "down", "j"):
                cursor = (cursor + (1 if pressed in ("down", "j") else -1)) % len(values)
            if single:
                selected = {values[cursor]}
            elif pressed == " ":
                selected.symmetric_difference_update([values[cursor]])
            if pressed in ("\r", "\n") and (selected or optional):
                return tuple(value for value in choices if value in selected)
