"""Writes Resources/products.db, the packaged products the app knows without the network, from what data/fetch_products.py kept.
Run: python -I data/build_products.py <all.tsv.gz> <products.db>
Source: Open Food Facts, https://openfoodfacts.org, database under the Open Database License (ODbL) 1.0. products.db is a derived database under the same licence.
It stays a file of its own, apart from the USDA table. This script, together with fetch_products.py, is how anybody can make it again.

products   id (most scanned first), code, name, brand, values (19 bytes, see pack())
codes      every barcode, also those of the same product in another size, and the product it belongs to
brands     id, name
search     FTS5 index of name and brand, without the text; "xxhu" in it means sold in Hungary"""
import gzip, html, math, os, re, sqlite3, struct, sys, unicodedata
SOURCE, TARGET = sys.argv[1], sys.argv[2]
COUNTRIES = {"en:hungary": "hu", "en:germany": "de", "en:austria": "at", "en:spain": "es", "en:france": "fr", "en:united-kingdom": "gb", "en:united-states": "us"}
BIT = {c: 1 << i for i, c in enumerate(COUNTRIES.values())}
EXPORTED = "2026-12-31"         # the day data/fetch_products.py ran
# From how many scans on a product is taken. All good Hungarian ones; elsewhere whatever somebody has scanned once. The file is about 85 MB, half of that in the download of the app.
SCANS = {"hu": 0, "at": 1, "de": 1, "es": 1, "gb": 1, "us": 1, "fr": 1}
NOT_FOOD = re.compile(r"en:(pet-food|non-food|cosmetic|open-beauty|baby-milks|infant-formulas|dog-food|cat-food)")
POWDERS = {"en:dehydrated-beverages", "en:instant-beverages", "en:beverage-preparations", "en:coffees", "en:teas", "en:cocoa-and-chocolate-powders"}
LIGHT = re.compile(r"en:(waters|beverages|sweeteners|salts|spices|vinegars|teas|coffees|chewing-gum|condiments|broths)")

def number(text):
    try: v = float(text)
    except ValueError: return None
    return v if math.isfinite(v) else None

def valid(code):
    if not code.isascii() or not code.isdigit(): return None
    code = code.lstrip("0")
    code = code.zfill(8) if len(code) <= 8 else code.zfill(13)
    if len(code) > 13 or int(code) < 100_000 or code.startswith(("02", "2")) and len(code) == 13: return None       # 2...: weighed in the shop, another product in every shop
    digits = [int(d) for d in code]
    return int(code) if (10 - sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1]))) % 10) % 10 == digits[-1] else None

def fold(text): return re.findall(r"[a-z0-9]+", "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("ß", "ss").replace("œ", "oe").replace("ø", "o").replace("ł", "l")) if not unicodedata.combining(c)))

def tidy(text, longest):
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>|[\x00-\x1f\u200b-\u200f\ufeff\ufffd®™©]", " ", html.unescape(html.unescape(text)))).strip(" ,.;:-–_*|/\"'")
    if len(text) > longest: text = text[:longest].rsplit(" ", 1)[0].rstrip(" ,.;:-–(")
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 4 and sum(c.isupper() for c in letters) > 0.8 * len(letters): text = text.lower().capitalize()
    return text[:1].upper() + text[1:] if text.islower() else text

def energy(kcal, kj, other, p, c, f, fibre, percent, tags):
    """The energy that fits the other numbers, or nothing."""
    low, high = 4 * p + 4 * max(0, c - (fibre or 0)) + 9 * f, 4 * p + 4 * c + 9 * f + 2 * (fibre or 0)
    drunk = 0.789 * 7 * (percent or 0)
    if not percent and "en:alcoholic-beverages" in tags: high += 230
    slack = max(12, 0.15 * high)
    for v in (kcal, kj / 4.184 if kj is not None else None, other / 4.184 if other is not None else None):
        if v is not None and 0 <= v <= 902 and low + drunk - slack <= v <= high + drunk + slack: return v
    return None

def pack(kcal, p, c, f, fibre, sugar, salt, serving, percent, drink, mask):
    def tenth(v, times=10): return 65535 if v is None else min(65534, round(v * times))
    return struct.pack("<8HBBB", tenth(kcal), tenth(p), tenth(c), tenth(f), tenth(fibre), tenth(sugar), tenth(salt, 100), tenth(serving), min(255, round((percent or 0) * 2)), int(drink), mask)

