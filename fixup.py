#!/usr/bin/env python3
"""Fixup pass for the Binaery clone.

Catches what mirror.py missed:
  - protocol-relative URLs (//www.binaery.com/..., //cdn.shopify.com/...)
  - ./ and ../ relative imports inside mirrored JS/CSS
  - runtime-constructed URLs (shop-js chunks, web-pixel workers, preloads.js, wpm)
  - internal pages (BFS over /pages/*, /blogs/* links) saved as <path>/index.html
Then rewrites remaining absolute/protocol-relative mirrored-host URLs to root-relative.
"""
import os, re, sys
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

BASE = "https://www.binaery.com/"
OUT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/145 Safari/537.36"}
MIRROR = {"www.binaery.com", "cdn.shopify.com"}
ASSET_EXT = {".js", ".mjs", ".css", ".webp", ".png", ".jpg", ".jpeg", ".svg", ".gif",
             ".webm", ".mp4", ".woff", ".woff2", ".json", ".avif", ".ico", ".wasm", ".map", ".txt"}

saved = set()      # local paths on disk
stats = {"fetched": 0, "bytes": 0, "miss": 0}

def fetch(url, force_dir=False):
    if url.startswith("//"):
        url = "https:" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or p.netloc not in MIRROR:
        return None, None
    local = p.path.lstrip("/")
    if not local:
        return None, None
    if force_dir or local.endswith("/"):
        local_dir = local if local.endswith("/") else local + "/"
        dest = os.path.join(OUT, local_dir, "index.html")
    else:
        dest = os.path.join(OUT, *local.split("/"))
    if os.path.exists(dest) or local in saved:
        saved.add(local)
        return local, None
    try:
        req = Request(url, headers=UA)
        with urlopen(req, timeout=45) as r:
            data = r.read()
            ctype = r.headers.get("Content-Type", "")
    except Exception as e:
        stats["miss"] += 1
        print(f"  MISS {url[:120]} ({e})")
        return local, None
    if "html" in ctype and not force_dir and not local.endswith((".html", ".txt")):
        dest = os.path.join(OUT, local, "index.html") if local.endswith("/") else os.path.join(OUT, local, "index.html")
    os.makedirs(os.path.dirname(dest) or OUT, exist_ok=True)
    with open(dest, "wb") as f:
        f.write(data)
    saved.add(local)
    stats["fetched"] += 1
    stats["bytes"] += len(data)
    return local, data

TOKEN_RE = re.compile(
    r"""https?://[^\s"'<>)\\]+|//[^\s"'<>)\\]+|\.{1,2}/[^\s"'<>)\\]+|href=["'](/[^"'<>]+)|src=["'](/[^"'<>]+)"""
)

def scan_text(text, base_url, depth=0):
    """Fetch every asset/URL referenced in text; recurse into css/js."""
    for m in TOKEN_RE.finditer(text):
        u = m.group(0)
        if u.startswith(("href=", "src=")):
            u = u.split("=", 1)[1].strip("'\"")
        if u.startswith("/"):
            try:
                u = urljoin(base_url, u)
            except ValueError:
                continue
        up = urlparse(urljoin(base_url, u) if not u.startswith("//") else "https:" + u)
        ext = os.path.splitext(up.path)[1].lower()
        if ext not in ASSET_EXT:
            continue
        local, data = fetch(urljoin(base_url, u) if not u.startswith("//") else "https:" + u)
        if data and local and local.endswith((".css", ".js", ".mjs")) and depth < 3:
            scan_text(data.decode("utf-8", "replace"), up.geturl(), depth + 1)

def rewrite(text):
    for host in MIRROR:
        text = re.sub(rf"https?://{re.escape(host)}(/[^\"'\s)<>)\\]+)", r"\1", text)
        text = re.sub(rf"//{re.escape(host)}(/[^\"'\s)<>)\\]+)", r"\1", text)
    return text

