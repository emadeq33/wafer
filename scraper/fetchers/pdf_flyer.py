"""Flyer PDFs: find the PDF links on the store's flyer page (or use the pdf_url list), download each (robots-checked, polite pace)
and turn every page into a 200 DPI PNG with PyMuPDF."""
import re
import urllib.parse

import shelf

DPI = 200
MAX_BYTES = 40 * 1024 * 1024
MAX_PAGES = 40  # per PDF: keeps a run inside the free AI quota


def pdf_links(html, base, match=None):
    found = []
    for href in re.findall(r'href="([^"#]+?\.pdf[^"]*)"', html, re.I):
        url = urllib.parse.urljoin(base, href.replace("&amp;", "&"))
        if url not in found and (not match or re.search(match, url, re.I)):
            found.append(url)
    return found


def render(pdf_bytes, max_pages=MAX_PAGES):
    import pymupdf  # PyMuPDF: only needed when a flyer is really read
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [doc[i].get_pixmap(dpi=DPI).tobytes("png") for i in range(min(len(doc), max_pages))]


def fetch(source):
    urls = list(source.get("pdf_urls") or [])
    if not urls and source.get("url"):
        html = shelf._get(source["url"])
        urls = pdf_links(html, source["url"], source.get("match"))[: source.get("latest", 2)] if html else []
    docs = []
    for url in urls:
        data = shelf._get(url, raw=True, limit=MAX_BYTES)
        if not data or not data.startswith(b"%PDF"):
            continue
        for n, png in enumerate(render(data, source.get("max_pages", MAX_PAGES)), 1):
            docs.append({"kind": "image", "data": png, "label": f"{url}#page={n}"})
    return docs
