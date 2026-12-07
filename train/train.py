import argparse
import json
import os
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paths import OUT, OUT_RU, REPO
from train.captcha_crnn import (BLANK, CHARSET, CYRILLIC, CaptchaDataset, CRNN, build_encoder,
                                build_items, cer, collate, find_types, greedy_decode, read_labels)

OUT_DIRS = [OUT, OUT_RU]

EXCLUDE = [
    "LagBug/XProtect/drop",
    "LagBug/XProtect/jump",
    "LagBug/XProtect/sneak",
    "LagBug/XProtect/different",
    "China2B2T/Captcha/wool",
    "jSdCool/minecaptcha/image",
    "GalleryCaptcha/ru-object-swatch",
    "CaptchaGUI/clickblock",
    "LagBug/XProtect/slot",
    "FeelingAlive0/AdvancedCaptcha/button",
    "jSdCool/minecaptcha/image",
    "LimboFilter/map",
    "GalleryCaptcha/ru-numberword",
    "GalleryCaptcha/ru-numberword-caption",
]

QUICK_TYPES = [
    "BotFilter/map",
    "GalleryCaptcha/ru-web",
    "irootdev/AnBot/captcha",
    "InstantlyMoist/Captcha/textcaptcha",
    "jSdCool/minecaptcha/text",
    "Archy-X/Krypton/map",
]
QUICK_VAL = ["InstantlyMoist/Captcha/textcaptcha", "haq/mapcha/map"]


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--quick", action="store_true", help="small smoke run")
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--lr", type=float, default=3e-3)
    p.add_argument("--head-lr", type=float, default=None,
                   help="learning rate for the head (default: lr / 10)")
    p.add_argument("--glyph-height", type=int, default=32)
    p.add_argument("--charset", choices=["latin", "cyrillic"], default="latin")
    p.add_argument("--types", nargs="*", default=None,
                   help="substring filters on the type id")
    p.add_argument("--val-types", nargs="*", default=None)
    p.add_argument("--limit-per-type", type=int, default=None)
    p.add_argument("--out", default=os.path.join(REPO, "train", "run"))
    p.add_argument("--save-every", type=int, default=200, help="steps between checkpoints")
    p.add_argument("--log-every", type=int, default=50)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--no-augment", action="store_true")
    p.add_argument("--augment-affine", action="store_true",
                   help="also apply a small rotation/shift/scale to the band. Off by "
                        "default: the JPEG/WebP/brightness pass is the documented "
                        "augmentation. Measured: without it the model memorises the "
                        "training styles instead of learning the glyphs")
    p.add_argument("--seed", type=int, default=1234)
    p.add_argument("--threads", type=int, default=0)
    p.add_argument("--device", default="auto",
                   help="auto | cuda | cpu | cuda:0")
    p.add_argument("--amp", action=argparse.BooleanOptionalAction, default=True,
                   help="mixed precision on the GPU (default on)")
    p.add_argument("--workers", type=int, default=0,
                   help="dataloader workers; on a GPU the image decoding is the bottleneck")
    p.add_argument("--trees", choices=["out", "out_ru", "both"], default="both",
                   help="which dataset tree to train on")
    p.add_argument("--allow-no-roi", action="store_true",
                   help="also train on types that have no text band. Off by default: a type "
                        "without a band is the ill-posed 'find the string somewhere in this "
                        "picture' task, and training on it teaches the model to read the "
                        "wrong line")
    p.add_argument("--exclude-types", nargs="*", default=None,
                   help="extra type ids to leave out, on top of the built-in list")
    return p.parse_args()


def pick_device(spec):
    if spec == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dev = torch.device(spec)
    if dev.type == "cuda" and not torch.cuda.is_available():
        print(f"warning: {spec} requested but CUDA is not available - falling back to CPU",
              file=sys.stderr)
        return torch.device("cpu")
    return dev


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def split_types(types, val_types, quick):
    val_types = val_types or []
    if quick:
        train_ids = [t for t in QUICK_TYPES if t not in val_types]
        val_ids = [t for t in (val_types or QUICK_VAL)]
    else:
        val_set = set(val_types)
        train_ids = [t for t in types if t not in val_set]
        val_ids = [t for t in types if t in val_set]
    return train_ids, val_ids


