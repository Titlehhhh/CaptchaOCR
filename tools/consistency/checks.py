"""The checks themselves: every rule that compares facts with the files."""
import json
import re
import urllib.request
from pathlib import Path

from .config import (BUILDER, DOC_GLOB, FACTS, PROSE_FILES, REPO, SITE,
                     expand_files, facts_stamp, iter_repo_files, rel, repo_files)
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
        where = None
        for match in DATA_FACT_RE.finditer(text):
            tag, rendered = match.group(1), match.group(2)
            if tag != path:
                continue
            found = True
            line = text.count("\n", 0, match.start()) + 1
            where = "%s:%d" % (name, line)
            if not any(variant in rendered for variant in variants):
                return True, "wrong value: %r instead of %r at %s" % (
                    rendered.strip(), value, where)
        return found, where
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
    r"^https://huggingface\.co/Titlehhhh/([A-Za-z0-9_.-]+)/resolve/([0-9a-f]{40})/([^/]+)$")
EXPECTED_MODEL_REPOS = {
    "medium": "captchaocr-ppocrv6-medium_onnx",
    "small": "captchaocr-ppocrv6-small_onnx",
}
MODEL_BLOCK_RE = re.compile(r"\{\s*id\s*:\s*['\"]([^'\"]+)['\"](.*?)\}", re.S)
JS_IMPORT_RE = re.compile(r"\bfrom\s+['\"](\.{1,2}/[^'\"]+)['\"]")


def parse_demo_models(text):
    """Extract the model objects of docs/demo/js/model.js."""
    out = {}
    for match in MODEL_BLOCK_RE.finditer(text):
        model_id, block = match.group(1), match.group(2)
        fields = {}
        for key in ("url", "charsUrl"):
            found = re.search(r"\b%s\s*:\s*['\"]([^'\"]+)['\"]" % key, block)
            if found:
                fields[key] = found.group(1)
        found = re.search(r"\bbytes\s*:\s*(\d+)", block)
        if found:
            fields["bytes"] = int(found.group(1))
        out[model_id] = fields
    return out


def check_demo_assets(facts, issues):
    """The browser demo must use pinned Hugging Face weights and existing local assets."""
    demo = REPO / "docs" / "demo"
    model_js = demo / "js" / "model.js"
    if not model_js.is_file():
        issues.append(Issue("ERROR", "docs/demo/js/model.js", "file is missing"))
    else:
        text = model_js.read_text(encoding="utf-8")
        models = parse_demo_models(text)
        if len(models) != 2:
            issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                "expected exactly 2 models, found %d" % len(models)))
        urls = []
        for model_id, fields in models.items():
            expected_repo = EXPECTED_MODEL_REPOS.get(model_id)
            if expected_repo is None:
                issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                    "unknown demo model id %r" % model_id))
                continue
            url = fields.get("url")
            chars_url = fields.get("charsUrl")
            if not url or not chars_url:
                issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                    "model %r needs both url and charsUrl" % model_id))
                continue
            urls.extend([url, chars_url])
            parsed = []
            for label, one in (("url", url), ("charsUrl", chars_url)):
                match = PINNED_HF_URL_RE.match(one)
                if not match:
                    issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                        "demo asset URL is not a pinned "
                                        "https://huggingface.co/Titlehhhh/ resolve URL: %r" % one))
                    continue
                repo, sha, filename = match.groups()
                parsed.append((repo, sha, filename))
                if repo != expected_repo:
                    issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                        "%s of model %r points at repo %r instead of %r"
                                        % (label, model_id, repo, expected_repo)))
            if len(parsed) == 2:
                if parsed[0][1] != parsed[1][1]:
                    issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                        "url and charsUrl of model %r use different commit SHAs"
                                        % model_id))
                files = {parsed[0][2], parsed[1][2]}
                if files != {"model_fp16.onnx", "character_list.txt"}:
                    issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                        "model %r should point at model_fp16.onnx and "
                                        "character_list.txt, found %s"
                                        % (model_id, sorted(files))))
            size = fields.get("bytes")
            if not isinstance(size, int) or size <= 0 or size > 512 * 1024 * 1024:
                issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                    "model %r has an implausible bytes value: %r"
                                    % (model_id, size)))
        if len(urls) == 4 and not any(i.level == "ERROR" and i.where.endswith("model.js")
                                      for i in issues):
            issues.append(Issue("OK", "docs/demo/js/model.js",
                                "4 demo asset URLs pinned to matching Hugging Face commits"))

        ort = re.search(r"\bORT_VERSION\s*=\s*['\"]([^'\"]+)['\"]", text)
        index_html = demo / "index.html"
        if not ort:
            issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                "ORT_VERSION is not defined"))
        elif index_html.is_file():
            html = index_html.read_text(encoding="utf-8")
            cdn = re.search(r"onnxruntime-web@([^/'\"]+)/", html)
            if not cdn:
                issues.append(Issue("ERROR", "docs/demo/index.html",
                                    "no onnxruntime-web CDN version found"))
            elif cdn.group(1) != ort.group(1):
                issues.append(Issue("ERROR", "docs/demo/index.html",
                                    "onnxruntime-web CDN version %r does not match "
                                    "ORT_VERSION %r in js/model.js"
                                    % (cdn.group(1), ort.group(1))))
            else:
                issues.append(Issue("OK", "docs/demo", "ORT version %s matches in model.js "
                                    "and index.html" % ort.group(1)))

        for js_path in sorted((demo / "js").glob("*.js")):
            source = js_path.read_text(encoding="utf-8")
            for ref in JS_IMPORT_RE.findall(source):
                target = (js_path.parent / ref).resolve()
                if not target.is_file():
                    issues.append(Issue("ERROR", rel(js_path),
                                        "imported module %r does not exist" % ref))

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

    onnx = []
    charlists = []
    for path in iter_repo_files():
        name = path.name.lower()
        if name.endswith(".onnx"):
            onnx.append(rel(path))
        elif name == "character_list.txt":
            charlists.append(rel(path))
    for name in sorted(onnx):
        issues.append(Issue("ERROR", name,
                            "ONNX binary left in the repository tree; publish it on "
                            "Hugging Face and fetch it from the demo instead"))
    for name in sorted(charlists):
        issues.append(Issue("ERROR", name,
                            "character_list.txt left in the repository tree; publish it on "
                            "Hugging Face and fetch it from the demo instead"))
    if not onnx and not charlists:
        issues.append(Issue("OK", "docs/demo",
                            "no *.onnx binaries or character_list.txt in the repository tree"))


