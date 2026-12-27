"""Per-invocation namespace propagated to provider threads by asyncio.to_thread."""

import os
from contextvars import ContextVar

current = ContextVar("profile", default="")


def name():
    """Return the profile bound to the current invocation and its worker threads."""
    return current.get()


def default():
    """Read the fallback profile name before applying command-line overrides."""
    return os.getenv("LOGIT_PROFILE", "")
