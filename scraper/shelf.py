"""Everyday shelf prices for وفر: every product the big chains list online, matched across chains by barcode.

Flyers (sources.py) only hold what is on offer this week; this file covers the whole catalogue so any product a person
searches for has a cheapest price. Each chain publishes a product sitemap and one plain page per product with its price
in the page data (no login, no API key). Writes scraper/cache/shelf.json (private state, kept between runs by the workflow cache) and docs/shelf-N.json:
  {"updated": date, "items": [{"b": barcode|"", "n": name, "br": brand, "c": category, "p": {store: [price, was|0]}, "u": {store: url}}]}
A product page that fails keeps its price from the last run, so one bad day does not empty the catalogue.
shortcut: prices are the chains' online prices (one default branch), not each city's branch; upgrade when a chain exposes branch prices.
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor

UA = "WaferBot/1.0 (+https://emadeq33.github.io/wafer/)"  # says who we are and where to complain
MAX_SECONDS = 100 * 60  # stop fetching after this and keep the last run's prices for the rest


ERRORS = {}  # why pages failed, for the run log: {"429": n, "timeout": n}
_PACE, _ROBOTS, _LOCK = {}, {}, threading.Lock()  # per host: {"gap", "next"} seconds between requests; parsed robots.txt


def atomic_write(path, text):
    """A run killed halfway must not leave a half-written JSON behind: write a sibling file, then swap it in."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    tmp.replace(path)


def allowed(url):
    """robots.txt of the host says whether our bot may fetch this url. No robots.txt (or unreadable) means allowed."""
    host = urllib.parse.urlsplit(url)
    base = f"{host.scheme}://{host.netloc}"
    if base not in _ROBOTS:  # fetched outside the lock: two threads may both ask once, which is harmless
        rp = urllib.robotparser.RobotFileParser()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA}), timeout=15) as r:
                rp.parse(r.read().decode("utf-8", "ignore").splitlines())
        except Exception:
            rp = None
        with _LOCK:
            _ROBOTS.setdefault(base, rp)
    rp = _ROBOTS[base]
    return rp is None or rp.can_fetch("WaferBot", url)


def _wait(host):
    """One shared pace per host: all workers together never go faster than its current gap."""
    with _LOCK:
        p = _PACE.setdefault(host, {"gap": 0.0, "next": 0.0})
        at = max(time.time(), p["next"])
        p["next"] = at + p["gap"]
    time.sleep(max(0, at - time.time()))


def _slow_down(host, retry_after):
    with _LOCK:
        p = _PACE.setdefault(host, {"gap": 0.0, "next": 0.0})
        p["gap"] = min(max(p["gap"] * 2, 0.25), 10)  # 429 / 503: back off, doubling up to 10 s
        p["next"] = max(p["next"], time.time() + min(retry_after, 60))


def _speed_up(host):
    with _LOCK:
        p = _PACE.setdefault(host, {"gap": 0.0, "next": 0.0})
        p["gap"] = p["gap"] * 0.95 if p["gap"] > 0.02 else 0.0


def _get(url, tries=3, wait=0.5, headers=None, raw=False, limit=None):
    """Page text (or bytes with raw=True, at most limit bytes: None when bigger). None when it cannot be read."""
    if not allowed(url):
        ERRORS["robots"] = ERRORS.get("robots", 0) + 1
        return None
    host = urllib.parse.urlsplit(url).netloc
    for i in range(tries):
        _wait(host)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})}), timeout=30) as r:
                body = r.read(limit + 1 if limit else -1)
            if limit and len(body) > limit:
                return None
            _speed_up(host)
            return body if raw else body.decode("utf-8", "ignore")
        except Exception as e:
            code = getattr(e, "code", "")
            why = str(code or type(e).__name__)
            ERRORS[why] = ERRORS.get(why, 0) + 1
            if code in (429, 503):
                ra = getattr(e, "headers", None) and e.headers.get("Retry-After", "")
                _slow_down(host, int(ra) if ra and ra.isdigit() else 0)
            time.sleep(wait * (i + 1))
    return None


def _locs(url):
    # A product list is the whole chain: wait longer for it than for one product page.
    return re.findall(r"<loc>(.*?)</loc>", _get(url, tries=5, wait=10) or "")


