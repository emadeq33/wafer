"""Offers pages: read the product list the page itself carries (schema.org JSON-LD); only a source marked "ai": true falls
back to the page text for ai_extractor. A page built by JavaScript has neither, so it returns nothing."""
import json
import re

import shelf

_LD = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S)
MAX_TEXT = 60000


def _products(node):
    if isinstance(node, list):
        for x in node:
            yield from _products(x)
    elif isinstance(node, dict):
        if node.get("@type") == "Product":
            yield node
        for v in node.values():
            if isinstance(v, (dict, list)):
                yield from _products(v)


def jsonld_rows(html, url):
    """[{"name", "price", "url", "brand", "gtin"}] for each Product with a price in the page's JSON-LD."""
    rows, seen = [], set()
    for block in _LD.findall(html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for p in _products(data):
            offer = p.get("offers")
            offer = offer[0] if isinstance(offer, list) and offer else offer
            try:
                price = float((offer or {}).get("price"))
            except (TypeError, ValueError):
                continue
            name, link = " ".join(str(p.get("name", "")).split()), p.get("url") or url
            if name and price > 0 and link not in seen:
                seen.add(link)
                brand = p.get("brand")
                rows.append({"name": name, "price": price, "url": link, "gtin": str(p.get("gtin13") or p.get("gtin") or ""),
                             "brand": (brand.get("name") if isinstance(brand, dict) else brand) or ""})
    return rows


def page_text(html):
    t = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", t).split())[:MAX_TEXT]


def fetch(source):
    docs = []
    for url in source.get("urls") or [source["url"]]:
        html = shelf._get(url)
        if not html:
            continue
        rows = jsonld_rows(html, url)
        if rows:
            docs.append({"kind": "rows", "data": rows, "label": url})
        elif source.get("ai"):
            docs.append({"kind": "text", "data": page_text(html), "label": url})
    return docs
