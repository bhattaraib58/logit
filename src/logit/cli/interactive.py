"""Terminal-only controls. Always restore terminal state before launching an editor."""

import os
import subprocess
import sys

from rich.console import Console
from rich.text import Text

from logit.renderers import render, terminal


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
        # Dashboard search accepts complete UTF-8 characters, including non-ASCII titles.
        if value and value[0] >= 128:
            import codecs

            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            while value and not (char := decoder.decode(value)):
                value = os.read(fd, 1)
            return char.lower() if value else ""
        return value.decode().lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def actions(report, compact):
    """Keep an editable draft in memory while showing details from the original report."""
    console = Console(markup=False, highlight=False)
    draft = render(report, "markdown")
    while True:
        console.print("[c] Copy    [e] Edit    [d] Details    [q] Quit", style="bold cyan")
        choice = key()
        if choice in ("q", "\n", "\r", "", "\x04", "\x03"):
            return
        try:
            if choice == "d":
                terminal.show(report, compact, details=True)
            elif choice == "e":
                draft = terminal.edit(draft)
                console.print(Text("\n".join(terminal.clean(line) for line in draft.splitlines())))
            elif choice == "c" and draft:
                terminal.copy(draft)
                console.print("Copied to clipboard", style="green")
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            console.print(f"Export failed — {exc}", style="red")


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
