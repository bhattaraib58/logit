#!/usr/bin/env python3
"""Compatibility entry point for running Logit directly from a checkout."""

from logit.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
