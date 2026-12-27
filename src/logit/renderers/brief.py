from html import escape

from rich.console import Console
from rich.text import Text

from logit.renderers.terminal import clean, footer, hanging


def warning(report):
    """Identify incomplete providers before presenting a summary as verified activity."""
    missing = [name for name, complete in report["complete"].items() if not complete]
    return "Incomplete data for " + ", ".join(missing) if missing else ""


def lines(section, partial):
    """Choose an empty-section message that reflects whether all sources succeeded."""
    return section["lines"] or ["No activity available" if partial else "No recorded work"]


def render(report, fmt):
    """Format generated sections as plain text, Markdown or escaped Slack bullets."""
    partial = warning(report)
    blocks = [partial] if partial else []
    for section in report["standup"]:
        title = section["heading"]
        if fmt == "markdown":
            title = "## " + title
        elif fmt == "slack":
            title = f"*{title}*"
        bullets = []
        for value in lines(section, partial):
            text = clean(value)
            bullets.append("• " + escape(text, quote=False) if fmt == "slack" else "- " + text)
        blocks.append("\n".join([title, *bullets]))
    return "\n\n".join(blocks)


def show(report, compact):
    """Present the generated brief and provider status using Rich."""
    console = Console()
    partial = warning(report)
    if partial:
        console.print(Text(partial, style="bold yellow"))
    for section in report["standup"]:
        style = "bold red" if section["heading"] == "Blockers reported" else "bold cyan"
        console.rule(Text(section["heading"], style=style), align="left", style="dim")
        for value in lines(section, partial):
            hanging(console, "  • ", value, prefix_style="cyan")
        if not compact:
            console.print()
    footer(report, console)
