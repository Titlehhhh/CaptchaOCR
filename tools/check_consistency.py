#!/usr/bin/env python3
"""Check that every published fact is the same everywhere.

    python tools/check_consistency.py           # human readable report
    python tools/check_consistency.py --strict  # warnings fail too

facts.json is the single source of truth; the rules live in it and the logic
lives in tools/consistency/. Exit code 0 when everything agrees, 1 otherwise.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.consistency import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
