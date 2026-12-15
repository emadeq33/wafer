"""Daily offers job for وفر: runs every source, cleans the offers, writes docs/offers/<city>.json.

Each source is a function in sources.py that returns a list of raw offers:
  {"name": str, "store": store id, "price": float, "was": float|None,
   "until": "YYYY-MM-DD"|None, "url": str, "cities": [city ids]|None (None = every city the store is in)}
A source that fails, or returns nothing, is skipped; the city files then keep that source's offers from the last run.
"""
import datetime
import json
import pathlib
import re
import sys

from shelf import atomic_write

from brands import BY_ID, brand_of

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_LOOSE = [(re.compile("[ً-ْـ]"), ""), (re.compile("[أإآ]"), "ا"), (re.compile("ى"), "ي"),
          (re.compile("ة"), "ه"), (re.compile(r"\s+"), " ")]
# Longest names first so "مل" is not read as "ل".
_UNITS = [("كيلو", "kg", 1), ("كجم", "kg", 1), ("كغ", "kg", 1), ("kg", "kg", 1), ("جرام", "kg", .001), ("جم", "kg", .001),
          ("غ", "kg", .001), ("g", "kg", .001), ("مل", "l", .001), ("ml", "l", .001), ("لتر", "l", 1), ("ل", "l", 1),
          ("l", "l", 1), ("حبه", "pc", 1), ("pcs", "pc", 1), ("pc", "pc", 1)]
_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(" + "|".join(re.escape(u[0]) for u in _UNITS) + r")(?![\w؀-ۿ])", re.I)


def loose(s):
    """Arabic text folded so spelling variants match: hamzas, ta marbuta, diacritics, digits."""
    s = s.translate(_DIGITS).lower()
    for rx, to in _LOOSE:
        s = rx.sub(to, s)
    return s.strip()


def norm(s):
    """Product text folded for matching the same product across stores: loose spelling, no leading "ال", "256 gb" = "256gb"."""
    s = re.sub(r"(\d)\s+(gb|tb|mb)\b", r"\1\2", loose(s))
    return " ".join(w[2:] if w.startswith("ال") and len(w) > 4 else w for w in s.split())


def size_of(name):
    """(amount, unit) from a product name, e.g. "حليب ندى ٢ لتر" -> (2.0, "l"); (None, None) if none."""
    m = _SIZE.search(loose(name))
    if not m:
        return None, None
    word = m.group(2).lower()
    _, unit, mul = next(u for u in _UNITS if u[0] == word)
    return round(float(m.group(1)) * mul, 3), unit


_U = "|".join(re.escape(u[0]) for u in _UNITS)
_EACH = r"(?:حبات|حبه|قطع|قطعه|علب|علبه)?\s*"
# Quantity deals, read only from words printed in the name (no guessing). Each gives (units, price of one unit, label).
_DEALS = [
    # "9 + 3 مجانًا": the offer price buys the whole pack, free units included.
    (re.compile(r"(\d+)\s*\+\s*(\d+)\s*(?:[^\s\d]+\s*)?مجان"),
     lambda m, p: (int(m[1]) + int(m[2]), p / (int(m[1]) + int(m[2])),
                   f"{max(int(m[1]), int(m[2]))} + {min(int(m[1]), int(m[2]))} مجانًا")),
    # "4 بـ 12 ريال": the total is printed.
    (re.compile(r"(\d+)\s*" + _EACH + r"بـ?\s*(\d+(?:\.\d+)?)\s*(?:ريال|ر\.?\s?س|sar)"),
     lambda m, p: (int(m[1]), float(m[2]) / int(m[1]), f"{m[1]} بـ {m[2]} ريال")),
    # "4 حبات بسعر 2": the offer price is read as the price of one unit.
    (re.compile(r"(\d+)\s*" + _EACH + r"بسعر\s*(\d+)(?!\s*(?:ريال|ر\.?\s?س|\.\d))"),
     lambda m, p: (int(m[1]), p * int(m[2]) / int(m[1]), f"{m[1]} بسعر {m[2]}")),
    # "18 × 200 مل" or "160 جرام × 2": a multipack at the offer price.
    (re.compile(r"(\d+)\s*[×x]\s*\d+(?:\.\d+)?\s*(?:" + _U + r")(?![\w؀-ۿ])|\d+(?:\.\d+)?\s*(?:" + _U + r")\s*[×x]\s*(\d+)", re.I),
     lambda m, p: (int(m[1] or m[2]), p / int(m[1] or m[2]), _units(int(m[1] or m[2])))),
]


def _units(n):
    """Arabic count of pieces: حبتان، ٣–١٠ حبات، ١١ فأكثر حبة."""
    return "حبتان" if n == 2 else f"{n} حبات" if n <= 10 else f"{n} حبة"


