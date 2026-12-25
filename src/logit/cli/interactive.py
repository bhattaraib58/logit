"""Terminal-only controls. Always restore terminal state before launching an editor."""
import os
import subprocess
import sys

from rich.console import Console
from rich.text import Text

from logit.renderers import render, terminal


def enabled():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def key():
    if os.name == "nt":
        import msvcrt
        value = msvcrt.getwch()
        if value in ("\x00", "\xe0"):
            return {"H": "up", "P": "down"}.get(msvcrt.getwch(), "")
        return value.lower()
    import termios
    import tty
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        value = os.read(fd, 1)
        return {b"A": "up", b"B": "down"}.get(value, value.decode(errors="ignore").lower())
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def actions(report, compact):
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
