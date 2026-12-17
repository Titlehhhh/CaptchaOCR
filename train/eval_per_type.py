#!/usr/bin/env python
"""Per-type evaluation of published PP-OCRv6 checkpoints on local renders.

The sample is deterministic: seed 42, 200 rows per type from ``dataset/out`` and
``dataset/out_ru`` (27 types, 5,400 rows by default), the same sample used by
the scratch per-type report.  It measures:

* baseline greedy CTC decoding;
* type-aware masked greedy decoding (per-type alphabet from ``webapp/type_policy.py``);
* prefix beam search, with and without the type mask/length constraints;
* TTA (average logits over mild canvas views, e.g. horizontal shifts).

Types are known from the local labels, so the mask and length constraints are
applied only there; unknown types would decode unmasked.  For word-to-number
types the JSON also records exact answer accuracy after ``webapp/numberword.py``
post-processing.

Example:
    .venv-gpu\\Scripts\\python.exe train\\eval_per_type.py --model medium ^
        --modes baseline masked masked_beam tta tta_beam --beam-width 5
"""
import argparse
import glob
import json
import os
import random
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("HF_HOME", os.path.join(ROOT, ".hf-cache"))
os.environ.setdefault("HF_HUB_CACHE", os.path.join(ROOT, ".hf-cache", "hub"))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
sys.path.insert(0, ROOT)

MODELS = {
    "medium": "Titlehhhh/captchaocr-ppocrv6-medium",
    "small": "Titlehhhh/captchaocr-ppocrv6-small",
}
ALL_MODES = ("baseline", "masked", "beam", "masked_beam",
             "tta", "tta_masked", "tta_beam")
TTA_MODES = ("tta", "tta_masked", "tta_beam")
BEAM_MODES = ("beam", "masked_beam", "tta_beam")
MASKED_MODES = ("masked", "masked_beam", "tta_masked", "tta_beam")


def find_model_snapshot(repo_id):
    cache = os.path.join(ROOT, ".hf-cache", "hub", "models--" + repo_id.replace("/", "--"))
    for snap in sorted(glob.glob(os.path.join(cache, "snapshots", "*"))):
        if os.path.isfile(os.path.join(snap, "model.safetensors")):
            return snap
    return None


def load_vocab():
    from train.finetune.ppocr_data import Vocab

    hub = os.path.join(ROOT, ".hf-cache", "hub")
    patterns = [
        "models--Titlehhhh--captchaocr-ppocrv6/snapshots/*/preprocessor_config.json",
        "models--Titlehhhh--captchaocr-ppocrv6-*/snapshots/*/preprocessor_config.json",
        "models--Titlehhhh--captchaocr-ppocrv6-*_onnx/snapshots/*/character_list.txt",
    ]
    for pattern in patterns:
        for path in sorted(glob.glob(os.path.join(hub, pattern))):
            if path.endswith(".json"):
                with open(path, encoding="utf-8") as f:
                    chars = json.load(f)["character_list"]
            else:
                with open(path, encoding="utf-8") as f:
                    chars = f.read().splitlines()
            if len(chars) == 18762:
                return Vocab(chars), path
    raise FileNotFoundError("no cached 18,762-entry character list found")


def load_checkpoint(path, device):
    import torch

    from transformers import PPOCRV6SmallRecForTextRecognition

    ck = torch.load(path, map_location="cpu", weights_only=False)
    model = PPOCRV6SmallRecForTextRecognition.from_pretrained(
        "PaddlePaddle/PP-OCRv6_medium_rec_safetensors")
    init_w = ck["model"].get("head.head.weight")
    if init_w is not None and init_w.shape[0] != model.head.head.out_features:
        old_head = model.head.head
        model.head.head = torch.nn.Linear(old_head.in_features, init_w.shape[0], bias=True)
    model.load_state_dict(ck["model"])
    return model.eval().to(device), path