def deal_of(name, price):
    """{"n": units, "per": price of one unit, "t": label} for a quantity deal in the name, or None."""
    s = loose(name)
    for rx, read in _DEALS:
        m = rx.search(s)
        if not m:
            continue
        n, per, label = read(m, price)
        if 2 <= n <= 200 and 0 < per < price + 1e-9:
            return {"n": n, "per": round(per, 2), "t": label}
    return None


def clean(raw, stores, src=""):
    """One raw offer checked and shaped for the site, or None when it is not usable."""
    try:
        price = float(raw["price"])
        was = float(raw["was"]) if raw.get("was") else None
    except (KeyError, TypeError, ValueError):
        return None
    name = " ".join(str(raw.get("name", "")).split())
    # A chain not in stores.json is kept only when the source says which cities it is in.
    if not name or not (raw.get("store") in stores or raw.get("cities")) or not 0 < price < 100000:
        return None
    amount, unit = size_of(name)
    sector = raw.get("sector") or (stores.get(raw["store"]) or {}).get("sector") or "supermarket"
    return {"name": name, "key": norm(name), "store": raw["store"], "price": round(price, 2), "sector": sector,
            "unit_price": {"v": round(price / amount, 2), "u": unit} if amount and sector != "electronics" else None,
            "promo": raw.get("promo", ""), "ai": bool(raw.get("ai")),
            "was": round(was, 2) if was and was > price else None, "size": amount, "unit": unit,
            "until": raw.get("until"), "url": raw.get("url", ""), "src": src, "cities": raw.get("cities"),
            "sn": raw.get("sn", ""), "cat": raw.get("cat", ""), "brand": brand_of(name, loose),
            "deal": deal_of(name, price)}


def cities_of(store, all_cities):
    c = store["cities"]
    return set(all_cities) if c == "all" else set(c.split())


def write(offers, stores, all_cities, failed, today):
    """One file per city: only stores with a branch there; a failed source keeps its offers from the last run."""
    out = DOCS / "offers"
    out.mkdir(exist_ok=True)
    seen = {}  # (cat, brand) -> offers across all cities, for docs/brands.json
    for city in all_cities:
        old = []
        path = out / f"{city}.json"
        if failed and path.exists():
            old = [o for o in json.loads(path.read_text("utf-8"))["offers"]
                   if o.get("src") in failed and not (o["until"] and o["until"] < today)]
        mine = [o for o in offers
                if (o["store"] not in stores or city in cities_of(stores[o["store"]], all_cities))
                and (not o["cities"] or city in o["cities"])
                and not (o["until"] and o["until"] < today)]
        rows = [{k: v for k, v in o.items() if k != "cities"} for o in mine] + old
        rows.sort(key=lambda o: (o["key"], o["price"]))
        atomic_write(path, json.dumps({"updated": today, "offers": rows}, ensure_ascii=False, separators=(",", ":")))
        for o in rows:
            if o.get("brand") in BY_ID:
                k = (o.get("cat") or "other", o["brand"])
                seen[k] = seen.get(k, 0) + 1
    cats = {}
    for (cat, bid), n in sorted(seen.items(), key=lambda kv: -kv[1]):
        cats.setdefault(cat, []).append({"id": bid, "ar": BY_ID[bid][0], "en": BY_ID[bid][1], "n": n})
    atomic_write(DOCS / "brands.json", json.dumps({"updated": today, "cats": cats}, ensure_ascii=False, separators=(",", ":")))


def main(what="all"):
    import sources
    stores = {s["id"]: s for s in json.loads((DOCS / "stores.json").read_text("utf-8"))}
    all_cities = [c["id"] for c in json.loads((DOCS / "cities.json").read_text("utf-8"))]
    today = datetime.date.today().isoformat()
    offers, failed = [], set()
    if what == "shelf":
        return run_shelf(today)
    for src, fetch in sources.build(today).items():
        try:
            got = [o for o in (clean(r, stores, src) for r in fetch()) if o]
            if not got:  # a changed page parses to nothing; treat it as broken, not as "no offers"
                raise ValueError("no offers parsed")
            offers += got
            print(f"{src}: {len(got)} offers")
        except Exception as e:  # one broken site must not stop the others
            failed.add(src)
            print(f"{src}: failed: {e}", file=sys.stderr)
    write(offers, stores, all_cities, failed, today)
    sources.save_track()
    if what == "all":
        run_shelf(today)


def run_shelf(today):
    try:
        import shelf
        print(f"shelf: {shelf.run(pathlib.Path(__file__).parent / 'cache' / 'shelf.json', today, site=DOCS, legacy=DOCS / 'shelf.json')} product pages read")
    except Exception as e:  # the catalogue is an extra: its failure must not undo the offers
        print(f"shelf: failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")  # "offers" (direct store pages), "shelf" (price catalogue) or both
