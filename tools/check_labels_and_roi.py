import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paths import REPO  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "webapp"))
from numberword import is_numberword_type, self_test as numberword_self_test, spell  # noqa: E402

try:
    from PIL import Image
except ImportError:
    Image = None


NUMBER_WORD_TYPES = {
    "GalleryCaptcha/ru-numberword",
    "GalleryCaptcha/ru-numberword-caption",
    "LimboFilter/map",
    "LimboFilter/framed3x3",
    "LimboFilter/framed2x2",
}

REVERSED_TEXT_TYPES = {
    "LagBug/XProtect/reverse",
}


def type_dirs(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        parts = os.path.relpath(dirpath, root).split(os.sep)
        if "real_shots" in parts:
            continue
        if "labels.jsonl" in filenames:
            out.append(dirpath)
    return sorted(out)


def check(root):
    problems = numberword_self_test()
    if problems:
        print("!! the checker's own spelling is broken:")
        for p in problems[:20]:
            print("   ", p)
        return 1

    label_mismatch = 0
    roi_problems = 0
    samples = 0
    with_roi = 0
    per_type = {}

    for d in type_dirs(root):
        rel = os.path.relpath(d, root).replace(os.sep, "/")
        rows = [json.loads(l) for l in open(os.path.join(d, "labels.jsonl"), encoding="utf-8")]
        t_bad = 0
        t_roi = 0
        t_min = None
        t_max = 0
        for row in rows:
            samples += 1
            answer = row.get("answer")
            text = row.get("text")
            if answer is None or text is None:
                continue

            if rel in NUMBER_WORD_TYPES or is_numberword_type(rel):
                n = int(answer)
                want = spell(n)
                if text != want:
                    t_bad += 1
                    label_mismatch += 1
                    print(f"!! {rel}/{row['file']}: answer {answer} -> text {text!r}, expected {want!r}")
            elif rel in REVERSED_TEXT_TYPES:
                if answer != text[::-1]:
                    t_bad += 1
                    label_mismatch += 1
                    print(f"!! {rel}/{row['file']}: answer {answer!r} is not the reverse of text {text!r}")
            else:
                if text != answer:
                    t_bad += 1
                    label_mismatch += 1
                    print(f"!! {rel}/{row['file']}: text {text!r} != answer {answer!r}")

            roi = row.get("roi")
            if not roi:
                continue
            t_roi += 1
            with_roi += 1
            x, y, w, h = roi
            if w <= 0 or h <= 0:
                roi_problems += 1
                print(f"!! {rel}/{row['file']}: empty roi {roi}")
                continue
            if x < 0 or y < 0 or x + w > row["width"] or y + h > row["height"]:
                roi_problems += 1
                print(f"!! {rel}/{row['file']}: roi {roi} outside {row['width']}x{row['height']}")
                continue
            if Image is None:
                continue
            png = os.path.join(d, row["file"])
            with Image.open(png) as im:
                crop = im.convert("RGB").crop((x, y, x + w, y + h))
                colors = crop.getcolors(maxcolors=1 << 22)
            n_colors = len(colors)
            if n_colors <= 1:
                roi_problems += 1
                print(f"!! {rel}/{row['file']}: roi {roi} is a single colour")
            t_min = n_colors if t_min is None else min(t_min, n_colors)
            t_max = max(t_max, n_colors)

        per_type[rel] = (len(rows), t_bad, t_roi, t_min, t_max)

    print()
    print(f"{'type':<40} {'n':>5} {'label bad':>10} {'with roi':>9} {'roi colours':>16}")
    print("-" * 84)
    for rel, (n, bad, r, t_min, t_max) in per_type.items():
        band = f"{t_min}-{t_max}" if t_min is not None else "-"
        print(f"{rel:<40} {n:>5} {bad:>10} {r:>9} {band:>16}")
    print("-" * 84)
    print(f"{samples} samples, {with_roi} with a roi")
    print(f"label mismatches: {label_mismatch}")
    print(f"roi problems:     {roi_problems}")
    ok = label_mismatch == 0 and roi_problems == 0
    verdict = "OK" if ok else "<-- CHECK"
    print("RESULT:", verdict)
    return 0 if ok else 1


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="check_labels_and_roi.py",
        description="Re-derive the labels of a generated dataset and check that every "
                    "roi() band is inside the canvas and is not a flat colour.")
    ap.add_argument("root", nargs="?", default=os.path.join(REPO, "dataset", "out_ru"),
                    help="dataset root (default: <repo>/dataset/out_ru)")
    return ap.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    sys.exit(check(args.root))
