from html import escape

from rich.console import Console
from rich.text import Text

from logit.renderers.terminal import clean


def warning(report):
    missing = [name for name, complete in report["complete"].items() if not complete]
    return "Incomplete data for " + ", ".join(missing) if missing else ""


def lines(section, partial):
    return section["lines"] or ["No activity available" if partial else "No recorded work"]


def render(report, fmt):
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
    console = Console()
    partial = warning(report)
    if partial:
        console.print(Text(partial, style="bold yellow"))
    for section in report["standup"]:
        style = "bold red" if section["heading"] == "Blockers reported" else "bold cyan"
        console.rule(Text(section["heading"], style=style), align="left", style="dim")
        for value in lines(section, partial):
            console.print(Text("  • " + clean(value)))
        if not compact:
            console.print()
    footer = Text()
    for name, ok in report["complete"].items():
        footer.append(("✓ " if ok else "! ") + name + "   ", style="green" if ok else "red")
    console.print(footer)
