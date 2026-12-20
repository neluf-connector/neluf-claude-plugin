"""Offline visual comparison. --repair writes a new preview only after regression checks."""
import argparse
import asyncio
from hashlib import sha256
import mimetypes
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from PIL import Image, ImageChops, ImageStat
from playwright.async_api import async_playwright

from migration import public_files

ORIGIN = "https://preview.invalid/"
SLUG = r"[a-z0-9][a-z0-9_-]{0,119}"
ASSET = r"assets/[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|avif|woff2)"
CSP = "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'"


def local(root, name):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", name):
        raise ValueError("Invalid local path")
    path = root
    for part in name.split("/"):
        path /= part
        if part.startswith(".") or path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Invalid local path")
    if not path.resolve(strict=True).is_relative_to(root) or not path.is_file():
        raise ValueError("Expected a local file")
    return path


def read(root, name):
    return json.loads(local(root, name).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def inputs(root, refs):
    design = read(root, "design.json")
    pages = design.get("pages") or [{"id": "index", "file": "index.html"}]
    files = {"style.css", "design.json"}
    files.update(n for n in ("components.json", "migration.json", "preview.js") if (root / n).exists())
    if (root / "assets").is_dir():
        files.update("assets/" + p.name for p in (root / "assets").iterdir()
                     if re.fullmatch(ASSET, "assets/" + p.name, re.I))
    legacy = not (refs / "manifest.json").exists()
    if legacy and (len(pages) != 1 or pages[0].get("devices")):
        raise ValueError("Missing capture manifest")
    sources = [] if legacy else read(refs, "manifest.json")["pages"]
    captures = {p["slug"]: p for p in sources}
    if len(captures) != len(sources):
        raise ValueError("Duplicate captured page")
    jobs = []
    for page in pages:
        slug, name = page["id"], page["file"]
        if not re.fullmatch(SLUG, slug) or name != slug + ".html" or name in files:
            raise ValueError("Invalid or duplicate preview page")
        files.add(name)
        if not legacy and page.get("sourceId") and page["sourceId"] != sha256(captures[slug]["url"].encode()).hexdigest():
            raise ValueError("Capture belongs to a different page")
        views = [{"width": w, "height": 900} for w in (390, 768, 1440)] if legacy else captures[slug]["views"]
        if not views or len({v["width"] for v in views}) != len(views):
            raise ValueError("Missing or duplicate viewport")
        for v in views:
            if not all(type(v[k]) is int and 1 <= v[k] <= 4096 for k in ("width", "height")):
                raise ValueError("Invalid viewport")
            jobs.append((slug, v))
    if not jobs or (not legacy and set(captures) != {s for s, _ in jobs}):
        raise ValueError("Preview and capture pages differ")
    if design.get("format") == "local-preview-v3":
        # Includes the same conflict check and file allowlist enforced at approval.
        return {name: p.read_bytes() for name, p in sorted(public_files(root).items())}, jobs, legacy
    return {name: local(root, name).read_bytes() for name in sorted(files)}, jobs, legacy


LENGTH = r"(?:0|[0-9]{1,4}(?:\.[0-9]+)?(?:px|%))"
ENUM = {
    "display": "block inline inline-block grid flex inline-grid inline-flex none",
    "position": "sticky static relative", "object-fit": "contain cover fill scale-down none",
    "text-align": "center left right start end justify", "font-style": "normal italic",
    "text-transform": "uppercase lowercase capitalize none",
    "flex-direction": "column row row-reverse column-reverse", "flex-wrap": "wrap nowrap",
    "align-items": "center start end flex-start flex-end stretch baseline",
    "justify-content": "center start end flex-start flex-end space-around space-between space-evenly",
}
PATTERNS = {k: "|".join(v.split()) for k, v in ENUM.items()}
PATTERNS.update({k: LENGTH for k in "font-size top column-gap row-gap width height".split()})
PATTERNS.update({
    "font-weight": r"[1-9]\d{0,2}|1000", "line-height": LENGTH + "|normal",
    "letter-spacing": "-?" + LENGTH + "|normal", "aspect-ratio": r"(?:auto )?[0-9.]+ / [0-9.]+",
    "font-family": r'(?:[A-Za-z0-9 _-]+|"[A-Za-z0-9 _-]+")(?:, (?:[A-Za-z0-9 _-]+|"[A-Za-z0-9 _-]+"))*',
    "object-position": rf"-?{LENGTH} -?{LENGTH}",
    "grid-template-columns": rf"{LENGTH}(?: {LENGTH}){{0,23}}",
    "color": r"rgba?\([0-9., ]{5,60}\)",
})
for side in ("top", "bottom", "left", "right"):
    PATTERNS.update({f"padding-{side}": LENGTH, f"margin-{side}": "-?" + LENGTH,
                     f"border-{side}-width": LENGTH, f"border-{side}-color": PATTERNS["color"],
                     f"border-{side}-style": "none|solid|dotted|dashed|double"})
for corner in ("top-left", "top-right", "bottom-left", "bottom-right"):
    PATTERNS[f"border-{corner}-radius"] = LENGTH


def repairs(slug, view, nodes, measured, desktop):
    rules, counts, skipped = [], {}, 0
    for node in nodes:
        key = str(node["id"])
        actual = measured.get(key)
        tag, styles = node["tag"].lower(), node["styles"]
        if not re.fullmatch(r"[0-9]{1,9}", key) or not actual or actual["tag"] != tag:
            skipped += 1
            continue
        attrs = node.get("attrs") or {}
        # Rebuild strips source class/id. Check identity against its source (widest DOM).
        base = desktop.get(key, {})
        if (base.get("tag") != node["tag"] or base.get("parent") != node.get("parent") or
                any(attrs.get(k) != base.get("attrs", {}).get(k) for k in ("id", "class"))):
            skipped += 1
            continue
        groups = set()
        label = f"{tag} {attrs.get('class','')} {attrs.get('id','')}".lower()
        for group, pattern in [("phone navigation", "nav|menu|header|hamburger"),
                               ("product cards", "product|card"), ("buy boxes", "buy|cart|purchase"),
                               ("collections", "collection|catalog"), ("footer", "footer")]:
            if re.search(pattern, label) and (group != "phone navigation" or view["width"] < 600):
                groups.add(group)
        changes = []
        for prop, pattern in PATTERNS.items():
            value, old = styles.get(prop), actual["styles"].get(prop)
            if not isinstance(value, str) or len(value) > 160 or value == old or not re.fullmatch(pattern, value):
                continue
            if prop in ("width", "height", "aspect-ratio", "object-fit", "object-position"):
                if tag != "img":
                    continue
                groups.add("image sizing and position")
            elif prop in ("position", "top"):
                if "sticky" not in (styles.get("position"), actual["styles"]["position"]):
                    continue
                groups.add("sticky")
            elif prop.startswith("border"):
                groups.add("borders")
            elif prop in ("font-size", "font-family", "font-weight", "font-style", "color",
                          "letter-spacing", "line-height", "text-transform", "text-align"):
                groups.add("typography")
            else:
                if prop == "display" and "none" in (old, value) and not re.search("nav|menu|header|hamburger", label):
                    continue
                groups.add("grid and spacing")
            changes.append(f"{prop}:{value}!important")
        if changes:
            for group in groups:
                counts[group] = counts.get(group, 0) + 1
            selector = f'body[data-page="{slug}"]'
            if tag != "body":
                selector += f' [data-node="{key}"]'
            rules.append(selector + "{" + ";".join(changes) + "}")
    # Restrict measured pixel values to the exact viewport. Never extrapolate to unseen widths.
    css = "@media(width:%dpx){\n%s\n}\n" % (view["width"], "\n".join(rules)) if rules else ""
    return css, {"categories": counts, "unmatched": skipped, "rules": len(rules)}


MEASURE = """keys => {
 const box = e => {const {x,y,width,height}=e.getBoundingClientRect();return {x,y,width,height}};
 const nodes = Object.fromEntries([...document.querySelectorAll('[data-node]')].map(e=>{
   const s=getComputedStyle(e);
   return [e.dataset.node,{tag:e.localName,id:e.id,class:e.getAttribute('class')||'',
     styles:Object.fromEntries(keys.map(k=>[k,s.getPropertyValue(k)]))}];
 }));
 return {nodes, overflow: Math.max(0,document.documentElement.scrollWidth-innerWidth),
   sections:[...document.querySelectorAll('[data-section]')].map(e=>({id:e.dataset.section,...box(e)})),
   broken:[...document.images].filter(i=>!i.naturalWidth).length};
}"""


async def render(browser, files, name, view, folder):
    context = await browser.new_context(viewport={k: view[k] for k in ("width", "height")},
                                        service_workers="block", java_script_enabled=False,
                                        reduced_motion="reduce")
    blocked, errors = [], []

    async def serve(route):
        req = route.request
        path = urlsplit(req.url).path[1:]
        if (req.method == "GET" and req.url == ORIGIN + path and path in files and
                (path in (name, "style.css") or re.fullmatch(ASSET, path, re.I))):

            await route.fulfill(body=files[path], content_type=mimetypes.guess_type(path)[0] or
                                "application/octet-stream", headers={"Content-Security-Policy": CSP})
        else:
            blocked.append(req.resource_type)
            await route.abort()
    try:
        await context.route("**/*", serve)
        page = await context.new_page()
        page.on("pageerror", lambda _: errors.append("script"))
        page.on("console", lambda msg: errors.append("console") if msg.type == "error" else None)
        await page.goto(ORIGIN + name)
        await page.evaluate("document.fonts.ready")
        if await page.evaluate("document.documentElement.scrollWidth*document.documentElement.scrollHeight > 64000000"):
            raise ValueError("Page too large for comparison")
        result = await page.evaluate(MEASURE, list(PATTERNS))
        result.update(blocked=blocked, errors=errors)
        await page.screenshot(path=folder / "preview.png", full_page=True, animations="disabled")
        return result
    finally:
        await context.close()


def metric(expected, actual, output):
    size = tuple(map(max, zip(expected.size, actual.size)))
    def pad(img, color):
        if img.size == size:
            return img
        canvas = Image.new("RGB", size, color)
        canvas.paste(img)
        return canvas
    diff = ImageChops.difference(pad(expected, "black"), pad(actual, "white"))
    diff.save(output)
    return {"expected": expected.size, "actual": actual.size,
            "size_delta": sum(abs(a-b) for a, b in zip(expected.size, actual.size)),
            "mean_channel_delta": sum(ImageStat.Stat(diff).mean) / 3}


def assess(result, refs, view, folder, legacy):
    screenshot = Image.open(folder / "preview.png").convert("RGB")
    if not legacy:
        expected = Image.open(local(refs, view["screenshot"])).convert("RGB")
        expected.save(folder / "reference.png")
        result["page"] = metric(expected, screenshot, folder / "difference.png")
    boxes = {str(b["id"]): b for b in result.pop("sections")}
    refs_list = view.get("sections", []) if not legacy else [
        {"id": k, "screenshot": f"{view['width']}-{i}.png"} for i, k in enumerate(boxes, 1)]
    result["sections"] = []
    for i, item in enumerate(refs_list, 1):
        key = str(item["id"])
        box = boxes.get(key)
        row = {"id": key, "status": "missing"}
        result["sections"].append(row)
        if not box or min(box["width"], box["height"]) < 1:
            continue
        rect = (max(0, int(box["x"])), max(0, int(box["y"])),
                min(screenshot.width, round(box["x"] + box["width"])),
                min(screenshot.height, round(box["y"] + box["height"])))
        if rect[2] <= rect[0] or rect[3] <= rect[1]:
            continue
        actual = screenshot.crop(rect)
        actual.save(folder / f"section-{i}.png")
        row.update(status="unverified", capture=f"section-{i}.png")
        if not item.get("screenshot") or (legacy and not (refs / item["screenshot"]).exists()):
            continue
        expected = Image.open(local(refs, item["screenshot"])).convert("RGB")
        row.update(status="compared", diff=f"diff-{i}.png",
                   **metric(expected, actual, folder / f"diff-{i}.png"))
    write(folder / "metrics.json", result)


def guard(before, after):
    if after["blocked"] or after["errors"] or any(after[k] > before[k] for k in ("overflow", "broken")):
        return "render regression"
    def worse(a, b):
        return any(b[k] > a[k] for k in ("size_delta", "mean_channel_delta"))
    if worse(before["page"], after["page"]):
        return "page regression"
    for a, b in zip(before["sections"], after["sections"], strict=True):
        if a["status"] == "compared" and (b["status"] != "compared" or worse(a, b)):
            return "section regression"
    if after["page"]["mean_channel_delta"] >= before["page"]["mean_channel_delta"]:
        return "no measured improvement"
    return "improved"


def report(output, rows, version):
    write(output / "checks.json", {"version": version, "views": rows})
    cards = []
    for row in rows:
        before = row["before"]["path"]
        after = row.get("candidate", {}).get("path")
        if not after and "page" not in row["before"]:
            continue
        def slider(left, right, caption):
            return f"""<label>{caption}<input aria-label="Reveal left image" type=range value=50>
<div><img loading=lazy src="{right}"><img loading=lazy src="{left}"></div></label>"""
        card = f'<h2>{row["slug"]} · {row["width"]} px · {row["status"]}</h2>'
        card += slider(before + "/reference.png", before + "/preview.png", "Reference / Original")
        if after:
            card += slider(before + "/preview.png", after + "/preview.png", "Original / Candidate")
        cards.append(card + f'<a href="{after or before}/difference.png">View pixel difference</a>')
    (output / "index.html").write_text("""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>Local comparison</title>
<style>body{font:16px system-ui;color:#20322e;background:#f6f7f4;max-width:1050px;margin:auto;padding:2rem}
label{display:block;margin:1rem 0}input{width:50%;vertical-align:middle;accent-color:#087561}
div{display:grid;position:relative;overflow:auto;max-height:74vh;background:#ddd}
img{grid-area:1/1;width:100%}img+img{clip-path:inset(0 calc(100% - var(--split,50%)) 0 0)}
div:after{content:'';grid-area:1/1;background:#087561;width:2px;margin-left:var(--split,50%);z-index:1}
</style><h1>Local comparison</h1><a href="checks.json">Measurements and decisions</a>
<script>document.addEventListener('input',e=>e.target.parentNode.style.setProperty('--split',e.target.value+'%'))</script>
""" + "".join(cards), encoding="utf-8")


async def compare(root, refs, output, repair, concurrency):
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in (root, refs)):
        raise ValueError("Use a separate comparison directory")
    output.mkdir(parents=True, exist_ok=True)
    cache = output / "cache"
    cache.mkdir(exist_ok=True)
    for directory in (cache, output / "versions"):
        if directory.is_symlink() or directory.resolve() != directory:
            raise ValueError("Unsafe output directory")
    files, jobs, legacy = inputs(root, refs)
    if repair and legacy:
        raise ValueError("Repairs require a v3 capture")
    lock = asyncio.Semaphore(concurrency)
    common = sha256(Path(__file__).read_bytes())
    for name, data in files.items():
        if name.startswith("assets/"):
            common.update(name.encode() + sha256(data).digest())
    accepted = {}

    async def check(slug, view):
        async with lock:
            name = slug + ".html"
            key = common.copy()
            key.update(json.dumps([slug, view], sort_keys=True).encode())
            key.update(sha256(files[name]).digest())
            if legacy:
                references = sorted(refs.glob(f"{view['width']}-*.png"))
                paths = [p.name for p in references]
            else:
                paths = [view["screenshot"], view["dom"]] + [s["screenshot"] for s in view["sections"] if s.get("screenshot")]
            for path in paths:
                key.update(path.encode() + sha256(local(refs, path).read_bytes()).digest())

            async def measure(bundle):
                digest = key.copy()
                digest.update(bundle["style.css"])
                dest = cache / digest.hexdigest()
                hit = dest.exists()
                if not hit:
                    with TemporaryDirectory(dir=cache) as temp:
                        folder = Path(temp)
                        result = await render(browser, bundle, name, view, folder)
                        await asyncio.to_thread(assess, result, refs, view, folder, legacy)
                        folder.rename(dest)
                result = read(cache, dest.name + "/metrics.json")
                result.update(path="cache/" + dest.name, cached=hit)
                return result, result.pop("nodes")

            before, nodes = await measure(files)
            row = dict(slug=slug, width=view["width"], height=view["height"], before=before,
                       status="compared")
            if repair:
                wide = max((v for s, v in jobs if s == slug), key=lambda v: v["width"])
                desktop = {str(n["id"]): n for n in read(refs, wide["dom"])["nodes"]}
                css, row["repairs"] = repairs(slug, view, read(refs, view["dom"])["nodes"], nodes, desktop)
                if css:
                    after, _ = await measure({**files, "style.css": files["style.css"] + b"\n" + css.encode()})
                    row.update(candidate=after, status=guard(before, after))
                    if row["status"] == "improved":
                        accepted[slug, view["width"]] = css
                else:
                    row["status"] = "no eligible changes"
            return row

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            common.update(browser.version.encode())
            rows = await asyncio.gather(*(check(*job) for job in jobs))
        finally:
            await browser.close()

    version = None
    if accepted:
        # Selectors use the page identifier and exact width, so accepted rules are disjoint.
        files["style.css"] += b"\n" + "".join(accepted[k] for k in sorted(accepted)).encode()
        version = "versions/" + uuid4().hex
        with TemporaryDirectory(dir=output) as temp:
            folder = Path(temp)
            (folder / "assets").mkdir()
            for name, data in files.items():
                (folder / name).write_bytes(data)
            (output / "versions").mkdir(exist_ok=True)
            folder.rename(output / version)
    with TemporaryDirectory(dir=output) as temp:
        report(Path(temp), rows, version)
        for name in ("checks.json", "index.html"):
            (Path(temp) / name).replace(output / name)
    print(json.dumps({"views": len(rows), "improved": len(accepted), "version": version,
                      "cache_hits": sum(row["before"]["cached"] for row in rows)}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("preview", "references", "output"):
        cli.add_argument(arg, type=Path)
    cli.add_argument("--repair", action="store_true")
    cli.add_argument("--jobs", type=int, choices=range(1, 9), default=3)
    args = cli.parse_args()
    asyncio.run(compare(args.preview.resolve(strict=True), args.references.resolve(strict=True),
                        args.output.resolve(), args.repair, args.jobs))
