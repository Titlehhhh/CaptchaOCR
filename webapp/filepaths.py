#!/usr/bin/env python
import os

from paths import OUT, OUT_RU, REPO

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = REPO
TRAIN = os.path.join(ROOT, "train")
STATIC = os.path.join(HERE, "static")

DATA_ROOTS = [OUT, OUT_RU]

os.environ.setdefault("HF_HOME", os.path.join(ROOT, ".hf-cache"))
os.environ.setdefault("HF_HUB_CACHE", os.path.join(ROOT, ".hf-cache", "hub"))