def load_model(repo_id, device):
    from transformers import PPOCRV6SmallRecForTextRecognition

    if os.path.isfile(repo_id):
        return load_checkpoint(repo_id, device)
    snap = find_model_snapshot(repo_id)
    model = PPOCRV6SmallRecForTextRecognition.from_pretrained(
        snap or repo_id, local_files_only=bool(snap))
    return model.eval().to(device), snap


def forward(model, px, tta_views=None):
    import torch

    from train.finetune.ppocr_core import forward_logits, forward_logits_tta

    with torch.no_grad():
        with torch.autocast("cuda", dtype=torch.float16,
                            enabled=px.device.type == "cuda"):
            if tta_views:
                logits = forward_logits_tta(model, px, tta_views)
            else:
                logits = forward_logits(model, px)
    return logits.float()


def _decode_sequence(seq, vocab):
    chars = []
    prev = -1
    blank = int(vocab.blank)
    for k in seq:
        k = int(k)
        if k != prev and k != blank:
            chars.append(k)
        prev = k
    return vocab.decode(chars)


def greedy_batch(logp, types, vocab, masked):
    """Fast greedy CTC decode on a batch; logp is float32 on the model device."""
    import torch

    n = logp.shape[0]
    out = [None] * n
    if not masked:
        arg = logp.argmax(-1).cpu().tolist()
        return [_decode_sequence(seq, vocab) for seq in arg]
    groups = {}
    for i, type_id in enumerate(types):
        from webapp import type_policy

        allowed = type_policy.allowed_indices(type_id, vocab)
        key = tuple(sorted(set(allowed) | {int(vocab.blank)})) if allowed else None
        groups.setdefault(key, []).append(i)
    for key, rows in groups.items():
        sub = logp[rows]
        if key is not None:
            idx = torch.tensor(key, dtype=torch.long, device=logp.device)
            sub = sub[:, :, idx]
            arg = sub.argmax(-1).cpu().tolist()
            for row, local in zip(rows, arg):
                out[row] = _decode_sequence([key[k] for k in local], vocab)
        else:
            arg = sub.argmax(-1).cpu().tolist()
            for row, seq in zip(rows, arg):
                out[row] = _decode_sequence(seq, vocab)
    return out


def beam_batch(logp_cpu, types, vocab, beam_width, masked, length_aware):
    from webapp import type_policy
    from train.finetune.ppocr_core import ctc_prefix_beam_search

    out = []
    for i, type_id in enumerate(types):
        allowed = None
        min_len = max_len = None
        if masked:
            allowed = type_policy.allowed_indices(type_id, vocab)
            if length_aware:
                min_len, max_len = type_policy.length_bounds(type_id)
        out.append(ctc_prefix_beam_search(
            logp_cpu[i], vocab, beam_width=beam_width, allowed=allowed,
            min_len=min_len, max_len=max_len))
    return out