def select(types, ids):
    keep = None if ids is None else set(ids)
    return [(tid, d) for tid, d, _r in types if keep is None or tid in keep]


def prepare_device(args):
    if args.threads:
        torch.set_num_threads(args.threads)
    set_seed(args.seed)
    device = pick_device(args.device)
    if device.type == "cuda":
        print(f"device: {torch.cuda.get_device_name(0)} "
              f"({torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB)")
    else:
        print("device: cpu")
    return device


def discover_types(args):
    all_found = find_types(OUT_DIRS, exclude=EXCLUDE)
    if args.trees != "both":
        want = "out_ru" if args.trees == "out_ru" else "out"
        all_found = [(t, d, r) for t, d, r in all_found if r.endswith(want)]
    if args.exclude_types:
        all_found = [(t, d, r) for t, d, r in all_found
                     if not any(e in t for e in args.exclude_types)]
    if args.types:
        all_types = [(t, d, r) for t, d, r in all_found
                     if any(w in t for w in args.types)]
    else:
        all_types = all_found

    found_ids = {t for t, _, _ in all_types}
    missing_val = [t for t in (args.val_types or []) if t not in found_ids]
    if missing_val:
        print("ERROR: these --val-types strings match no discovered type id: "
              + ", ".join(missing_val), file=sys.stderr)
        print("       A held-out type must be an exact type id that survives "
              "--types, --trees and the exclusion list, and it must be listed in "
              "--types as well - otherwise it is never discovered and the split is "
              "not a split at all.", file=sys.stderr)
        return None
    return all_types


def filter_training_types(args, all_types, cs):
    kept = []
    dropped_band = []
    dropped_partial_band = []
    dropped_charset = []
    keep_files = {}
    for t, d, _r in all_types:
        rows = read_labels(d)
        with_roi = [row for row in rows if row.get("roi")]
        if not args.allow_no_roi:
            if not with_roi:
                dropped_band.append(t)
                continue
            if len(with_roi) < len(rows):
                dropped_partial_band.append((t, len(rows) - len(with_roi)))
                keep_files[t] = {row["file"] for row in with_roi}
        bad = 0
        for row in rows:
            text = row.get("text") or row.get("answer") or ""
            if len(cs.encode(text)) != len(text):
                bad += 1
        if bad:
            dropped_charset.append((t, bad))
            continue
        kept.append((t, d, _r))
    if dropped_band:
        print("no text band, not training on: " + ", ".join(dropped_band))
    if dropped_partial_band:
        print("samples without a text band, dropped: "
              + ", ".join(f"{t} ({n})" for t, n in dropped_partial_band))
    if dropped_charset:
        print(f"labels are not in the {args.charset} charset, not training on: "
              + ", ".join(f"{t} ({n} rows)" for t, n in dropped_charset))
    if args.quick:
        quick_ids = set(QUICK_TYPES + QUICK_VAL)
        kept = [(t, d, r) for t, d, r in kept if t in quick_ids]
    return kept, keep_files


def build_datasets(args, train_items, val_items, encode):
    train_ds = CaptchaDataset(train_items, encode, glyph_height=args.glyph_height,
                              augment=not args.no_augment, seed=args.seed,
                              affine=args.augment_affine)
    val_ds = CaptchaDataset(val_items, encode, glyph_height=args.glyph_height,
                            augment=False)
    return train_ds, val_ds


def build_loaders(args, train_ds, val_ds, val_items):
    loader = torch.utils.data.DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                                         collate_fn=collate, num_workers=args.workers,
                                         drop_last=False, persistent_workers=args.workers > 0)
    val_loader = torch.utils.data.DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                                             collate_fn=collate, num_workers=args.workers,
                                             persistent_workers=args.workers > 0) if val_items else None
    return loader, val_loader


def build_model(args, num_classes, device):
    model = CRNN(num_classes, glyph_height=args.glyph_height)
    model.to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"model: {num_classes} classes, {n_params:,} parameters")
    return model, n_params


