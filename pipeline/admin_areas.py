"""İdari sınır önbelleği (il=4, ilçe=6, mahalle=8). OSM çıkarımı sırasında kaydedilir; başka kaynaklar
(Overture) PBF'i yeniden okumadan nokta-poligon ataması yapar.
Kullanım: .venv/bin/python -m pipeline.admin_areas   (önbellek yoksa PBF'ten üretir)
"""
import pickle

import shapely
from shapely import STRtree
from shapely.geometry import Polygon

from .common import PBF_PATH

CACHE = PBF_PATH.parent / "admin_areas.pkl"


def save(admin):
    """admin: {seviye: [(ad, iso, Polygon), ...]}"""
    out = {lvl: [(n, iso, shapely.to_wkb(p if p.is_valid else p.buffer(0))) for n, iso, p in items]
           for lvl, items in admin.items()}
    CACHE.write_bytes(pickle.dumps(out, protocol=pickle.HIGHEST_PROTOCOL))


def build(pbf=PBF_PATH):
    import osmium
    idx = pbf.parent / "nodes_admin.idx"
    fp = (osmium.FileProcessor(str(pbf)).with_locations(f"sparse_file_array,{idx}")
          .with_areas(osmium.filter.TagFilter(("boundary", "administrative")))
          .with_filter(osmium.filter.KeyFilter("boundary")))
    admin = {4: [], 6: [], 8: []}
    for o in fp:
        if not o.is_area():
            continue
        tags = o.tags
        lvl = tags.get("admin_level")
        if tags.get("boundary") != "administrative" or lvl not in ("4", "6", "8") or not tags.get("name"):
            continue
        for outer in o.outer_rings():
            try:
                admin[int(lvl)].append((tags.get("name"), tags.get("ISO3166-2"), Polygon(
                    [(n.lon, n.lat) for n in outer],
                    [[(n.lon, n.lat) for n in inner] for inner in o.inner_rings(outer)])))
            except Exception:
                pass
    idx.unlink(missing_ok=True)
    save(admin)
    return admin


def load():
    """{seviye: (adlar, STRtree)}; önbellek yoksa PBF'ten üretilir."""
    if not CACHE.exists():
        build()
    raw = pickle.loads(CACHE.read_bytes())  # yalnız bu hattın kendi yazdığı dosya
    return {lvl: ([n for n, _, _ in items], STRtree(shapely.from_wkb([w for _, _, w in items])))
            for lvl, items in raw.items()}


def locate(areas, level, lons, lats):
    """Nokta dizini → idari birim adı (içinde olduğu ilk poligon)."""
    names, tree = areas[level]
    pi, gi = tree.query(shapely.points(lons, lats), predicate="within")
    out = {}
    for p, g in zip(pi.tolist(), gi.tolist()):
        out.setdefault(p, names[g])
    return out


if __name__ == "__main__":
    a = build()
    print({k: len(v) for k, v in a.items()}, CACHE.stat().st_size // 1_000_000, "MB")
