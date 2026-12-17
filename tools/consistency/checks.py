"""The checks themselves: every rule that compares facts with the files."""
import re
from pathlib import Path

from .config import (BUILDER, DOC_GLOB, FACTS, PROSE_FILES, REPO, SITE,
                     expand_files, facts_stamp, rel, repo_files)
from .numbers import known_numbers, line_numbers, render_variants, resolve
from .report import Issue

DATA_FACT_RE = re.compile(r'data-fact="([^"]+)"[^>]*>([^<]*)<')
STAMP_RE = re.compile(r"facts-stamp:\s*([0-9a-f]{64})")


def spec_files(spec):
    """Normalise the 'files' field into {file: {severity, context, ...}}."""
    files = spec.get("files", [])
    out = {}
    if isinstance(files, dict):
        for name, options in files.items():
            if isinstance(options, str):
                options = {"severity": options}
            out[name] = dict(options)
    else:
        for name in files:
            out[name] = {"severity": spec.get("severity", "error")}
    for name in out:
        out[name].setdefault("severity", spec.get("severity", "error"))
        if out[name].get("context") is None:
            out[name]["context"] = spec.get("context")
    return out


def context_hint(context):
    if not context:
        return ""
    return " next to %s" % " / ".join(context)


def fact_present(path, value, spec, options, name):
    """Is one fact written down in one file? Returns (found, where)."""
    target = REPO / name
    if not target.is_file():
        return False, None
    text = target.read_text(encoding="utf-8")
    variants = render_variants(value, spec)
    context = options.get("context")
    if target.suffix == ".html" and isinstance(value, (int, float)) \
            and not isinstance(value, bool):
        found = False
        for tag, rendered in DATA_FACT_RE.findall(text):
            if tag != path:
                continue
            found = True
            if not any(variant in rendered for variant in variants):
                return True, "wrong value: %r instead of %r" % (rendered.strip(), value)
        return found, None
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
    if not hits:
        return False, None
    return True, "%s:%d" % (name, hits[0][0])


def check_facts_shape(facts, issues):
    if facts.get("schema") != "captchaocr-facts/1":
        issues.append(Issue("ERROR", "facts.json",
                            "unknown schema %r" % facts.get("schema")))
    for section in ("dataset", "model", "metrics", "training", "inference", "links"):
        if section not in facts:
            issues.append(Issue("ERROR", "facts.json", "missing section %r" % section))


def check_inventory_against_facts(facts, inventory, issues):
    """Every dataset fact must equal the inventory it was taken from."""
    for path, key in facts.get("inventory_map", {}).items():
        try:
            value = resolve(facts, path)
        except KeyError:
            issues.append(Issue("ERROR", "facts.json",
                                "inventory_map points at unknown fact %r" % path))
            continue
        cursor = inventory
        for part in key.split("."):
            if not isinstance(cursor, dict) or part not in cursor:
                issues.append(Issue("ERROR", "dataset/dataset_inventory.json",
                                    "no key %r for fact %r" % (key, path)))
                cursor = None
                break
            cursor = cursor[part]
        if cursor is None:
            continue
        if cursor != value:
            issues.append(Issue("ERROR", "facts.json",
                                "%s = %r but the inventory says %r"
                                % (path, value, cursor)))


def check_inventory_internally(inventory, issues):
    """The inventory must agree with itself."""
    totals = inventory.get("totals", {})
    types = inventory.get("types", [])
    plugins = inventory.get("plugins", [])

    def compare(name, computed, expected):
        if computed != expected:
            issues.append(Issue("ERROR", "dataset/dataset_inventory.json",
                                "totals.%s = %r but the rows add up to %r"
                                % (name, expected, computed)))

    compare("types", len(types), totals.get("types"))
    compare("samples", sum(t.get("samples", 0) for t in types), totals.get("samples"))
    compare("png_files", sum(t.get("png_files", 0) for t in types), totals.get("png_files"))
    compare("rows_with_roi", sum(t.get("rows_with_roi", 0) for t in types),
            totals.get("rows_with_roi"))
    compare("rows_without_roi", sum(t.get("rows_without_roi", 0) for t in types),
            totals.get("rows_without_roi"))
    compare("types_with_roi", sum(1 for t in types if t.get("rows_with_roi")),
            totals.get("types_with_roi"))
    compare("types_text_ne_answer",
            sum(1 for t in types if t.get("rows_text_ne_answer")),
            totals.get("types_text_ne_answer"))
    compare("plugins", len(plugins), totals.get("plugins"))
    compare("samples", sum(p.get("samples", 0) for p in plugins), totals.get("samples"))


