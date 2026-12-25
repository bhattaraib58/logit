"""Optional Textual shell for the shared timeline."""
from textual.app import App
from textual.widgets import Static

from logit.cli.timeline import Timeline


class Dashboard(App):
    CSS = "Static { height: 1fr; width: 1fr; padding: 1; }"
    BINDINGS = [("q", "quit", "Quit"), ("escape", "quit", "Quit")]

    def __init__(self, timeline: Timeline):
        super().__init__()
        self.timeline = timeline

    def compose(self):
        yield Static(id="activity", markup=False)

    def on_mount(self):
        self.redraw_activity()

    def on_resize(self):
        if self.is_mounted:
            self.call_after_refresh(self.redraw_activity)

    def redraw_activity(self):
        self.query_one("#activity", Static).update(self.timeline.view(self.size.height - 2, self.size.width - 2))

    def on_key(self, event):
        if event.key in ("left", "right", "up", "down", "s", "enter", "space"):
            self.timeline.move(" " if event.key == "space" else event.key)
            self.redraw_activity()
