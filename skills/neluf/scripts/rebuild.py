"""Produce an inert, editable local first pass. Python 3.10+. No network."""
import argparse
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED


TAGS = set("""header nav main section article aside footer div span p h1 h2 h3 h4 h5 h6
ul ol li dl dt dd strong em b i small figure figcaption blockquote details summary
table tr th td thead tbody a button label""".split())
DROP = set("script style noscript template iframe svg object form textarea head video audio".split())
SECTIONS = set("header nav section article aside footer".split())
SIGNATURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff",
              ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}


def local_file(root, name):
    parsed = urlsplit(name)
    if parsed.scheme or parsed.netloc or parsed.query:
        raise ValueError
    relative = Path(unquote(parsed.path))
    if relative.anchor or ".." in relative.parts or ":" in str(relative):
        raise ValueError
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise ValueError
    path = current.resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError
    return path


class Extract(HTMLParser):
    def __init__(self, root, target):
        super().__init__()
        self.root, self.target = root, target
        self.nodes, self.skip, self.sections, self.assets, self.stack = [], [], [], [], []

    def image(self, attrs):
        entry = {"slot": len(self.assets) + 1, "status": "missing"}
        self.assets.append(entry)
        alt = escape(attrs.get("alt") or "")
        try:
            source = local_file(self.root, attrs.get("src") or "")
            ext = source.suffix.lower()
            if ext not in SIGNATURES or source.stat().st_size > 8 * 1024 * 1024:
                raise ValueError
            data = source.read_bytes()
            if not data.startswith(SIGNATURES[ext]) or (ext == ".webp" and data[8:12] != b"WEBP"):
                raise ValueError
            digest = sha256(data).hexdigest()
            file = f"assets/{digest}{ext}"
            (self.target / file).write_bytes(data)
            entry.update(status="local", file=file, sha256=digest)
            return f'<img src="{file}" alt="{alt}">'
        except (ValueError, OSError, RuntimeError):
            return f'<span data-missing="{entry["slot"]}">[Image {entry["slot"]}] {alt}</span>'

    def handle_starttag(self, tag, attrs):
        if tag in DROP:
            self.skip.append(tag)
        if self.skip:
            return
        if tag == "img":
            self.nodes.append(self.image(dict(attrs)))
        elif tag in ("br", "hr"):
            self.nodes.append(f"<{tag}>")
        elif tag in TAGS:
            extra = ""
            if tag in SECTIONS:
                key = f"{tag}-{len(self.sections) + 1}"
                self.sections.append(key)
                extra = f' data-section="{key}"'
            if tag in ("button", "a"):
                extra = " disabled" if tag == "button" else ""
            self.stack.append(tag)
            self.nodes.append(f"<{tag}{extra}>")

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
        elif tag in self.stack:
            while self.stack:
                last = self.stack.pop()
                self.nodes.append(f"</{last}>")
                if tag == last:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.nodes.append(escape(data))


def extract(source, target):
    source = source.resolve(strict=True)
    if source.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("Supply a smaller sanitised HTML file")
    target.mkdir()
    (target / "assets").mkdir()
    parser = Extract(source.parent, target)
    parser.feed(source.read_text(encoding="utf-8-sig"))
    parser.close()
    if parser.stack:
        parser.handle_endtag(parser.stack[0])
    (target / "design.json").write_text(json.dumps({
        "format": "local-preview-v1", "sections": parser.sections, "assets": parser.assets,
        "bindings": [], "checks": [], "limitations": ["Unreviewed structure only"]
    }, indent=2), encoding="utf-8")
    (target / "index.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Private design preview</title><link rel="stylesheet" href="style.css">
<body>""" + "".join(parser.nodes) + "</body></html>", encoding="utf-8")
    (target / "style.css").write_text("""
*{box-sizing:border-box}
body{max-width:80rem;margin:auto;padding:clamp(1rem,4vw,4rem);font:1rem/1.5 system-ui;overflow-wrap:anywhere}
img{display:block;max-width:100%;height:auto}
nav{display:flex;flex-wrap:wrap;gap:1rem}
h1{font-size:clamp(2rem,5vw,4rem)}
@media(max-width:40rem){nav{flex-direction:column}}
""", encoding="utf-8")


def pack(root, archive):
    root = root.resolve(strict=True)
    files = ["index.html", "style.css", "design.json"]
    if (root / "preview.js").exists():
        files.append("preview.js")
    for asset in sorted((root / "assets").iterdir()):
        if asset.suffix.lower() in (*SIGNATURES, ".woff2") and not asset.name.startswith("."):
            files.append("assets/" + asset.name)
    approved = [(name, local_file(root, name)) for name in files]
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as output:
        for name, path in approved:
            output.write(path, name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=["extract", "pack"])
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--rights-confirmed", required=True, action="store_true")
    args = cli.parse_args()
    (extract if args.operation == "extract" else pack)(args.source, args.destination)
