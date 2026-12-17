"""Russian number-word solver for the word-to-number captcha types.

The generators draw numbers in words (``text``) while the player types digits
(``answer``) for:

* ``out_ru/GalleryCaptcha/ru-numberword``
* ``out_ru/GalleryCaptcha/ru-numberword-caption`` (same words plus a caption)
* ``out_ru/LimboFilter/map``

The tables match ``LimboFilter.spellNumber`` / ``RussianCaptcha`` (values
0..999, nominative forms, space-separated words).  Pure standard library so it
works in the webapp and in the label checker without torch.
"""
import re

ZERO = "ноль"

ONES = {
    1: "один", 2: "два", 3: "три", 4: "четыре", 5: "пять",
    6: "шесть", 7: "семь", 8: "восемь", 9: "девять",
}
TEENS = {
    10: "десять", 11: "одиннадцать", 12: "двенадцать", 13: "тринадцать",
    14: "четырнадцать", 15: "пятнадцать", 16: "шестнадцать", 17: "семнадцать",
    18: "восемнадцать", 19: "девятнадцать",
}
TENS = {
    20: "двадцать", 30: "тридцать", 40: "сорок", 50: "пятьдесят",
    60: "шестьдесят", 70: "семьдесят", 80: "восемьдесят", 90: "девяносто",
}
HUNDREDS = {
    100: "сто", 200: "двести", 300: "триста", 400: "четыреста",
    500: "пятьсот", 600: "шестьсот", 700: "семьсот", 800: "восемьсот",
    900: "девятьсот",
}

VALUE_OF = {
    "ноль": 0,
    "один": 1, "два": 2, "три": 3, "четыре": 4, "пять": 5,
    "шесть": 6, "семь": 7, "восемь": 8, "девять": 9,
    "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13,
    "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17,
    "восемнадцать": 18, "девятнадцать": 19,
    "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
    "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80, "девяносто": 90,
    "сто": 100, "двести": 200, "триста": 300, "четыреста": 400,
    "пятьсот": 500, "шестьсот": 600, "семьсот": 700, "восемьсот": 800,
    "девятьсот": 900,
}

# Suffixes of the three dataset types whose domain is number words -> digits.
NUMBER_WORD_SUFFIXES = (
    "GalleryCaptcha/ru-numberword-caption",
    "GalleryCaptcha/ru-numberword",
    "LimboFilter/map",
)

_TOKEN_SPLIT_RE = re.compile(r"[\s\-]+")
_PUNCT_RE = re.compile(r"[^а-яёa-z0-9]+", re.IGNORECASE)


def is_numberword_type(type_id):
    """True when ``type_id`` is one of the three Russian number-word types."""
    if not type_id:
        return False
    flat = str(type_id).replace("\\", "/").strip("/")
    return any(flat == suffix or flat.endswith("/" + suffix)
               for suffix in NUMBER_WORD_SUFFIXES)


def spell(n):
    """Spell an integer 0..999 as Russian number words."""
    n = int(n)
    if not 0 <= n <= 999:
        raise ValueError("number out of range 0..999: %r" % (n,))
    if n == 0:
        return ZERO
    words = []
    hundreds = (n // 100) * 100
    rest = n % 100
    if hundreds:
        words.append(HUNDREDS[hundreds])
    if 10 <= rest <= 19:
        words.append(TEENS[rest])
    else:
        tens = (rest // 10) * 10
        unit = rest % 10
        if tens:
            words.append(TENS[tens])
        if unit:
            words.append(ONES[unit])
    return " ".join(words)


def _tokens(text):
    text = str(text or "").replace("ё", "е").replace("Ё", "Е").lower()
    text = text.replace("-", " ")
    return [token for token in _TOKEN_SPLIT_RE.split(text) if token]


def parse(text, ignore_unknown=False):
    """Parse Russian number words into an int.

    Accepts extra whitespace, hyphens, case and ``ё``/``е`` variants.  Unknown
    tokens raise ``ValueError`` unless ``ignore_unknown`` is true (useful when
    OCR text also contains a caption such as ``ВВЕДИТЕ ТОЛЬКО ЦИФРЫ``).
    """
    tokens = _tokens(text)
    total = 0
    seen = 0
    for token in tokens:
        token = _PUNCT_RE.sub("", token)
        if not token:
            continue
        if token in VALUE_OF:
            total += VALUE_OF[token]
            seen += 1
        elif ignore_unknown:
            continue
        else:
            raise ValueError("unknown number word: %r" % (token,))
    if not seen:
        raise ValueError("no number words in %r" % (text,))
    return total


def solve(text, ignore_unknown=False):
    """Convert OCR/label words to digits; return None if not parseable."""
    try:
        return str(parse(text, ignore_unknown=ignore_unknown))
    except (TypeError, ValueError):
        return None


EXPECTED = {
    1: "один", 2: "два", 5: "пять", 9: "девять",
    10: "десять", 11: "одиннадцать", 12: "двенадцать", 13: "тринадцать",
    14: "четырнадцать", 15: "пятнадцать", 16: "шестнадцать", 17: "семнадцать",
    18: "восемнадцать", 19: "девятнадцать",
    20: "двадцать", 21: "двадцать один", 30: "тридцать", 31: "тридцать один",
    40: "сорок", 50: "пятьдесят", 60: "шестьдесят", 70: "семьдесят",
    80: "восемьдесят", 90: "девяносто", 99: "девяносто девять",
    100: "сто", 101: "сто один", 110: "сто десять", 111: "сто одиннадцать",
    120: "сто двадцать", 199: "сто девяносто девять",
    200: "двести", 300: "триста", 400: "четыреста", 500: "пятьсот",
    600: "шестьсот", 700: "семьсот", 800: "восемьсот", 900: "девятьсот",
    999: "девятьсот девяносто девять",
}


def self_test():
    """Check round trips and canonical spellings; returns a list of problems."""
    problems = []
    seen = {}
    for n in range(0, 1000):
        words = spell(n)
        try:
            got = parse(words)
        except ValueError as exc:
            problems.append(f"round trip failed for {n}: {words!r} ({exc})")
            continue
        if got != n:
            problems.append(f"round trip failed for {n}: {words!r} -> {got}")
        if words in seen:
            problems.append(f"{n} and {seen[words]} spell the same: {words!r}")
        seen[words] = n
    for n, want in EXPECTED.items():
        got = spell(n)
        if got != want:
            problems.append(f"spell({n}) = {got!r}, expected {want!r}")
    return problems


if __name__ == "__main__":
    problems = self_test()
    if problems:
        for problem in problems[:20]:
            print("!!", problem)
        raise SystemExit(1)
    print("numberword self-test OK (0..999 round trip)")
