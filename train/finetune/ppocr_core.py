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


def ctc_prefix_beam_search(logp, vocab, beam_width=5, allowed=None,
                           min_len=None, max_len=None):
    """Beam-search CTC decode. logp: (T, C) log-probabilities.

    ``allowed`` restricts characters to the given class indices (blank is
    always kept).  ``min_len``/``max_len`` filter final prefixes by length;
    prefixes longer than ``max_len`` are pruned during the search.
    """
    if logp.dim() == 3:
        logp = logp[0]
    logp = logp.detach().float().cpu()
    t_len, classes = logp.shape
    if beam_width <= 1:
        return greedy_decode(logp.unsqueeze(0), vocab, allowed=allowed)[0]
    beam = {(): (0.0, NEG_INF)}
    blank = int(vocab.blank)
    if allowed is not None:
        idx_all = [int(i) for i in _allowed_indices(allowed, vocab) if int(i) != blank
                   and 0 <= int(i) < classes]
        if not idx_all:
            return ""
        allowed_t = torch.tensor(idx_all, dtype=torch.long)
        k_top = min(len(idx_all), beam_width * 3 + 4)
    else:
        allowed_t = None
        k_top = min(classes, beam_width * 3 + 4)
    for t in range(t_len):
        lp = logp[t]
        blank_lp = float(lp[blank])
        if allowed_t is not None:
            vals = lp[allowed_t]
            topv, topi = torch.topk(vals, k=k_top)
            cand = [(idx_all[int(j)], float(v))
                    for v, j in zip(topv, topi)]
        else:
            topv, topi = torch.topk(lp, k=k_top)
            cand = [(int(i), float(v)) for v, i in zip(topv, topi)
                    if int(i) != blank]
        nxt = {}

        def add(prefix, pb, pnb):
            old_b, old_nb = nxt.get(prefix, (NEG_INF, NEG_INF))
            nxt[prefix] = (_logaddexp(old_b, pb), _logaddexp(old_nb, pnb))

        for prefix, (pb, pnb) in beam.items():
            ptot = _logaddexp(pb, pnb)
            add(prefix, ptot + blank_lp, NEG_INF)
            for idx, lp_k in cand:
                can_extend = max_len is None or len(prefix) + 1 <= max_len
                if prefix and prefix[-1] == idx:
                    add(prefix, NEG_INF, pnb + lp_k)
                    if can_extend:
                        add(prefix + (idx,), NEG_INF, pb + lp_k)
                elif can_extend:
                    add(prefix + (idx,), NEG_INF, ptot + lp_k)
        beam = dict(sorted(nxt.items(),
                           key=lambda kv: _logaddexp(*kv[1]), reverse=True)[:beam_width])
    items = list(beam.items())
    if min_len is not None or max_len is not None:
        in_range = [(prefix, probs) for prefix, probs in items
                    if (min_len is None or len(prefix) >= min_len)
                    and (max_len is None or len(prefix) <= max_len)]
        if in_range:
            items = in_range
    best = max(items, key=lambda kv: _logaddexp(*kv[1]))
    return vocab.decode(best[0])


def _apply_view(px, view):
    if view == "id":
        return px
    if view == "hflip":
        return torch.flip(px, dims=(-1,))
    if view.startswith("shift"):
        dx = int(view[len("shift"):])
        if dx == 0:
            return px
        out = torch.zeros_like(px)
        if dx > 0:
            out[..., dx:] = px[..., :-dx]
        else:
            out[..., :dx] = px[..., -dx:]
        return out
    if view.startswith("vshift"):
        dy = int(view[len("vshift"):])
        if dy == 0:
            return px
        out = torch.zeros_like(px)
        if dy > 0:
            out[..., dy:, :] = px[..., :-dy, :]
        else:
            out[..., :dy, :] = px[..., -dy:, :]
        return out
    if view.startswith("contrast"):
        factor = float(view[len("contrast"):])
        return px * factor
    raise ValueError("unknown TTA view %r" % (view,))


def forward_logits_tta(model, px, views=("id", "shift-2", "shift+2")):
    """Average raw logits over mild views of the normalised canvas batch."""
    views = list(views) if views else ["id"]
    total = None
    for view in views:
        vx = _apply_view(px, view)
        logits = forward_logits(model, vx).float()
        total = logits if total is None else total + logits
    return total / len(views)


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
def evaluate(model, loader, vocab, device, amp=True, beam_width=0,
             type_policy=None, tta_views=None):
    model.eval()
    per_type = {}
    for batch in loader:
        px = batch["images"].to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.float16, enabled=amp and device.type == "cuda"):
            if tta_views:
                logits = forward_logits_tta(model, px, tta_views)
            else:
                logits = forward_logits(model, px)
        logp = F.log_softmax(logits.float(), dim=-1)
        preds = []
        for b in range(logp.shape[0]):
            idx = int(batch["indices"][b])
            type_id = batch["types"][b]
            allowed = None
            min_len, max_len = None, None
            if type_policy is not None:
                allowed = type_policy.allowed_indices(type_id, vocab)
                min_len, max_len = type_policy.length_bounds(type_id)
            sample_logp = logp[b]
            if beam_width > 1:
                preds.append(ctc_prefix_beam_search(
                    sample_logp, vocab, beam_width=beam_width, allowed=allowed,
                    min_len=min_len, max_len=max_len))
            else:
                preds.append(greedy_decode(sample_logp.unsqueeze(0), vocab,
                                           allowed=allowed)[0])
        for i, (idx, t) in enumerate(zip(batch["indices"], batch["types"])):
            item = loader.dataset.items[idx]
            accumulate_type(per_type, t, preds[i], item["text"])
    out = finalise_per_type(per_type)
    return out


def aggregate(per_type):
    return finetune_common.aggregate(per_type, cer_micro_over="all")


def print_per_type(per_type, title):
    return finetune_common.print_per_type(per_type, title, aggregate, precision=3)
