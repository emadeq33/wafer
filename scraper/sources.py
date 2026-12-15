"""One fetch function per source. Each returns raw offers in the shape described in wafer.py.

Sources come from stores_config.json: every source of every active store is read from the store's own official page
(fetchers/), unchanged flyers are skipped (last_processed.json), and flyers/page text are read by ai_extractor.
Stores whose site refuses bots (403) are listed as "blocked" and are never bypassed."""
import datetime
import json
import pathlib

import ai_extractor
import fetchers
from shelf import atomic_write

HERE = pathlib.Path(__file__).parent
CONFIG = HERE / "stores_config.json"
TRACK = HERE / "last_processed.json"
KEEP_DAYS = {"rows": 7, "image": 14, "text": 14}  # offers without a printed end date stay this long


def load_config(path=CONFIG):
    """[(sector, store)] for every store, each store with its sectors' name filled in."""
    cfg = json.loads(path.read_text("utf-8"))
    return [(sector, s) for sector, stores in cfg.items() if not sector.startswith("_") for s in stores]


def _track(path=TRACK):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def make_source(sector, store, src, track, today):
    """A fetch function for one source of one store."""
    key = src.get("url") or (src.get("urls") or src.get("pdf_urls") or [""])[0]
    cities = src.get("cities") or (None if store["cities"] == "all" else store["cities"])
    meta = {"store": store["id"], "store_ar": store["ar"], "sector": sector, "cities": cities, "url": key}

    def fetch():
        docs = fetchers.fetch(src)
        if not docs:
            raise RuntimeError("nothing to read at " + key)
        out = [dict(r, **{k: meta[k] for k in ("store", "sector", "cities")}, sn=store["ar"], was=None, until=_until(today, "rows"), promo="")
               for d in docs if d["kind"] == "rows" for r in d["data"]]
        ai_docs = [d for d in docs if d["kind"] != "rows"]
        if ai_docs:
            h = fetchers.digest(ai_docs)
            if track.get(key, {}).get("hash") == h:
                if not out:
                    raise RuntimeError("unchanged since " + track[key]["at"])  # not an error: the offers from the last run stay
            else:
                got = ai_extractor.extract(ai_docs, meta)
                for r in got:
                    r["until"] = r["until"] or _until(today, ai_docs[0]["kind"])
                out += got
                if got:
                    track[key] = {"hash": h, "at": today}
        return out
    return fetch


def _until(today, kind):
    return (datetime.date.fromisoformat(today) + datetime.timedelta(days=KEEP_DAYS[kind])).isoformat()


def build(today, config=None, track=None):
    """{source id: fetch function} for every source of every active store."""
    track = _track() if track is None else track
    ALL.clear()
    for sector, store in config or load_config():
        if store["status"] != "active":
            continue
        for i, src in enumerate(store["sources"]):
            ALL[f"direct:{store['id']}:{i}"] = make_source(sector, store, src, track, today)
    STATE["track"] = track
    return ALL


def save_track():
    atomic_write(TRACK, json.dumps(STATE["track"], ensure_ascii=False, indent=1, sort_keys=True))


ALL = {}  # source id -> fetch function, filled by build()
STATE = {"track": {}}
