"""YOKLA veri hattı orkestratörü. İki bağımsız hat:
  discover : Geofabrik PBF (yalnız değiştiyse indirilir) → işletme keşfi → eski kayıtlar → yineleme denetimi
  update   : yorum kaynakları (Mangrove) → yerel analiz (Ollama açıksa) → dışa aktarma → doğrulama
Kullanım: .venv/bin/python -m pipeline.run [discover] [update] [--no-download] [--report dosya.md]
Panel kontrolü: progress 'control.paused'='1' ise hat başlamaz (çıkış kodu 3).
Hiç veri toplanamayan çalıştırma BAŞARISIZ sayılır (çıkış kodu 1).
"""
import json
import subprocess
import sys
import time
import urllib.request
from email.utils import formatdate, parsedate_to_datetime

from . import analyze, dedupe, export, extract_osm, import_legacy, reviews_mangrove
from .common import PBF_PATH, ROOT, connect

PBF_URL = "https://download.geofabrik.de/europe/turkey-latest.osm.pbf"


def download():
    """Uzak dosya yereldekinden yeniyse indirir (If-Modified-Since); kesilirse kaldığı yerden sürer."""
    PBF_PATH.parent.mkdir(parents=True, exist_ok=True)
    part = PBF_PATH.with_suffix(".part")
    if PBF_PATH.exists():
        req = urllib.request.Request(PBF_URL, method="HEAD", headers={"User-Agent": "yokla-pipeline/4.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            remote = parsedate_to_datetime(r.headers["Last-Modified"]).timestamp()
        if remote <= PBF_PATH.stat().st_mtime:
            return "güncel (indirilmedi)"
    r = subprocess.run(["curl", "-sSfL", "--retry", "3", "-C", "-", "-A", "yokla-pipeline/4.0", "-R", "-o", str(part), PBF_URL])
    if r.returncode:
        raise SystemExit("PBF indirilemedi; mevcut veri değiştirilmedi")
    part.replace(PBF_PATH)
    return f"indirildi ({PBF_PATH.stat().st_size / 1e6:.0f} MB)"


def ollama_up():
    try:
        with urllib.request.urlopen(analyze.OLLAMA + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except OSError:
        return []


def report(since_id):
    con = connect()
    lines = ["# YOKLA otomasyon raporu", ""]
    for kind, started, finished, ok, failed, new, upd, dup, racc, ran, errors, remaining, note in con.execute(
            "SELECT kind,started_at,finished_at,ok,failed,new_count,updated_count,duplicates,reviews_accessed,"
            "reviews_analyzed,errors,remaining,note FROM runs WHERE id>? ORDER BY id", (since_id,)):
        lines.append(f"- **{kind}** başarılı={ok} başarısız={failed} yeni={new} güncellenen={upd} yinelenen={dup} "
                     f"erişilen_yorum={racc} analiz={ran} kalan={remaining} hata={errors or '-'}  \n  `{note}`")
    total = con.execute("SELECT COUNT(*) FROM businesses WHERE COALESCE(status,'') NOT IN ('yinelenen','kaynakta_yok')").fetchone()[0]
    lines += ["", f"Toplam yayınlanabilir işletme: **{total}**"]
    return "\n".join(lines), total


def main(argv):
    lines = [a for a in argv if not a.startswith("--")] or ["discover", "update"]
    con = connect()
    if con.execute("SELECT value FROM progress WHERE key='control.paused'").fetchone() == ("1",):
        print("Panelden duraklatılmış (control.paused=1); çalıştırılmadı.")
        return 3
    since = con.execute("SELECT COALESCE(MAX(id),0) FROM runs").fetchone()[0]
    con.close()
    t0 = time.time()
    if "discover" in lines:
        if "--no-download" not in argv:
            print("PBF:", download())
        extract_osm.run(PBF_PATH)
        import_legacy.run()
        dedupe.run()
    if "update" in lines:
        try:
            reviews_mangrove.run()
        except SystemExit as e:  # kaynak hatası kayda geçti; diğer adımlar sürer
            print(e)
        model = "gemma3:4b"
        if any(m.startswith(model) for m in ollama_up()):
            analyze.analyze(model)
        else:
            print("Ollama/model yok: yorum analizi ATLANDI (mevcut analizler korunur).")
        analyze.export(model)
    export.run()
    v = subprocess.run([sys.executable, str(ROOT / "validate.py")], capture_output=True, text=True)
    print(v.stdout.strip()[-600:])
    text, total = report(since)
    text += f"\n\nDoğrulama: {'GEÇTİ' if v.returncode == 0 else 'KALDI'} · Toplam süre: {time.time() - t0:.0f} sn\n"
    if "--report" in argv:
        (ROOT / argv[argv.index("--report") + 1]).write_text(text, encoding="utf-8")
    print(text)
    return 0 if v.returncode == 0 and total > 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