def main():
    kept, why, brands = [], {}, {}
    def no(reason): why[reason] = why.get(reason, 0) + 1
    with gzip.open(SOURCE, "rt", encoding="utf8", errors="replace", newline="\n") as lines:
        next(lines)
        for line in lines:
            r = line.rstrip("\n").split("\t")
            if len(r) != 20: no("broken line"); continue
            sold = [COUNTRIES[t] for t in r[4].split(",") if t in COUNTRIES]
            scans = int(number(r[7]) or 0)
            if not any(scans >= SCANS[c] for c in sold): no("seldom scanned"); continue
            # Most errors Open Food Facts notes are about labels and categories; the numbers are checked here. These two we could not see.
            if "starch-greater-than" in r[9] or "nutrition-all-values-are-same" in r[9] or "nutrition-value-very-high" in r[9]: no("errors noted by Open Food Facts"); continue
            if NOT_FOOD.search(r[3]): no("not food"); continue
            code = valid(r[0])
            if code is None: no("barcode"); continue
            name, brand = tidy(r[1], 70), tidy(re.split(r"[,;]", r[2])[0], 30)
            latin = re.findall(r"[a-zß-ɏ]", name.lower())
            if len(latin) < 3 or len(latin) < 0.5 * len(name.replace(" ", "")): no("name"); continue
            if re.search(r"\S@\S+\.\w", name + " " + brand): no("somebody's e-mail address"); continue
            p, c, f, fibre, sugar, salt, percent = map(number, r[13:20])
            if None in (p, c, f) or min(p, c, f) < 0 or p + c + f > 101: no("macros"); continue
            if fibre is not None and not 0 <= fibre <= 100: fibre = None
            if sugar is not None and not 0 <= sugar <= c + 0.6: no("sugar"); continue
            if "salt-does-not-match-sodium" in r[9]: salt = None
            if salt is not None and not 0 <= salt <= 100: no("salt"); continue
            if percent is not None and not 0.5 <= percent <= 80: percent = None
            tags = set(r[3].split(","))
            kcal = energy(number(r[10]), number(r[11]), number(r[12]), p, c, f, fibre, percent, tags)
            if kcal is None: no("energy"); continue
            if kcal < 1 and p + c + f < 0.1 and not LIGHT.search(r[3]): no("all zero"); continue
            # Kilojoules or the calories of a whole bottle, entered as calories of 100 ml.
            if tags & {"en:beers", "en:ciders"} and kcal > 120 or "en:wines" in tags and kcal > 220: no("too much for the drink"); continue
            serving = number(r[5])
            if serving is not None and not 1 <= serving <= 600: serving = None
            drink = "en:beverages" in tags and not tags & POWDERS or percent is not None
            if drink and kcal > 150 and percent is None: drink = False          # syrups and powders
            mask = 0
            for s in sold: mask |= BIT[s]
            kept.append((scans, code, name, brand, (kcal, p, c, f, fibre, sugar, salt, serving, percent, drink), mask))
    kept.sort(key=lambda k: (-k[0], k[1]))
    # One product in several sizes, or entered twice: the most scanned one stays, the others only lead to it by their barcode.
    products, codes, first = [], {}, {}
    joined = hidden = 0
    for scans, code, name, brand, values, mask in kept:
        if code in codes: continue
        key = (frozenset(fold(name)) | frozenset(fold(brand)))
        same = first.get(key)
        if same is not None:
            old = products[same][3]
            if abs(old[0] - values[0]) <= max(5, 0.08 * old[0]) and all(abs(a - b) <= 1.5 for a, b in zip(old[1:4], values[1:4])):
                products[same][4] |= mask; codes[code] = same; joined += 1; continue
        codes[code] = len(products)
        products.append([code, name, brand, values, mask, same is None]); hidden += same is not None
        if same is None: first[key] = len(products) - 1
    if os.path.exists(TARGET): os.remove(TARGET)
    db = sqlite3.connect(TARGET)
    db.executescript("""PRAGMA page_size=4096; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE about(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
        CREATE TABLE brands(id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE products(id INTEGER PRIMARY KEY, code INTEGER, name TEXT, brand INTEGER, n BLOB);
        CREATE TABLE codes(code INTEGER PRIMARY KEY, product INTEGER);
        CREATE VIRTUAL TABLE search USING fts5(text, content='', columnsize=0, detail=none, prefix='2 3', tokenize="unicode61 remove_diacritics 2");""")
    for i, (code, name, brand, values, mask, found) in enumerate(products, 1):
        b = brands.setdefault(brand, len(brands) + 1) if brand else None
        db.execute("INSERT INTO products VALUES(?,?,?,?,?)", (i, code, name, b, pack(*values, mask)))
        if found:
            db.execute("INSERT INTO search(rowid, text) VALUES(?,?)", (i, " ".join(dict.fromkeys(fold(name) + fold(brand) + ["xx" + c for c, bit in BIT.items() if mask & bit]))))
    db.executemany("INSERT INTO brands VALUES(?,?)", [(i, b) for b, i in brands.items()])
    db.executemany("INSERT INTO codes VALUES(?,?)", ((c, i + 1) for c, i in sorted(codes.items())))
    db.executemany("INSERT INTO about VALUES(?,?)", [("source", "Open Food Facts, https://openfoodfacts.org"), ("licence", "Open Database License (ODbL) 1.0, https://opendatacommons.org/licenses/odbl/1-0/"), ("exported", EXPORTED)])
    db.execute("INSERT INTO search(search) VALUES('optimize')"); db.commit(); db.execute("VACUUM"); db.close()
    sold = {c: sum(1 for p in products if p[4] & bit and p[5]) for c, bit in BIT.items()}
    print(len(kept), "kept;", len(products), "products,", joined, "joined,", hidden, "only by barcode,", len(codes), "barcodes;", sold, os.path.getsize(TARGET) // 1_000_000, "MB\nleft out:", why)
main()
