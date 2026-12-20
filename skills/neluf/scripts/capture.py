"""Static, explicitly authorised captures. Python 3.10+, Playwright, Pillow."""
import argparse
import asyncio
from hashlib import sha256
from http.client import HTTPSConnection
import ipaddress
from io import BytesIO
import json
from pathlib import Path
import re
import socket
import ssl
from urllib.parse import quote, unquote, urlsplit

from PIL import Image
from playwright.async_api import async_playwright

LOCAL = "local.invalid"
SIZES = [(390, 844), (768, 1024), (1440, 900)]
TYPES = {"document": {"html": "text/html", "htm": "text/html"},
         "stylesheet": {"css": "text/css"},
         "image": {"png":"image/png", "jpg":"image/jpeg", "jpeg":"image/jpeg",
                   "webp":"image/webp", "avif":"image/avif"},
         "font": {e: "font/" + e for e in ("woff", "woff2", "ttf", "otf")}}
CSP = ("default-src 'none'; script-src 'none'; style-src 'unsafe-inline' https:; "
       "img-src https:; font-src https:; form-action 'none'; base-uri 'none'; "
       "sandbox allow-same-origin")


def validate(url, hosts):
    if re.search(r"[\\\x00-\x20\x7f]", url):
        raise ValueError("unsafe URL")
    u = urlsplit(url)
    if (u.scheme != "https" or u.netloc.lower() != u.hostname or u.hostname not in hosts
            or not re.fullmatch(r"[a-z0-9.-]+", u.hostname) or u.fragment
            or any(not re.fullmatch(r"(?:v|ver|version|width|height|w|h|format|quality)=[\w.-]+", p)
                   for p in u.query.split("&") if p)):
        raise ValueError("requires authorised HTTPS host without credentials or private parameters")
    return u


def public_ip(host):
    addresses = [ipaddress.ip_address(a[4][0]) for a in
                 socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    if not addresses or any(not a.is_global or a.is_multicast or a.is_reserved
                            or (a.version == 6 and (a.ipv4_mapped or a.sixtofour or a.teredo))
                            for a in addresses):
        raise ValueError("non-public address")
    return str(min(addresses, key=lambda a: a.version))


def fetch(url, kind, hosts, root):
    u = validate(url, hosts)
    types = TYPES[kind]
    limit = (25 if kind == 'image' else 10) * 1024 * 1024
    if root:
        name = unquote(u.path[1:])
        if (u.hostname != LOCAL or re.search(r"[:\\\x00]", name)
                or any(p.startswith(".") or not p or p.endswith((" ", "."))
                       for p in name.split("/"))):
            raise ValueError("invalid local path")
        path = (root / name).resolve(strict=True)
        ext = path.suffix[1:].lower()
        if not path.is_relative_to(root) or ext not in types or not path.is_file():
            raise ValueError("invalid local resource")
        with path.open("rb") as f:
            data = f.read(limit + 1)
    else:
        ip = public_ip(u.hostname)
        conn = HTTPSConnection(u.hostname, timeout=12, context=ssl.create_default_context())
        # Preserve TLS verification and SNI while pinning the TCP destination.
        conn._create_connection = lambda *_: socket.create_connection((ip, 443), timeout=12)
        try:
            conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""))
            response = conn.getresponse()
            if response.status != 200 or response.getheader("Location"):
                raise ValueError("redirect or unsuccessful request")
            mime = response.headers.get_content_type()
            if mime not in types.values():
                raise ValueError("content type mismatch")
            ext = next(k for k, v in types.items() if v == mime)
            data = response.read(limit + 1)
        finally:
            conn.close()
    if len(data) > limit:
        raise ValueError("resource too large")
    if kind == "image":
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "AVIF", "WEBP"]) as image:
            if image.width * image.height > 40_000_000 or image.get_format_mimetype() != types[ext]:
                raise ValueError("image dimension limit or MIME mismatch")
            image.verify()
        if ext == "jpeg":
            ext = "jpg"
    return data, types[ext], ext


