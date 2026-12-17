import argparse
import hashlib
import json
import os
import time

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader

from paths import OUT, OUT_RU, REPO as ROOT

from .common import (DEFAULT_VAL_TYPES, open_log, pick_device,  # noqa: E402
                     runtime_block, seed_everything)
from .ppocr_core import (DEFAULT_MODEL, aggregate, build_split, evaluate,  # noqa: E402
                         forward_logits, print_per_type)
from .ppocr_data import PPOCRDataset, Vocab, build_eval_items, build_items, collate  # noqa: E402
from .ppocr_data import find_types, read_labels  # noqa: E402


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4, help="backbone learning rate")
    ap.add_argument("--head-lr", type=float, default=1e-4, help="head learning rate")
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--grad-clip", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--limit-per-type", type=int, default=None)
    ap.add_argument("--out", default=os.path.join("train", "run_ppocr", "run"))
    ap.add_argument("--val-types", nargs="*", default=DEFAULT_VAL_TYPES)
    ap.add_argument("--exclude-types", nargs="*", default=[])
    ap.add_argument("--include-types", nargs="*", default=None)
    ap.add_argument("--eval-types", nargs="*", default=None,
                    help="types to evaluate (default: the held-out ones plus the trained ones)")
    ap.add_argument("--no-roi-mode", choices=("frame", "content", "skip"), default="frame",
                    help="how a type without a band is evaluated (the bench used 'frame')")
    ap.add_argument("--holdout-per-type", type=int, default=0,
                    help="0 = off. When N > 0, N items of every trained type go to the evaluation "
                         "set and the type still trains on the rest")
    ap.add_argument("--holdout-mode", choices=("grouped", "first"), default="grouped",
                    help="grouped keeps every answer/text value wholly in train or holdout "
                         "(default, avoids answer leakage); first reproduces the old split")
    ap.add_argument("--train-frames", action="store_true",
                    help="do not drop the types without a band: train them on the whole frame "
                         "(the same crop build_eval_items(no_roi_mode='frame') uses). Group C is "
                         "still dropped")
    ap.add_argument("--norm", choices=("paddle", "imagenet"), default="paddle")
    ap.add_argument("--glyph-scale", choices=("band", "glyph"), default="band")
    ap.add_argument("--no-augment", action="store_true")
    ap.add_argument("--augment-strong", action="store_true",
                    help="add tilt, horizontal stretch and gaussian noise on top of the "
                         "default jpeg/brightness/contrast augmentation (training only)")
    ap.add_argument("--freeze-stages", type=int, default=0,
                    help="freeze the stem and the first N backbone blocks (0 = train all)")
    ap.add_argument("--no-amp", action="store_true")
    ap.add_argument("--save-every", type=int, default=100, help="checkpoint every N steps")
    ap.add_argument("--eval-every", type=int, default=2, help="evaluate every N epochs")
    ap.add_argument("--max-minutes", type=float, default=None, help="stop after this many minutes")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--init-from", default=None,
                    help="start from the weights of this checkpoint (model only; a fresh "
                         "optimiser and a fresh OneCycleLR schedule are created). Use it to "
                         "continue a finished run with a new, gentler schedule.")
    ap.add_argument("--expand-charset", action="store_true",
                    help="expand the CTC dictionary with the characters missing from the "
                         "pretrained one (the Cyrillic) found in the training labels, and grow "
                         "the head's output layer accordingly - so the previously dropped Cyrillic "
                         "types become trainable")
    ap.add_argument("--teacher-ckpt", default=None,
                    help="teacher checkpoint for CTC-KL distillation (e.g. medium_stage1_v1/best.pt); "
                         "must share the student dictionary")
    ap.add_argument("--kd-weight", type=float, default=1.0,
                    help="weight of the CTC-KL distillation loss when --teacher-ckpt is set")
    ap.add_argument("--beam-width", type=int, default=0,
                    help="CTC prefix beam width for evaluation/decode (0 = greedy)")
    ap.add_argument("--type-aware-decode", action="store_true",
                    help="use per-type alphabets and length constraints from type metadata")
    ap.add_argument("--tta-views", default="",
                    help="comma-separated TTA views for evaluation (e.g. id,shift-2,shift+2)")
    ap.add_argument("--zero-step", action="store_true", help="only measure the pretrained model")
    ap.add_argument("--eval-only", action="store_true")
    ap.add_argument("--device", default="auto")
    return ap