def build_items(seed, samples_per_type, limit_types=None):
    from train.finetune.ppocr_data import find_types, read_labels

    roots = [os.path.join(ROOT, "dataset", "out"),
             os.path.join(ROOT, "dataset", "out_ru")]
    types = find_types(roots)
    rng = random.Random(seed)
    items = []
    for type_id, directory in types:
        rows = read_labels(directory)
        k = min(samples_per_type, len(rows))
        if limit_types and not any(p in type_id for p in limit_types):
            picked = []
        else:
            picked = rng.sample(rows, k)
        for r in picked:
            text = r.get("text") or r.get("answer") or ""
            answer = r.get("answer") if r.get("answer") is not None else text
            roi = r.get("roi") or None
            item = {
                "type": type_id,
                "path": os.path.join(directory, r["file"]),
                "text": text,
                "answer": str(answer),
                "roi": roi,
                "has_roi": bool(roi),
            }
            if not roi:
                item["roi_mode"] = "frame"
            items.append(item)
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=tuple(MODELS), default="medium")
    ap.add_argument("--models", default=None,
                    help="comma-separated models (medium,small); overrides --model")
    ap.add_argument("--modes", default="baseline,masked,masked_beam",
                    help="comma-separated modes: " + ", ".join(ALL_MODES))
    ap.add_argument("--beam-width", type=int, default=5)
    ap.add_argument("--tta-views", default="id,vshift-1,vshift+1",
                    help="comma-separated canvas views for TTA")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--samples-per-type", type=int, default=200)
    ap.add_argument("--limit-types", nargs="*", default=None,
                    help="substring filters for a quick run")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", default=None, help="write JSON results here")
    ap.add_argument("--checkpoint", default=None,
                    help="local .pt checkpoint to evaluate as well")
    ap.add_argument("--checkpoint-name", default="checkpoint")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    import torch
    import torch.nn.functional as F

    from train.finetune.ppocr_data import PPOCRDataset, collate
    from webapp import type_policy

    try:
        from train.metrics import levenshtein as lev
    except ImportError:
        from metrics import levenshtein as lev

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    bad = [m for m in modes if m not in ALL_MODES]
    if bad:
        ap.error("unknown modes: %s" % ", ".join(bad))
    models = ([m.strip() for m in args.models.split(",") if m.strip()]
              if args.models else [args.model])
    if args.checkpoint:
        MODELS[args.checkpoint_name] = args.checkpoint
        models.append(args.checkpoint_name)
    tta_views = [v.strip() for v in args.tta_views.split(",") if v.strip()]

    device = torch.device(args.device if args.device != "auto" else
                          ("cuda" if torch.cuda.is_available() else "cpu"))
    vocab, vocab_path = load_vocab()
    items = build_items(args.seed, args.samples_per_type, args.limit_types)
    if not items:
        raise SystemExit("no local label rows matched --limit-types")
    ds = PPOCRDataset(items, vocab, glyph_scale="band", norm="paddle")
    batches = []
    for start in range(0, len(items), args.batch_size):
        chunk = [ds[i] for i in range(start, min(start + args.batch_size, len(items)))]
        batches.append(collate(chunk))
    if not args.quiet:
        print(f"types={len({i['type'] for i in items})} rows={len(items)} "
              f"vocab={len(vocab.character_list)} from {vocab_path}", flush=True)

    payload = {
        "seed": args.seed, "samples_per_type": args.samples_per_type,
        "rows": len(items), "modes": modes, "beam_width": args.beam_width,
        "tta_views": tta_views, "vocab_source": os.path.relpath(vocab_path, ROOT),
        "models": {},
    }
    for model_name in models:
        repo = MODELS[model_name]
        t0 = time.time()
        model, snap = load_model(repo, device)
        load_s = time.time() - t0
        if not args.quiet:
            print(f"model={model_name} repo={repo} snapshot="
                  f"{os.path.basename(snap) if snap else 'remote'} load={load_s:.1f}s",
                  flush=True)
        stats = {m: {} for m in modes}
        decode_time = {m: 0.0 for m in modes}
        infer_time = 0.0

        def record(mode, i, pred):
            item = items[i]
            type_id = item["type"]
            d = stats[mode].setdefault(type_id, {
                "n": 0, "exact": 0, "exact_answer": 0, "cer_sum": 0.0})
            d["n"] += 1
            if pred == item["text"]:
                d["exact"] += 1
            golden = item["text"]
            if golden:
                d["cer_sum"] += lev(pred, golden) / len(golden)
            solved = type_policy.solve_answer(pred, type_id)
            answer_pred = solved if solved is not None else pred
            if answer_pred == item["answer"]:
                d["exact_answer"] += 1

        for batch in batches:
            px = batch["images"].to(device, non_blocking=True)
            types = batch["types"]
            need_plain = any(m not in TTA_MODES for m in modes)
            need_tta = any(m in TTA_MODES for m in modes)
            logp_plain = logp_tta = None
            t_inf = time.perf_counter()
            if need_plain:
                logits = forward(model, px, None)
                logp_plain = F.log_softmax(logits, dim=-1)
            if need_tta:
                logits = forward(model, px, tta_views)
                logp_tta = F.log_softmax(logits, dim=-1)
            torch.cuda.synchronize()
            infer_time += time.perf_counter() - t_inf

            # plain greedy modes
            for mode in modes:
                if mode in ("baseline", "masked"):
                    t = time.perf_counter()
                    preds = greedy_batch(logp_plain, types, vocab,
                                         masked=(mode == "masked"))
                    decode_time[mode] += time.perf_counter() - t
                    for local_i, pred in enumerate(preds):
                        record(mode, batch["indices"][local_i], pred)
            # TTA greedy modes
            for mode in modes:
                if mode in ("tta", "tta_masked"):
                    t = time.perf_counter()
                    preds = greedy_batch(logp_tta, types, vocab,
                                         masked=(mode == "tta_masked"))
                    decode_time[mode] += time.perf_counter() - t
                    for local_i, pred in enumerate(preds):
                        record(mode, batch["indices"][local_i], pred)
            # beam modes (share a CPU copy of log-probabilities per batch)
            beam_needed = [m for m in modes if m in BEAM_MODES]
            if beam_needed:
                need_plain_beam = any(m == "beam" for m in beam_needed)
                need_tta_beam = any(m == "tta_beam" for m in beam_needed)
                cpu_plain = logp_plain.cpu() if need_plain_beam else None
                cpu_tta = logp_tta.cpu() if need_tta_beam else None
                for mode in beam_needed:
                    t = time.perf_counter()
                    if mode == "beam":
                        preds = beam_batch(cpu_plain, types, vocab, args.beam_width,
                                           masked=False, length_aware=False)
                    elif mode == "masked_beam":
                        preds = beam_batch(logp_plain.cpu(), types, vocab,
                                           args.beam_width, masked=True,
                                           length_aware=True)
                    else:
                        preds = beam_batch(cpu_tta, types, vocab, args.beam_width,
                                           masked=True, length_aware=True)
                    decode_time[mode] += time.perf_counter() - t
                    for local_i, pred in enumerate(preds):
                        record(mode, batch["indices"][local_i], pred)

        model_out = {"repo": repo,
                     "snapshot": os.path.relpath(snap, ROOT).replace("\\", "/")
                     if snap else None,
                     "load_seconds": round(load_s, 2),
                     "infer_seconds": round(infer_time, 2),
                     "decode_seconds": {m: round(decode_time[m], 2) for m in modes},
                     "results": {}}
        for mode in modes:
            per_type = {}
            for type_id, d in stats[mode].items():
                n = d["n"]
                per_type[type_id] = {
                    "n": n,
                    "exact_pct": round(100.0 * d["exact"] / n, 2),
                    "cer": round(d["cer_sum"] / n, 4),
                    "exact_answer_pct": round(100.0 * d["exact_answer"] / n, 2),
                }
            n_total = sum(v["n"] for v in per_type.values())
            exact_total = sum(d["exact"] for d in stats[mode].values())
            cer_micro = sum(v["cer"] * v["n"] for v in per_type.values()) / max(n_total, 1)
            exact_pcts = [v["exact_pct"] for v in per_type.values()]
            cer_med = statistics.median(v["cer"] for v in per_type.values())
            overall = {
                "n": n_total,
                "exact_micro_pct": round(100.0 * exact_total / max(n_total, 1), 2),
                "cer_micro": round(cer_micro, 4),
                "exact_median_pct": round(statistics.median(exact_pcts), 2),
                "cer_median": round(cer_med, 4),
            }
            model_out["results"][mode] = {"overall": overall, "per_type": per_type}
            if not args.quiet:
                print(f"  {mode:12s} micro exact={overall['exact_micro_pct']:5.2f}% "
                      f"CER={overall['cer_micro']:.4f} "
                      f"median exact={overall['exact_median_pct']:5.2f}% "
                      f"decode={decode_time[mode]:.1f}s", flush=True)
        payload["models"][model_name] = model_out
        del model
        if device.type == "cuda":
            torch.cuda.empty_cache()

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        print("wrote", args.out, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
