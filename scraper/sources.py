"""One fetch function per source. Each returns raw offers in the shape described in wafer.py.

Store sites were checked on 2026-12-08: Panda (429) and Carrefour (403) refuse plain requests, BinDawood did not
answer, and Tamimi, Danube, Lulu and Othaim load their prices with JavaScript. D4D serves real flyer offers per
city as plain HTML and its robots.txt allows everything, so it is the source. Its prices are read from the flyers
by D4D (it says so on every product), so the site links each offer to its D4D page.
"""
import html
import json
import os
import pathlib
import re
import time
import urllib.request

UA = "WaferBot/1.0 (+https://emadeq33.github.io/wafer/)"
BASE = "https://d4donline.com/ar/saudi-arabia"
# Page titles, not names, so a better name_from_title applies without fetching the pages again.
CACHE = pathlib.Path(__file__).with_name("d4d_titles.json")

# D4D city pages and the site's city each one belongs to.
D4D_CITIES = {"riyadh": "riyadh", "jeddah": "jeddah", "mecca": "makkah", "taif": "taif", "medina": "madinah",
              "yanbu": "yanbu", "dammam": "dammam", "al-khobar": "dammam", "al-hasa": "ahsa", "jubail": "jubail",
              "hafar-al-batin": "hafr", "buraidah": "buraidah", "unayzah": "buraidah", "abha": "abha",
              "khamis-mushait": "abha", "tabuk": "tabuk", "hail": "hail", "arar": "arar", "jazan": "jazan",
              "najran": "najran", "al-bahah": "bahah", "sakaka": "sakaka"}
# D4D product categories (ids from its category menu) and the site's category for each.
D4D_CATS = {37: "produce", 4: "produce", 40: "dairy", 71: "dairy", 72: "dairy", 114: "dairy", 117: "dairy",
            42: "meat", 124: "meat", 6: "meat", 38: "pantry", 39: "pantry", 48: "pantry", 54: "pantry",
            60: "pantry", 43: "pantry", 67: "drinks", 68: "drinks", 95: "care", 93: "care", 97: "care",
            44: "care", 55: "clean", 51: "clean", 47: "clean"}
# Chains in stores.json, matched by a word of D4D's Arabic name; other chains keep D4D's own name.
ALIAS = {"لولو": "lulu", "التميمي": "tamimi", "الدانوب": "danube", "داود": "bindawood", "العثيم": "othaim",
         "بنده": "panda", "كارفور": "carrefour", "الراية": "raya", "السدحان": "sadhan"}

_AR = re.compile("[؀-ۿ]")
_LAT = re.compile("[A-Za-z]")
_LETTER = re.compile("[ء-ي]")
# Urdu letters and Indian scripts: D4D's multilingual category label, which stands in when it has no name.
_FOREIGN = re.compile("[ٹپچڈژگںھہےऀ-෿]")
_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")


def num(s):
    """"ر.س ٧,٤٩٩.٠٠" -> 7499.0; None when there is no number."""
    m = re.search(r"\d+(?:\.\d+)?", s.translate(_DIG).replace(",", "").replace("٬", ""))
    return float(m.group()) if m else None


def name_from_title(title, store_ar):
    """D4D page titles are the flyer text read by machine, then D4D's clean name (Arabic and English), then the
    store. The clean Arabic name is the last run of words without Latin letters before the store; None if unclear."""
    toks = title.split(" — ")[0].split()
    st = store_ar.split()
    if st and toks[-len(st):] == st:
        toks = toks[:-len(st)]
    while toks and not _AR.search(toks[-1]):  # the English name and the store's English name
        toks.pop()
    run = []
    while toks and not _LAT.search(toks[-1]):
        run.insert(0, toks.pop())
    if any(_FOREIGN.search(t) for t in run):
        return None
    run = [t for t in run[-14:] if not re.fullmatch(r"[\d.,#%/-]{5,}", t.translate(_DIG))]  # flyer item codes
    while run and not _LETTER.search(run[0]):  # prices and marks left over from the flyer text
        run.pop(0)
    # shortcut: a long run may still start with flyer words; trim further if names look noisy
    return " ".join(run) if sum(bool(_LETTER.search(t)) for t in run) >= 2 else None


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
        finally:
            time.sleep(0.4)  # polite pace