def barcode(s):
    """Digits only, leading zeros dropped, so the same product has the same code in every chain; "" when it is not a barcode."""
    d = re.sub(r"\D", "", str(s or "")).lstrip("0")
    return d if 8 <= len(d) <= 14 else ""


def _num(s):
    try:
        v = float(s)
        return v if 0 < v < 100000 else None
    except (TypeError, ValueError):
        return None


def parse_panda(html, url):
    g = html.replace('\\"', '"')
    m = next((t for t in re.findall(r'application/ld\+json[^>]*>(.*?)</script>', html, re.S) if '"Product"' in t), None)
    if not m:
        return None
    d = json.loads(m)
    price = _num((d.get("offers") or {}).get("price"))
    if not price or not d.get("name"):
        return None
    # null here means no discount: a lazy match past it would read the next product's old price.
    was = re.search(r'"barcode":"[^"]*".{0,3000}?"undiscounted_price":(?:"([\d.]+)"|null)', g, re.S)
    return {"store": "panda", "b": barcode(d.get("gtin")), "n": d["name"], "br": (d.get("brand") or {}).get("name", ""),
            "c": d.get("category", ""), "price": price,
            "was": _num(was.group(1)) if was and was.group(1) else None, "url": url}


def _unescape(s):
    """The page data is JSON text: \u0026 -> &."""
    try:
        return json.loads('"' + s + '"')
    except ValueError:
        return s


def parse_tamimi(html, url):
    g = html.replace('\\"', '"')
    m = re.search(r'"barcode":"([^"]*)","product_id":"[^"]*","product_name":"([^"]*)","product_name_ar":"([^"]*)".{0,1500}?'
                  r'"brand":"([^"]*)".{0,600}?"variant_name":"([^"]*)".{0,4000}?"pricing":\{"price":([\d.]+),"currency":"SAR","old_price":([\d.]+|null)', g, re.S)
    if not m:
        return None
    code, en, ar, brand, variant, price, old = m.groups()
    en, ar, brand, variant = (_unescape(x) for x in (en, ar, brand, variant))
    price = _num(price)
    if not price or not (en or ar):
        return None
    name = " ".join(x for x in (ar, en, variant) if x)
    return {"store": "tamimi", "b": barcode(code), "n": name, "br": brand, "c": "", "price": price,
            "was": _num(old) if old != "null" else None, "url": url}


def parse_ninja(html, url):
    """A Ninja brand page lists every product of the brand with its price; the barcode is in the product photo's file name."""
    g = html.replace('\\"', '"')
    links = dict((m.group(2), m.group(1)) for m in re.finditer(r'href="/sa/ar/product/([^"]*?-(\d+))"', g))
    out = []
    for o in re.findall(r'\{"isAvailable":true,.*?"isFeatured":(?:true|false)', g):
        pid, price = re.search(r'"productId":"(\d+)"', o), re.search(r'"priceCents":(\d+)', o)
        if not pid or not price or pid.group(1) not in links:
            continue
        price, orig = _num(int(price.group(1)) / 100), re.search(r'"originalPriceCents":(\d+)', o)
        was = _num(int(orig.group(1)) / 100) if orig else None
        ar, en = re.search(r'"nameAr":"([^"]*)"', o), re.search(r'"name":"([^"]*)"', o)
        name = " ".join(_unescape(x.group(1)).strip() for x in (ar, en) if x and x.group(1).strip())
        code = re.search(r'/(\d{8,14})_\d+\.(?:png|jpe?g)', o)
        if price and name:
            out.append({"store": "ninja", "b": barcode(code.group(1)) if code else "", "n": name, "br": "", "c": "",
                        "price": price, "was": was if was and was > price else None, "url": PREFIX["ninja"] + links[pid.group(1)]})
    return out


def parse_hungerstation(html, url):
    m = next((t for t in re.findall(r'application/ld\+json[^>]*>(.*?)</script>', html, re.S) if '"Product"' in t), None)
    if not m:
        return None
    d = json.loads(m)
    price = _num((d.get("offers") or {}).get("price"))
    if not price or not d.get("name"):
        return None
    return {"store": "hungerstation", "b": "", "n": d["name"], "br": (d.get("brand") or {}).get("name", ""), "c": "",
            "price": price, "was": None, "url": urllib.parse.unquote(url)}


