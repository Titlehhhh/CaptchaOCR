import argparse
import os
import sys

import torch


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Interpolate two fine-tuned checkpoints (weight soup) without the base model.")
    ap.add_argument("--ckpt-a", required=True, help="first fine-tuned checkpoint (.pt)")
    ap.add_argument("--ckpt-b", required=True, help="second fine-tuned checkpoint (.pt)")
    ap.add_argument("--alpha", type=float, default=0.5,
                    help="weight of ckpt-a: theta = alpha*a + (1-alpha)*b")
    ap.add_argument("--out", required=True, help="output checkpoint (.pt)")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    a = torch.load(args.ckpt_a, map_location="cpu", weights_only=False)
    b = torch.load(args.ckpt_b, map_location="cpu", weights_only=False)
    for ck, path in ((a, args.ckpt_a), (b, args.ckpt_b)):
        if not isinstance(ck, dict) or "model" not in ck:
            raise SystemExit(f"{path}: no 'model' key - is it a fine-tune checkpoint?")
    if a.get("character_list") and b.get("character_list"):
        if list(a["character_list"]) != list(b["character_list"]):
            raise SystemExit("checkpoints have different character_list; cannot soup")
    char_list = a.get("character_list") or b.get("character_list")
    if char_list is None:
        raise SystemExit("checkpoints have no character_list; cannot soup safely")

    alpha = float(args.alpha)
    if not (0.0 <= alpha <= 1.0):
        raise SystemExit(f"--alpha must be in [0, 1], got {alpha}")
    aa, ab = a.get("args") or {}, b.get("args") or {}
    for key in ("model", "expand_charset", "norm", "glyph_scale"):
        if key in aa and key in ab and aa[key] != ab[key]:
            raise SystemExit(f"checkpoint args differ in {key}: {aa[key]!r} vs {ab[key]!r}")
    wa, wb = a["model"], b["model"]
    if set(wa) != set(wb):
        raise SystemExit("checkpoints have different state_dict keys")
    out_state = {}
    n_mix = 0
    for k in wa:
        va, vb = wa[k], wb[k]
        if tuple(va.shape) != tuple(vb.shape):
            raise SystemExit(f"shape mismatch for {k}: {tuple(va.shape)} vs {tuple(vb.shape)}")
        if va.is_floating_point():
            out_state[k] = (alpha * va.float() + (1.0 - alpha) * vb.float()).to(va.dtype).contiguous()
            n_mix += 1
        else:
            out_state[k] = va.clone()

    payload = {
        "model": out_state,
        "epoch": a.get("epoch", b.get("epoch")),
        "step": a.get("step", b.get("step")),
        "args": a.get("args") or b.get("args") or {},
        "character_list": list(char_list),
        "soup": {
            "ckpt_a": os.path.abspath(args.ckpt_a),
            "ckpt_b": os.path.abspath(args.ckpt_b),
            "alpha": alpha,
            "mixed_tensors": n_mix,
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    torch.save(payload, args.out)
    print(f"soup: alpha={alpha} ({n_mix} float tensors mixed) -> {os.path.abspath(args.out)}")
    print("evaluate with: finetune_ppocr.py --eval-only --init-from <out.pt> --out <eval_dir> ...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