def prepare_run(args):
    t_start = time.time()
    seed_everything(args.seed)
    device = pick_device(args.device)
    out_dir = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    ckpt_dir = os.path.join(out_dir, "ckpt")
    os.makedirs(ckpt_dir, exist_ok=True)
    log, log_f = open_log(out_dir)
    log(f"=== PP-OCRv6 fine-tune === {time.strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"args: {vars(args)}")
    log(f"device: {device}  torch {torch.__version__}")
    return t_start, device, out_dir, ckpt_dir, log, log_f


def apply_init_weights(model, args, log):
    init_ck = torch.load(args.init_from, map_location="cpu", weights_only=False)
    init_w = init_ck["model"].get("head.head.weight")
    if init_w is not None:
        old_head = model.head.head
        if init_w.shape[0] != old_head.out_features:
            grown = nn.Linear(old_head.in_features, init_w.shape[0], bias=True)
            model.head.head = grown
    model.load_state_dict(init_ck["model"])
    ckpt_char_list = init_ck.get("character_list")
    log(f"initialised the weights from {args.init_from} "
        f"(epoch={init_ck.get('epoch')} step={init_ck.get('step')})")
    return ckpt_char_list


def load_model(args, log):
    from transformers import PPOCRV6SmallRecForTextRecognition, __version__ as tfm_version

    model = PPOCRV6SmallRecForTextRecognition.from_pretrained(args.model)
    n_params = sum(p.numel() for p in model.parameters())
    log(f"model: {args.model}  class=PPOCRV6SmallRecForTextRecognition  transformers {tfm_version}")
    log(f"params: {n_params}  model_type={model.config.model_type} "
        f"hidden_size={model.config.hidden_size} head_out_channels={model.config.head_out_channels} "
        f"backbone={model.config.backbone_config.model_type}")

    ckpt_char_list = None
    if args.init_from:
        ckpt_char_list = apply_init_weights(model, args, log)
    return model, n_params, tfm_version, ckpt_char_list


def expand_charset(model, args, vocab, log):
    from .common import GROUP_C

    missing_chars = set()
    for tid, directory in find_types([OUT, OUT_RU]):
        if not args.teacher_ckpt:
            if any(p in tid for p in args.val_types):
                continue
            if any(p in tid for p in args.exclude_types):
                continue
            if tid in GROUP_C:
                continue
            if args.include_types and not any(p in tid for p in args.include_types):
                continue
        rows = read_labels(directory)
        if (not args.teacher_ckpt and rows
                and all(not r.get("roi") for r in rows) and not args.train_frames):
            continue
        if not args.teacher_ckpt and args.limit_per_type:
            rows = rows[:args.limit_per_type]
        for row in rows:
            text = row.get("text") or row.get("answer") or ""
            missing_chars.update(ch for ch in text if ch not in vocab.table)
    added_chars = sorted(missing_chars)
    k_added = len(added_chars)
    log(f"--expand-charset: {k_added} characters missing from the dictionary: "
        + " ".join(repr(ch) for ch in added_chars))
    if not k_added:
        return vocab

    vocab = Vocab.from_extended(vocab.character_list, added_chars)
    log(f"--expand-charset: dictionary extended to {len(vocab)} classes")
    old_head = model.head.head
    new_head = nn.Linear(old_head.in_features, old_head.out_features + k_added, bias=True)
    with torch.no_grad():
        new_head.weight.copy_(torch.cat(
            [old_head.weight, torch.zeros((k_added, old_head.in_features),
                                          dtype=old_head.weight.dtype)], dim=0))
        new_head.bias.copy_(torch.cat(
            [old_head.bias, torch.zeros((k_added,), dtype=old_head.bias.dtype)]))
        old_std = float(old_head.weight[:old_head.out_features].float().std().item())
        old_std = max(old_std, 1e-4)
        gen = torch.Generator()
        gen.manual_seed(int(args.seed))
        noise = torch.randn((k_added, old_head.in_features), generator=gen,
                            dtype=old_head.weight.dtype) * old_std
        new_head.weight[old_head.out_features:] = noise
        new_head.bias[old_head.out_features:] = 0.0
    model.head.head = new_head
    log(f"--expand-charset: head output layer replaced, now {new_head.out_features} classes")
    return vocab


def load_teacher(args, vocab, log, device):
    if not args.teacher_ckpt:
        return None
    from transformers import PPOCRV6SmallRecForTextRecognition

    ck = torch.load(args.teacher_ckpt, map_location="cpu", weights_only=False)
    teacher_chars = ck.get("character_list")
    if teacher_chars is not None and list(teacher_chars) != list(vocab.character_list):
        raise ValueError(
            f"teacher dictionary ({len(teacher_chars)} classes) differs from student "
            f"dictionary ({len(vocab)} classes); use the same --expand-charset for both"
        )
    head_w = ck["model"].get("head.head.weight")
    if head_w is not None and int(head_w.shape[0]) != len(vocab):
        raise ValueError(
            f"teacher head has {int(head_w.shape[0])} classes, student dictionary has "
            f"{len(vocab)}")
    teacher_repo = (ck.get("args") or {}).get("model") or args.model
    teacher = PPOCRV6SmallRecForTextRecognition.from_pretrained(teacher_repo)
    init_w = ck["model"].get("head.head.weight")
    if init_w is not None and init_w.shape[0] != teacher.head.head.out_features:
        old_head = teacher.head.head
        teacher.head.head = nn.Linear(old_head.in_features, init_w.shape[0], bias=True)
    teacher.load_state_dict(ck["model"])
    teacher.to(device)
    teacher.eval()
    for param in teacher.parameters():
        param.requires_grad = False
    log(f"teacher: {args.teacher_ckpt}  repo={teacher_repo}  "
        f"epoch={ck.get('epoch')} step={ck.get('step')}  kd_weight={args.kd_weight}")
    return teacher


def load_vocab(args, model, ckpt_char_list, log):
    from huggingface_hub import hf_hub_download

    proc_path = hf_hub_download(args.model, "preprocessor_config.json")
    proc = json.load(open(proc_path, encoding="utf-8"))
    vocab = Vocab(proc["character_list"])
    if ckpt_char_list is not None:
        vocab = Vocab(ckpt_char_list)
    log(f"dictionary: {len(vocab)} classes, blank index={vocab.blank}, "
        f"space index={vocab.table.get(' ')}")
    log(f"processor: size={proc.get('size')} pad_size={proc.get('pad_size')} "
        f"max_image_width={proc.get('max_image_width')} "
        f"normalisation={args.norm} glyph_scale={args.glyph_scale} bgr=True")

    if args.expand_charset:
        vocab = expand_charset(model, args, vocab, log)
    save_char_list = bool(args.expand_charset) or ckpt_char_list is not None
    return vocab, save_char_list


def frozen_modules(model, args):
    if args.freeze_stages <= 0:
        return []
    backbone = model.model.backbone.encoder
    return [backbone.convolution] + list(backbone.blocks[:args.freeze_stages])


def apply_model_train_mode(model, args):
    model.train()
    for module in frozen_modules(model, args):
        module.eval()


def freeze_backbone(model, args, log):
    if args.freeze_stages <= 0:
        return
    frozen = frozen_modules(model, args)
    n_frozen = 0
    for module in frozen:
        for param in module.parameters():
            param.requires_grad = False
            n_frozen += param.numel()
        module.eval()
    n_total = sum(p.numel() for p in model.parameters())
    log(f"--freeze-stages {args.freeze_stages}: frozen {n_frozen} of {n_total} parameters "
        f"(stem + blocks 0..{args.freeze_stages - 1})")


def split_training_samples(args, train_items, log):
    heldout_items = []
    heldout_per_type = {}
    if not args.holdout_per_type or args.holdout_per_type <= 0:
        return train_items, heldout_items, heldout_per_type

    n = args.holdout_per_type
    mode = getattr(args, "holdout_mode", "grouped")
    by_type = {}
    for item in train_items:
        by_type.setdefault(item["type"], []).append(item)
    kept = []
    for type_id, items in by_type.items():
        if mode == "first":
            held = items[:n]
            kept.extend(items[n:])
        else:
            groups = {}
            for item in items:
                key = item.get("answer") or item.get("text") or ""
                groups.setdefault(key, []).append(item)
            order = sorted(groups, key=lambda k: hashlib.sha1(
                f"{type_id}\0{k}".encode("utf-8")).hexdigest())
            held = []
            for key in order:
                if len(held) < n:
                    held.extend(groups[key])
                else:
                    kept.extend(groups[key])
        heldout_per_type[type_id] = len(held)
        heldout_items.extend(dict(item, has_roi=bool(item["roi"])) for item in held)
    train_items = kept
    short = {t: k for t, k in heldout_per_type.items() if k < n}
    label = "first" if mode == "first" else "grouped by answer"
    log(f"HELD-OUT samples ({label}, {n} per type): {len(heldout_items)} items over "
        f"{len(heldout_per_type)} types")
    for type_id in sorted(heldout_per_type):
        log(f"   {type_id:48s} held-out={heldout_per_type[type_id]:4d} "
            f"train={len(by_type[type_id]) - heldout_per_type[type_id]:4d} "
            f"of {len(by_type[type_id])}")
    if short:
        log(f"   WARNING: {len(short)} types had fewer than {n} items to hold out: "
            + ", ".join(sorted(short)))
    return train_items, heldout_items, heldout_per_type


def build_split_lists(args, vocab, log):
    train_types, val_types, dropped, stats = build_split(args, vocab)
    if args.include_types:
        train_types = [t for t in train_types if any(p in t[0] for p in args.include_types)]
    log("")
    log(f"TRAIN types ({len(train_types)}):")
    for type_id, _ in train_types:
        log(f"   {type_id:48s} n={stats[type_id]['n']:4d} "
            f"roi={stats[type_id]['n_roi']:4d} "
            f"alphabet={stats[type_id]['alphabet'][:40]}")
    log(f"HELD-OUT types ({len(val_types)}):")
    for type_id, _ in val_types:
        log(f"   {type_id:48s} n={stats[type_id]['n']:4d} with band={stats[type_id]['n_roi']}")
    log(f"DROPPED types ({len(dropped)}):")
    for type_id, why in dropped:
        log(f"   {type_id:48s} {why}")
    log("")

    frame_types = [(t, d) for t, d in train_types if stats[t]["n_roi"] == 0]
    banded_types = [(t, d) for t, d in train_types if stats[t]["n_roi"] > 0]
    train_items = build_items(banded_types, limit_per_type=args.limit_per_type)
    if frame_types:
        train_items += build_eval_items(frame_types, limit_per_type=args.limit_per_type,
                                        no_roi_mode="frame")
        log(f"--train-frames: {len(frame_types)} band-less types trained as full frames: "
            + ", ".join(t for t, _ in frame_types))

    train_items, heldout_items, heldout_per_type = split_training_samples(
        args, train_items, log)

    eval_types = val_types
    if args.eval_types:
        wanted = set(args.eval_types)
        eval_types = [(t, d) for t, d in (val_types + train_types) if t in wanted]
    eval_items = build_eval_items(eval_types, limit_per_type=args.limit_per_type,
                                  no_roi_mode=args.no_roi_mode) + heldout_items
    eval_sample_types = sorted({item["type"] for item in eval_items})
    heldout_type_ids = {t for t, _ in eval_types} | set(heldout_per_type)
    val_items = [item for item in eval_items if item["type"] in heldout_type_ids]
    log(f"train items: {len(train_items)}   eval items: {len(eval_items)}   "
        f"held-out items: {len(val_items)}")
    log(f"eval covers {len(eval_sample_types)} types "
        f"({len({t for t, _ in val_types})} from --val-types, "
        f"{len(heldout_per_type)} with held-out samples): "
        + ", ".join(eval_sample_types))
    log(f"held-out aggregate: {len(heldout_type_ids)} types "
        f"(of which on eval loader: {len(val_items)})")

    return {
        "train_items": train_items,
        "eval_items": eval_items,
        "val_items": val_items,
        "val_types": val_types,
        "train_types": train_types,
        "frame_types": frame_types,
        "dropped": dropped,
        "heldout_type_ids": heldout_type_ids,
        "heldout_per_type": heldout_per_type,
    }


def build_loaders(args, vocab, train_items, eval_items):
    dataset_kw = dict(vocab=vocab, norm=args.norm, glyph_scale=args.glyph_scale)
    train_ds = PPOCRDataset(train_items, augment=not args.no_augment, seed=args.seed,
                            augment_strong=args.augment_strong, **dataset_kw)
    eval_ds = PPOCRDataset(eval_items, augment=False, **dataset_kw)

    loader_kw = dict(num_workers=args.workers, pin_memory=True, collate_fn=collate,
                     persistent_workers=args.workers > 0)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              drop_last=False, **loader_kw)
    eval_loader = DataLoader(eval_ds, batch_size=args.batch_size, shuffle=False, **loader_kw)
    return train_loader, eval_loader