def check_online(facts, issues):
    """Optional live comparison with Hugging Face (dataset inventory and pinned commits)."""
    def fetch_json(url):
        request = urllib.request.Request(url, headers={"User-Agent": "captchaocr-check"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    try:
        live = fetch_json("https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset"
                          "/resolve/main/dataset_inventory.json")
        for path, key in facts.get("inventory_map", {}).items():
            value = resolve(facts, path)
            cursor = live
            for part in key.split("."):
                cursor = cursor[part]
            if cursor != value:
                issues.append(Issue("ERROR", "facts.json",
                                    "online: %s = %r but the live inventory says %r"
                                    % (path, value, cursor)))
        info = fetch_json("https://huggingface.co/api/datasets/Titlehhhh/captchaocr-dataset")
        revision = facts.get("dataset", {}).get("published", {}).get("revision")
        if revision and info.get("sha") != revision:
            issues.append(Issue("ERROR", "facts.json",
                                "online: dataset revision %r != live %r"
                                % (revision, info.get("sha"))))
        issues.append(Issue("OK", "facts.json", "online: dataset inventory and revision match"))
    except Exception as exc:  # noqa: BLE001
        issues.append(Issue("ERROR", "facts.json",
                            "online: cannot compare dataset with Hugging Face: %s: %s"
                            % (type(exc).__name__, exc)))

    model_js = REPO / "docs" / "demo" / "js" / "model.js"
    if model_js.is_file():
        models = parse_demo_models(model_js.read_text(encoding="utf-8"))
        for model_id, fields in models.items():
            url = fields.get("url", "")
            match = PINNED_HF_URL_RE.match(url)
            if not match:
                continue
            repo, sha, _filename = match.groups()
            full_repo = "Titlehhhh/%s" % repo
            try:
                info = fetch_json("https://huggingface.co/api/models/%s/revision/%s"
                                  % (full_repo, sha))
                if info.get("sha") != sha:
                    issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                        "online: pinned commit %s for %s is not reachable "
                                        "(revision API returned %s)"
                                        % (sha, full_repo, info.get("sha"))))
                else:
                    issues.append(Issue("OK", "docs/demo/js/model.js",
                                        "online: %s pinned commit %s exists on Hugging Face"
                                        % (full_repo, sha)))
            except Exception as exc:  # noqa: BLE001
                issues.append(Issue("ERROR", "docs/demo/js/model.js",
                                    "online: cannot check %s: %s: %s"
                                    % (full_repo, type(exc).__name__, exc)))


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