def ninja_urls():
    import gzip
    sitemap = "https://web-assets.ananinja.com/sitemaps/sa/ar/sitemap.xml.gz"
    if not allowed(sitemap):
        return []
    try:
        _wait(urllib.parse.urlsplit(sitemap).netloc)
        with urllib.request.urlopen(urllib.request.Request(sitemap, headers={"User-Agent": UA}), timeout=60) as r:
            xml = gzip.decompress(r.read()).decode("utf-8", "ignore")
    except Exception:
        return []
    return [u for u in re.findall(r"<loc>(.*?)</loc>", xml) if "/sa/ar/brand/" in u]


def parse_noon(html, url):
    m = next((t for t in re.findall(r'application/ld\+json[^>]*>(.*?)</script>', html, re.S) if '"Product"' in t), None)
    if not m:
        return None
    d = json.loads(m)
    price = _num((d.get("offers") or {}).get("price"))
    if not price or not d.get("name"):
        return None
    return {"store": "noon", "b": "", "n": d["name"], "br": (d.get("brand") or {}).get("name", ""), "c": "",
            "price": price, "was": None, "url": url}


def noon_urls():
    """noon Minutes (quick delivery): every Saudi Arabic product page in its sitemaps."""
    out = set()
    for sm in _locs("https://f.nooncdn.com/noon-cdn/s/app/minutes-web/sitemap-index.xml"):
        out.update(re.findall(r'https://minutes\.noon\.com/saudi-ar/now-product/[^"<\s]+', _get(sm) or ""))
    return sorted(out)


def hungerstation_urls():
    return _locs("https://hungerstation.com/sitemaps/sa-ar/hmarket/products.xml")


def panda_urls():
    out = []
    for sm in _locs("https://panda.sa/sitemap.xml"):
        if "/products-" in sm:
            out += [u for u in _locs(sm) if "/ar/p/" in u]
    return out


def tamimi_urls():
    out = []
    for sm in _locs("https://www.tamimimarkets.com/sitemap.xml"):
        if "/products-" in sm:
            out += _locs(sm)
    return out


# Smaller chains first: if the time limit cuts the run, the big ones keep last run's prices for what was not read.
CHAINS = {"ninja": (ninja_urls, parse_ninja), "hungerstation": (hungerstation_urls, parse_hungerstation),
          "noon": (noon_urls, parse_noon), "panda": (panda_urls, parse_panda), "tamimi": (tamimi_urls, parse_tamimi)}


def collect(chains=CHAINS, workers=8, limit=None, deadline=None):
    """{product url: parsed product} for every chain; products whose page could not be read are simply missing.
    A parser returns one product, or a list when the page lists many (Ninja brand pages)."""
    jobs = []
    for urls, parse in chains.values():
        jobs += [(u, parse) for u in (urls() if callable(urls) else urls)][:limit]
    got, lock = {}, threading.Lock()
    stop = time.time() + (deadline or MAX_SECONDS)

    failed = []

    def one(job, slow=False):
        url, parse = job
        if time.time() > stop:
            return
        html = _get(url, tries=4, wait=5) if slow else _get(url)
        if not html:
            failed.append(job)
            return
        try:
            rows = parse(html, url) if html else None
        except Exception:
            rows = None
        with lock:
            for r in rows if isinstance(rows, list) else [rows] if rows else []:
                got[r["url"]] = r

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, jobs))
    # Pages a site refused under load: once more, slowly (two at a time, longer waits).
    again, failed[:] = failed[:], []
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda j: one(j, True), again))
    per = {}
    for r in got.values():
        per[r["store"]] = per.get(r["store"], 0) + 1
    print(f"shelf: read {per}, retried {len(again)}, still failed {len(failed)}, errors {ERRORS}")
    return got


KEEP_DAYS = 3  # a price not read again for this long is dropped (a chain that blocks us must not show stale prices)


def _day(today):
    import datetime
    return (datetime.date.fromisoformat(today) - datetime.date(2020, 1, 1)).days if today else 0


