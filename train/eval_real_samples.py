import argparse
import json
import os
import random
import sys

import torch
from torch.utils.data import DataLoader

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEBAPP = os.path.join(ROOT, "webapp")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if WEBAPP not in sys.path:
    sys.path.insert(0, WEBAPP)

from ppocr_core import aggregate, evaluate  # noqa: E402
from ppocr_data import PPOCRDataset, build_eval_items, collate, find_types  # noqa: E402

DEFAULT_REAL_DIR = os.path.join(ROOT, "samples", "candymine", "real")
DEFAULT_OLD_TYPES = [
    "out_ru/LimboFilter/map",
    "out_ru/LimboFilter/digits",
    "out/haq/mapcha/map",
    "out/jonesdevelopment/sonar/standard",
]
DEFAULT_NEW_TYPES = [
    "out_ru/limbo-photo-3digit/shadow-hollow",
    "out_ru/limbo-photo-3digit/shadow-filled",
    "out_ru/limbo-photo-3digit/flat",
    "out_ru/limbo-photo-3digit/bold",
]


def sample_items(types, limit, seed):
    rng = random.Random(seed)
    items = build_eval_items(types, no_roi_mode="frame")
    by_type = {}
    for item in items:
        by_type.setdefault(item["type"], []).append(item)
    picked = []
    for type_id in sorted(by_type):
        rows = by_type[type_id]
        rng.shuffle(rows)
        picked.extend(rows[:limit])
    return picked


def run_dataset_eval(backend, items, batch_size):
    dataset = PPOCRDataset(items, vocab=backend.vocab, augment=False, norm="paddle",
                           glyph_scale="band")
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, collate_fn=collate)
    return evaluate(backend.model, loader, backend.vocab, backend.device, amp=True)


class Model:
    def __init__(self, checkpoint, device):
        from backends import PPOCRBackend
        from ppocr_data import Vocab

        self.backend = PPOCRBackend(checkpoint, device)
        self.model = self.backend.model
        self.device = torch.device(device)
        self.vocab = Vocab(self.backend.character_list)


def load_model(checkpoint, device):
    model = Model(checkpoint, device)
    return model


def read_index(real_dir):
    with open(os.path.join(real_dir, "index.json"), encoding="utf-8-sig") as f:
        return json.load(f)


def real_frame(model, real_dir):
    from PIL import Image
    from backends import ppocr_prepare

    index = read_index(real_dir)
    results = []
    for item in index["items"]:
        if not item["file"].startswith(("candy-", "solve-", "verified-")):
            continue
        path = os.path.join(real_dir, item["file"])
        image = Image.open(path).convert("RGB")
        canvas, width = ppocr_prepare(image, None)
        px = torch.from_numpy(canvas).unsqueeze(0).to(model.device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.float16, enabled=True):
                hidden = model.model.model(px).last_hidden_state
                enc = model.model.head.encoder(hidden).last_hidden_state
                logits = model.model.head.head(enc)
            probs = torch.softmax(logits.float(), dim=-1)[0]
        result = decode_probs(probs, model.backend)
        results.append({"file": item["file"], "verified": bool(item.get("verified")),
                        "label": item.get("code"), "labelSource": item.get("codeSource"),
                        "pred": result["text"], "confidence": result["confidence"]})
    return results


def decode_probs(probs, backend):
    from backends import greedy_decode

    return greedy_decode(probs, backend.blank, backend.decode_indices)


def real_cropper(model, real_dir, crop_limit, crop_conf):
    from PIL import Image
    from pipeline import App

    index = read_index(real_dir)
    args = argparse.Namespace(checkpoint=None, device="cuda", crop_limit=crop_limit,
                              crop_conf=crop_conf, demo_types=0)
    app = App(args)
    app.backend = model.backend
    app.ready.set()
    results = []
    for item in index["items"]:
        if not item["file"].startswith(("candy-", "solve-", "verified-")):
            continue
        path = os.path.join(real_dir, item["file"])
        image = Image.open(path).convert("RGB")
        result, meta = app.predict_frame(image)
        results.append({"file": item["file"], "verified": bool(item.get("verified")),
                        "label": item.get("code"), "labelSource": item.get("codeSource"),
                        "pred": result["text"], "confidence": result["confidence"],
                        "cropMethod": meta["crop_method"]})
    return results


def real_summary(results):
    verified = [r for r in results if r["verified"]]
    labelled = [r for r in results if r["label"]]
    return {
        "n": len(results),
        "verified_n": len(verified),
        "verified_exact": sum(1 for r in verified if r["pred"] == r["label"]),
        "labelled_n": len(labelled),
        "labelled_agreement": sum(1 for r in labelled if r["pred"] == r["label"]),
        "predicted_codes": [r["pred"] for r in results],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ckpt", required=True)
    parser.add_argument("--real-dir", default=DEFAULT_REAL_DIR)
    parser.add_argument("--real-mode", choices=("frame", "cropper", "both", "none"), default="both")
    parser.add_argument("--old-types", nargs="*", default=DEFAULT_OLD_TYPES)
    parser.add_argument("--new-types", nargs="*", default=DEFAULT_NEW_TYPES)
    parser.add_argument("--limit", type=int, default=300)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--crop-limit", type=int, default=32)
    parser.add_argument("--crop-conf", type=float, default=0.99)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = load_model(args.ckpt, device)
    report = {"checkpoint": os.path.abspath(args.ckpt), "device": device}

    if args.real_mode in ("frame", "both"):
        results = real_frame(model, args.real_dir)
        report["real_frame"] = {"summary": real_summary(results), "items": results}
        print_real("REAL whole frame", results)

    if args.real_mode in ("cropper", "both"):
        results = real_cropper(model, args.real_dir, args.crop_limit, args.crop_conf)
        report["real_cropper"] = {"summary": real_summary(results), "items": results}
        print_real("REAL production cropper", results)

    types = find_types([os.path.join(ROOT, "dataset", "out"),
                        os.path.join(ROOT, "dataset", "out_ru")])
    by_id = dict(types)

    for key, wanted in (("old_types", args.old_types), ("new_types", args.new_types)):
        selected = [(t, by_id[t]) for t in wanted if t in by_id]
        missing = [t for t in wanted if t not in by_id]
        if missing:
            print("missing types:", ", ".join(missing))
        if not selected:
            continue
        items = sample_items(selected, args.limit, args.seed)
        per_type = run_dataset_eval(model, items, args.batch_size)
        aggregate_block = aggregate(per_type)
        report[key] = {"aggregate": aggregate_block, "per_type": per_type}
        print(f"--- {key} ---")
        for type_id in sorted(per_type):
            row = per_type[type_id]
            print(f"  {type_id:52s} n={row['n']:4d} exact={row['exact_match']:.3f} "
                  f"cer={row['cer']:.3f}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("written", args.out)


def print_real(title, results):
    summary = real_summary(results)
    print(f"--- {title} ---")
    for row in results:
        mark = "OK" if row["pred"] == row["label"] else "  "
        flag = "verified" if row["verified"] else (row["labelSource"] or "-")
        print(f"  {mark} label={str(row['label']):5s} pred={row['pred']:5s} "
              f"conf={row['confidence']:.3f} {flag:16s} {row['file']}")
    print(f"  verified {summary['verified_exact']}/{summary['verified_n']}  "
          f"agreement with stored labels {summary['labelled_agreement']}/{summary['labelled_n']}")


if __name__ == "__main__":
    main()
