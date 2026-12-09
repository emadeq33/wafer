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

    def test_brand(self):
        from brands import brand_of
        self.assertEqual(brand_of("لبنة، الصافي، ٤٠٠ جرام", wafer.loose), "al-safi")
        self.assertEqual(brand_of("حبة رضوي دجاج ناجت", wafer.loose), "radwa")  # ى/ي folded
        self.assertEqual(brand_of("Pepsi 6 x 330ml", wafer.loose), "pepsi")
        self.assertEqual(brand_of("ماء جوز الهند", wafer.loose), "")
        self.assertEqual(brand_of("دوفي", wafer.loose), "")  # whole words only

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


if __name__ == "__main__":
    unittest.main()
