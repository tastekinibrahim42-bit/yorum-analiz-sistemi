"""YOKLA veri hattı orkestratörü. İki bağımsız hat:
  discover : Geofabrik PBF (yalnız değiştiyse indirilir) → işletme keşfi → eski kayıtlar → yineleme denetimi
  update   : yorum kaynakları (Mangrove) → yerel analiz (Ollama açıksa) → dışa aktarma → doğrulama
Kullanım: .venv/bin/python -m pipeline.run [discover] [update] [--il SLUG [--ilce SLUG]] [--no-download] [--ci]
                                           [--report dosya.md]
  --il/--ilce : keşfi yalnız seçilen il/ilçeyle sınırlar (diğer kayıtlara dokunulmaz).
  --ci        : GitHub Actions kipi. Yerel veritabanı yoksa yayınlanmış data/ ağacından kurulur; yerel yapay zekâ
                gerektiren analiz yapılmaz ve mevcut analiz dosyalarına dokunulmaz (bilgisayar açılınca yerelde sürer).
Güvenlik: doğrulama ya da kapsam koruması başarısız olursa data/ son yayınlanan hâline döndürülür; son başarılı
güncelleme tarihleri değişmez. Panel kontrolü: progress 'control.paused'='1' ise hat başlamaz (çıkış kodu 3).
"""
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import analyze, common, dedupe, export, extract_osm, hydrate, import_legacy, reviews_mangrove, status
from .common import PBF_PATH, ROOT, connect, job_status

PBF_URL = "https://download.geofabrik.de/europe/turkey-latest.osm.pbf"
MAX_DROP = 0.02      # yayınlanan işletme sayısı bir çalıştırmada en çok %2 azalabilir; fazlası hata sayılır
MIN_PROVINCES = 81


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
        raise RuntimeError("PBF indirilemedi; mevcut veri değiştirilmedi")
    part.replace(PBF_PATH)
    return f"indirildi ({PBF_PATH.stat().st_size / 1e6:.0f} MB)"


