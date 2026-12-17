"""Paths, constants and loaders for the consistency check.

The rules of the check live in facts.json ("spread", "stale", "watch",
"known_numbers"); this module only knows where the files are.
"""
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FACTS = REPO / "facts.json"
INVENTORY = REPO / "dataset" / "dataset_inventory.json"
SITE = REPO / "docs" / "index.html"
BUILDER = REPO / "tools" / "site_build"

PROSE_FILES = ["README.md", "README.ru.md", "CITATION.cff", "NOTICE", "LICENSE"]
DOC_GLOB = "docs/*.md"
DOCS_GLOB = "docs/*.md"

SKIP_DIRS = {".git", ".venv-gpu", ".venv", "__pycache__", ".hf-cache", "build",
             "node_modules", ".mypy_cache", ".pytest_cache"}
SKIP_PREFIXES = ("dataset/out", "dataset/out_ru", "dataset/full", "dataset/eval_fresh")
SKIP_SUFFIXES = (".py", ".md", ".cff", ".html", ".txt", ".json", ".yml", ".yaml",
                 ".ps1", ".js", ".css", "")


def load_facts(path=FACTS):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_inventory(path=INVENTORY):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def facts_stamp(facts, inventory):
    """The same fingerprint the site builder writes into docs/index.html."""
    payload = json.dumps(
        {"facts": facts, "inventory": inventory},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(REPO)).replace("\\", "/")
    except ValueError:
        return str(path)


def expand_files(patterns):
    """Turn 'docs/*.md' into the files it stands for."""
    out = []
    for pattern in patterns:
        if "*" in pattern:
            base = REPO / Path(pattern).parent
            name = Path(pattern).name
            if base.is_dir():
                out.extend(sorted(str(p) for p in base.glob(name)))
        else:
            out.append(str(REPO / pattern))
    return out


def repo_files():
    """Every file the watch rules look at."""
    for path in REPO.rglob("*"):
        if not path.is_file():
            continue
        if set(path.parts) & SKIP_DIRS:
            continue
        if path.suffix.lower() not in SKIP_SUFFIXES:
            continue
        text = str(path.relative_to(REPO)).replace("\\", "/")
        if any(text.startswith(prefix) for prefix in SKIP_PREFIXES):
            continue
        yield path
