"""The checks themselves: every rule that compares facts with the files."""
import re
from pathlib import Path

from .config import (BUILDER, DOC_GLOB, FACTS, PROSE_FILES, REPO, SITE, SKIP_DIRS,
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


PINNED_HF_URL_RE = re.compile(
    r"^https://huggingface\.co/Titlehhhh/[A-Za-z0-9_.-]+/resolve/[0-9a-f]{40}/[^/]+$")


def check_demo_assets(facts, issues):
    """The browser demo must use pinned Hugging Face weights and existing local assets."""
    demo = REPO / "docs" / "demo"
    model_js = demo / "js" / "model.js"
    if not model_js.is_file():
        issues.append(Issue("ERROR", "docs/demo/js/model.js", "file is missing"))
    else:
        text = model_js.read_text(encoding="utf-8")
        ids = re.findall(r"\bid\s*:\s*['\"]([^'\"]+)['\"]", text)
        urls = re.findall(r"(?:url|charsUrl)\s*:\s*['\"]([^'\"]+)['\"]", text)
        if len(ids) != 2:
            issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                "expected exactly 2 models, found %d" % len(ids)))
        if len(urls) != 4:
            issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                "expected 2 weight URLs and 2 character-list URLs, found %d"
                                % len(urls)))
        bad = 0
        for url in urls:
            if not PINNED_HF_URL_RE.match(url):
                issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                    "demo asset URL is not a pinned "
                                    "https://huggingface.co/Titlehhhh/ URL: %r" % url))
                bad += 1
        if urls and not bad:
            issues.append(Issue("OK", "docs/demo/js/model.js",
                                "%d demo asset URLs pinned to Hugging Face commits" % len(urls)))

    samples_js = demo / "js" / "samples.js"
    if not samples_js.is_file():
        issues.append(Issue("ERROR", "docs/demo/js/samples.js", "file is missing"))
    else:
        text = samples_js.read_text(encoding="utf-8")
        srcs = re.findall(r"\bsrc\s*:\s*['\"]([^'\"]+)['\"]", text)
        missing = 0
        for src in srcs:
            target = (demo / src).resolve()
            if not target.is_file():
                issues.append(Issue("ERROR", "docs/demo/js/samples.js",
                                    "sample image %r does not exist (resolved to %s)"
                                    % (src, rel(target))))
                missing += 1
        if srcs and not missing:
            issues.append(Issue("OK", "docs/demo/js/samples.js",
                                "%d sample images exist" % len(srcs)))

    index_html = demo / "index.html"
    if not index_html.is_file():
        issues.append(Issue("ERROR", "docs/demo/index.html", "file is missing"))
    else:
        text = index_html.read_text(encoding="utf-8")
        refs = []
        for tag in re.findall(r"<(?:script|link)\b[^>]*>", text, flags=re.I):
            match = re.search(r"\b(?:src|href)\s*=\s*['\"]([^'\"]+)['\"]", tag, flags=re.I)
            if match:
                refs.append(match.group(1))
        missing = 0
        local = 0
        for ref in refs:
            low = ref.lower()
            if low.startswith(("http://", "https://", "//", "data:")):
                continue
            local += 1
            target = (demo / ref).resolve()
            if not target.is_file():
                issues.append(Issue("ERROR", "docs/demo/index.html",
                                    "referenced file %r does not exist" % ref))
                missing += 1
        if not missing:
            issues.append(Issue("OK", "docs/demo/index.html",
                                "%d local script/style references exist" % local))

    skip = SKIP_DIRS | {"tmp"}
    onnx = []
    for path in REPO.rglob("*.onnx"):
        if not path.is_file():
            continue
        if set(path.relative_to(REPO).parts) & skip:
            continue
        onnx.append(rel(path))
    for name in sorted(onnx):
        issues.append(Issue("ERROR", name,
                            "ONNX binary left in the repository tree; publish it on "
                            "Hugging Face and fetch it from the demo instead"))
    if not onnx:
        issues.append(Issue("OK", "docs/demo", "no *.onnx binaries in the repository tree"))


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
