#!/bin/zsh
# YOKLA yerel günlük güncelleme (launchd: her gün 03:00 ve oturum açılışında).
# Bilgisayar 03:00'te kapalıysa/uyuyorsa açıldığında çalışır. Son 20 saatte başarılı çalıştıysa yeniden çalışmaz.
# Bulutta (GitHub Actions) yapılamayan yerel yapay zekâ analizi burada tamamlanır.
# Kullanım: scripts/yokla_gunluk.sh [--force]
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
ROOT="${0:A:h:h}"
cd "$ROOT" || exit 1
LOGS="$ROOT/data_local/logs"; mkdir -p "$LOGS"
LOG="$LOGS/gunluk_$(date +%Y%m%d).log"
STAMP="$ROOT/data_local/gunluk_son_basarili"
LOCK="$ROOT/data_local/gunluk.lock"
say() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

if [[ "$1" != "--force" && -f "$STAMP" ]]; then
  age=$(( $(date +%s) - $(stat -f %m "$STAMP") ))
  (( age < 72000 )) && { say "Son başarılı çalıştırma ${age} sn önce; atlandı."; exit 0; }
fi
mkdir "$LOCK" 2>/dev/null || { say "Başka bir güncelleme çalışıyor; atlandı."; exit 0; }
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

say "Başladı."
git pull -q --rebase --autostash origin main >> "$LOG" 2>&1 || { say "git pull başarısız; mevcut veri korundu."; exit 1; }

# Yerel yapay zekâ (Ollama) kuruluysa ve kapalıysa bu çalıştırma için aç
OLLAMA_PID=""
if command -v ollama >/dev/null && ! curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null; then
  ollama serve >> "$LOGS/ollama.log" 2>&1 &
  OLLAMA_PID=$!
  for i in {1..20}; do curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done
fi

.venv/bin/python -m pipeline.run discover update --report data_local/logs/son_rapor.md >> "$LOG" 2>&1
rc=$?
[[ -n "$OLLAMA_PID" ]] && kill "$OLLAMA_PID" 2>/dev/null

if (( rc != 0 )); then say "Veri hattı başarısız (kod $rc); yayın yapılmadı, mevcut veri korundu."; exit $rc; fi
git add data reviews_database.json
if git diff --cached --quiet; then
  say "Değişiklik yok."
else
  git commit -q -m "Veri güncellemesi (otomatik, yerel, $(date '+%d.%m.%Y %H:%M') TSİ)" >> "$LOG" 2>&1 \
    && git push -q origin main >> "$LOG" 2>&1 || { say "Commit/push başarısız."; exit 1; }
  say "Yayınlandı: $(git rev-parse --short HEAD)"
fi
touch "$STAMP"
say "Bitti."
