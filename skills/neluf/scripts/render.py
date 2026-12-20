"""Convert a measured DOM into inert markup and local responsive CSS."""
import re
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from migration import digest, local_file, safe_path, MAX_BYTES, IMAGES

TAGS = set("""body header nav main section article aside footer div span p h1 h2 h3 h4 h5 h6
ul ol li dl dt dd strong em b i small figure figcaption blockquote details summary
table tr th td thead tbody a button label br hr img picture time mark sub sup s del ins
address pre code form fieldset legend""".split())
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
DROP = set("script style noscript template iframe svg object textarea head video audio select".split())
SECTIONS = set("header nav section article aside footer".split())
CSS = """display position top right bottom left z-index box-sizing width height min-width
min-height max-width max-height margin padding border border-radius border-top border-bottom
border-left border-right border-collapse border-spacing background-color background-image
background-position background-size background-repeat background-clip color opacity visibility
overflow-x overflow-y text-align text-transform text-decoration text-indent text-shadow
font-family font-style font-weight font-size font-stretch line-height letter-spacing word-spacing
white-space word-break overflow-wrap vertical-align object-fit object-position flex-direction
flex-wrap flex-grow flex-shrink flex-basis order align-items align-self align-content justify-items
justify-content justify-self row-gap column-gap grid-template-columns grid-template-rows
grid-column-start grid-column-end grid-row-start grid-row-end grid-auto-flow grid-auto-columns
grid-auto-rows box-shadow transform transform-origin filter list-style-type float clear direction
aspect-ratio""".split()
URL = re.compile(r"""url\(\s*['"]?([^'")]+?)['"]?\s*\)""", re.I)
VALUE = re.compile(r"""[\w\s.,%()#+"'/\-]*""")
CSP = "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'"


class Offline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes, self.stack = [], []
        self.handle_starttag("body", [])

    def handle_starttag(self, tag, attrs):
        if tag in ("html", "body") and self.nodes:
            return
        idx = len(self.nodes)
        if self.stack:
            self.nodes[self.stack[-1]]["children"].append(idx)
        self.nodes.append(dict(id=idx, tag=tag, attrs=dict(attrs), children=[],
                               parent=self.stack[-1] if self.stack else None))
        if tag not in VOID:
            self.stack.append(idx)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.nodes[self.stack[i]]["tag"] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.nodes[self.stack[-1]]["children"].append(data)


def image(data, ext):
    from PIL import Image, ImageOps
    try:
        original = Image.open(BytesIO(data))
    except Image.DecompressionBombError as exc:
        raise ValueError("Oversized image") from exc
    with original as im:
        if im.format != {".jpg": "JPEG", ".jpeg": "JPEG"}.get(ext, ext[1:].upper()):
            raise ValueError("Unsupported image")
        if im.width * im.height > 40_000_000 or getattr(im, "is_animated", False):
            raise ValueError("Image dimensions or animation")
        clean = ImageOps.exif_transpose(im)
        clean.info.clear()
        output = BytesIO()
        clean.save(output, format=im.format, quality=95, lossless=True)
        return output.getvalue()


def asset(root, cache, item):
    url, name = item
    info = {"sourceId": digest(url.encode()), "status": "missing"}
    try:
        path = local_file(root, name)
        ext = path.suffix.lower()
        if ext not in IMAGES | {".woff2"} or path.stat().st_size > MAX_BYTES:
            raise ValueError()
        data = path.read_bytes()
        key = info["sourceSha256"] = digest(data)
        cached = safe_path(cache, "assets/" + key + ext)
        check = safe_path(cache, "assets/" + key + ext + ".sha256")
        if cached.exists() and check.exists() and digest(cached.read_bytes()) == check.read_text():
            data = cached.read_bytes()
        else:
            if ext == ".woff2":
                if not data.startswith(b"wOF2") or len(data) < 48:
                    raise ValueError()
            else:
                data = image(data, ext)
            if len(data) > MAX_BYTES:
                raise ValueError()
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
            check.write_text(digest(data))
        info.update(file="assets/" + digest(data) + (".jpg" if ext == ".jpeg" else ext), sha256=digest(data),
                    status="local", rights="confirmed", bytes=len(data))
        return info, data
    except (OSError, ValueError, RuntimeError, SyntaxError):
        return info, None


def value(raw, assets):
    if not isinstance(raw, str) or not raw:
        return ""
    def substitute(match):
        ref = assets.get(match[1])
        return 'url("' + ref + '")' if ref else "none"
    text = URL.sub(substitute, raw)
    if not VALUE.fullmatch(text) or re.search(r"(?:image-set|expression|attr|paint|var)\s*\(", text, re.I):
        return ""
    if "url" in re.sub(r'url\("assets/[a-f0-9]+\.\w+"\)', "", text).lower():
        return ""
    return text


def fonts(dom, assets):
    for face in dom.get("fonts", []):
        family = re.search(r"font-family:\s*([^;}]+)", face)
        if not family:
            continue
        props = ["font-family:" + value(family[1], assets)]
        for prop in ("font-weight", "font-style", "unicode-range"):
            part = re.search(prop + r":\s*([^;}]+)", face)
            if part:
                props.append(prop + ":" + value(part[1], assets))
        for url in URL.findall(face):
            file = assets.get(url, "")
            if file.endswith(".woff2"):
                yield "@font-face{" + ";".join(props) + ';src:url("' + file + '")}'
                break


