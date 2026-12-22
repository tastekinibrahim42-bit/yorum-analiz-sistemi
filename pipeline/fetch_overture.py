"""Overture Maps Places (CDLA-Permissive 2.0 / Apache 2.0) Türkiye kayıtlarını S3'ten akışla süzüp yerel Parquet'e yazar.
Hesap/anahtar gerekmez. Yalnız Türkiye kutusuyla kesişen satır grupları okunur; ülke filtresi adres alanından.
Kullanım: .venv/bin/python -m pipeline.fetch_overture
"""
import re
import time
import urllib.request

import duckdb

from .common import ROOT

OUT = ROOT / ".cache" / "overture"
S3 = "https://overturemaps-us-west-2.s3.amazonaws.com/"


def latest():
    x = urllib.request.urlopen(S3 + "?prefix=release/&delimiter=/", timeout=30).read().decode()
    return sorted(re.findall(r"release/([0-9.-]+)/", x))[-1]


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    rel = latest()
    dst = OUT / f"tr_places_{rel}.parquet"
    if dst.exists():
        print("güncel (indirilmedi):", dst.name)
        return dst
    t0 = time.time()
    c = duckdb.connect()
    c.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2'; SET memory_limit='1500MB'; SET threads=4;"
              f"SET temp_directory='{OUT}/tmp'; SET preserve_insertion_order=false;")
    tmp = dst.with_suffix(".part")
    c.execute(f"""COPY (
      SELECT id, names."primary" AS name, confidence, basic_category, taxonomy."primary" AS tax,
             bbox.xmin AS lon, bbox.ymin AS lat, addresses[1].freeform AS addr, addresses[1].locality AS locality,
             addresses[1].postcode AS postcode, addresses[1].region AS region, phones[1] AS phone, websites[1] AS web,
             brand.names."primary" AS brand, operating_status, sources[1].dataset AS dataset,
             sources[1].update_time AS update_time, sources[1].license AS license
      FROM read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*')
      WHERE bbox.xmin BETWEEN 25.5 AND 45.0 AND bbox.ymin BETWEEN 35.5 AND 42.5 AND addresses[1].country = 'TR'
    ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)""")
    tmp.rename(dst)
    for old in OUT.glob("tr_places_*.parquet"):
        if old != dst:
            old.unlink()
    n = c.execute(f"SELECT COUNT(*) FROM '{dst}'").fetchone()[0]
    print({"surum": rel, "kayit": n, "mb": round(dst.stat().st_size / 1e6, 1), "sn": round(time.time() - t0, 1)})
    return dst


if __name__ == "__main__":
    run()