def merge(rows, old=(), today=None):
    """Items, one per product: rows with the same barcode share an item; the rest stay one item per chain page.
    old: items from the last run; a chain page missing from rows keeps its old price for KEEP_DAYS.
    Each price is [price, was|0, day read] (day = days since 2020-01-01)."""
    seen, now = {r["url"] for r in rows}, _day(today)
    rows = [dict(r, day=now) for r in rows] + [
        dict(store=s, b=it["b"], n=it["n"], e=it.get("e", ""), br=it["br"], c=it["c"], price=pr[0], was=pr[1] or None, url=it["u"][s],
             day=pr[2] if len(pr) > 2 else now)
        for it in old for s, pr in it["p"].items() if it["u"].get(s) and it["u"][s] not in seen]
    rows = [r for r in rows if not now or now - r["day"] <= KEEP_DAYS]
    items = {}
    for r in rows:
        key = r["b"] or r["url"]
        it = items.setdefault(key, {"b": r["b"], "n": r["n"], "e": "", "br": r["br"], "c": r["c"], "p": {}, "u": {}})
        it["e"] = max(it["e"], r.get("e") or _latin(r["n"]), key=len)
        it["p"][r["store"]] = [r["price"], r["was"] or 0, r["day"]]
        it["u"][r["store"]] = r["url"]
        for f in ("br", "c"):  # fill what the first chain did not have
            it[f] = it[f] or r[f]
        if r["store"] == "panda" or not it["n"]:  # Panda's names are the cleanest Arabic
            it["n"] = r["n"]
    out = same_name(list(items.values()))
    from brands import BY_ID, brand_of
    from wafer import loose
    for it in out:
        # English words to search by, when the shown (Arabic) name has none: another chain's English name, else the brand's.
        if _latin(it["n"]):
            it["e"] = ""
        elif not it["e"] and brand_of(it["n"], loose):
            it["e"] = BY_ID[brand_of(it["n"], loose)][1]
        if not it["e"]:
            del it["e"]
    return sorted(out, key=lambda it: it["n"])


def _latin(name):
    """The English part of a mixed name ("المراعي حليب Almarai Milk 1L" -> "Almarai Milk 1L"); "" when there is none."""
    s = " ".join(re.sub(r"[^A-Za-z0-9&'.%\- ]+", " ", name).split())
    return s if re.search(r"[A-Za-z]{3}", s) else ""


_FILLER = {"عبوه", "حبه", "علبه", "كيس", "زجاجه", "قطعه", "عرض", "جديد", "من", "مع", "و"}


def _words(name):
    """The Arabic words of a name (no numbers, units, English or filler), "ال" dropped: the product, not the label."""
    from wafer import loose
    out = set()
    for w in re.findall(r"[\u0621-\u064a]+", loose(name)):
        w = w[2:] if w.startswith("ال") and len(w) > 4 else w
        if w not in _FILLER and len(w) > 1 and w not in ("مل", "لتر", "جم", "جرام", "غرام", "كجم", "كيلو", "ل", "غ"):
            out.add(w)
    return out


def _pairs(words):
    return {w[k:k + 2] for w in words for k in range(len(w) - 1)}


def _plausible(a, b):
    """A name match is only a guess: refuse it when both brands are known and differ, or the prices are far apart."""
    from wafer import loose
    if a["br"] and b["br"] and loose(a["br"]) != loose(b["br"]) and loose(a["br"]) not in loose(b["br"]) and loose(b["br"]) not in loose(a["br"]):
        return False
    pa, pb = min(v[0] for v in a["p"].values()), min(v[0] for v in b["p"].values())
    return max(pa, pb) <= 2.5 * min(pa, pb)


