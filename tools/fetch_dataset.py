#!/usr/bin/env python3

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REPO_ID = "Titlehhhh/captchaocr-dataset"
DEFAULT_DEST = os.path.join("dataset", "full")
LOCAL_CACHE = os.path.join(REPO_ROOT, ".hf-cache")
INVENTORY_PATH = os.path.join(REPO_ROOT, "dataset", "dataset_inventory.json")
FACTS_PATH = os.path.join(REPO_ROOT, "facts.json")
LABEL_KEYS = ("file", "type_id", "tree", "plugin", "captcha", "answer", "text", "prompt",
              "roi", "width", "height", "source")


def load_inventory(path=INVENTORY_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def match_types(types, wanted):
    selected = []
    unknown = []
    for w in wanted:
        w = w.strip().strip("/")
        if not w:
            continue
        low = w.lower()
        hits = [t for t in types if low in t["type_id"].lower()]
        if hits:
            for h in hits:
                if h not in selected:
                    selected.append(h)
        else:
            unknown.append(w)
    return selected, unknown


def resolve_cache_dir(explicit):
    if explicit:
        return os.path.abspath(explicit), "--cache-dir"
    env = os.environ.get("HF_HUB_CACHE")
    if env:
        return os.path.abspath(env), "HF_HUB_CACHE"
    home = os.environ.get("HF_HOME")
    if home:
        return os.path.abspath(os.path.join(home, "hub")), "HF_HOME"
    standard = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
    if os.access(standard, os.W_OK):
        return os.path.abspath(standard), "standard hub cache"
    return LOCAL_CACHE, "standard hub cache is read-only -> .hf-cache/"


def human(n):
    return "%.2f MB" % (n / 1048576.0)


def shard_count():
    """Read the published shard count from facts.json instead of hard-coding it."""
    try:
        with open(FACTS_PATH, encoding="utf-8") as fh:
            facts = json.load(fh)
        return int(facts["dataset"]["published"]["parquet_shards"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def print_plan(args, types, selected, unknown):
    dest = os.path.abspath(args.dest)
    print("CaptchaOCR dataset fetch - plan")
    print("  repo        : %s (dataset, revision %s)" % (args.repo_id, args.revision))
    print("  destination : %s" % dest)
    print("  types       : %d of %d in the published inventory" % (len(selected), len(types)))
    if unknown:
        print("  UNKNOWN     : %s (no such type in dataset_inventory.json)" % ", ".join(unknown))
    print()
    total = 0
    for t in selected:
        print("  %-52s %6d rows  %-8s roi=%s" % (
            t["type_id"], t["samples"], t.get("mode", "?"),
            "yes" if t.get("rows_with_roi") else "no"))
        total += t["samples"]
    print()
    print("  total       : %d rows in %d types" % (total, len(selected)))
    shards = shard_count()
    source = ("%d parquet shards" % shards) if shards else "parquet shards"
    print("  source      : %s under data/ on Hugging Face" % source)
    if len(selected) != len(types):
        print("  note        : parquet shards are downloaded whole, then rows are filtered by type")
    print()
    print("  dry run: nothing was downloaded, no network request was made.")


def extract_rows(dest, wanted):
    import pyarrow.parquet as pq

    data_dir = os.path.join(dest, "data")
    if not os.path.isdir(data_dir):
        print("no data/ directory with parquet shards under %s" % dest, file=sys.stderr)
        return 2
    shards = sorted(f for f in os.listdir(data_dir) if f.endswith(".parquet"))
    if not shards:
        print("no parquet shards under %s" % data_dir, file=sys.stderr)
        return 2
    written = 0
    types_done = {}
    for name in shards:
        path = os.path.join(data_dir, name)
        pf = pq.ParquetFile(path)
        for batch in pf.iter_batches(batch_size=1024):
            rows = batch.to_pylist()
            for row in rows:
                type_id = row["type_id"]
                if wanted is not None and type_id not in wanted:
                    continue
                type_dir = os.path.join(dest, *type_id.split("/"))
                if type_id not in types_done:
                    os.makedirs(type_dir, exist_ok=True)
                    types_done[type_id] = []
                filename = row["file"]
                with open(os.path.join(type_dir, filename), "wb") as fh:
                    fh.write(row["image"])
                label = {k: row.get(k) for k in LABEL_KEYS}
                types_done[type_id].append(label)
                written += 1
        print("  %s done" % name)
    for type_id, labels in sorted(types_done.items()):
        type_dir = os.path.join(dest, *type_id.split("/"))
        with open(os.path.join(type_dir, "labels.jsonl"), "w", encoding="utf-8") as fh:
            for label in labels:
                fh.write(json.dumps(label, ensure_ascii=False) + "\n")
    print()
    print("  extracted %d PNG rows in %d types under %s" % (written, len(types_done), dest))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="fetch_dataset.py",
        description="Download the published CaptchaOCR parquet dataset from Hugging Face and extract PNGs + labels.jsonl.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("examples:\n"
                "  python tools/fetch_dataset.py\n"
                "  python tools/fetch_dataset.py --dry-run\n"
                "  python tools/fetch_dataset.py --types haq/mapcha/map GalleryCaptcha/ru-symbols\n"),
    )
    ap.add_argument("--repo-id", default=DEFAULT_REPO_ID, help="HF dataset repo id")
    ap.add_argument("--dest", default=os.path.join(REPO_ROOT, DEFAULT_DEST),
                    help="destination directory (default: dataset/full)")
    ap.add_argument("--types", nargs="+", default=[], metavar="TYPE",
                    help="extract only these types, e.g. haq/mapcha/map or GalleryCaptcha/ru-symbols")
    ap.add_argument("--revision", default="main", help="repo revision (default: main)")
    ap.add_argument("--cache-dir", default=None, help="hub cache directory")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan and exit without downloading (no network access)")
    ap.add_argument("--inventory", default=INVENTORY_PATH,
                    help="path to dataset_inventory.json (default: dataset/dataset_inventory.json)")
    args = ap.parse_args(argv)

    inventory = load_inventory(args.inventory)
    types = inventory["types"]
    selected = types
    unknown = []
    if args.types:
        selected, unknown = match_types(types, args.types)
        if not selected:
            print("No known type matches %s. Known types:\n  %s"
                  % (", ".join(args.types), "\n  ".join(t["type_id"] for t in types)),
                  file=sys.stderr)
            return 2

    if args.dry_run:
        print_plan(args, types, selected, unknown)
        return 0

    if len(selected) == len(types):
        filter_ids = None
    else:
        filter_ids = {t["type_id"] for t in selected}
    cache_dir, _why = resolve_cache_dir(args.cache_dir)
    return do_download(args, filter_ids, cache_dir)


def do_download(args, wanted, cache_dir):
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("huggingface_hub is not installed. Install it first:\n"
              "    pip install -U huggingface_hub", file=sys.stderr)
        return 2
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("pyarrow is not installed. Install it first:\n"
              "    pip install -r requirements.txt", file=sys.stderr)
        return 2

    dest = os.path.abspath(args.dest)
    os.makedirs(dest, exist_ok=True)
    print("Downloading %s parquet shards -> %s" % (args.repo_id, dest))
    snapshot_download(
        repo_id=args.repo_id,
        repo_type="dataset",
        revision=args.revision,
        local_dir=dest,
        cache_dir=cache_dir,
        allow_patterns=["data/*.parquet", "dataset_inventory.json", "README.md", "LICENSE"],
    )
    return extract_rows(dest, wanted)


if __name__ == "__main__":
    sys.exit(main())
