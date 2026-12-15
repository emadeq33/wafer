import json
import tempfile
import pathlib
import unittest

import wafer

STORES = {"lulu": {"id": "lulu", "cities": "riyadh jeddah"}, "panda": {"id": "panda", "cities": "all"}}
CITIES = ["riyadh", "madinah"]


class Wafer(unittest.TestCase):
    def test_loose_and_size(self):
        self.assertEqual(wafer.loose("حليب ندى ٢ لتر"), "حليب ندي 2 لتر")
        self.assertEqual(wafer.size_of("حليب ندى ٢ لتر"), (2.0, "l"))
        self.assertEqual(wafer.size_of("لبن المراعي 500 مل"), (0.5, "l"))
        self.assertEqual(wafer.size_of("دجاج ساديا 1200 جم"), (1.2, "kg"))
        self.assertEqual(wafer.size_of("موز"), (None, None))

    def test_quantity_deals(self):
        d = wafer.deal_of
        self.assertEqual(d("ورق حمام كلينكس ٩ + ۳ رول مجاناً", 24), {"n": 12, "per": 2.0, "t": "9 + 3 مجانًا"})
        self.assertEqual(d("كلينكس 3+9 مجانا", 24)["t"], "9 + 3 مجانًا")  # free part is the smaller number
        self.assertEqual(d("بيبسي 4 بـ 12 ريال", 12), {"n": 4, "per": 3.0, "t": "4 بـ 12 ريال"})
        self.assertEqual(d("صابون 4 حبات بسعر 2", 5), {"n": 4, "per": 2.5, "t": "4 بسعر 2"})
        self.assertEqual(d("حليب المراعي ۱۸ × ۲۰۰ مل", 25.99), {"n": 18, "per": 1.44, "t": "18 حبة"})
        self.assertEqual(d("زبادي ١٦٠ جرام × ٢", 9), {"n": 2, "per": 4.5, "t": "حبتان"})
        self.assertEqual(d("المراعي حليب مبخر 6×170غ", 10)["t"], "6 حبات")
        self.assertIsNone(d("حليب ندى ٢ لتر", 9))
        self.assertIsNone(d("خصم 33 %", 9))
        self.assertEqual(wafer.clean({"name": "بيبسي 4 بـ 12 ريال", "store": "panda", "price": 12}, STORES)["deal"]["per"], 3.0)

    def test_brand(self):
        from brands import brand_of
        self.assertEqual(brand_of("لبنة، الصافي، ٤٠٠ جرام", wafer.loose), "al-safi")
        self.assertEqual(brand_of("حبة رضوي دجاج ناجت", wafer.loose), "radwa")  # ى/ي folded
        self.assertEqual(brand_of("Pepsi 6 x 330ml", wafer.loose), "pepsi")
        self.assertEqual(brand_of("ماء جوز الهند", wafer.loose), "")
        self.assertEqual(brand_of("دوفي", wafer.loose), "")  # whole words only

    def test_shelf_merge_by_barcode_and_carry_over(self):
        import shelf
        rows = [{"store": "panda", "b": shelf.barcode("06281016100110"), "n": "تي شوب بسكويت", "br": "", "c": "", "i": "", "price": 2.0, "was": None, "url": shelf.PREFIX["panda"] + "a"},
                {"store": "tamimi", "b": shelf.barcode("6281016100110"), "n": "Teashop", "br": "", "c": "", "i": "", "price": 1.5, "was": 2.0, "url": shelf.PREFIX["tamimi"] + "b"}]
        items = shelf.merge(rows, today="2026-12-10")
        d = shelf._day("2026-12-10")
        self.assertEqual(len(items), 1)  # same barcode, leading zero ignored
        self.assertEqual(items[0]["p"], {"panda": [2.0, 0, d], "tamimi": [1.5, 2.0, d]})
        # next day Tamimi's page fails: its old price stays (with its old day), Panda's is replaced
        new = shelf.merge([dict(rows[0], price=2.5)], shelf.unpack(shelf.pack(items)), today="2026-12-11")
        self.assertEqual(new[0]["p"], {"panda": [2.5, 0, d + 1], "tamimi": [1.5, 2.0, d]})
        # four days without reading Tamimi: its price is dropped
        late = shelf.merge([dict(rows[0], price=2.5)], shelf.unpack(shelf.pack(new)), today="2026-12-14")
        self.assertEqual(set(late[0]["p"]), {"panda"})
        self.assertEqual(shelf.barcode("abc"), "")
        self.assertEqual(shelf._unescape("Honey \u0026 Almond"), "Honey & Almond")

    def test_clean_rejects_bad_rows(self):
        self.assertIsNone(wafer.clean({"name": "x", "store": "nope", "price": 3}, STORES))
        self.assertIsNone(wafer.clean({"name": "x", "store": "lulu", "price": "abc"}, STORES))
        self.assertIsNone(wafer.clean({"name": "", "store": "lulu", "price": 3}, STORES))
        o = wafer.clean({"name": "حليب", "store": "lulu", "price": 5, "was": 4}, STORES)
        self.assertIsNone(o["was"])  # a "was" below the price is not a discount

    def test_city_files_skip_stores_without_branches(self):
        with tempfile.TemporaryDirectory() as d:
            wafer.DOCS = pathlib.Path(d)
            offers = [wafer.clean({"name": "حليب ندى ٢ لتر", "store": s, "price": p}, STORES, src) for s, p, src in (("lulu", 9, "direct:lulu:0"), ("panda", 10, "panda"))]
            offers.append(wafer.clean({"name": "قديم", "store": "panda", "price": 1, "until": "2000-01-01"}, STORES))
            wafer.write(offers, STORES, CITIES, set(), "2026-12-08")
            madinah = json.loads((wafer.DOCS / "offers/madinah.json").read_text("utf-8"))["offers"]
            riyadh = json.loads((wafer.DOCS / "offers/riyadh.json").read_text("utf-8"))["offers"]
            self.assertEqual([o["store"] for o in madinah], ["panda"])  # no Lulu in Madinah, expired offer gone
            self.assertEqual([o["store"] for o in riyadh], ["lulu", "panda"])  # cheapest first
            self.assertEqual(json.loads((wafer.DOCS / "brands.json").read_text("utf-8"))["cats"], {"other": [{"id": "nada", "ar": "ندى", "en": "Nada", "n": 3}]})
            # The source that carried Lulu fails next day: its offers stay, Panda's are replaced.
            wafer.write([], STORES, CITIES, {"direct:lulu:0"}, "2026-12-09")
            riyadh = json.loads((wafer.DOCS / "offers/riyadh.json").read_text("utf-8"))["offers"]
            self.assertEqual([o["store"] for o in riyadh], ["lulu"])

    def test_shelf_ninja_and_hungerstation(self):
        import shelf
        page = ('<a href="/sa/ar/product/almarai-laban-180-ml-1212">x</a>'
                '{\\"isAvailable\\":true,\\"nameAr\\":\\"المراعي لبن 180 مل\\",\\"productId\\":\\"1212\\",\\"originalPriceCents\\":250,'
                '\\"medias\\":[{\\"url\\":\\"https://img/A1/6281007023122_1.png\\"}],\\"name\\":\\"Almarai Laban\\",\\"priceCents\\":200,\\"isFeatured\\":false}'
                '{\\"isAvailable\\":false,\\"nameAr\\":\\"غير متوفر\\",\\"productId\\":\\"9\\",\\"priceCents\\":100,\\"isFeatured\\":false}')
        [r] = shelf.parse_ninja(page, "brand")
        self.assertEqual((r["b"], r["n"], r["price"], r["was"]), ("6281007023122", "المراعي لبن 180 مل Almarai Laban", 2.0, 2.5))
        self.assertEqual(r["url"], "https://ananinja.com/sa/ar/product/almarai-laban-180-ml-1212")
        hs = '<script type="application/ld+json">{"@type":"Product","name":"حليب 2لتر","offers":{"price":"12.5"}}</script>'
        r = shelf.parse_hungerstation(hs, "https://hungerstation.com/sa-ar/hmarket/product/%d8%ad-8PB")
        self.assertEqual((r["price"], r["url"]), (12.5, "https://hungerstation.com/sa-ar/hmarket/product/ح-8PB"))

    def test_shelf_same_name_join(self):
        import shelf
        it = lambda s, n, p: {"b": "", "n": n, "br": "", "c": "", "i": "", "p": {s: [p, 0]}, "u": {s: s + n}}
        got = shelf.same_name([it("hungerstation", "نادك زيت زيتون بكر ممتاز عضوي 1لتر", 54.01),
                               it("panda", "نادك زيت زيتون عضوي بكر ممتاز عصرة أولى عبوة 1لتر", 70.5),
                               it("panda", "نادك زيت زيتون عضوي بكر ممتاز 4لتر", 272.99),   # other size
                               it("ninja", "ندى زبادي يوناني 3×160 جم", 9.5),
                               it("hungerstation", "ندى زبادي يوناني 6×160 جم", 18)])          # other pack
        self.assertEqual(sorted(len(x["p"]) for x in got), [1, 1, 1, 2])

    def test_same_name_refuses_doubtful_joins(self):
        import shelf
        it = lambda s, n, p, br="": {"b": "", "n": n, "br": br, "c": "", "i": "", "p": {s: [p, 0]}, "u": {s: s + n}}
        # same words and size, but prices 5x apart, or two known and different brands: stay apart
        far = shelf.same_name([it("hungerstation", "نادك زيت زيتون بكر ممتاز عضوي 1لتر", 10), it("panda", "نادك زيت زيتون بكر ممتاز عضوي 1لتر", 50)])
        self.assertEqual(len(far), 2)
        brands = shelf.same_name([it("hungerstation", "نادك زيت زيتون بكر ممتاز عضوي 1لتر", 54, "نادك"), it("panda", "نادك زيت زيتون بكر ممتاز عضوي 1لتر", 55, "المراعي")])
        self.assertEqual(len(brands), 2)

    def test_robots_and_pace(self):
        import shelf
        shelf._ROBOTS["http://x.test"] = None
        self.assertTrue(shelf.allowed("http://x.test/a"))
        shelf._slow_down("x.test", 0)
        self.assertGreaterEqual(shelf._PACE["x.test"]["gap"], 0.25)
        shelf._speed_up("x.test")
        self.assertLess(shelf._PACE["x.test"]["gap"], 0.25)

    def test_norm_merges_spellings_across_stores(self):
        self.assertEqual(wafer.norm("الحليب المراعي ١ لتر"), wafer.norm("حليب مراعي 1 لتر"))
        self.assertEqual(wafer.norm("Apple iPhone 16 Pro 256 GB"), wafer.norm("apple iphone 16 pro 256GB"))
        self.assertEqual(wafer.norm("أرز بسمتي"), wafer.norm("ارز بسمتي"))

    def test_clean_sector_and_unit_price(self):
        stores = {"nahdi": {"id": "nahdi", "cities": "all", "sector": "pharmacy"}, "jarir": {"id": "jarir", "cities": "all", "sector": "electronics"}}
        a = wafer.clean({"name": "كريم 40 مل", "store": "nahdi", "price": 20}, stores)
        self.assertEqual((a["sector"], a["unit_price"]), ("pharmacy", {"v": 500.0, "u": "l"}))
        b = wafer.clean({"name": "iPhone 16 Pro 256GB", "store": "jarir", "price": 4000, "promo": "تقسيط 0%"}, stores)
        self.assertEqual((b["sector"], b["unit_price"], b["promo"]), ("electronics", None, "تقسيط 0%"))

    def test_web_offers_reads_json_ld_products(self):
        from fetchers import web_offers
        html = ('<script type="application/ld+json">{"@type":"CollectionPage","mainEntity":{"@type":"ItemList","itemListElement":['
                '{"item":{"@type":"Product","name":"كريم  40 مل","url":"https://x.test/p/1","gtin13":123,"brand":{"name":"افين"},"offers":{"price":64.29}}},'
                '{"item":{"@type":"Product","name":"بلا سعر","url":"https://x.test/p/2","offers":{}}}]}}</script>')
        rows = web_offers.jsonld_rows(html, "https://x.test/")
        self.assertEqual(rows, [{"name": "كريم 40 مل", "price": 64.29, "url": "https://x.test/p/1", "gtin": "123", "brand": "افين"}])
        self.assertEqual(web_offers.jsonld_rows("<p>no data</p>", "https://x.test/"), [])

    def test_pdf_links_and_digest(self):
        from fetchers import pdf_flyer, digest
        html = '<a href="/f/week1.pdf?x=1&amp;y=2">a</a><a href="https://c.test/vat.PDF">b</a><a href="/f/week1.pdf?x=1&amp;y=2">dup</a>'
        self.assertEqual(pdf_flyer.pdf_links(html, "https://s.test/flyers"), ["https://s.test/f/week1.pdf?x=1&y=2", "https://c.test/vat.PDF"])
        self.assertEqual(pdf_flyer.pdf_links(html, "https://s.test/", match="week"), ["https://s.test/f/week1.pdf?x=1&y=2"])
        # the link may sit in a script or data attribute, not only an href (Danube, Othaim)
        self.assertEqual(pdf_flyer.pdf_links('<div data-doc="https://c.test/b/9/x.pdf?1"></div><script>var u="//d.test/Supermarkets.pdf";</script>', "https://s.test/"),
                         ["https://c.test/b/9/x.pdf?1", "https://d.test/Supermarkets.pdf"])
        d = [{"kind": "image", "data": b"abc", "label": "l"}]
        self.assertEqual(digest(d), digest([{"kind": "image", "data": b"abc", "label": "other"}]))
        self.assertNotEqual(digest(d), digest([{"kind": "image", "data": b"abd", "label": "l"}]))

    def test_ai_extractor_checks_every_field(self):
        import types
        import ai_extractor as ai
        O = lambda **k: types.SimpleNamespace(**{"product_name": "حليب المراعي 1 لتر", "price": 6.5, "original_price": None, "valid_until": None, "promo_note": None, **k})
        src = {"store": "nahdi", "store_ar": "النهدي", "sector": "pharmacy", "cities": None, "url": "u"}
        self.assertEqual(ai.to_raw(O(original_price=8, valid_until="2026-12-31", promo_note="خصم 20%"), src)["was"], 8)
        self.assertIsNone(ai.to_raw(O(price=0), src))
        self.assertIsNone(ai.to_raw(O(original_price=5), src)["was"])               # not a discount
        self.assertIsNone(ai.to_raw(O(valid_until="الخميس"), src)["until"])          # only a real date
        self.assertIsNotNone(ai.to_raw(O(), src, text="عرض حليب المراعي 1 لتر بسعر 6.5"))
        self.assertIsNone(ai.to_raw(O(product_name="حليب المراعي ذهبي 1 لتر"), src, text="حليب المراعي 1 لتر"))  # "ذهبي" is not in the page

    def test_direct_sources_rows_unchanged_and_ai(self):
        import sources, fetchers
        store = {"id": "nahdi", "ar": "النهدي", "cities": "all", "status": "active", "sources": [{"kind": "web_offers", "url": "u"}]}
        row = {"name": "كريم", "price": 5.0, "url": "https://x/1", "gtin": "", "brand": ""}
        fake = lambda src: [{"kind": "rows", "data": [row], "label": "u"}]
        old = fetchers.FETCHERS["web_offers"]
        fetchers.FETCHERS["web_offers"] = fake
        try:
            fns = sources.build("2026-12-16", [("pharmacy", store)], {})
            got = fns["direct:nahdi:0"]()
            self.assertEqual((got[0]["store"], got[0]["sector"], got[0]["until"]), ("nahdi", "pharmacy", "2026-12-23"))
            # a flyer whose hash is already recorded is not read again (and its old offers stay: it raises, wafer.main keeps them)
            img = [{"kind": "image", "data": b"png", "label": "u#page=1"}]
            fetchers.FETCHERS["web_offers"] = lambda src: img
            track = {"u": {"hash": fetchers.digest(img), "at": "2026-12-15"}}
            with self.assertRaises(RuntimeError):
                sources.build("2026-12-16", [("pharmacy", store)], track)["direct:nahdi:0"]()
        finally:
            fetchers.FETCHERS["web_offers"] = old

    def test_config_is_complete(self):
        import sources
        cfg = sources.load_config()
        self.assertEqual({s for s, _ in cfg}, {"supermarket", "pharmacy", "electronics"})
        ids = {s["id"] for _, s in cfg}
        for want in ("panda", "othaim", "danube", "tamimi", "bindawood", "carrefour", "lulu", "almazraa", "sadhan", "manuel", "nahdi", "aldawaa",
                     "whites", "boots", "jarir", "extra", "shatta", "almuneef", "electro", "noonoffers"):
            self.assertIn(want, ids)
        stores = {s["id"] for s in json.loads((pathlib.Path(__file__).resolve().parent.parent / "docs" / "stores.json").read_text("utf-8"))}
        for _, s in cfg:
            self.assertIn(s["status"], ("active", "needs-api", "blocked", "unverified"))
            if s["status"] == "active":
                self.assertTrue(s["sources"] and s["id"] in stores)   # an active store must exist in stores.json
            else:
                self.assertEqual(s["sources"], [])                    # nothing is fetched from a store that is not verified

if __name__ == "__main__":
    unittest.main()
