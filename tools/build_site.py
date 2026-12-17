#!/usr/bin/env python3
"""Build the gallery page in docs/ from facts.json and the dataset inventory.

    python tools/build_site.py

The page is generated, never edited by hand. The sources live in
tools/site_build/: the template, the styles, the client script, the gallery
and the social preview. Every published number comes from facts.json.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.site_build import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
