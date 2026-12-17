import sys
from pathlib import Path

from paths import REPO

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = Path(__file__).resolve().parent.parent
REPO_ROOT = Path(REPO)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NO_AUTH = 2
EXIT_NO_CONFIRM = 3

DATA_PREFIX = "data"

INVENTORY_NAME = "dataset_inventory.json"