def evaluation_options(args):
    policy = None
    if getattr(args, "type_aware_decode", False):
        from webapp import type_policy as policy
    raw = (getattr(args, "tta_views", "") or "").strip()
    tta_views = [v.strip() for v in raw.split(",") if v.strip()] if raw else None
    return policy, tta_views


def evaluate_held_out(model, eval_loader, vocab, device, args, heldout_type_ids):
    type_policy, tta_views = evaluation_options(args)
    per_type = evaluate(model, eval_loader, vocab, device, amp=not args.no_amp,
                        beam_width=getattr(args, "beam_width", 0),
                        type_policy=type_policy, tta_views=tta_views)
    val_per = {t: v for t, v in per_type.items() if t in heldout_type_ids}
    return per_type, val_per, aggregate(val_per)


def run_zero_step(model, eval_loader, vocab, device, args, heldout_type_ids, log):
    t0 = time.time()
    per_type, _val_per, held_out = evaluate_held_out(
        model, eval_loader, vocab, device, args, heldout_type_ids)
    zero = {"per_type": per_type,
            "held_out": held_out,
            "all": aggregate(per_type),
            "seconds": round(time.time() - t0, 1)}
    print_per_type(per_type, "ZERO STEP (pretrained, before any training)")
    log(f"zero step: {zero['seconds']}s  held-out median exact="
        f"{zero['held_out']['exact_match_median']} cer={zero['held_out']['cer_median']}")
    return zero


