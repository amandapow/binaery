#!/usr/bin/env python3
"""Mirror https://www.binaery.com/ homepage + all its assets into a local folder.

Shopify-specific handling:
- Asset URLs carry `??v=...` double-question-mark version queries -> keyed by PATH only.
- Theme assets live under www.binaery.com/cdn/..., app/extension assets under cdn.shopify.com.
- Trackers/analytics hosts stay remote (absolute URLs untouched).
- Fixpoint scan: HTML -> CSS (url()) -> JS (string literals) until no new assets.
Rewrites mirrored hosts to root-relative /cdn/... paths in saved files.
"""
import os, re, sys, hashlib
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

BASE = "https://www.binaery.com/"
OUT = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/145 Safari/537.36"}
MIRROR_HOSTS = {"www.binaery.com", "cdn.shopify.com"}

stats = {"fetched": 0, "bytes": 0, "misses": 0}
cache = {}   # localpath -> saved
seen_urls = set()

def fetch(url):
    """Return (localpath, data|None). Caches by localpath."""
    p = urlparse(url)
    if p.netloc not in MIRROR_HOSTS:
        return None, None
    local = p.path.lstrip("/")
    if not local:  # site root — homepage handled by main()
        return None, None
    if local in cache:
        return local, cache[local]
    try:
        req = Request(url, headers=UA)
        with urlopen(req, timeout=30) as r:
            data = r.read()
    except Exception as e:
        stats["misses"] += 1
        print(f"  MISS {url[:110]} ({e})")
        cache[local] = None
        return local, None
    path = os.path.join(OUT, *local.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    cache[local] = data
    stats["fetched"] += 1
    stats["bytes"] += len(data)
    return local, data

def rewrite(text):
    """Point mirrored-host absolute URLs at their local root-relative path."""
    for host in MIRROR_HOSTS:
        text = re.sub(rf"https?://{re.escape(host)}(/[^\"'\s)<>)\\\\]+)",
                      lambda m: m.group(1) if _local_exists(m.group(1)) else m.group(0),
                      text)
    return text

def _local_exists(path):
    p = urlparse("https://x" + path.split("?")[0])
    return p.path.lstrip("/") in cache and cache[p.path.lstrip("/")] is not None

URL_RE = re.compile(
    r"""(?:https?://[^\s"'<>)\\]+|/cdn/[^\s"'<>)\\]+|\.\./[^"'\s)<>)\\]+)"""
)

def scan(text, base_url):
    """Find candidate URLs in text; fetch each; return new local paths found."""
    new = []
    for m in URL_RE.finditer(text):
        u = m.group(0)
        if u.startswith("data:") or u.startswith("#"):
            continue
        abs_u = urljoin(base_url, u)
        p = urlparse(abs_u)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc not in MIRROR_HOSTS:
            continue
        if abs_u in seen_urls:
            continue
        seen_urls.add(abs_u)
        local, data = fetch(abs_u)
        if data is None:
            continue
        new.append(local)
        # recurse into css/js
        if local.endswith((".css", ".js")):
            try:
                t = data.decode("utf-8", "replace")
            except Exception:
                continue
            sub = scan(t, abs_u)
            new.extend(sub)
    return new

def main():
    # 1. homepage
    req = Request(BASE, headers=UA)
    with urlopen(req, timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    print(f"homepage: {len(html)} chars")
    scan(html, BASE)
    print(f"after homepage scan: {stats['fetched']} files, {stats['bytes']/1e6:.1f} MB, {stats['misses']} misses")
    # 2. rewrite + save index.html
    html2 = rewrite(html)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html2)
    # 3. report
    n = 0
    for root, _, files in os.walk(OUT):
        for fn in files:
            if fn != os.path.basename(__file__) and fn != "index.html":
                n += 1
    print(f"TOTAL: {n} asset files + index.html, {stats['bytes']/1e6:.1f} MB downloaded, {stats['misses']} misses")

if __name__ == "__main__":
    main()