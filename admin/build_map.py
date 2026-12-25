#!/usr/bin/env python3
"""Yönetim panelindeki Türkiye haritası için il geometrisini üretir.

Kullanım:  .venv/bin/python admin/build_map.py [--tolerance DERECE] [--out YOL]

Girdi (yalnız OKUNUR): .cache/osm/admin_areas.pkl içindeki il (admin_level=4) poligonları
(bkz. pipeline/admin_areas.py) ve data/indexes/provinces.json (slug + ad beyaz listesi).
Çıktı: admin/tr_provinces.json
  {"viewBox": "0 0 1000 H", "attribution": "...", "tolerance": t,
   "provinces": [{"slug", "name", "d"}]}   (81 il; d = SVG path, Web Mercator izdüşümü)

Sınırlar komşu illerle ortak kenarları koruyarak sadeleştirilir (shapely.coverage_simplify);
bu olmazsa il il `simplify` kullanılır. Dosya ~150 KB'ı aşarsa tolerans kendiliğinden artırılır.
Kaynak: © OpenStreetMap katkıcıları (ODbL).
"""
import argparse
import json
import math
import pickle
import re
import sys
from pathlib import Path

import shapely
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
PKL = ROOT / ".cache" / "osm" / "admin_areas.pkl"
INDEX = ROOT / "data" / "indexes" / "provinces.json"
OUT = Path(__file__).resolve().parent / "tr_provinces.json"
ATTRIBUTION = "İl sınırları © OpenStreetMap katkıcıları (ODbL)"
MAX_BYTES = 150 * 1024
WIDTH = 1000.0
MIN_PART_SHARE = 0.004  # ilin en büyük parçasının bu oranından küçük adacıklar atılır

_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def slug(s):
    s = str(s).replace("İ", "i").replace("I", "ı").lower().translate(_TR)
    return re.sub(r"[^a-z0-9]+", " ", s).strip().replace(" ", "-")


def merc(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def load_provinces():
    raw = pickle.loads(PKL.read_bytes())  # hattın kendi yazdığı önbellek; yalnız okunur
    index = json.loads(INDEX.read_text(encoding="utf-8"))["provinces"]
    names = {p["slug"]: p["name"] for p in index}
    parts = {}
    for name, _iso, wkb in raw[4]:
        parts.setdefault(slug(name), []).append(shapely.from_wkb(wkb))
    missing, extra = sorted(set(names) - set(parts)), sorted(set(parts) - set(names))
    if missing or extra:
        sys.exit(f"İl eşleşmesi tutmadı. Poligonu olmayan: {missing}; listede olmayan: {extra}")
    slugs = sorted(names)
    return slugs, names, [unary_union(parts[s]) for s in slugs]


def simplify_all(geoms, tol):
    try:
        out = list(shapely.coverage_simplify(geoms, tol))
        if all(g is not None and not g.is_empty for g in out):
            return out, "coverage_simplify"
    except Exception:
        pass
    return [g.simplify(tol, preserve_topology=True) for g in geoms], "simplify"


def polygons(g):
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]


def build(tol):
    slugs, names, geoms = load_provinces()
    simple, method = simplify_all(geoms, tol)
    minx, miny, maxx, maxy = shapely.total_bounds(geoms)
    top, bottom = merc(maxy), merc(miny)
    k = WIDTH / math.radians(maxx - minx)
    height = round((top - bottom) * k, 1)

    def pt(lon, lat):
        return round(math.radians(lon - minx) * k, 1), round((top - merc(lat)) * k, 1)

    def ring(coords):
        pts, last = [], None
        for lon, lat in coords:
            p = pt(lon, lat)
            if p != last:
                pts.append(p)
                last = p
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        if len(pts) < 3:
            return ""
        return "M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z"

    items = []
    for s, g in zip(slugs, simple):
        polys = polygons(g)
        biggest = max(p.area for p in polys)
        d = "".join(ring(p.exterior.coords) + "".join(ring(i.coords) for i in p.interiors)
                    for p in polys if p.area >= biggest * MIN_PART_SHARE)
        if not d:
            sys.exit(f"{s}: geometri boş çıktı")
        items.append({"slug": s, "name": names[s], "d": d})
    return {"viewBox": f"0 0 {WIDTH:g} {height:g}", "attribution": ATTRIBUTION, "tolerance": tol,
            "method": method, "provinces": items}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Panel haritası için il geometrisi üretir")
    ap.add_argument("--tolerance", type=float, default=0.01, help="sadeleştirme toleransı (derece)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    tol = a.tolerance
    while True:
        doc = build(tol)
        data = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(data) <= MAX_BYTES or tol > 0.5:
            break
        tol = round(tol * 1.5, 4)
    Path(a.out).write_bytes(data)
    print(json.dumps({"dosya": a.out, "il": len(doc["provinces"]), "bayt": len(data), "tolerans": tol,
                      "yontem": doc["method"], "viewBox": doc["viewBox"]}, ensure_ascii=False))
    return 0 if len(doc["provinces"]) == 81 else 1


if __name__ == "__main__":
    sys.exit(main())
