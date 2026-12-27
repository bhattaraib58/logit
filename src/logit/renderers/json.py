import json


def render(report):
    """Serialize the complete report with readable Unicode titles."""
    return json.dumps(report, indent=2, ensure_ascii=False)
