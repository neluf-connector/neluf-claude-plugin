"""Compare approved local preview sections to matching PNG crops, without remote requests."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright
from rebuild import local_file, SIGNATURES

ORIGIN = "https://preview.invalid"
WIDTHS = (390, 768, 1440)


def compare(root, references, output, browser):
    results = []
    for width in WIDTHS:
        context = browser.new_context(viewport={"width": width, "height": 900},
                                      service_workers="block", reduced_motion="reduce")
        blocked, errors = [], []

        def serve(route):
            req = route.request
            url = urlsplit(req.url)
            try:
                if req.method != "GET" or not req.url.startswith(ORIGIN + "/"):
                    raise ValueError
                path = local_file(root, url.path[1:])
                if path.name not in ("index.html", "style.css", "preview.js") and not (
                        path.parent == root / "assets" and path.suffix.lower() in (*SIGNATURES, ".woff2")):
                    raise ValueError
                route.fulfill(path=path)
            except (ValueError, RuntimeError, OSError):
                blocked.append(req.resource_type)
                route.abort()

        context.route("**/*", serve)
        context.route_web_socket("**/*", lambda ws: ws.close())
        page = context.new_page()
        page.on("pageerror", lambda _: errors.append("script"))
        page.on("console", lambda msg: errors.append("console") if msg.type == "error" else None)
        page.goto(ORIGIN + "/index.html")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=output / f"{width}.png", full_page=True, animations="disabled")
        report = {"width": width, "blocked": blocked, "errors": errors, "sections": [],
                  "overflow": page.evaluate("document.documentElement.scrollWidth > innerWidth")}
        for i, node in enumerate(page.locator("[data-section]").all(), 1):
            item = {"id": node.get_attribute("data-section"), "status": "unverified"}
            report["sections"].append(item)
            if not node.is_visible():
                item["status"] = "hidden"
                continue
            filename = f"{width}-{i}.png"
            item["capture"] = filename
            node.screenshot(path=output / filename, animations="disabled")
            reference = references / filename
            if not reference.is_file():
                continue
            expected = Image.open(reference).convert("RGB")
            actual = Image.open(output / filename).convert("RGB")
            item.update(expected=expected.size, actual=actual.size)
            if expected.size != actual.size:
                item["status"] = "dimensions differ"
                continue
            diff = ImageChops.difference(expected, actual)
            diff.save(output / ("diff-" + filename))
            item.update(status="compared", mean_channel_delta=sum(ImageStat.Stat(diff).mean) / 3)
        context.close()
        results.append(report)
    (output / "checks.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("preview", "references", "output"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    args.output.mkdir()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        try:
            compare(args.preview.resolve(strict=True), args.references, args.output, chromium)
        finally:
            chromium.close()