def build_optimizer(args, model, loader):
    head_lr = args.head_lr if args.head_lr is not None else args.lr / 10
    cnn_params = list(model.cnn.parameters()) + list(model.rnn.parameters())
    head_params = list(model.fc.parameters())
    opt = torch.optim.AdamW(
        [{"params": cnn_params, "lr": args.lr}, {"params": head_params, "lr": head_lr}],
        weight_decay=1e-2)
    steps_per_epoch = max(1, len(loader))
    resume_slack = steps_per_epoch if args.resume else 0
    total_steps = args.epochs * steps_per_epoch + resume_slack
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=[args.lr, head_lr], total_steps=total_steps,
        pct_start=0.05)
    ctc = nn.CTCLoss(blank=BLANK, zero_infinity=True)
    return opt, sched, ctc, head_lr


def resume_from_checkpoint(args, model, opt, sched, train_ds, ckpt_dir):
    start_epoch, step = 0, 0
    if not args.resume:
        return start_epoch, step

    ckpts = sorted(
        (f for f in os.listdir(ckpt_dir) if f.startswith("step_") and f.endswith(".pt")),
        key=lambda f: int(f[5:-3]))
    if not ckpts:
        print("no checkpoint found, starting fresh")
        return start_epoch, step

    path = os.path.join(ckpt_dir, ckpts[-1])
    state = torch.load(path, map_location="cpu", weights_only=False)
    model.load_state_dict(state["model"])
    opt.load_state_dict(state["optim"])
    sched.load_state_dict(state["sched"])
    start_epoch = state["epoch"]
    step = state["step"]
    torch.set_rng_state(state["rng"])
    if state.get("cuda_rng") and torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["cuda_rng"])
    if state.get("aug_rng"):
        train_ds.rng.setstate(state["aug_rng"])
    print(f"resumed from {path} (epoch {start_epoch}, step {step})")
    return start_epoch, step


def save_checkpoint(ckpt_dir, epoch, step, model, opt, sched, train_ds, args, charset):
    path = os.path.join(ckpt_dir, f"step_{step:07d}.pt")
    torch.save({
        "model": model.state_dict(),
        "optim": opt.state_dict(),
        "sched": sched.state_dict(),
        "epoch": epoch,
        "step": step,
        "rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        "aug_rng": train_ds.rng.getstate(),
        "args": vars(args),
        "charset": charset,
    }, path)
    keep = sorted((f for f in os.listdir(ckpt_dir) if f.startswith("step_")),
                  key=lambda f: int(f[5:-3]))
    for f in keep[:-2]:
        os.remove(os.path.join(ckpt_dir, f))
    print(f"  checkpoint -> {os.path.basename(path)}", flush=True)


def evaluate(loader_, model, device, decode):
    if loader_ is None:
        return None
    model.eval()
    per_type = {}
    total_exact, total_cer, n = 0, 0.0, 0
    with torch.no_grad():
        for batch in loader_:
            logits, t = model(batch["images"].to(device))
            preds = greedy_decode(logits.float().cpu(), decode)
            offset = 0
            for i, (pred, conf) in enumerate(preds):
                gold = batch["labels"][offset:offset + int(batch["lengths"][i])]
                gold_text = decode(gold.tolist())
                typ = batch["types"][i]
                d = per_type.setdefault(typ, {"n": 0, "exact": 0, "cer": 0.0})
                d["n"] += 1
                if pred == gold_text:
                    d["exact"] += 1
                c = cer(pred, gold_text)
                if c is not None:
                    d["cer"] += c
                offset += int(batch["lengths"][i])
                total_exact += int(pred == gold_text)
                total_cer += c or 0.0
                n += 1
    model.train()
    for d in per_type.values():
        d["accuracy"] = d["exact"] / max(1, d["n"])
        d["cer"] = d["cer"] / max(1, d["n"])
    return {"overall": {"n": n, "accuracy": total_exact / max(1, n),
                        "cer": total_cer / max(1, n)}, "per_type": per_type}