MEASURE = r"""() => {
  const all = [...document.querySelectorAll('*')];
  const ids = new Map(all.map((el,i)=>[el,i]));
  const box = e => {
    const {x,y,width,height}=e.getBoundingClientRect();
    return {x,y,width,height};
  };
  const sections=[];
  const {scrollHeight,scrollWidth}=document.documentElement;
  function visit(el) {
    const b=box(el);
    if (el.matches('header,nav,section,article,aside,footer') && b.width >= 1 && b.height >= 1
        && b.x+b.width >= 1 && b.y+b.height >= 1 && b.x<scrollWidth && b.y<scrollHeight) {
      sections.push({id:ids.get(el),nodeId:ids.get(el),index:sections.length+1,...b});
    } else for (const child of el.children) visit(child);
  }
  visit(document.body);
  if (!sections.length) {
    const id=ids.get(document.body);
    sections.push({id,nodeId:id,index:1,x:0,y:0,width:scrollWidth,height:scrollHeight});
  }
  const nodes=all.map((el,id)=>{
    const s=getComputedStyle(el);
    const styles=Object.fromEntries([...s,'margin','padding','border','background','border-radius','gap']
      .filter(k=>!k.startsWith('--')).map(k=>[k,s.getPropertyValue(k)]));
    const attrs=Object.fromEntries([...el.attributes].filter(a=>
      !/^on|^nonce$|^value$|^srcdoc$|^action$|^formaction$|^data-/i.test(a.name))
      .map(a=>[a.name,a.value]));
    if (el.currentSrc || el.src) attrs.src=el.currentSrc || el.src;
    if (typeof el.href==='string' && el.href) attrs.href=el.href;
    const children=el.matches('script,textarea,template')?[]:[...el.childNodes]
      .map(c=>c.nodeType===3?c.data:ids.get(c)).filter(c=>c!==undefined);
    return {id,parent:ids.get(el.parentElement)??null,tag:el.localName,attrs,styles,
      box:box(el),children,text:children.filter(c=>typeof c==='string').join('')};
  });
  const fonts=new Set(), css=new Set();
  function read(sheet) {
    if (!sheet) return;
    for (const r of sheet.cssRules) {
      if (r.styleSheet) { read(r.styleSheet); continue; }
      const value=r.cssText.replace(/url\("([^"]+)"\)/g,(m,path)=>{
        try { return 'url("'+new URL(path,sheet.href||document.baseURI).href+'")'; }
        catch { return m; }
      });
      if (r.type===CSSRule.FONT_FACE_RULE) fonts.add(value);
      css.add(value);
    }
  }
  for (const sheet of document.styleSheets) { try { read(sheet); } catch {} }
  const clone=document.documentElement.cloneNode(true);
  [clone,...clone.querySelectorAll('*')].forEach((el,i)=>{
    for(const a of [...el.attributes]) el.removeAttribute(a.name);
    for(const [k,v] of Object.entries(nodes[i].attrs)) {
      try { el.setAttribute(k,v); } catch {}
    }
    el.dataset.node=i;
    if(sections.some(s=>s.id===i)) el.dataset.section=i;
  });
  clone.querySelectorAll('script,iframe,object,embed,meta,textarea,template').forEach(e=>e.remove());
  return {title:document.title,nodes,sections,stylesheets:[...css],fonts:[...fonts],html:clone.outerHTML};
}"""


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")
    temp.replace(path)


