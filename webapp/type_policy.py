"""Per-type decoding constraints derived from the captcha labels.

Each policy lists the exact character alphabet and output-length range seen in
the local ``labels.jsonl`` files (and produced by the generators).  It is pure
standard library so evaluation, the webapp backend and tests can share it
without importing torch.

Lookup is by dataset ``type_id`` (``out/...`` or ``out_ru/...``); the shorter
form without the tree prefix is also accepted.  Unknown types return ``None``:
callers must then decode without a mask, so general image upload and the
browser demo keep the plain path.
"""
import json
import os

TYPE_POLICY = {
    "out/Archy-X/Krypton/map": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "min_len": 5, "max_len": 5,
    },
    "out/InstantlyMoist/Captcha/textcaptcha": {
        "charset": "abcdefghijklmnopqrstuvwxyz",
        "min_len": 5, "max_len": 5,
    },
    "out/JSH32/Minecaptcha/map": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYabcdefghijklmnopqrstuvwxyz",
        "min_len": 4, "max_len": 4,
    },
    "out/LagBug/XProtect/code": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "min_len": 6, "max_len": 6,
    },
    "out/LagBug/XProtect/map": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "min_len": 6, "max_len": 6,
    },
    "out/haq/mapcha/map": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYabcdefghijklmnopqrstuvwxyz",
        "min_len": 4, "max_len": 4,
    },
    "out/irootdev/AnBot/captcha": {
        "charset": "0123456789abcdefghijklmnopqrstuvwxyz",
        "min_len": 3, "max_len": 3,
    },
    "out/jonesdevelopment/sonar/complex": {
        "charset": "abcdefhjkmnoprstuxyz",
        "min_len": 3, "max_len": 4,
    },
    "out/jonesdevelopment/sonar/legacy": {
        "charset": "abcdefhjkmnoprstuxyz",
        "min_len": 3, "max_len": 4,
    },
    "out/jonesdevelopment/sonar/standard": {
        "charset": "abcdefhjkmnoprstuxyz",
        "min_len": 3, "max_len": 4,
    },
    "out/just-captcha/ProstoCaptcha/map": {
        "charset": "23456789ABCDEFGHIJKLMNPQRSTUVWXYZabcdefghijklmnpqrstuvwxyz",
        "min_len": 6, "max_len": 6,
    },
    "out/ringoame196-s-mcPlugin/ReproductionCAPTCHA/map": {
        "charset": "0123456789ABCDEF",
        "min_len": 5, "max_len": 5,
    },
    "out_ru/BotFilter/map": {
        "charset": "0123456789",
        "min_len": 4, "max_len": 5,
    },
    "out_ru/CaptchaVerifyZ/map": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "min_len": 5, "max_len": 5,
    },
    "out_ru/GalleryCaptcha/ru-numberword": {
        "charset": " авдеикмнопрстцчшыья",
        "min_len": 3, "max_len": 28, "solver": "ru-numberword",
    },
    "out_ru/GalleryCaptcha/ru-numberword-caption": {
        "charset": " авдеикмнопрстцчшыья",
        "min_len": 3, "max_len": 28, "solver": "ru-numberword",
    },
    "out_ru/GalleryCaptcha/ru-symbols": {
        "charset": "0123456789ЁАБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
        "min_len": 3, "max_len": 3,
    },
    "out_ru/GalleryCaptcha/ru-web": {
        "charset": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "min_len": 5, "max_len": 5,
    },
    "out_ru/LimboFilter/background1": {
        "charset": "0123456789",
        "min_len": 4, "max_len": 4,
    },
    "out_ru/LimboFilter/background2": {
        "charset": "0123456789",
        "min_len": 4, "max_len": 4,
    },
    "out_ru/LimboFilter/digits": {
        "charset": "0123456789",
        "min_len": 4, "max_len": 4,
    },
    "out_ru/LimboFilter/map": {
        "charset": " авдеикмнопрстцчшыья",
        "min_len": 3, "max_len": 28, "solver": "ru-numberword",
    },
    "out_ru/LimboFilter/symbols": {
        "charset": "0123456789ЁАБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
        "min_len": 3, "max_len": 3,
    },
    "out_ru/limbo-photo-3digit/bold": {
        "charset": "0123456789",
        "min_len": 3, "max_len": 3,
    },
    "out_ru/limbo-photo-3digit/flat": {
        "charset": "0123456789",
        "min_len": 3, "max_len": 3,
    },
    "out_ru/limbo-photo-3digit/shadow-filled": {
        "charset": "0123456789",
        "min_len": 3, "max_len": 3,
    },
    "out_ru/limbo-photo-3digit/shadow-hollow": {
        "charset": "0123456789",
        "min_len": 3, "max_len": 3,
    },
}

_LOOKUP = {}
for _tid, _policy in TYPE_POLICY.items():
    _LOOKUP[_tid] = _policy
    if "/" in _tid:
        _LOOKUP.setdefault(_tid.split("/", 1)[1], _policy)


def lookup_type_policy(type_id):
    """Return the policy dict for a known type id, else None."""
    if not type_id:
        return None
    flat = str(type_id).replace("\\", "/").strip("/")
    return _LOOKUP.get(flat)


def allowed_chars(type_id):
    policy = lookup_type_policy(type_id)
    return policy.get("charset") if policy else None


def length_bounds(type_id):
    policy = lookup_type_policy(type_id)
    if not policy:
        return None, None
    return policy.get("min_len"), policy.get("max_len")


def allowed_indices(type_id, vocab):
    """Class indices (without blank) allowed for ``type_id`` or None."""
    policy = lookup_type_policy(type_id)
    if not policy:
        return None
    table = getattr(vocab, "table", None)
    if table is None:
        table = {}
    out = []
    for ch in policy["charset"]:
        if ch in table and table[ch] not in out:
            out.append(table[ch])
    return out or None


def solve_answer(text, type_id):
    """Apply the word-to-number solver when ``type_id`` uses it.

    Returns the digits string, or None when the type has no solver or the text
    cannot be parsed.  Non-number-word types are left to the caller.
    """
    policy = lookup_type_policy(type_id)
    if not policy or policy.get("solver") != "ru-numberword":
        return None
    try:
        from . import numberword  # package import (tests / train)
    except ImportError:
        import numberword  # webapp script import (webapp/ on sys.path)
    return numberword.solve(text, ignore_unknown=True)


def derive_policy_from_labels(root):
    """Read local labels under one tree root and return {type_id: policy}."""
    root = str(root)
    tree = os.path.basename(os.path.normpath(root))
    out = {}
    for dirpath, _dirs, files in os.walk(root):
        if "labels.jsonl" not in files:
            continue
        rel = os.path.relpath(dirpath, root).replace(os.sep, "/")
        rows = []
        with open(os.path.join(dirpath, "labels.jsonl"), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
        texts = [r.get("text") or "" for r in rows]
        lengths = [len(t) for t in texts if t]
        out["%s/%s" % (tree, rel)] = {
            "charset": "".join(sorted(set("".join(texts)))),
            "min_len": min(lengths) if lengths else 0,
            "max_len": max(lengths) if lengths else 0,
        }
    return out
