"""Yinelenen kayıt denetimi. Kesin kopya (aynı ad + aynı kategori + ≤30 m) tek kayda iner (silinmez:
status='yinelenen'); belirsiz (benzer ad ≤80 m) inceleme kuyruğuna alınır. Zincir şubeleri uzak olduğu için birleşmez.
Kullanım: .venv/bin/python -m pipeline.dedupe
"""
import json
import math
import time
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher

from .common import connect

CELL = 0.001  # ~111 m ızgara
RANK = {"google-manuel": 0, "osm": 1, "overture": 2}  # kesin kopyada hangi kaynak kalır


def meters(a, b, c, d):
    return 111_320 * math.hypot(a - c, (b - d) * math.cos(math.radians(a)))


def run():
    t0, con = time.time(), connect()
    rows = con.execute("SELECT yokla_id,name_norm,category,lat,lon,source,phone FROM businesses "
                       "WHERE lat IS NOT NULL AND COALESCE(status,'')!='yinelenen'").fetchall()
    grid = defaultdict(list)
    for r in rows:
        grid[(int(r[3] / CELL), int(r[4] / CELL))].append(r)
    dup, queue, seen = [], [], set()
    for (gx, gy), cell in grid.items():
        near = [r for dx in (0, 1) for dy in (-1, 0, 1) if (dx, dy) > (0, -1) or (dx, dy) == (0, 0)
                for r in grid.get((gx + dx, gy + dy), ()) if (dx, dy) != (0, 0)]
        for i, a in enumerate(cell):
            for b in cell[i + 1:] + near:
                if a[0] == b[0] or (a[0], b[0]) in seen:
                    continue
                d = meters(a[3], a[4], b[3], b[4])
                if d > 80:
                    continue
                same = a[1] == b[1]
                if same and a[2] == b[2] and d <= 30:
                    # kaynak önceliği: elle doğrulanmış > OSM > Overture; eşitse küçük kimlik kalır
                    keep, drop = (a, b) if (RANK.get(a[5], 9), a[0]) <= (RANK.get(b[5], 9), b[0]) else (b, a)
                    dup.append((drop[0],))
                    seen.add((a[0], b[0]))
                elif same or (len(a[1]) > 4 and SequenceMatcher(None, a[1], b[1]).ratio() >= 0.85):
                    x, y = sorted((a[0], b[0]))
                    queue.append((x, y, "ayni_ad_yakin" if same else "benzer_ad_yakin", round(d, 1)))
                    seen.add((a[0], b[0]))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con.executemany("UPDATE businesses SET status='yinelenen' WHERE yokla_id=?", dup)
    con.executemany("INSERT OR IGNORE INTO review_queue(a_id,b_id,reason,score,created_at) VALUES(?,?,?,?,?)",
                    [q + (now,) for q in queue])
    stats = {"taranan": len(rows), "kesin_yinelenen": len(dup), "inceleme_kuyrugu": len(queue),
             "sn": round(time.time() - t0, 1)}
    con.execute("INSERT INTO runs(kind,started_at,finished_at,ok,duplicates,note) VALUES('dedupe',?,?,?,?,?)",
                (now, now, len(rows), len(dup), json.dumps(stats)))
    con.commit()
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    run()
