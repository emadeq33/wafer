"""Gemini Flash reads flyer page images and page text into offers (google-genai, structured output).
Strict grounding: the prompt forbids guessing, every number is checked here, and for page text each word of a
product name must be in the text. Only public flyer pages leave this machine, never user data.
The free tier is limited: 4 s between requests and at most GEMINI_MAX_CALLS (default 150) requests per run."""
import datetime
import os
import re
import time

import wafer

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")  # 2.5-flash returns 404 for new keys (Dec 2026)
PAUSE = 4
SECTORS = ("supermarket", "pharmacy", "electronics")
_calls = 0

PROMPT = (
    "You read one page of a Saudi store's offers flyer or offers web page. Return every product that has a printed price. "
    "Copy product names exactly as printed in Arabic or English; for supermarkets and pharmacies keep the weight or size, "
    "for electronics keep the model and capacity (e.g. iPhone 16 Pro 256GB). price is the current offer price in riyals. "
    "original_price only if the page prints a price before discount. promo_note is the printed offer text (e.g. 1+1 free, 30% off, 0% instalments). "
    "valid_until is the printed end date as YYYY-MM-DD, otherwise null. city only if the page names one. "
    "Never guess, translate, infer or complete anything that is not printed; skip any product whose price you cannot read clearly.")


def _models():
    from typing import Literal, Optional
    from pydantic import BaseModel

    class Offer(BaseModel):
        sector: Literal["supermarket", "pharmacy", "electronics"]
        store: str
        city: Optional[str] = None
        product_name: str
        brand: Optional[str] = None
        price: float
        original_price: Optional[float] = None
        promo_note: Optional[str] = None
        valid_until: Optional[str] = None

    class Page(BaseModel):
        offers: list[Offer]
    return Page


def _client():
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    from google import genai
    return genai.Client(api_key=key)


def _ask(client, doc):
    from google.genai import types
    part = types.Part.from_bytes(data=doc["data"], mime_type=doc.get("mime", "image/png")) if doc["kind"] == "image" else doc["data"]
    resp = client.models.generate_content(model=MODEL, contents=[PROMPT, part], config=types.GenerateContentConfig(
        response_mime_type="application/json", response_schema=_models(), temperature=0))
    return resp.parsed.offers if resp.parsed else []


def to_raw(o, source, text=None):
    """One extracted offer as a raw offer for wafer.clean, or None when a check fails."""
    name = " ".join(str(o.product_name).split())
    try:
        price = float(o.price)
    except (TypeError, ValueError):
        return None
    if not name or not 0 < price < 100000:
        return None
    if text is not None:  # grounded in text: every word of the name must be in the page
        have = wafer.loose(text)
        if not all(w in have for w in wafer.loose(name).split() if len(w) > 1):
            return None
    was = float(o.original_price) if o.original_price and o.original_price > price else None
    until = o.valid_until if o.valid_until and re.fullmatch(r"\d{4}-\d{2}-\d{2}", o.valid_until) else None
    return {"name": name, "store": source["store"], "sn": source["store_ar"], "sector": source["sector"], "price": price, "was": was,
            "until": until, "url": source["url"], "promo": (o.promo_note or "").strip(), "cities": source["cities"], "ai": True}


def extract(docs, source, client=None):
    """Raw offers from image and text documents; documents of kind "rows" are not for the model."""
    global _calls
    client = client or _client()
    cap = int(os.environ.get("GEMINI_MAX_CALLS", "150"))
    out = []
    fails = 0
    for doc in docs:
        if doc["kind"] == "rows":
            continue
        if fails >= 3:  # a wrong key, model or quota fails every page: stop instead of burning the budget
            print("ai: 3 failures in a row, rest of this source skipped")
            break
        if _calls >= cap:
            print(f"ai: call budget of {cap} used, rest waits for tomorrow")
            break
        _calls += 1
        try:
            found = _ask(client, doc)
            fails = 0
        except Exception as e:
            fails += 1
            print(f"ai: {doc['label']}: {type(e).__name__}: {str(e)[:300]}")
            found = []
        finally:
            time.sleep(PAUSE)
        for o in found:
            r = to_raw(o, dict(source, url=doc["label"].split("#")[0]), doc["data"] if doc["kind"] == "text" else None)
            if r:
                out.append(r)
    return out