def pixels(length):
    return float(length[:-2]) if re.fullmatch(r"-?[0-9]+(?:[.][0-9]+)?px", length or "") else 0


def tracks(styles):
    columns = styles.get("grid-template-columns", "").split()
    if not columns or not all(pixels(c) > 0 for c in columns):
        return []
    widths = [pixels(c) for c in columns]
    total = sum(widths) + (len(widths) - 1) * pixels(styles.get("column-gap"))
    available = pixels(styles.get("width"))
    if styles.get("box-sizing") == "border-box":
        available -= sum(pixels(styles.get(k)) for k in
                         ("padding-left", "padding-right", "border-left-width", "border-right-width"))
    return widths if abs(available - total) < 1 else []


def style(node, parent, assets):
    props = node.get("styles", {})
    output = {}
    for key in CSS:
        raw = value(props.get(key), assets)
        if not raw:
            continue
        if key == "grid-template-columns" and tracks(props):
            raw = " ".join(f"minmax(0,{w}fr)" for w in tracks(props))
        if key == "width" and raw.endswith("px") and node["tag"] != "img":
            box = (node.get("box") or {}).get("width")
            p = parent.get("styles", {})
            candidates = tracks(p) or [pixels(p.get("width"))]
            if (node["tag"] == "body" or box and props.get("position") not in ("absolute", "fixed")
                    and any(abs(box - w) < 1 for w in candidates)):
                raw = "auto"
        if key == "height" and node["tag"] not in ("img", "button") and props.get("position") != "absolute":
            if node.get("children") and props.get("background-image", "none") == "none":
                continue
        output[key] = raw
    return output


def section_css(chunk, views, assets, slug):
    rules = []
    previous = {}
    for width, nodes in views:
        groups = {}
        for idx in chunk:
            if idx not in nodes or nodes[idx]["tag"] != views[-1][1][idx]["tag"]:
                continue
            node = nodes[idx]
            parent = nodes.get(node.get("parent"), {})
            props = style(node, parent, assets)
            if node["tag"] == "img":
                source = assets.get(node["attrs"].get("src"))
                if source and source != assets.get(views[-1][1][idx]["attrs"].get("src")):
                    props["content"] = f'url("{source}")'
            old = previous.get(idx, {})
            diff = {k: v for k, v in props.items() if old.get(k) != v}
            diff.update({k: "revert" for k in old if k not in props})
            previous[idx] = props
            if diff:
                selector = f'body[data-page="{slug}"]' + ("" if node["tag"] == "body" else f' [data-node="{idx}"]')
                groups.setdefault(";".join(k + ":" + v for k, v in diff.items()), []).append(selector)
        rules.append("\n".join(",".join(v) + "{" + k + "}" for k, v in groups.items()))
    return rules


def render(nodes, sections, slug, assets, links):
    groups, parts, diagnostics = {}, {}, []
    root = next(n["id"] for n in nodes.values() if n["tag"] == "body")
    visited = set()

    def walk(idx, owner):
        if isinstance(idx, str):
            return escape(idx, quote=False)
        if idx in visited or idx not in nodes or type(idx) is not int:
            raise ValueError("Invalid DOM tree")
        visited.add(idx)
        n = nodes[idx]
        tag = n["tag"]
        if tag in DROP or tag in VOID - {"img", "br", "hr"}:
            if tag in ("input", "svg", "video", "select"):
                diagnostics.append({"node": idx, "omitted": tag})
            return ""
        attrs = n.get("attrs", {})
        tag = tag if tag in TAGS else "div"
        if tag == "form":
            tag = "div"
            diagnostics.append({"node": idx, "omitted": "submission"})
        extra = f' data-node="{idx}"'
        if idx == root:
            extra += f' data-page="{slug}"'
        if idx in sections:
            owner = idx
            extra += f' data-section="{idx}"'
        groups.setdefault(owner, []).append(idx)
        if tag == "button":
            extra += " disabled"
        if tag == "details" and "open" in attrs:
            extra += " open"
        if tag == "a" and attrs.get("href") in links:
            extra += ' href="' + links[attrs["href"]] + '"'
        if tag == "img":
            file = assets.get(attrs.get("src"))
            alt = escape(attrs.get("alt") or "")
            if file and not file.endswith(".woff2"):
                extra += f' src="{file}" alt="{alt}"'
            else:
                diagnostics.append({"node": idx, "omitted": "image"})
                return f'<span{extra} data-missing="{idx}">[Image {idx}] {alt}</span>'
        html = f"<{tag}{extra}>"
        if tag not in VOID:
            html += "".join(walk(c, owner) for c in n.get("children", [n.get("text", "")]))
            html += f"</{tag}>"
        if idx in sections:
            parts[idx] = html
        return html

    body = walk(root, None)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Private design preview</title><link rel="stylesheet" href="style.css">
{body}</html>"""
    return html.encode(), groups, parts, diagnostics