def build_training(args, model, train_loader, device, vocab):
    backbone_params = list(model.model.parameters())
    head_params = list(model.head.parameters())
    optimizer = torch.optim.AdamW(
        [{"params": backbone_params, "lr": args.lr},
         {"params": head_params, "lr": args.head_lr}],
        weight_decay=args.weight_decay)
    steps_per_epoch = max(1, len(train_loader))
    total_steps = steps_per_epoch * args.epochs
    sched = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=[args.lr, args.head_lr], total_steps=total_steps,
        pct_start=0.05, anneal_strategy="cos")
    scaler = torch.amp.GradScaler("cuda", enabled=not args.no_amp and device.type == "cuda")
    ctc = nn.CTCLoss(blank=vocab.blank, zero_infinity=True)
    ctc_raw = nn.CTCLoss(blank=vocab.blank, zero_infinity=False)
    return {
        "optimizer": optimizer,
        "sched": sched,
        "scaler": scaler,
        "ctc": ctc,
        "ctc_raw": ctc_raw,
        "steps_per_epoch": steps_per_epoch,
        "total_steps": total_steps,
    }


def throughput(img_counts, step_seconds):
    images = sum(img_counts)
    seconds = sum(step_seconds)
    return images / max(seconds, 1e-9)


def resume_from_checkpoint(args, model, training, ckpt_dir, vocab, log):
    start_epoch = 0
    global_step = 0
    if not args.resume:
        return start_epoch, global_step, vocab

    cks = [f for f in os.listdir(ckpt_dir)
           if (f.startswith("step_") or f == "final.pt") and f.endswith(".pt")]
    if not cks:
        log(f"--resume: no checkpoint in {ckpt_dir}, starting from the pretrained model")
        return start_epoch, global_step, vocab
    if "final.pt" in cks:
        ck_name = "final.pt"
    else:
        ck_name = max(cks, key=lambda f: int(f.split("_")[1].split(".")[0]))

    ck = torch.load(os.path.join(ckpt_dir, ck_name), map_location="cpu", weights_only=False)
    if ck.get("character_list"):
        vocab = Vocab(ck["character_list"])
        log(f"dictionary from checkpoint {ck_name} 'character_list': {len(vocab)} classes")
    model.load_state_dict(ck["model"])
    training["optimizer"].load_state_dict(ck["optimizer"])
    training["sched"].load_state_dict(ck["sched"])
    training["scaler"].load_state_dict(ck["scaler"])
    start_epoch = ck["epoch"] + 1
    global_step = ck["step"]
    log(f"resumed from {ck_name} (epoch {start_epoch}, step {global_step})")
    return start_epoch, global_step, vocab


