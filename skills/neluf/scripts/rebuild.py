"""Build an offline editable preview from reviewed HTML or a capture directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from migration import approve, pack, save, digest, encode, safe_path, local_file, MAX_BYTES
from render import Offline, SECTIONS, asset, fonts, render, section_css, URL

VERSION = "local-preview-v3"
DEFAULT = """*{box-sizing:border-box}
body{max-width:80rem;margin:auto;padding:clamp(1rem,4vw,4rem);font:1rem/1.5 system-ui;overflow-wrap:anywhere}
img{display:block;max-width:100%;height:auto}
nav{display:flex;flex-wrap:wrap;gap:1rem}
h1{font-size:clamp(2rem,5vw,4rem)}
@media(max-width:40rem){nav{flex-direction:column}}
"""


def source_data(source):
    if source.is_dir():
        return source, json.loads(local_file(source, "manifest.json").read_bytes())
    if source.name == "manifest.json":
        return source.parent, json.loads(source.read_bytes())
    if source.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("Supply a smaller sanitised HTML file")
    parser = Offline()
    parser.feed(source.read_text(encoding="utf-8-sig"))
    parser.close()
    refs = {n["attrs"].get("src") for n in parser.nodes if n["tag"] == "img"}
    sections = [{"id": n["id"]} for n in parser.nodes if n["tag"] in SECTIONS]
    view = dict(width=0, height=0, sections=sections, dom={"nodes": parser.nodes})
    return source.parent, dict(pages=[dict(slug="index", url="/", views=[view])],
                               assets={ref: ref for ref in refs if ref})


def page_kind(page):
    if page.get("type") in ("home", "product", "collection", "cart", "content"):
        return page["type"]
    path = urlsplit(page["url"]).path.strip("/").lower()
    if not path or path in ("index.html", "index"):
        return "home"
    for kind in ("product", "collection", "cart"):
        if re.search(r"(^|/)" + kind + r"s?([./_-]|$)", path):
            return kind
    return "content"


def component(html, components):
    # Store literal fragments and ordered replacement values separately. Interleaving
    # the two recreates the exact section without executing a template language.
    chunks = re.split(r'(?<==")[^"<>]*(?=")|(?<=>)[^<>]+(?=<)', html)
    values = re.findall(r'(?<==")[^"<>]*(?=")|(?<=>)[^<>]+(?=<)', html)
    key = digest(encode(chunks))
    components.setdefault(key, chunks)
    return {"component": key, "values": values}


def cached_section(cache, chunk, views, mapping, slug):
    key = digest(encode(["css3.1", chunk, slug, mapping, [
        [width, [[nodes.get(idx), nodes.get(nodes.get(idx, {}).get("parent"), {}).get("styles")]
                 for idx in chunk]] for width, nodes in views]]))
    path = safe_path(cache, "sections/" + key + ".json")
    if path.exists():
        try:
            record = json.loads(path.read_bytes())
            if digest(encode(record["rules"])) == record["checksum"]:
                return record["rules"]
        except (ValueError, KeyError, TypeError):
            pass
    rules = section_css(chunk, views, mapping, slug)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(encode(dict(rules=rules, checksum=digest(encode(rules)))))
    return rules


def extract(source, target, resume=False, workers=4):
    root, manifest = source_data(source.resolve(strict=True))
    if target.is_symlink():
        raise ValueError("Cannot use a linked destination")
    if resume:
        local_file(target, ".rebuild/state.json")
    else:
        target.mkdir()
    safe_path(target, "assets").mkdir(exist_ok=True)
    cache = safe_path(target, ".rebuild/cache")
    cache.mkdir(parents=True, exist_ok=True)
    safe_path(cache, "sections").mkdir(exist_ok=True)  # establish the checked directory before workers resolve paths
    links, ids = {}, set()
    for i, page in enumerate(manifest["pages"]):
        slug = page["slug"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug) or slug.lower() in ids or i and slug.lower() == "index":
            raise ValueError("Invalid or duplicate page slug")
        ids.add(slug.lower())
        links[page["url"]] = slug + ".html" if i else "index.html"
    if len(links) != len(ids) or not ids:
        raise ValueError("Expected unique pages")
    files, mapping, inventory = {}, {}, []
    # Serialize image decodes to bound peak memory for 40 MP inputs.
    for ref, name in sorted(manifest.get("assets", {}).items()):
        info, data = asset(root, cache, (ref, name))
        inventory.append(info)
        if data is not None:
            mapping[ref] = info["file"]
            files[info["file"]] = data
    pages, components, templates, sheet, faces, bindings = [], {}, {}, [], set(), []
    tokens = {prop: Counter() for prop in ("font-family", "font-size", "color", "background-color")}
    with ThreadPoolExecutor(max_workers=max(1, min(16, workers))) as pool:
        for page in manifest["pages"]:
            slug, kind = page["slug"], page_kind(page)
            views, devices, hashes, refs, section_set = [], [], [], set(), set()
            for view in sorted(page["views"], key=lambda v: v["width"]):
                src = view["dom"]
                raw = local_file(root, src).read_bytes() if isinstance(src, str) else encode(src)
                dom = json.loads(raw)
                hashes.append(digest(raw))
                nodes = {n["id"]: n for n in dom["nodes"]}
                if len(nodes) != len(dom["nodes"]) or type(view["width"]) is not int:
                    raise ValueError("Invalid capture")
                views.append((view["width"], nodes))
                devices.append({"width": view["width"], "height": view["height"]})
                section_set.update(s["id"] for s in view["sections"])
                faces.update(fonts(dom, mapping))
                for n in nodes.values():
                    props = n.get("styles", {})
                    refs.update(URL.findall(props.get("background-image", "")))
                    if n["tag"] == "img" and n["attrs"].get("src"):
                        refs.add(n["attrs"]["src"])
                    for prop in tokens:
                        if props.get(prop) and re.fullmatch(r"""[\w .%,'"#()/-]+""", props[prop]):
                            tokens[prop][props[prop]] += 1
            sections = [idx for idx in nodes if idx in section_set]
            output, groups, parts, diagnostics = render(nodes, sections, slug, mapping, links)
            tree = lambda v: [(n["id"], n["tag"], n.get("parent")) for n in v.values()]
            if any(tree(v) != tree(nodes) for _, v in views[:-1]):
                diagnostics.append({"review": "DOM differs across widths; largest layout used"})
            for ref in sorted(refs - mapping.keys()):
                diagnostics.append({"missingAssetId": digest(ref.encode())})
            patterns = [component(parts[k], components) for k in sections if k in parts]
            template = digest(encode([kind, [p["component"] for p in patterns]]))
            templates[template] = dict(type=kind, components=[p["component"] for p in patterns])
            file = links[page["url"]]
            files[file] = output
            sections = [str(k) for k in sections if k in parts]
            entry = dict(id=slug, type=kind, file=file, sections=sections, template=template,
                         sourceId=digest(page["url"].encode()), sourceSha256=digest(encode(hashes)),
                         generatedSha256=digest(output), devices=devices if devices[0]["width"] else [],
                         diagnostics=diagnostics, instances=patterns)
            pages.append(entry)
            bindings.append(dict(page=slug, type=kind, status="unbound",
                                 review={"product":"product and variants", "collection":"catalogue and filters",
                                         "cart":"synthetic cart and checkout"}.get(kind, "navigation and content")))
            if not views[0][0]:
                sheet.append(DEFAULT)
                continue
            futures = [pool.submit(cached_section, cache, chunk, views, mapping, slug) for chunk in groups.values()]
            chunks = [future.result() for future in futures]
            for i, (width, _) in enumerate(views):
                rules = "\n".join(chunk[i] for chunk in chunks if chunk[i])
                if rules:
                    minimum = (width + views[i - 1][0]) // 2
                    sheet.append(f"@media(min-width:{minimum}px){{\n{rules}\n}}" if i else rules)
    files["style.css"] = ("\n".join(sorted(faces) + sheet) + "\n").encode()
    files["components.json"] = encode(dict(components=components, templates=templates))
    gaps = ["Unverified interactions and data bindings", "Breakpoints inferred from measured widths",
            "Review omitted controls, alternative image sources, icons and dynamic states"]
    design = dict(format=VERSION, pages=pages, assets=inventory, bindings=bindings, checks=[],
                  sections=pages[0]["sections"], limitations=gaps,
                  tokens={key: dict(counter.most_common(20)) for key, counter in tokens.items()})
    files["design.json"] = encode(design)
    migration = dict(format="local-migration-v3", pages=[{k:v for k,v in p.items() if k != "instances"}
                                                        for p in pages], assets=inventory,
                     bindings=bindings, limitations=gaps, rights="confirmed", templates=templates,
                     limits=dict(bytes=MAX_BYTES, pixels=40000000),
                     generated={name:digest(data) for name,data in files.items()})
    save(target, files, migration, resume)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=["extract", "approve", "pack"])
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--rights-confirmed", required=True, action="store_true")
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--approval", type=Path)
    args = cli.parse_args()
    if args.operation == "extract":
        extract(args.source, args.destination, args.resume, args.workers)
    elif args.operation == "approve":
        approve(args.source, args.destination)
    elif args.approval:
        pack(args.source, args.destination, args.approval)
    else:
        cli.error("pack requires --approval PATH")