def check_spread(facts, issues):
    """Every fact must be written down where the facts say it belongs."""
    for path, spec in facts.get("spread", {}).items():
        try:
            value = resolve(facts, path)
        except KeyError:
            issues.append(Issue("ERROR", "facts.json",
                                "spread points at unknown fact %r" % path))
            continue
        for name, options in spec_files(spec).items():
            level = "ERROR" if options["severity"] == "error" else "WARN"
            if not (REPO / name).is_file():
                issues.append(Issue(level, name, "file is missing"))
                continue
            found, where = fact_present(path, value, spec, options, name)
            if not found:
                issues.append(Issue(
                    level, name,
                    "fact %s (%s) is not written down%s"
                    % (path, value, context_hint(options.get("context")))))
                continue
            if where and where.startswith("wrong value"):
                issues.append(Issue("ERROR", name,
                                    "fact %s is written down %s, facts.json says %r"
                                    % (path, where.split(": ", 1)[1], value)))
                continue
            issues.append(Issue("OK", where, "fact %s = %s" % (path, value)))
        check_any_of(path, value, spec, issues)


def check_any_of(path, value, spec, issues):
    """A fact that is not on the landing page must be published somewhere."""
    names = spec.get("any_of")
    if not names:
        return
    for name in expand_files(names):
        if not (REPO / name).is_file():
            continue
        options = {"context": spec.get("context")}
        found, _ = fact_present(path, value, spec, options, name)
        if found:
            issues.append(Issue("OK", name, "fact %s is published here" % path))
            return
    issues.append(Issue("ERROR", "facts.json",
                        "fact %s (%s) is not published in any of: %s"
                        % (path, value, ", ".join(names))))


def check_unknown_facts(facts, issues):
    """A page must not show a fact that facts.json does not know."""
    if not SITE.is_file():
        return
    text = SITE.read_text(encoding="utf-8")
    for tag, rendered in DATA_FACT_RE.findall(text):
        try:
            resolve(facts, tag)
        except KeyError:
            issues.append(Issue("WARN", "docs/index.html",
                                "the page shows %r, which facts.json does not define"
                                % tag))


def check_site_stamp(facts, inventory, issues):
    """The page must be built from the current facts."""
    if not SITE.is_file():
        issues.append(Issue("ERROR", "docs/index.html", "file is missing"))
        return
    text = SITE.read_text(encoding="utf-8")
    found = STAMP_RE.search(text)
    if not found:
        issues.append(Issue("ERROR", "docs/index.html",
                            "no facts-stamp marker, regenerate with "
                            "python tools/build_site.py"))
        return
    if found.group(1) != facts_stamp(facts, inventory):
        issues.append(Issue("ERROR", "docs/index.html",
                            "the page was built from older facts, run "
                            "python tools/build_site.py"))


def builder_sources():
    """Every source file of the site builder, templates included."""
    if not BUILDER.is_dir():
        return []
    out = []
    for path in sorted(BUILDER.rglob("*")):
        if path.is_file() and path.suffix.lower() in (".py", ".html", ".css", ".js"):
            out.append(path)
    return out


def check_builder_is_clean(facts, issues):
    """The builder must not hide a number of its own."""
    if not SITE.is_file():
        return
    page = SITE.read_text(encoding="utf-8")
    for path in builder_sources():
        source = path.read_text(encoding="utf-8")
        for tag, rendered in DATA_FACT_RE.findall(page):
            literal = rendered.strip()
            if not literal or not any(char.isdigit() for char in literal):
                continue
            if "." not in literal and "," not in literal:
                continue
            if literal in source:
                issues.append(Issue("ERROR", rel(path),
                                    "the rendering %r of fact %s is written down "
                                    "here, take it from facts.json instead"
                                    % (literal, tag)))


def check_stale(facts, issues):
    """Numbers and paths of an older snapshot must not come back."""
    for rule in facts.get("stale", {}).get("rules", []):
        pattern = rule["pattern"]
        for path in expand_files(rule.get("files", [])):
            target = Path(path)
            if not target.is_file():
                continue
            text = target.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                if pattern in line:
                    issues.append(Issue("ERROR", "%s:%d" % (rel(target), number),
                                        "stale text %r: %s"
                                        % (pattern, rule.get("why", ""))))


def check_unknown_numbers(facts, issues):
    """A number in a public file that facts.json does not know."""
    known = known_numbers(facts)
    for name in PROSE_FILES + [DOC_GLOB]:
        for path in expand_files([name]):
            target = Path(path)
            if not target.is_file():
                continue
            text = target.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                for token, value in line_numbers(line):
                    if value in known:
                        continue
                    issues.append(Issue("WARN", "%s:%d" % (rel(target), number),
                                        "the number %s is not in facts.json; add it "
                                        "there or to known_numbers" % token))


def check_watch(facts, issues):
    """Whole repository look: things that look like an old number."""
    for rule in facts.get("watch", []):
        pattern = rule["pattern"]
        level = "ERROR" if rule.get("severity") == "error" else "WARN"
        for path in repo_files():
            if path.name == FACTS.name:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                if pattern in line:
                    issues.append(Issue(level, "%s:%d" % (rel(path), number),
                                        "looks stale: %r: %s"
                                        % (pattern, rule.get("why", ""))))
