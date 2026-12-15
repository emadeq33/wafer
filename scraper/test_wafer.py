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
            offers = [wafer.clean({"name": "حليب ندى ٢ لتر", "store": s, "price": p}, STORES, src) for s, p, src in (("lulu", 9, "d4d"), ("panda", 10, "panda"))]
            offers.append(wafer.clean({"name": "قديم", "store": "panda", "price": 1, "until": "2000-01-01"}, STORES))
            wafer.write(offers, STORES, CITIES, set(), "2026-12-08")
            madinah = json.loads((wafer.DOCS / "offers/madinah.json").read_text("utf-8"))["offers"]
            riyadh = json.loads((wafer.DOCS / "offers/riyadh.json").read_text("utf-8"))["offers"]
            self.assertEqual([o["store"] for o in madinah], ["panda"])  # no Lulu in Madinah, expired offer gone
            self.assertEqual([o["store"] for o in riyadh], ["lulu", "panda"])  # cheapest first
            self.assertEqual(json.loads((wafer.DOCS / "brands.json").read_text("utf-8"))["cats"], {"other": [{"id": "nada", "ar": "ندى", "en": "Nada", "n": 3}]})
            # The D4D source (which carried Lulu) fails next day: its offers stay, Panda's are replaced.
            wafer.write([], STORES, CITIES, {"d4d"}, "2026-12-09")
            riyadh = json.loads((wafer.DOCS / "offers/riyadh.json").read_text("utf-8"))["offers"]
            self.assertEqual([o["store"] for o in riyadh], ["lulu"])

    def test_d4d_parsing(self):
        import sources
        self.assertEqual(sources.num("ر.س ٧,٤٩٩.٠٠"), 7499.0)
        self.assertEqual(sources.num("ر.س ١٧٫٩٩"), 17.99)
        self.assertIsNone(sources.num(""))
        tail = " — Al Madina Hypermarket مملكة العربية السعودية - الرياض | في دي٤دي"
        cases = [
            ("powder 0 % nadec حليب مجفف وررر # 49.95 milk full fat 12 x 1 liter حليب نادك ١ لتر كرتون ١٢ حبة al hussain top up الحسين توب أب" + tail,
             "الحسين توب أب", "حليب نادك ١ لتر كرتون ١٢ حبة"),
            ("no powder full fat 1l full fat المراعي حليب طويل الأجل ١٤ لتر almarai uht milk ff 4x1l al madina hypermarket المدينة هايبرماركت" + tail,
             "المدينة هايبرماركت", "المراعي حليب طويل الأجل ١٤ لتر"),
            ("18 tails صافيو حليب طويل الأجل بنكهات متنوعة (۱۸) * ١٨٥ مل) safio uht flavoured milk assorted 18 x 185ml aljazera shopping center أسواق الجزيرة" + tail,
             "أسواق الجزيرة", "صافيو حليب طويل الأجل بنكهات متنوعة (۱۸) * ١٨٥ مل)"),
            ("x 10506005 10506015 حليب عالي البروتين ۳۰۰ مل u pro" + tail, "", "حليب عالي البروتين ۳۰۰ مل"),
            ("milk # 35.95 حليب طويل الأجل، نادك، ١٨٥ مل nadec" + tail, "", "حليب طويل الأجل، نادك، ١٨٥ مل"),
            ("rice 5 kg أرز അരി چاول" + tail, "", None),
            ("12gb 256gb ram samsung galaxy s26 ultra hyper al wafa هايبر الوفاء" + tail, "هايبر الوفاء", None),
        ]
        for title, store, want in cases:
            self.assertEqual(sources.name_from_title(title, store), want)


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

    def test_deepseek_names_must_be_copied_from_title(self):
        import io, json, os, unittest.mock as m, sources
        cache = {"1": ["عروض بنده حليب المراعي كامل الدسم 1 لتر السعر 5", "2099-01-01"], "2": ["عروض بنده شاي ليبتون 100 كيس", "2099-01-01"]}
        reply = {"choices": [{"message": {"content": json.dumps({"names": {"1": "حليب المراعي كامل الدسم 1 لتر", "2": "شاي ليبتون ذهبي"}})}}]}
        resp = m.MagicMock(); resp.__enter__.return_value.read.return_value = json.dumps(reply).encode()
        with m.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "k"}), m.patch("urllib.request.urlopen", return_value=resp):
            sources._ai_names(cache, {"1", "2"}, {"1": "بنده", "2": "بنده"})
        self.assertEqual(cache["1"][2], "حليب المراعي كامل الدسم 1 لتر")  # a copy of the title: kept
        self.assertEqual(cache["2"][2], "")                              # "ذهبي" is not in the title: refused
        with m.patch.dict(os.environ, {}, clear=True), m.patch("urllib.request.urlopen") as u:
            sources._ai_names({"3": ["x y", None]}, {"3"}, {"3": "s"})
            u.assert_not_called()                                         # no key: nothing is sent

    def test_run_keeps_state_private_and_reads_legacy_once(self):
        import json, pathlib, tempfile, shelf
        row = {"store": "panda", "b": "6281016100110", "n": "شاي تست", "br": "", "c": "", "price": 3.0, "was": None, "url": shelf.PREFIX["panda"] + "a"}
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); (d / "site").mkdir()
            old = {"store": "tamimi", "b": "6281016100110", "n": "شاي تست", "br": "", "c": "", "price": 2.0, "was": None, "url": shelf.PREFIX["tamimi"] + "b"}
            shelf.run(d / "legacy.json", "2026-01-01", lambda: {old["url"]: old}, site=d / "site")          # builds the legacy file
            n = shelf.run(d / "cache" / "shelf.json", "2026-01-02", lambda: {row["url"]: row}, site=d / "site", legacy=d / "legacy.json")
            self.assertEqual(n, 1)
            state = json.loads((d / "cache" / "shelf.json").read_text("utf-8"))["items"]
            self.assertEqual(sorted(state[0]["p"]), ["panda", "tamimi"])         # the legacy copy's price was carried over
            self.assertTrue((d / "site" / "shelf-0.json").exists() and not list(d.rglob("*.tmp")))

if __name__ == "__main__":
    unittest.main()
