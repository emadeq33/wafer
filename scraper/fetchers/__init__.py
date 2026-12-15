"""Two ways to read a store's own offers page, picked per source in stores_config.json:
  pdf_flyer  - the flyer PDF linked from the store's flyer page, one image per page (ai_extractor reads them)
  web_offers - the offers page itself: product data the page already carries (JSON-LD) first, page text otherwise
A fetcher returns documents: {"kind": "rows"|"text"|"image", "data": ..., "label": str}; nothing when the page has none."""
import hashlib
import json

from . import pdf_flyer, web_offers

FETCHERS = {"pdf_flyer": pdf_flyer.fetch, "web_offers": web_offers.fetch}


def fetch(source):
    return FETCHERS[source["kind"]](source)


def digest(docs):
    """One hash of everything a source returned: unchanged content means nothing to read again."""
    h = hashlib.sha256()
    for d in docs:
        h.update(d["data"] if isinstance(d["data"], bytes) else json.dumps(d["data"], ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()
