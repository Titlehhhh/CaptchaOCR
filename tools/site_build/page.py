"""Render docs/index.html, docs/site.css and docs/site.js from templates/.

The template language is deliberately small:

    {{facts.dataset.published.rows}}      a value from facts.json
    {{computed.gallery_count}}             a value computed by the builder
    {{palette.ink}}                        a colour of the page
    {{#each facts.metrics.weak_styles}}    repeat a block for every item
        {{this.exact}} {{@index}} {{@last}}
    {{/each}}
    {{#if @last}}last{{else}}not last{{/if}}

Every number on the page is written down by the template, never by the code.
"""
import re

from .data import (ACCENT, INK, LINE, MONO, MUTED, PAPER, SANS, SERIF, TEMPLATES,
                   format_tree, resolve)

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_@.\[\]]+)\s*\}\}")
EACH_RE = re.compile(r"\{\{#each\s+([A-Za-z0-9_.\[\]]+)\s*\}\}(.*?)\{\{/each\}\}", re.S)
IF_RE = re.compile(r"\{\{#if\s+([A-Za-z0-9_@.\[\]]+)\s*\}\}(.*?)\{\{/if\}\}", re.S)
DATA_FACT_RE = re.compile(r'data-fact="([A-Za-z0-9_.\[\]]+)"')


class TemplateError(Exception):
    pass


def palette():
    return {
        "paper": PAPER, "ink": INK, "muted": MUTED, "line": LINE, "accent": ACCENT,
        "serif": SERIF, "sans": SANS, "mono": MONO,
    }


def _lookup(scope, path):
    if path.startswith("this."):
        return resolve(scope["this"], path[len("this."):])
    if path == "this":
        raise TemplateError("{{this}} has no rendering, name a field")
    if path.startswith("@"):
        return scope[path]
    return resolve(scope, path)


def _fill(template, scope):
    def replace(match):
        path = match.group(1)
        try:
            value = _lookup(scope, path)
        except KeyError:
            raise TemplateError("unknown placeholder {{%s}}" % path)
        if isinstance(value, (dict, list)):
            raise TemplateError("{{%s}} has no single value" % path)
        return str(value)

    return PLACEHOLDER_RE.sub(replace, template)


def _expand_if(template, scope):
    def replace(match):
        path, body = match.group(1), match.group(2)
        truthy = _lookup(scope, path)
        if_body, _, else_body = body.partition("{{else}}")
        return if_body if truthy else else_body

    return IF_RE.sub(replace, template)


def _expand_each(template, scope):
    def replace(match):
        path, body = match.group(1), match.group(2)
        try:
            items = resolve(scope, path)
        except KeyError:
            raise TemplateError("unknown list {{#each %s}}" % path)
        if not isinstance(items, list):
            raise TemplateError("{{#each %s}} is not a list" % path)
        out = []
        for index, item in enumerate(items):
            inner = dict(scope)
            inner["this"] = item
            inner["@index"] = index
            inner["@first"] = index == 0
            inner["@last"] = index == len(items) - 1
            out.append(_fill(_expand_if(body, inner), inner))
        return "".join(out)

    return EACH_RE.sub(replace, template)


def render(template, scope):
    return _fill(_expand_if(_expand_each(template, scope), scope), scope)


def check_fact_markers(template, facts):
    """Every data-fact path in the template must be a fact in facts.json."""
    for path in set(DATA_FACT_RE.findall(template)):
        try:
            resolve(facts, path)
        except KeyError:
            raise TemplateError("data-fact=%s is not a fact in facts.json" % path)


def page_scope(facts, inventory, cards, gallery_html, hero_html, stamp):
    scope = {
        "facts": format_tree(facts),
        "palette": palette(),
        "computed": {
            "facts_stamp": stamp,
            "gallery_count": len(cards),
            "gallery_cards": gallery_html,
            "hero_strip": hero_html,
            "page_title": "Minecraft Captcha OCR: dataset and %s recogniser"
                          % facts["model"]["family"],
            "meta_description": "%s labelled Minecraft anti-bot captchas from %d "
                                "plugin styles, with answer-band boxes, and a %s "
                                "recogniser fine-tuned on them."
                                % ("{:,}".format(facts["dataset"]["published"]["rows"]),
                                   facts["dataset"]["published"]["types"],
                                   facts["model"]["family"]),
            "og_description": "%s labelled captchas from %d anti-bot styles, and a "
                              "fine-tuned %s recogniser."
                              % ("{:,}".format(facts["dataset"]["published"]["rows"]),
                                 facts["dataset"]["published"]["types"],
                                 facts["model"]["family"]),
        },
    }
    return scope


def render_page(facts, inventory, cards, gallery_html, hero_html, stamp):
    template = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    check_fact_markers(template, facts)
    scope = page_scope(facts, inventory, cards, gallery_html, hero_html, stamp)
    return render(template, scope)


def render_asset(name, scope):
    template = (TEMPLATES / name).read_text(encoding="utf-8")
    return render(template, scope)