def same_name(items):
    """Joins items that are one product listed without a shared barcode (HungerStation has none, chains word it
    differently): same numbers in the name (size, pack count), same first letters, and one name's words inside the
    other's (or most words shared). Never joins two items of the same chain, so variants stay apart."""
    from wafer import loose, size_of
    groups = {}
    for i, it in enumerate(items):
        size = size_of(it["n"])
        w = _words(it["n"])
        if not size[0] or len(w) < 2:
            continue
        nums = tuple(sorted(set(re.findall(r"\d+(?:\.\d+)?", loose(it["n"])))))
        first = re.search(r"[\u0621-\u064a]{3}", loose(it["n"]))
        if first:
            groups.setdefault((size, nums, first.group(0)), []).append((i, w))
    parent = list(range(len(items)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    stores = [set(it["p"]) for it in items]
    for members in groups.values():
        pairs = []
        for x in range(len(members)):
            for y in range(x + 1, len(members)):
                (i, a), (j, b) = members[x], members[y]
                shared = len(a & b)
                close = shared / len(a | b)
                if not ((shared == min(len(a), len(b)) and shared >= 3) or close >= 0.7):
                    # Words run together ("نادكزيت") or spelled a bit apart: compare letter pairs instead.
                    ga, gb = _pairs(a), _pairs(b)
                    close = len(ga & gb) / len(ga | gb)
                    if close < 0.8:
                        continue
                if not _plausible(items[i], items[j]):
                    continue
                pairs.append((close, i, j))
        for _, i, j in sorted(pairs, reverse=True):  # closest names first
            ri, rj = root(i), root(j)
            if ri != rj and not stores[ri] & stores[rj]:
                parent[rj] = ri
                stores[ri] |= stores[rj]
    out = {}
    for i, it in enumerate(items):
        r = root(i)
        if r not in out:
            out[r] = it
            continue
        t = out[r]
        t["e"] = max(t.get("e", ""), it.get("e", ""), key=len)
        t["p"].update(it["p"])
        t["u"].update(it["u"])
        for f in ("b", "br", "c"):
            t[f] = t[f] or it[f]
        if "panda" in it["p"]:
            t["n"] = it["n"]
    return list(out.values())


PREFIX = {"panda": "https://panda.sa/ar/p/", "tamimi": "https://www.tamimimarkets.com/products/",
          "ninja": "https://ananinja.com/sa/ar/product/", "hungerstation": "https://hungerstation.com/sa-ar/hmarket/product/",
          "noon": "https://minutes.noon.com/saudi-ar/now-product/"}


def pack(items):
    """Smaller items for the file: page links as their last part."""
    return [{**it, "u": {s: u[len(PREFIX[s]):] for s, u in it["u"].items()}} for it in items]


def unpack(items):
    return [{**it, "u": {s: PREFIX[s] + u for s, u in it["u"].items()}} for it in items]


def run(path, today, collect_fn=collect, site=None, legacy=None):
    """Fetches every product page and writes path. When far fewer pages than last time were read (a chain blocked us),
    the old prices are kept for the missing ones; with nothing read the file is left alone. Returns the number of pages read.
    path is the private state (not published); the site's part files go to site; legacy is the old published copy, read once if path is missing."""
    old, src = [], path if path.exists() else legacy
    if src and src.exists():
        try:
            old = unpack(json.loads(src.read_text("utf-8"))["items"])
        except (ValueError, KeyError):
            old = []
    got = collect_fn()
    if not got:
        return 0
    items = pack(merge(list(got.values()), old, today))
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps({"updated": today, "items": items}, ensure_ascii=False, separators=(",", ":")))
    write_parts(site or path.parent, today, items)
    return len(got)


PART = 8000  # products per file: a phone parses and shows the first part while the rest download


def write_parts(folder, today, items):
    """The site's copy of shelf.json cut into small files (shelf-0.json ...) with only what a card shows, plus shelf-meta.json."""
    slim = []
    for it in items:
        x = {"n": it["n"], "p": {st: v[:2] if v[1] else v[0] for st, v in it["p"].items()}, "u": it["u"], "c": it["c"]}
        if it.get("e"):
            x["e"] = it["e"]
        if it["br"] and it["br"] not in it["n"]:
            x["br"] = it["br"]
        slim.append(x)
    for old in folder.glob("shelf-[0-9]*.json"):
        old.unlink()
    parts = [slim[i:i + PART] for i in range(0, len(slim), PART)]
    for i, part in enumerate(parts):
        atomic_write(folder / f"shelf-{i}.json", json.dumps(part, ensure_ascii=False, separators=(",", ":")))
    atomic_write(folder / "shelf-meta.json", json.dumps({"updated": today, "parts": len(parts)}))
