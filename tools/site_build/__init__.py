"""Build the gallery page in docs/ from facts.json and the dataset inventory.

    python tools/build_site.py

The page is generated, never edited by hand. See ../facts.json for the numbers.
"""
from .data import OUT, THUMBS, facts_stamp, load_facts, load_inventory
from .gallery import build_cards, gallery_markup, hero_strip
from .og import build_og
from .page import page_scope, render_asset, render_page


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    facts = load_facts()
    inventory = load_inventory()
    cards = build_cards(inventory)
    stamp = facts_stamp(facts, inventory)
    scope = page_scope(facts, inventory, cards, gallery_markup(cards),
                       hero_strip(cards), stamp)

    (OUT / "index.html").write_text(render_page(facts, inventory, cards,
                                                 gallery_markup(cards),
                                                 hero_strip(cards), stamp),
                                    encoding="utf-8")
    (OUT / "site.css").write_text(render_asset("site.css", scope), encoding="utf-8")
    (OUT / "site.js").write_text(render_asset("site.js", scope), encoding="utf-8")
    build_og(cards, facts, OUT / "og.png")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print("wrote docs/index.html with %d styles, %d thumbnails"
          % (len(cards), len(list(THUMBS.glob("*.png")))))
    return 0