def train_epochs(args, model, loader, val_loader, opt, sched, ctc, scaler, device, decode,
                 train_ds, ckpt_dir, start_epoch, step, charset, use_amp, t0):
    t_log = t0
    for epoch in range(start_epoch, args.epochs):
        window_loss, window_images, epoch_loss = 0.0, 0, 0.0
        t_epoch0 = time.time()
        for batch in loader:
            images = batch["images"].to(device, non_blocking=True)
            labels = batch["labels"].to(device)
            lengths = batch["lengths"].to(device)
            with torch.amp.autocast("cuda", enabled=use_amp):
                logits, t = model(images)
                log_probs = logits.log_softmax(dim=-1).permute(1, 0, 2)
                input_lengths = torch.full((logits.shape[0],), t, dtype=torch.long,
                                           device=device)
                loss = ctc(log_probs, labels, input_lengths, lengths)
            opt.zero_grad(set_to_none=True)
            if torch.isfinite(loss):
                scaler.scale(loss).backward()
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt)
                scaler.update()
                sched.step()
            window_loss += float(loss.detach()) * images.shape[0]
            epoch_loss += float(loss.detach())
            window_images += images.shape[0]
            step += 1
            if step % args.log_every == 0:
                now = time.time()
                window_seconds = max(1e-6, now - t_log)
                window_rate = window_images / window_seconds
                print(f"  step {step:6d}  loss {window_loss / max(1, window_images):.4f}  "
                      f"{window_rate:.1f} img/s  elapsed {(now - t0) / 60:.1f} min", flush=True)
                window_loss, window_images = 0.0, 0
                t_log = now
            if step % args.save_every == 0:
                save_checkpoint(ckpt_dir, epoch, step, model, opt, sched,
                                train_ds, args, charset)

        t_eval0 = time.time()
        report = evaluate(val_loader, model, device, decode)
        t_eval = time.time() - t_eval0
        line = f"epoch {epoch + 1}/{args.epochs}  train loss {epoch_loss / max(1, len(loader)):.4f}"
        if report:
            o = report["overall"]
            line += f"  VAL acc {o['accuracy']:.3f}  CER {o['cer']:.3f}"
        print(line, flush=True)
        if report:
            for typ, d in sorted(report["per_type"].items()):
                print(f"      {typ:46s} acc {d['accuracy']:.3f}  cer {d['cer']:.3f}  n={d['n']}")
            with open(os.path.join(args.out, "val_report.json"), "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=1)
        t_save0 = time.time()
        save_checkpoint(ckpt_dir, epoch, step, model, opt, sched,
                        train_ds, args, charset)
        print(f"      [train {time.time() - t_epoch0:.1f}s  eval {t_eval:.1f}s  "
              f"checkpoint {time.time() - t_save0:.1f}s]", flush=True)
    return step


def main():
    args = parse_args()
    device = prepare_device(args)

    charset = CHARSET if args.charset == "latin" else CYRILLIC
    cs = build_encoder(charset)
    encode, decode, num_classes = cs.encode, cs.decode, cs.num_classes

    all_types = discover_types(args)
    if all_types is None:
        return 2

    all_types, keep_files = filter_training_types(args, all_types, cs)
    train_ids, val_ids = split_types([t for t, _, _ in all_types], args.val_types, args.quick)
    train_types = select(all_types, train_ids)
    val_types = select(all_types, val_ids)

    if not train_types:
        print("no training types selected - check --types / --quick", file=sys.stderr)
        return 1

    train_items = build_items(train_types, limit_per_type=args.limit_per_type, keep=keep_files)
    val_items = build_items(val_types, limit_per_type=args.limit_per_type, keep=keep_files)
    print(f"train types {len(train_ids)}  samples {len(train_items)}")
    print(f"val   types {len(val_ids)}  samples {len(val_items)}")
    if val_ids:
        print(f"  held out: {', '.join(val_ids)}")

    train_ds, val_ds = build_datasets(args, train_items, val_items, encode)
    loader, val_loader = build_loaders(args, train_ds, val_ds, val_items)

    model, _n_params = build_model(args, num_classes, device)
    opt, sched, ctc, _head_lr = build_optimizer(args, model, loader)

    os.makedirs(args.out, exist_ok=True)
    ckpt_dir = os.path.join(args.out, "ckpt")
    os.makedirs(ckpt_dir, exist_ok=True)

    start_epoch, step = resume_from_checkpoint(args, model, opt, sched, train_ds, ckpt_dir)

    model.train()
    use_amp = args.amp and device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    t0 = time.time()
    train_epochs(args, model, loader, val_loader, opt, sched, ctc, scaler, device, decode,
                 train_ds, ckpt_dir, start_epoch, step, charset, use_amp, t0)

    print(f"done in {(time.time() - t0) / 60:.1f} min; model in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
