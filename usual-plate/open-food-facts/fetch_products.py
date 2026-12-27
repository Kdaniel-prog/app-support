"""Reads the export of Open Food Facts from the network and keeps only what could go into the app; the export itself is never stored.
Run: python -I data/fetch_products.py <result.tsv.gz> [folder of a lock shared with other heavy work]
Open Food Facts, https://openfoodfacts.org, database under the Open Database License (ODbL) 1.0. Then: data/build_products.py"""
import gzip, os, sys, time, urllib.request, zlib
URL = "https://openfoodfacts-ds.s3.eu-west-3.amazonaws.com/en.openfoodfacts.org.products.csv.gz"
OUT, LOCK = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
COUNTRIES = [b"en:hungary", b"en:germany", b"en:austria", b"en:spain", b"en:france", b"en:united-kingdom", b"en:united-states"]
WORK, REST = 140, 8             # seconds with the lock, seconds without
FIELDS = ["code", "product_name", "brands", "categories_tags", "countries_tags", "serving_quantity", "product_quantity", "unique_scans_n", "last_modified_t", "data_quality_errors_tags",
          "energy-kcal_100g", "energy-kj_100g", "energy_100g", "proteins_100g", "carbohydrates_100g", "fat_100g", "fiber_100g", "sugars_100g", "salt_100g", "alcohol_100g"]

held = 0.0
def take():
    global held
    while LOCK:
        try: os.mkdir(LOCK); break
        except FileExistsError:
            try:
                if time.time() - os.stat(LOCK).st_mtime > 180: os.rmdir(LOCK); continue
            except OSError: pass
            time.sleep(3)
    held = time.time()
def give():
    if LOCK: os.rmdir(LOCK)

def main():
    done, whole, unzip, rest, place, seen, kept = 0, None, zlib.decompressobj(31), b"", None, 0, 0
    out = gzip.open(OUT, "wb", 5)
    out.write("\t".join(FIELDS).encode() + b"\n")
    take(); touched = time.time()
    try:
        while whole is None or done < whole:
            try:
                ask = urllib.request.Request(URL, headers={"User-Agent": "UsualPlate/1.0 (iOS)", "Range": f"bytes={done}-"})
                with urllib.request.urlopen(ask, timeout=60) as r:
                    total = int(r.headers["Content-Range"].rsplit("/", 1)[1])
                    if whole not in (None, total): sys.exit("the export changed meanwhile, start again")
                    whole = total
                    while block := r.read(1 << 20):
                        done += len(block)
                        lines = (rest + unzip.decompress(block)).split(b"\n"); rest = lines.pop()
                        for line in lines:
                            if place is None: place = [line.decode().split("\t").index(f) for f in FIELDS]; continue
                            seen += 1
                            if not any(c in line for c in COUNTRIES): continue
                            row = line.rstrip(b"\r").split(b"\t")
                            if len(row) <= place[-1]: continue
                            r2 = [row[i] for i in place]
                            if not r2[1] or not (r2[10] or r2[11] or r2[12]) or not r2[13] or not r2[14] or not r2[15] or not any(c in r2[4] for c in COUNTRIES): continue
                            kept += 1; out.write(b"\t".join(r2) + b"\n")
                        now = time.time()
                        if LOCK and now - touched > 20: os.utime(LOCK); touched = now
                        if now - held > WORK:
                            print(f"{done / whole:.0%} read, {seen} products, {kept} kept", flush=True)
                            give(); time.sleep(REST); take(); touched = time.time()
            except OSError as problem: print("again:", problem, flush=True); time.sleep(5)
    finally: give(); out.close()
    print(f"all read, {seen} products, {kept} kept, {os.path.getsize(OUT) >> 20} MB")
main()
