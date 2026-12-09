"""Known brands, so each offer can carry the company that makes it ("brand") and docs/brands.json can list them per category.

Flyer names have no brand field, so a brand is found by its Arabic or English name inside the product name.
Common words that are also brands (هنا، نور، شمس، السعودية...) are left out: they would tag unrelated products.
shortcut: a brand missing here is never detected; add it to BRANDS when users ask for it.
"""
import re

# (Arabic, English); the English name, lowercased with dashes, is the brand id the site and the app store.
BRANDS = [
    ("المراعي", "Almarai"), ("ندى", "Nada"), ("نادك", "Nadec"), ("الصافي", "Al Safi"), ("بوك", "Puck"),
    ("كيري", "Kiri"), ("كرافت", "Kraft"), ("فيلادلفيا", "Philadelphia"), ("التاج", "Al Taj"), ("لورباك", "Lurpak"),
    ("ابو الولد", "Abu Al Walad"), ("الربيع", "Al Rabie"), ("سيزر", "Caesar"), ("ساديا", "Sadia"), ("رضوى", "Radwa"),
    ("الوطنية", "Alwatania"), ("التنمية", "Altanmia"), ("أمريكانا", "Americana"), ("الكبير", "Al Kabeer"),
    ("السنبلة", "Sunbulah"), ("سيارا", "Seara"), ("فقيه", "Fakieh"), ("أبو كاس", "Abu Kass"), ("الوليمة", "Al Walimah"),
    ("الشعلان", "Al Shalan"), ("المهيدب", "Al Muhaidib"), ("قودي", "Goody"), ("العلالي", "Alalali"), ("فوم", "Foom"),
    ("عافية", "Afia"), ("مستر شيف", "Mr Chef"), ("ريو ماري", "Rio Mare"), ("لونا", "Luna"), ("حدائق كاليفورنيا", "California Garden"),
    ("هاينز", "Heinz"), ("الوفاء", "Al Wafa"), ("نستله", "Nestle"), ("نيدو", "Nido"),
    ("ربيع", "Rabea"), ("ليبتون", "Lipton"), ("شاي أحمد", "Ahmad Tea"), ("نسكافيه", "Nescafe"), ("باجة", "Baja"),
    ("نوفا", "Nova"), ("بيرين", "Berain"), ("أروى", "Arwa"), ("أكوافينا", "Aquafina"), ("بيبسي", "Pepsi"),
    ("كوكاكولا", "Coca-Cola"), ("سفن اب", "7Up"), ("ميرندا", "Mirinda"), ("ريد بول", "Red Bull"), ("كودرد", "Code Red"),
    ("فيمتو", "Vimto"), ("تانج", "Tang"), ("لوزين", "L'usine"), ("ابو ريشة", "Abu Risha"), ("جالاكسي", "Galaxy"),
    ("كيت كات", "KitKat"), ("ليز", "Lay's"), ("تايد", "Tide"), ("أريال", "Ariel"), ("برسيل", "Persil"),
    ("فيري", "Fairy"), ("داوني", "Downy"), ("كلوركس", "Clorox"), ("ديتول", "Dettol"), ("فاين", "Fine"),
    ("كلينكس", "Kleenex"), ("سانيتا", "Sanita"), ("بامبرز", "Pampers"), ("هجيز", "Huggies"), ("مولفيكس", "Molfix"),
    ("كولجيت", "Colgate"), ("سيجنال", "Signal"), ("هيد اند شولدرز", "Head & Shoulders"), ("بانتين", "Pantene"),
    ("دوف", "Dove"), ("لوكس", "Lux"), ("نيفيا", "Nivea"), ("جونسون", "Johnson's"), ("لايف بوي", "Lifebuoy"),
]


def brand_id(en):
    return re.sub(r"[^a-z0-9]+", "-", en.lower()).strip("-")


BY_ID = {brand_id(en): (ar, en) for ar, en in BRANDS}


def brand_of(name, loose):
    """Brand id found in a product name, or "" when none of BRANDS is in it. loose: wafer.loose, passed in to avoid a circular import."""
    text = " " + re.sub(r"[^\w]+", " ", loose(name)) + " "  # "لبنة، الصافي، ٤٠٠" still has " الصافي "
    low = name.lower()
    for ar, en in BRANDS:
        if " " + loose(ar) + " " in text or re.search(r"(?<![a-z])" + re.escape(en.lower()) + r"(?![a-z])", low):
            return brand_id(en)
    return ""