def ollama_up():
    try:
        with urllib.request.urlopen(analyze.OLLAMA + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except OSError:
        return []


class PbfLock:
    """Aynı PBF'i aynı anda iki sürecin okumasını önler (konum dizini dosyası ortaktır)."""
    def __enter__(self):
        self.d = PBF_PATH.parent / "pbf.lock"
        for _ in range(240):
            try:
                self.d.mkdir()
                return self
            except FileExistsError:
                time.sleep(30)
        raise RuntimeError("PBF kilidi 2 saattir açılmadı (.cache/osm/pbf.lock)")

    def __exit__(self, *a):
        self.d.rmdir()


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


def published_totals():
    p = common.DATA_DIR / "metadata" / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8"))["totals"] if p.exists() else None


def restore_data():
    """data/ klasörünü son commit'teki (yayındaki) hâline döndürür. Yalnız varsayılan data/ için çalışır."""
    if common.DATA_DIR != ROOT / "data" or not (ROOT / ".git").exists():
        return "geri alma atlandı (özel veri klasörü)"
    a = subprocess.run(["git", "-C", str(ROOT), "checkout", "--", "data"], capture_output=True, text=True)
    b = subprocess.run(["git", "-C", str(ROOT), "clean", "-fdq", "data"], capture_output=True, text=True)
    return "data/ son yayınlanan hâline döndürüldü" if a.returncode == 0 and b.returncode == 0 else "geri alma BAŞARISIZ: " + (a.stderr + b.stderr)[:200]


def opt(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    vals = {opt(argv, n) for n in ("--il", "--ilce", "--report")}
    lines = [a for a in argv if not a.startswith("--") and a not in vals] or ["discover", "update"]
    ci, il, ilce = "--ci" in argv, opt(argv, "--il"), opt(argv, "--ilce")
    if ilce and not il:
        print("--ilce için --il gerekir")
        return 2
    if ci:
        hydrate.run()
    con = connect()
    if con.execute("SELECT value FROM progress WHERE key='control.paused'").fetchone() == ("1",):
        print("Panelden duraklatılmış (control.paused=1); çalıştırılmadı.")
        return 3
    since = con.execute("SELECT COALESCE(MAX(id),0) FROM runs").fetchone()[0]
    before = published_totals()
    t0 = time.time()
    problems = []
    try:
        if "discover" in lines:
            if "--no-download" not in argv:
                job_status(con, "OSM dosyası denetleniyor")
                print("PBF:", download())
            with PbfLock():
                extract_osm.run(PBF_PATH, il, ilce)
            import_legacy.run()
            job_status(con, "Mükerrer kayıt denetimi")
            dedupe.run()
        if "update" in lines:
            job_status(con, "Yorumlar denetleniyor")
            try:
                reviews_mangrove.run()
            except SystemExit as e:  # kaynak hatası kayda geçti; diğer adımlar sürer, yorum tarihi değişmez
                print(e)
            model = "gemma3:4b"
            if ci:
                n = con.execute("SELECT COUNT(*) FROM reviews WHERE text IS NOT NULL AND fetched_at>=?",
                                (datetime.fromtimestamp(t0, timezone.utc).isoformat(timespec="seconds"),)).fetchone()[0]
                print(f"Bulut kipi: yapay zekâ analizi yerel bilgisayarda yapılır. Yerel analizi bekleyen yeni yorum: {n}")
            elif any(m.startswith(model) for m in ollama_up()):
                job_status(con, "Yapay zekâ analizi")
                analyze.analyze(model)
                analyze.export(model)
            else:
                print("Ollama/model yok: yorum analizi ATLANDI (mevcut analizler korunur, analiz tarihi değişmez).")
                analyze.export(model)
        job_status(con, "Web sitesi verisi üretiliyor")
        stats = export.run()
    except Exception as e:  # kaynak/işleme hatası: yayın verisi korunur
        problems.append(f"{type(e).__name__}: {e}")
        stats = None
    v = None
    if not problems:
        v = subprocess.run([sys.executable, str(ROOT / "validate.py")], capture_output=True, text=True)
        print(v.stdout.strip()[-600:])
        if v.returncode != 0 and common.DATA_DIR == ROOT / "data":
            problems.append("doğrulama kaldı: " + v.stdout.strip()[-200:])
        after = published_totals()
        if before and after:
            if after["businesses"] < before["businesses"] * (1 - MAX_DROP):
                problems.append(f"kapsam koruması: işletme sayısı {before['businesses']} → {after['businesses']} "
                                f"(%{MAX_DROP * 100:.0f}'den fazla düşüş)")
            if after["provinces"] < MIN_PROVINCES:
                problems.append(f"kapsam koruması: il sayısı {after['provinces']}")
    text, total = report(since)
    if not total:
        problems.append("yayınlanabilir işletme yok")
    if problems:
        msg = restore_data()
        status.note_failure("pipeline", "; ".join(problems), datetime.now(timezone.utc).isoformat(timespec="seconds"))
        job_status(con, "Hata: mevcut veri korundu", failed=1)
        text += "\n\n**BAŞARISIZ:** " + "; ".join(problems) + f"\n\n{msg}. Son başarılı güncelleme tarihleri değişmedi.\n"
    else:
        job_status(con, "Tamamlandı", total, total, None, total, 0, 0, stats.get("yeni"), stats.get("degisen"))
        text += (f"\n\nYayın verisi farkı: yeni={stats['yeni']} silinen={stats['silinen']} değişen={stats['degisen']} "
                 f"yazılan dosya={stats['yazilan']}\n\nDoğrulama: GEÇTİ · Toplam süre: {time.time() - t0:.0f} sn\n")
    if "--report" in argv:
        (ROOT / opt(argv, "--report")).write_text(text, encoding="utf-8")
    print(text)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
