"""Paths, constants and formatting rules for the gallery builder.

Everything published comes from facts.json or from the dataset inventory;
this module only knows how to read them and how to write one number down.
"""
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FACTS = REPO / "facts.json"
INVENTORY = REPO / "dataset" / "dataset_inventory.json"
OUT = REPO / "docs"
THUMBS = OUT / "thumbs"
TEMPLATES = Path(__file__).resolve().parent / "templates"

# Page furniture, not facts.
PAPER = "#f6f4ee"
INK = "#171614"
MUTED = "#66635c"
LINE = "#d8d3c8"
ACCENT = "#b8451f"

SERIF = '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif'
SANS = 'system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'
MONO = 'ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace'

# The inventory keeps the alphabet kind in Russian; the page is English.
ALPHABET_KIND_EN = {
    "кириллица": "Cyrillic",
    "кириллица+пробел": "Cyrillic with space",
    "латиница": "Latin",
    "цифры": "digits",
}

TOKEN_RE = r"([A-Za-z0-9_]+)|\[(\d+)\]"


def load_facts(path=FACTS):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_inventory(path=INVENTORY):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve(root, path):
    """Resolve 'metrics.weak_styles[0].exact' inside a tree."""
    import re

    current = root
    for name, index in re.findall(TOKEN_RE, path):
        if name:
            if not isinstance(current, dict) or name not in current:
                raise KeyError(path)
            current = current[name]
        else:
            i = int(index)
            if not isinstance(current, list) or i >= len(current):
                raise KeyError(path)
            current = current[i]
    return current


def format_value(path, value):
    """How one fact is written down on the page."""
    if isinstance(value, str) or isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return "{:,}".format(value)
    if path.endswith((".median_exact", ".micro_exact", ".cer")):
        return "%.4f" % value
    if path.endswith(".exact"):
        return "%.3f" % value
    if path.endswith(".latency_ms"):
        return repr(value)
    return "%g" % value


def format_tree(value, path=""):
    """A copy of the facts tree with every leaf already written down."""
    if isinstance(value, dict):
        return {key: format_tree(item, "%s.%s" % (path, key) if path else key)
                for key, item in value.items()}
    if isinstance(value, list):
        return [format_tree(item, "%s[%d]" % (path, index))
                for index, item in enumerate(value)]
    return format_value(path, value)


def facts_stamp(facts, inventory):
    """Fingerprint of the inputs, written into the page so a stale build shows."""
    payload = json.dumps(
        {"facts": facts, "inventory": inventory},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def alphabet_kind_en(kind):
    return ALPHABET_KIND_EN.get(kind, kind)