async def capture(args):
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    remote = "://" in args.sources[0]
    root = None if remote else Path(args.sources[0]).resolve(strict=True).parent
    hosts = set(args.allow_host) if remote else {LOCAL}
    urls = []
    for source in args.sources:
        if remote:
            u = validate(source, hosts)
            if u.query:
                raise ValueError("page query strings are unsupported")
            url = "https://" + u.hostname + (u.path or "/")
        else:
            path = Path(source).resolve(strict=True)
            if path.suffix.lower() not in (".html", ".htm"):
                raise ValueError("HTML input required")
            url = "https://" + LOCAL + "/" + quote(path.relative_to(root).as_posix())
        if url not in urls:
            urls.append(url)
    # The manifest is the completion signal. Keep valid per-view checkpoints on failure.
    (out / "manifest.json").unlink(missing_ok=True)
    cache = {}
    slots = asyncio.Semaphore(args.jobs)
    network = asyncio.Semaphore(8)

    async def get(url, kind):
        async with network:
            data, mime, ext = await asyncio.to_thread(fetch, url, kind, hosts, root)
            name = "assets/" + sha256(data).hexdigest() + "." + ext
            if kind != "document":
                (out / name).write_bytes(data)
            return data, mime, name

    async def view(browser, url, slug, width, height):
        folder = out / slug / str(width)
        folder.mkdir(parents=True, exist_ok=True)
        marker = folder / "complete.json"
        source_hash = ""
        if root:
            data, _, _ = fetch(url, "document", hosts, root)
            source_hash = sha256(data).hexdigest()
        key = sha256(str((url, root, sorted(hosts), width, height, 4, source_hash)).encode()).hexdigest()
        if marker.exists() and not args.refresh:
            try:
                old = json.loads(marker.read_text(encoding="utf8"))
                if old["key"] == key and all((out / p).is_file() and (out / p).stat().st_size
                                             for p in old["files"]):
                    return old["view"], old["assets"]
            except (KeyError, ValueError, OSError):
                pass
        marker.unlink(missing_ok=True)
        assets, blocked = {}, []
        loaded = False

        async def serve(route):
            nonlocal loaded
            req = route.request
            kind = req.resource_type
            try:
                if req.method != "GET" or kind not in TYPES:
                    raise ValueError()
                if kind == "document":
                    if loaded or req.url != url:
                        raise ValueError()
                    loaded = True
                validate(req.url, hosts)
                k = (req.url, kind)
                if k not in cache:
                    if len(cache) >= 512:
                        raise ValueError()
                    cache[k] = asyncio.create_task(get(*k))
                data, mime, name = await cache[k]
                if kind != "document":
                    assets[req.url] = name
                if kind in ("document", "stylesheet"):
                    mime += "; charset=utf-8"
                await route.fulfill(body=data, content_type=mime, headers={
                    "Content-Security-Policy": CSP, "Access-Control-Allow-Origin": "*",
                    "X-DNS-Prefetch-Control": "off", "X-Content-Type-Options": "nosniff"})
            except Exception:
                blocked.append(kind)
                await route.abort()

        async with slots:
            ctx = await browser.new_context(viewport=dict(width=width, height=height),
                java_script_enabled=False, service_workers="block", reduced_motion="reduce")
            try:
                await ctx.route("**/*", serve)
                page = await ctx.new_page()
                await page.goto(url, timeout=45000)
                await page.evaluate("document.fonts.ready")
                if not loaded or page.url != url or await page.evaluate(
                    "document.documentElement.scrollHeight*document.documentElement.scrollWidth>40000000 || document.all.length>5000"):
                    raise ValueError("invalid capture or oversized document")
                dom = await page.evaluate(MEASURE)
                png = await page.screenshot(full_page=True, animations="disabled")
            finally:
                await ctx.close()
        sections = dom.pop("sections")
        save(folder / "dom.json", dom)
        (folder / "full.png").write_bytes(png)
        prefix = f"{slug}/{width}/"
        item = dict(width=width, height=height, screenshot=prefix+"full.png",
                    dom=prefix+"dom.json", sections=sections, blocked=blocked)
        files = [item["dom"], item["screenshot"], *assets.values()]
        with Image.open(BytesIO(png)) as im:
            for section in sections:
                x, y, w, h = [section[k] for k in ("x","y","width","height")]
                left, top = max(0, int(x)), max(0, int(y))
                right, bottom = min(im.width, round(x+w)), min(im.height, round(y+h))
                if left >= right or top >= bottom:
                    continue
                name = prefix + f"section-{section['index']}.png"
                im.crop((left,top,right,bottom)).save(out / name)
                section["screenshot"] = name
                files.append(name)
        item["sections"] = [section for section in sections if "screenshot" in section]
        save(marker, dict(key=key, files=files, view=item, assets=assets))
        print(f"Captured {slug} {width}px", flush=True)
        return item, assets

    async def capture_page(browser, url, index):
        slug = "index" if not index else f"page-{index+1}"
        results = await asyncio.gather(*(view(browser,url,slug,w,h) for w,h in SIZES))
        return dict(url=url, slug=slug, views=[v for v,a in results]), {
            k:p for v,a in results for k,p in a.items()}

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            results = await asyncio.gather(*(capture_page(browser,u,i) for i,u in enumerate(urls)))
        finally:
            await browser.close()
    save(out / "manifest.json", dict(pages=[p for p,a in results], assets={
        k:v for p,a in results for k,v in a.items()}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", nargs="+")
    cli.add_argument("out", type=Path)
    cli.add_argument("--allow-host", action="append", default=[])
    cli.add_argument("--rights-confirmed", action="store_true", required=True)
    cli.add_argument("--jobs", type=int, default=3, choices=range(1,9))
    cli.add_argument("--refresh", action="store_true")
    try:
        asyncio.run(capture(cli.parse_args()))
    except Exception as exc:
        cli.exit(1, f"Capture failed ({type(exc).__name__}). Check sources, host permissions and browser installation.\n")