# ---------- runtime-only URLs (never literals in HTML; constructed by JS) ----------
RUNTIME = [
    "https://www.binaery.com/checkouts/internal/preloads.js?locale=en-US",
    "https://www.binaery.com/cdn/wpm/b517eed15w99d63b05pbbd1414fm5ce255ddm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/loader.init-shop-cart-sync.en.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/client.init-shop-cart-sync_Dt6WMeGn.en.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/client.shop-cart-sync_AbckRc55.en.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.document_DMcRsBXN.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.window_CAbVMZox.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.init_D9SOv4ZB.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.register_CXRE7NDV.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.networkErrorMessages_Du380vAr.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.defineInitFunction_DyjeAYT_.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.casing_U_9x-Om3.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.v4_C3N_0s0v.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.utils_DutSSBUO.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.useUserRecognitionSignal_DAMpk8wr.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.storage_n5jjEbMM.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.hooks_C1fX6yo8.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.authorize_DINGMyE5.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.useEventListener_CKWEviJ5.esm.js",
    "https://cdn.shopify.com/shopifycloud/shop-js/modules/v2/chunk.validators_BbO3UEjF.esm.js",
    "https://www.binaery.com/web-pixels@517eed15w99d63b05pbbd1414fm5ce255dd/app/web-pixel-453148907@a3321ca85cf5aaf6b57585fcd8d67b3a~2/pixel.modern.js",
    "https://www.binaery.com/web-pixels@517eed15w99d63b05pbbd1414fm5ce255dd/custom/web-pixel-shopify-custom-pixel@0541/sandbox/modern/",
    "https://www.binaery.com/web-pixels@517eed15w99d63b05pbbd1414fm5ce255dd/web-pixel-1843495147@878c511326fb2179b5e64aca3ce2ed8a/sandbox/worker.modern.js",
    "https://www.binaery.com/web-pixels@517eed15w99d63b05pbbd1414fm5ce255dd/web-pixel-1975877867@be6f9f0c0e5fcbc42746cfafa4c0097f/sandbox/worker.modern.js",
    "https://www.binaery.com/web-pixels@517eed15w99d63b05pbbd1414fm5ce255dd/web-pixel-shopify-app-pixel@0541/sandbox/worker.modern.js",
]

def main():
    for u in RUNTIME:
        fetch(u, force_dir=u.endswith("/"))
    print(f"runtime urls: {stats['fetched']} fetched")

    # homepage: scan for protocol-relative + relative tokens
    html = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
    scan_text(html, BASE)
    print(f"after index rescan: {stats['fetched']} fetched, {stats['bytes']/1e6:.1f} MB, {stats['miss']} misses")

    # BFS internal pages
    page_re = re.compile(r"""href=["'](/[a-z0-9\-/_]*(?:pages|blogs)/[a-z0-9\-/_]*)["']""", re.I)
    queue, seen_pages = [], set()
    for m in page_re.finditer(html):
        queue.append(m.group(1))
    pages_done = 0
    while queue and pages_done < 40:
        link = queue.pop(0).split("?")[0].rstrip("/")
        if link in seen_pages or link == "":
            continue
        seen_pages.add(link)
        url = urljoin(BASE, link)
        local, data = fetch(url, force_dir=True)
        if data is None:
            continue
        pages_done += 1
        text = data.decode("utf-8", "replace")
        scan_text(text, url)
        for m in page_re.finditer(text):
            q = m.group(1).split("?")[0].rstrip("/")
            if q not in seen_pages:
                queue.append(q)
        # rewrite + save page
        with open(os.path.join(OUT, local, "index.html"), "w", encoding="utf-8") as f:
            f.write(rewrite(text))
        print(f"  page: {link} ({len(text)//1024} KB)")
    print(f"pages mirrored: {pages_done}")

    # final rewrite of index.html (protocol-relative + absolutes)
    html2 = rewrite(html)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html2)

    n = sum(len(fs) for _, _, fs in os.walk(OUT))
    print(f"TOTAL: {n} files, misses={stats['miss']}")

if __name__ == "__main__":
    main()