def checkpoint_payload(model, training, epoch, step, args, vocab, save_char_list):
    payload = {
        "model": model.state_dict(),
        "epoch": epoch,
        "step": step,
        "args": vars(args),
    }
    if save_char_list:
        payload["character_list"] = list(vocab.character_list)
    return payload


def save_step_checkpoint(model, training, epoch, step, args, vocab, save_char_list, ckpt_dir):
    payload = checkpoint_payload(model, training, epoch, step, args, vocab, save_char_list)
    payload["optimizer"] = training["optimizer"].state_dict()
    payload["sched"] = training["sched"].state_dict()
    payload["scaler"] = training["scaler"].state_dict()
    path = os.path.join(ckpt_dir, f"step_{step:06d}.pt")
    torch.save(payload, path)


def train_one_epoch(epoch, model, train_loader, device, args, training, state,
                    ckpt_dir, vocab, save_char_list, t_start, log, teacher=None):
    optimizer = training["optimizer"]
    sched = training["sched"]
    scaler = training["scaler"]
    ctc = training["ctc"]
    ctc_raw = training["ctc_raw"]
    total_steps = training["total_steps"]
    kd_weight = args.kd_weight if teacher is not None else 0.0

    apply_model_train_mode(model, args)
    t_ep = time.time()
    epoch_loss = 0.0
    epoch_batches = 0
    state["epoch_img_counts"] = []
    state["epoch_step_seconds"] = []
    window_loss = 0.0
    window_batches = 0
    window_img_counts = []
    window_step_seconds = []
    stop = False
    for batch in train_loader:
        px = batch["images"].to(device, non_blocking=True)
        labels = batch["labels"].to(device, non_blocking=True)
        lengths = batch["lengths"].to(device, non_blocking=True)
        bs = px.shape[0]
        t0 = time.time()
        with torch.autocast("cuda", dtype=torch.float16,
                            enabled=not args.no_amp and device.type == "cuda"):
            logits = forward_logits(model, px)
        logp = F.log_softmax(logits.float(), dim=-1).permute(1, 0, 2)
        t_steps = logp.shape[0]
        input_lengths = torch.full((bs,), t_steps, dtype=torch.long, device=device)
        loss = ctc(logp, labels, input_lengths, lengths)
        if teacher is not None and kd_weight > 0.0:
            with torch.no_grad():
                with torch.autocast("cuda", dtype=torch.float16,
                                    enabled=not args.no_amp and device.type == "cuda"):
                    t_logits = forward_logits(teacher, px)
                t_logp = F.log_softmax(t_logits.float(), dim=-1).permute(1, 0, 2)
            kl = F.kl_div(logp, t_logp.exp(), reduction="none").sum(dim=-1)
            widths = batch["widths"].to(device, non_blocking=True)
            valid_len = ((widths + 7) // 8).clamp(min=1, max=kl.shape[0])
            valid = torch.arange(kl.shape[0], device=device).unsqueeze(1) < valid_len.unsqueeze(0)
            kd = (kl * valid).sum() / valid.sum().clamp(min=1)
            loss = loss + kd_weight * kd
        with torch.no_grad():
            raw = ctc_raw(logp, labels, input_lengths, lengths)
        state["infeasible"] += int((raw == float("inf")).any().item())
        optimizer.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
        scale_before = scaler.get_scale()
        scaler.step(optimizer)
        scaler.update()
        if scaler.get_scale() >= scale_before:
            sched.step()
        state["global_step"] += 1
        step_seconds = time.time() - t0
        loss_value = float(loss.item())
        epoch_loss += loss_value
        epoch_batches += 1
        window_loss += loss_value
        window_batches += 1
        state["step_times"].append(step_seconds)
        state["img_counts"].append(bs)
        state["epoch_img_counts"].append(bs)
        state["epoch_step_seconds"].append(step_seconds)
        window_img_counts.append(bs)
        window_step_seconds.append(step_seconds)
        global_step = state["global_step"]
        if global_step % 20 == 0:
            epoch_elapsed = time.time() - t_ep
            window_avg_loss = window_loss / max(window_batches, 1)
            window_rate = throughput(window_img_counts, window_step_seconds)
            log(f"  epoch {epoch} step {global_step}/{total_steps} "
                f"loss={window_avg_loss:.4f} "
                f"lr={sched.get_last_lr()[0]:.2e} {epoch_elapsed:.1f}s "
                f"img/s={window_rate:.1f}")
            window_loss = 0.0
            window_batches = 0
            window_img_counts = []
            window_step_seconds = []
        if global_step % args.save_every == 0:
            save_step_checkpoint(model, training, epoch, global_step, args, vocab,
                                 save_char_list, ckpt_dir)
        if args.max_minutes and (time.time() - t_start) / 60.0 > args.max_minutes:
            log(f"  time budget reached ({args.max_minutes} min) - stopping")
            stop = True
            break

    ep_time = time.time() - t_ep
    avg_loss = epoch_loss / max(epoch_batches, 1)
    return avg_loss, ep_time, stop


def final_evaluation(model, eval_loader, vocab, device, args, out_dir, heldout_type_ids, log,
                     prefer_best=True):
    best_path = os.path.join(out_dir, "best.pt")
    if prefer_best and os.path.isfile(best_path):
        ck = torch.load(best_path, map_location="cpu", weights_only=False)
        if ck.get("character_list"):
            vocab = Vocab(ck["character_list"])
            log(f"dictionary from checkpoint {best_path} 'character_list': {len(vocab)} classes")
        model.load_state_dict(ck["model"])
        per_type, _val_per, held_out = evaluate_held_out(
            model, eval_loader, vocab, device, args, heldout_type_ids)
        final = {"per_type": per_type, "held_out": held_out, "all": aggregate(per_type),
                 "epoch": ck["epoch"], "step": ck["step"]}
        print_per_type(per_type, f"FINAL (best checkpoint, epoch {ck['epoch']})")
        return final, vocab

    per_type, _val_per, held_out = evaluate_held_out(
        model, eval_loader, vocab, device, args, heldout_type_ids)
    final = {"per_type": per_type, "held_out": held_out, "all": aggregate(per_type),
             "epoch": None, "step": None}
    print_per_type(per_type, "FINAL (last epoch, no best checkpoint)")
    return final, vocab


def train(args, model, train_loader, eval_loader, vocab, device, out_dir, ckpt_dir,
          heldout_type_ids, save_char_list, t_start, log, teacher=None):
    training = build_training(args, model, train_loader, device, vocab)
    start_epoch, global_step, vocab = resume_from_checkpoint(
        args, model, training, ckpt_dir, vocab, log)

    log(f"training: {args.epochs} epochs x {training['steps_per_epoch']} steps = "
        f"{training['total_steps']} steps, "
        f"lr={args.lr}/{args.head_lr}, batch={args.batch_size}, amp={not args.no_amp}")

    state = {"global_step": global_step, "infeasible": 0, "step_times": [],
             "img_counts": [], "epoch_img_counts": [], "epoch_step_seconds": []}
    best = {"key": None, "epoch": -1, "step": -1}
    history = []
    last_epoch = start_epoch - 1
    stop = False

    for epoch in range(start_epoch, args.epochs):
        last_epoch = epoch
        avg_loss, ep_time, stop = train_one_epoch(
            epoch, model, train_loader, device, args, training, state,
            ckpt_dir, vocab, save_char_list, t_start, log, teacher=teacher)

        epoch_img_per_s = throughput(state["epoch_img_counts"], state["epoch_step_seconds"])
        last_step_ms = state["step_times"][-1] * 1000 if state["step_times"] else 0
        log(f"epoch {epoch}: loss={avg_loss:.4f}  {ep_time:.1f}s  {epoch_img_per_s:.1f} img/s  "
            f"step={last_step_ms:.0f}ms")

        should_evaluate = (epoch == args.epochs - 1) or stop or (epoch + 1) % args.eval_every == 0
        if should_evaluate:
            per_type, val_per, agg = evaluate_held_out(
                model, eval_loader, vocab, device, args, heldout_type_ids)
            print_per_type(per_type, f"EPOCH {epoch} "
                                     f"(held-out types are the {len(val_per)} marked ones)")
            log(f"epoch {epoch}: held-out median exact={agg['exact_match_median']} "
                f"cer={agg['cer_median']}  micro exact={agg['exact_match_micro']}")
            history.append({"epoch": epoch, "step": state["global_step"],
                            "loss": round(avg_loss, 5), "held_out": agg,
                            "per_type": per_type, "epoch_seconds": round(ep_time, 1)})
            score_key = (
                agg["exact_match_median"] or 0.0,
                agg["exact_match_micro"] or 0.0,
                -(agg["cer_median"] if agg["cer_median"] is not None else 1.0),
            )
            if best["key"] is None or score_key > best["key"]:
                best = {"key": score_key, "epoch": epoch, "step": state["global_step"]}
                best_state = checkpoint_payload(model, training, epoch, state["global_step"],
                                                args, vocab, save_char_list)
                torch.save(best_state, os.path.join(out_dir, "best.pt"))
                log(f"  new best held-out median exact={agg['exact_match_median']} "
                    f"micro exact={agg['exact_match_micro']} cer={agg['cer_median']} "
                    f"-> {out_dir}/best.pt")
        apply_model_train_mode(model, args)
        if stop:
            break

    final_payload = checkpoint_payload(model, training, last_epoch, state["global_step"],
                                      args, vocab, save_char_list)
    final_payload["optimizer"] = training["optimizer"].state_dict()
    final_payload["sched"] = training["sched"].state_dict()
    final_payload["scaler"] = training["scaler"].state_dict()
    torch.save(final_payload, os.path.join(ckpt_dir, "final.pt"))
    log(f"resumable checkpoint written: {ckpt_dir}/final.pt "
        f"(epoch {final_payload['epoch']}, step {final_payload['step']})")

    return (history, state["infeasible"], vocab,
            state["step_times"], state["img_counts"])


def build_result(args, model, n_params, tfm_version, vocab, split, zero, final,
                 history, infeasible, step_times, img_counts, t_start):
    return {
        "config": vars(args),
        "model": {"repo": args.model, "params": n_params,
                  "transformers": tfm_version, "torch": torch.__version__,
                  "classes": len(vocab), "blank_index": vocab.blank,
                  "charset_expanded": bool(args.expand_charset),
                  "head": ("extended to {} classes".format(len(vocab))
                           if args.expand_charset else "pretrained head kept (not replaced)")},
        "split": {"train_types": [t for t, _ in split["train_types"]],
                  "frame_train_types": [t for t, _ in split["frame_types"]],
                  "held_out_types": [t for t, _ in split["val_types"]],
                  "holdout_per_type": split["heldout_per_type"],
                  "held_out_types_total": sorted(split["heldout_type_ids"]),
                  "items": {"train": len(split["train_items"]),
                            "eval": len(split["eval_items"]),
                            "held_out": len(split["val_items"])},
                  "dropped": {t: w for t, w in split["dropped"]}},
        "zero_step": zero,
        "final": final,
        "history": history,
        "runtime": runtime_block(t_start, step_times, img_counts,
                                 {"ctc_infeasible_batches": infeasible}),
    }


def main():
    args = build_parser().parse_args()
    t_start, device, out_dir, ckpt_dir, log, log_f = prepare_run(args)

    model, _n_params_before, tfm_version, ckpt_char_list = load_model(args, log)
    vocab, save_char_list = load_vocab(args, model, ckpt_char_list, log)
    n_params = sum(p.numel() for p in model.parameters())
    freeze_backbone(model, args, log)

    split = build_split_lists(args, vocab, log)
    train_loader, eval_loader = build_loaders(
        args, vocab, split["train_items"], split["eval_items"])
    heldout_type_ids = split["heldout_type_ids"]

    model.to(device)
    apply_model_train_mode(model, args)
    teacher = load_teacher(args, vocab, log, device)

    zero = None
    if not args.eval_only or args.zero_step:
        zero = run_zero_step(model, eval_loader, vocab, device, args,
                             heldout_type_ids, log)

    if args.zero_step and not args.eval_only:
        zero_path = os.path.join(out_dir, "zero_step.json")
        with open(zero_path, "w", encoding="utf-8") as f:
            json.dump({"zero_step": zero}, f, ensure_ascii=False, indent=1)
        log("zero step only - stopping.")
        return

    if args.eval_only:
        final, vocab = final_evaluation(
            model, eval_loader, vocab, device, args, out_dir, heldout_type_ids, log,
            prefer_best=False)
        result = build_result(args, model, n_params, tfm_version, vocab, split, zero, final,
                              [], 0, [], [], t_start)
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        log(f"eval only done in {result['runtime']['minutes']} min -> {out_dir}/result.json")
        log_f.close()
        return

    history, infeasible, vocab, step_times, img_counts = train(
        args, model, train_loader, eval_loader, vocab, device, out_dir, ckpt_dir,
        heldout_type_ids, save_char_list, t_start, log, teacher=teacher)

    final, vocab = final_evaluation(
        model, eval_loader, vocab, device, args, out_dir, heldout_type_ids, log)

    result = build_result(args, model, n_params, tfm_version, vocab, split, zero, final,
                          history, infeasible, step_times, img_counts, t_start)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    log(f"done in {result['runtime']['minutes']} min -> {out_dir}/result.json")
    log_f.close()


if __name__ == "__main__":
    main()
