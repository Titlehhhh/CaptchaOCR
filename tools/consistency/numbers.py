"""Numbers: how one value may be written down, and how to recognise it."""
import re

TOKEN_RE = re.compile(r"([A-Za-z0-9_]+)|\[(\d+)\]")
NUMBER_RE = re.compile(r"(?<![\w\-/])\d[\d ,]*(?:\.\d+)?(?:[eE][-+]?\d+)?(?![.\d])")


def unique(items):
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def resolve(root, path):
    """Resolve 'metrics.weak_styles[0].exact' inside a tree."""
    current = root
    for name, index in TOKEN_RE.findall(path):
        if name:
            if not isinstance(current, dict) or name not in current:
                raise KeyError(path)
            current = current[name]
        else:
            i = int(index)
            if not isinstance(current, list) or i >= len(current):
                raise KeyError(path)
            current = current[i]
    return current


def numeric_variants(value):
    """Every way one number may be written down."""
    if isinstance(value, int) and not isinstance(value, bool):
        return unique([
            "{:,}".format(value),
            "{:,}".format(value).replace(",", " "),
            str(value),
        ])
    plain = repr(value)
    out = [plain, plain.replace(".", ",")]
    for digits in (1, 2, 3, 4):
        fixed = "{:.{}f}".format(value, digits)
        out.append(fixed)
        out.append(fixed.replace(".", ","))
    if float(value) == int(value):
        out.append(str(int(value)))
    return unique(out)


def render_variants(value, spec):
    """Renderings of one fact: the number alone, or with its unit or suffix."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        base = numeric_variants(value)
    else:
        base = [str(value)]
    unit = spec.get("unit")
    suffix = spec.get("suffix")
    out = []
    for item in base:
        if unit:
            for one in unit:
                out.append(item + one)
                out.append(item + " " + one)
        elif suffix:
            for one in suffix:
                out.append(item + one)
        else:
            out.append(item)
    out.extend(spec.get("variants", []))
    return unique(out)


def normalize_number(token):
    """'240 000', '240,000' and '240000' are the same number."""
    text = token.strip().rstrip(",").replace(" ", "")
    if "," in text:
        head, _, tail = text.rpartition(",")
        if tail.isdigit() and len(tail) == 3:
            text = head + tail
        else:
            text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return None
    if number == int(number):
        return str(int(number))
    return str(round(number, 6))


def find_in_text(text, variants, context=None):
    """Lines that carry one of the renderings, optionally next to a keyword."""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        lowered = line.lower()
        for variant in variants:
            if variant.lower() not in lowered:
                continue
            if context and not any(word.lower() in lowered for word in context):
                continue
            hits.append((number, line.strip()))
            break
    return hits


def walk_facts(node, prefix=""):
    """Every leaf of the facts tree, with its path."""
    skip = ("spread", "inventory_map", "provenance", "stale", "watch", "known_numbers")
    if isinstance(node, dict):
        for key, value in node.items():
            if key in skip:
                continue
            for item in walk_facts(value, "%s.%s" % (prefix, key) if prefix else key):
                yield item
    elif isinstance(node, list):
        for index, value in enumerate(node):
            for item in walk_facts(value, "%s[%d]" % (prefix, index)):
                yield item
    else:
        yield prefix, node


def known_numbers(facts):
    """Every number a public file may contain: the facts and the rest."""
    known = set()
    for _, value in walk_facts(facts):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            for variant in numeric_variants(value):
                known.add(normalize_number(variant))
        elif isinstance(value, str):
            # A fact written as a number, like the learning rate "8e-6".
            known.add(normalize_number(value))
    for value in facts.get("known_numbers", {}).get("values", []):
        known.add(normalize_number(value))
    known.discard(None)
    return known


def line_numbers(line):
    """The numbers written down on one line."""
    out = []
    for token in NUMBER_RE.findall(line):
        value = normalize_number(token)
        if value is not None:
            out.append((token.strip(), value))
    return out
