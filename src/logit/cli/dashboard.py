"""Optional Textual shell for the shared timeline."""

from textual.app import App
from textual.widgets import Static

from logit.cli.timeline import Timeline


class Dashboard(App):
    """Display the shared timeline model in an optional Textual application."""

    CSS = "Static { height: 1fr; width: 1fr; padding: 1; }"
    BINDINGS = [("q", "quit", "Quit"), ("escape", "quit", "Quit")]

    def __init__(self, timeline: Timeline):
        """Bind the dashboard to an already loaded report."""
        super().__init__()
        self.timeline = timeline

    def compose(self):
        """Mount the activity view without interpreting user content as markup."""
        yield Static(id="activity", markup=False)

    def on_mount(self):
        """Draw the first frame once the widget is available."""
        self.redraw_activity()

    def on_resize(self):
        """Defer resizing until Textual has completed the layout pass."""
        if self.is_mounted:
            self.call_after_refresh(self.redraw_activity)

    def redraw_activity(self):
        """Fit the timeline to the usable area inside the widget padding."""
        self.query_one("#activity", Static).update(self.timeline.view(self.size.height - 2, self.size.width - 2))

    def on_key(self, event):
        """Forward navigation keys to the same model used by the Rich viewer."""
        if event.key in ("left", "right", "up", "down", "s", "enter", "space"):
            self.timeline.move(" " if event.key == "space" else event.key)
            self.redraw_activity()