def _cards(page):
    for c in re.split(r'(?=<a [^>]*class="product-card")', page)[1:]:
        g = lambda rx: (lambda m: html.unescape(m.group(1)).strip() if m else "")(re.search(rx, c, re.S))
        yield {"href": g(r'href="([^"]+)"'), "id": g(r'data-product-id="(\d+)"'), "store": g(r'data-pic-desc="([^"]*)"'),
               "img": g(r'data-image-tr="([^"]*)"'), "price": num(g(r'product-amount">(.*?)</p>')),
               "was": num(g(r'sub_txt">(.*?)</p>'))}


def _product(url):
    """(page title, valid until) from a D4D product page."""
    page = _get(url)
    title = html.unescape(re.search(r"<title>(.*?)</title>", page, re.S).group(1))
    m = re.search(r'"priceValidUntil":\s*"(\d{4}-\d{2}-\d{2})"', page)
    return " ".join(title.split()), m.group(1) if m else None


def _ai_names(cache, ids, store_of):
    """DeepSeek cleans product names out of flyer page titles. It may only COPY words from the title, in order:
    anything else is dropped here and the plain parser's name is used. Prices never go through it.
    Needs the DEEPSEEK_API_KEY secret; without it nothing is sent. Only public flyer titles leave this machine."""
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    todo = [i for i in ids if len(cache[i]) < 3]
    if not key or not todo:
        return
    done = bad = 0
    for k in range(0, len(todo), 40):
        batch = todo[k:k + 40]
        ask = [{"id": i, "title": cache[i][0], "store": store_of[i]} for i in batch]
        body = {"model": "deepseek-chat", "temperature": 0, "response_format": {"type": "json_object"}, "messages": [
            {"role": "system", "content": "Each item is a supermarket flyer page title. Return JSON {\"names\": {id: name}}. "
             "name = the product name only, copied exactly from the title: same words, same order, nothing added, "
             "without the store name, price, dates or marketing words. Use \"\" when the title has no product name."},
            {"role": "user", "content": json.dumps(ask, ensure_ascii=False)}]}
        try:
            req = urllib.request.Request("https://api.deepseek.com/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": "Bearer " + key, "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                names = json.loads(json.loads(r.read())["choices"][0]["message"]["content"])["names"]
        except Exception:
            bad += len(batch)  # not cached: asked again next run
            continue
        for i in batch:
            n = " ".join(str(names.get(i, "")).split())
            t, w = cache[i][0].split(), n.split()
            ok = bool(w) and any(t[s:s + len(w)] == w for s in range(len(t) - len(w) + 1))  # strict grounding: a copy of the title
            cache[i] = cache[i][:2] + [n if ok else ""]
            done += 1
    print(f"deepseek: {done} titles read, {bad} not asked (error)")


def d4d():
    today = time.strftime("%Y-%m-%d")
    cache = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {}
    cache = {k: v for k, v in cache.items() if not v[1] or v[1] >= today}
    pending, errors = [], 0
    for slug, city in D4D_CITIES.items():
        for cat_id, cat in D4D_CATS.items():
            try:
                cards = list(_cards(_get(f"{BASE}/{slug}/products/{cat_id}/url-fragment")))
            except Exception:
                errors += 1
                continue
            for c in cards:
                if not c["price"] or not c["href"]:
                    continue
                if c["id"] not in cache:
                    try:
                        cache[c["id"]] = list(_product(c["href"]))
                    except Exception:
                        errors += 1
                        continue
                pending.append((c, cat, city))
    _ai_names(cache, {c["id"] for c, _, _ in pending}, {c["id"]: c["store"] for c, _, _ in pending})
    out = []
    for c, cat, city in pending:
        title, until = cache[c["id"]][:2]
        name = (cache[c["id"]][2:3] or [""])[0] or name_from_title(title, c["store"])
        if not name:
            continue
        store = next((v for k, v in ALIAS.items() if k in c["store"]), "d4d:" + c["store"])
        out.append({"name": name, "store": store, "sn": c["store"], "price": c["price"], "was": c["was"],
                    "until": until, "url": c["href"], "cat": cat, "cities": [city]})
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), "utf-8")
    print(f"d4d: {len(out)} rows, {errors} failed requests, {len(cache)} cached products")
    return out


ALL = {"d4d": d4d}
