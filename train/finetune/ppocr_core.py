import math
import os

import torch
import torch.nn.functional as F

from . import common as finetune_common  # noqa: E402
from .common import (DEFAULT_VAL_TYPES, GROUP_C, accumulate_type,  # noqa: E402
                     finalise_per_type, norm)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEFAULT_MODEL = "PaddlePaddle/PP-OCRv6_medium_rec_safetensors"


def forward_logits(model, pixel_values):
    h = model.model(pixel_values).last_hidden_state
    enc = model.head.encoder(h).last_hidden_state
    return model.head.head(enc)


def _allowed_indices(allowed, vocab):
    return sorted(set(int(i) for i in allowed) | {int(vocab.blank)})


def greedy_decode(logp, vocab, allowed=None):
    if allowed is not None:
        idx = _allowed_indices(allowed, vocab)
        masked = torch.full_like(logp, -1e30)
        masked[..., idx] = logp[..., idx]
        logp = masked
    best = logp.argmax(dim=-1)
    out = []
    for b in range(best.shape[0]):
        chars = []
        prev = -1
        for t in range(best.shape[1]):
            k = int(best[b, t])
            if k != prev and k != vocab.blank:
                chars.append(k)
            prev = k
        out.append(vocab.decode(chars))
    return out


NEG_INF = -1e30


def _logaddexp(a, b):
    if a <= NEG_INF / 2:
        return b
    if b <= NEG_INF / 2:
        return a
    m = max(a, b)
    return m + math.log(math.exp(a - m) + math.exp(b - m))


def ctc_prefix_beam_search(logp, vocab, beam_width=5, allowed=None):
    """Beam-search CTC decode. logp: (T, C) log-probabilities."""
    if logp.dim() == 3:
        logp = logp[0]
    logp = logp.detach().float().cpu()
    t_len, classes = logp.shape
    if beam_width <= 1:
        return greedy_decode(logp.unsqueeze(0), vocab, allowed=allowed)[0]
    beam = {(): (0.0, NEG_INF)}
    k_top = min(classes, beam_width * 3 + 4)
    for t in range(t_len):
        lp = logp[t]
        if allowed is not None:
            idx = _allowed_indices(allowed, vocab)
            mask = torch.full_like(lp, NEG_INF)
            mask[idx] = lp[idx]
            lp = mask
        blank_lp = float(lp[vocab.blank])
        topv, topi = torch.topk(lp, k=k_top)
        cand = [(int(i), float(v)) for v, i in zip(topv, topi)
                if int(i) != vocab.blank]
        nxt = {}

        def add(prefix, pb, pnb):
            old_b, old_nb = nxt.get(prefix, (NEG_INF, NEG_INF))
            nxt[prefix] = (_logaddexp(old_b, pb), _logaddexp(old_nb, pnb))

        for prefix, (pb, pnb) in beam.items():
            ptot = _logaddexp(pb, pnb)
            add(prefix, ptot + blank_lp, NEG_INF)
            for idx, lp_k in cand:
                if prefix and prefix[-1] == idx:
                    add(prefix, NEG_INF, pnb + lp_k)
                    add(prefix + (idx,), NEG_INF, pb + lp_k)
                else:
                    add(prefix + (idx,), NEG_INF, ptot + lp_k)
        beam = dict(sorted(nxt.items(),
                           key=lambda kv: _logaddexp(*kv[1]), reverse=True)[:beam_width])
    best = max(beam.items(), key=lambda kv: _logaddexp(*kv[1]))
    return vocab.decode(best[0])


def build_split(args, vocab):
    roots = [os.path.join(ROOT, "dataset", "out"), os.path.join(ROOT, "dataset", "out_ru")]
    types, stats = finetune_common.discover_types(roots)

    def keep_type(st):
        if st["n_roi"] == 0 and not args.train_frames:
            return False, ("no band (roi = null): not a recognition target "
                           "(pass --train-frames to train them as full frames)")
        alphabet = st["alphabet"]
        missing = sorted(set(alphabet) - set(vocab.table))
        if missing:
            return False, "label outside the model dictionary: " + "".join(missing)
        return True, None

    return finetune_common.build_split(types, stats, args, GROUP_C, keep_type)


@torch.no_grad()
def evaluate(model, loader, vocab, device, amp=True, beam_width=0):
    model.eval()
    per_type = {}
    for batch in loader:
        px = batch["images"].to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.float16, enabled=amp and device.type == "cuda"):
            logits = forward_logits(model, px)
        logp = F.log_softmax(logits.float(), dim=-1)
        preds = []
        for b in range(logp.shape[0]):
            sample_logp = logp[b]
            if beam_width > 1:
                preds.append(ctc_prefix_beam_search(sample_logp, vocab, beam_width=beam_width))
            else:
                preds.append(greedy_decode(sample_logp.unsqueeze(0), vocab)[0])
        for i, (idx, t) in enumerate(zip(batch["indices"], batch["types"])):
            item = loader.dataset.items[idx]
            accumulate_type(per_type, t, preds[i], item["text"])
    out = finalise_per_type(per_type)
    return out


def aggregate(per_type):
    return finetune_common.aggregate(per_type, cer_micro_over="all")


def print_per_type(per_type, title):
    return finetune_common.print_per_type(per_type, title, aggregate, precision=3)
