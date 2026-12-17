"""The gallery: thumbnails for every published style and the card markup."""
import html
import json
from pathlib import Path

from .data import REPO, THUMBS, alphabet_kind_en

HERO_PICKS = [
    "out/haq/mapcha/map",
    "out_ru/LimboFilter/symbols",
    "out/LagBug/XProtect/code",
    "out_ru/GalleryCaptcha/ru-web",
]


def slug(type_id):
    return type_id.replace("/", "_")


def make_thumb(src, dst, max_w=176, max_h=128):
    from PIL import Image

    img = Image.open(src).convert("RGB")
    scale = min(max_w / img.width, max_h / img.height, 1.6)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    img = img.resize(size, Image.NEAREST if scale != 1.0 else Image.LANCZOS)
    img.save(dst, optimize=True)


def sample_row(type_dir):
    labels = type_dir / "labels.jsonl"
    if not labels.is_file():
        return {}
    with labels.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                return json.loads(line)
    return {}


def build_cards(inventory):
    """One card per published style that has a local render."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    cards = []
    for entry in inventory["types"]:
        type_id = entry["type_id"]
        type_dir = REPO / "dataset" / type_id
        pngs = sorted(type_dir.glob("*.png")) if type_dir.is_dir() else []
        if not pngs:
            continue
        name = slug(type_id) + ".png"
        make_thumb(pngs[0], THUMBS / name)
        row = sample_row(type_dir)
        cards.append({
            "type_id": type_id,
            "plugin": entry["plugin"],
            "captcha": type_id.rsplit("/", 1)[-1],
            "samples": entry["samples"],
            "mode": entry.get("mode", "unknown"),
            "licence": entry.get("licence", "not established"),
            "has_roi": bool(entry.get("rows_with_roi")),
            "rows_with_roi": entry.get("rows_with_roi", 0),
            "alphabet_kind": alphabet_kind_en(entry.get("alphabet_kind", "")),
            "answer_len": entry.get("answer_length", {}).get("max", "?"),
            "thumb": "thumbs/" + name,
            "answer": row.get("answer", ""),
            "source": entry.get("source", ""),
        })
    return cards


def pick(cards, wanted, count):
    """Keep the wanted type ids first, fill the rest from the remaining cards."""
    by_id = {card["type_id"]: card for card in cards}
    picked = [by_id[type_id] for type_id in wanted if type_id in by_id]
    if len(picked) < count:
        for card in cards:
            if card not in picked:
                picked.append(card)
            if len(picked) >= count:
                break
    return picked[:count]


def esc(text):
    return html.escape(str(text), quote=True)


def hero_strip(cards):
    return "\n".join(
        '        <img src="%s" alt="%s captcha sample">'
        % (esc(card["thumb"]), esc(card["type_id"]))
        for card in pick(cards, HERO_PICKS, 4)
    )


def card_markup(card):
    region = "answer band" if card["has_roi"] else "whole frame"
    search = ("%s %s %s %s" % (card["type_id"], card["plugin"],
                               card["licence"], card["mode"])).lower()
    return """
      <figure class="card" data-mode="%s" data-roi="%s" data-search="%s">
        <div class="shot"><img src="%s" alt="%s captcha sample, answer %s" width="176" height="128" loading="lazy"></div>
        <figcaption>
          <p class="typeid">%s</p>
          <dl class="meta">
            <div><dt>Plugin</dt><dd>%s</dd></div>
            <div><dt>Answer</dt><dd>%s chars, %s</dd></div>
            <div><dt>Region</dt><dd>%s</dd></div>
            <div><dt>Licence</dt><dd>%s</dd></div>
            <div><dt>Mode</dt><dd>%s</dd></div>
          </dl>
        </figcaption>
      </figure>""" % (
        esc(card["mode"]),
        "yes" if card["has_roi"] else "no",
        esc(search),
        esc(card["thumb"]),
        esc(card["type_id"]),
        esc(card["answer"]),
        esc(card["type_id"]),
        esc(card["plugin"]),
        esc(card["answer_len"]),
        esc(card["alphabet_kind"]),
        esc(region),
        esc(card["licence"]),
        esc(card["mode"]),
    )


def gallery_markup(cards):
    return "\n".join(card_markup(card) for card in cards)
