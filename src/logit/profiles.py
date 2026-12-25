"""Per-invocation namespace propagated to provider threads by asyncio.to_thread."""
import os
from contextvars import ContextVar

current = ContextVar("profile", default="")


def name():
    return current.get()


def default():
    return os.getenv("LOGIT_PROFILE", "")
