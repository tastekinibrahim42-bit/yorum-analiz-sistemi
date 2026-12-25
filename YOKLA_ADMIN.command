#!/bin/zsh
# YOKLA ADMIN PANEL — çift tıklayarak açılır. Panel yalnız bu bilgisayarda (127.0.0.1) çalışır.
ROOT="$HOME/yorum-analiz-sistemi"
[[ -f "${0:A:h}/admin/server.py" ]] && ROOT="${0:A:h}"
PORT=8790
URL="http://127.0.0.1:$PORT/"
cd "$ROOT" || { echo "Proje klasörü bulunamadı: $ROOT"; read -k1; exit 1; }
if curl -s -m 2 -o /dev/null "$URL"; then
  echo "YOKLA ADMIN PANEL zaten çalışıyor: $URL"
  open "$URL"
  exit 0
fi
PY="$ROOT/.venv/bin/python"; [[ -x "$PY" ]] || PY="$(command -v python3)"
echo "YOKLA ADMIN PANEL başlatılıyor…  ($URL)"
echo "Kapatmak için bu pencerede Ctrl+C tuşlayın ya da pencereyi kapatın."
( for i in {1..40}; do curl -s -m 1 -o /dev/null "$URL" && { open "$URL"; break; }; sleep 0.5; done ) &
exec "$PY" admin/server.py --port $PORT
