def levenshtein(a, b):
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            deletion = prev[j] + 1
            insertion = cur[j - 1] + 1
            substitution = prev[j - 1] + (ca != cb)
            cur.append(min(deletion, insertion, substitution))
        prev = cur
    return prev[-1]


def cer(pred, gold):
    if not gold:
        return None
    return levenshtein(pred, gold) / len(gold)
