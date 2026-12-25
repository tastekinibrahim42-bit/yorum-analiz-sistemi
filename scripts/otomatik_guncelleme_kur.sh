#!/bin/zsh
# YOKLA yerel otomatik güncelleme zamanlayıcısını kurar ya da kaldırır (macOS launchd, ücretsiz).
# Kullanım: scripts/otomatik_guncelleme_kur.sh [kur|kaldir|durum]
ROOT="${0:A:h:h}"
LABEL="com.yokla.guncelle"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
case "${1:-kur}" in
  kur)
    mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/data_local/logs"
    cat > "$PLIST" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/zsh</string><string>$ROOT/scripts/yokla_gunluk.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>StandardOutPath</key><string>$ROOT/data_local/logs/launchd.log</string>
  <key>StandardErrorPath</key><string>$ROOT/data_local/logs/launchd.log</string>
</dict></plist>
P
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
    launchctl bootstrap "gui/$(id -u)" "$PLIST" && echo "Kuruldu: her gün 03:00 ve oturum açılışında ($PLIST)";;
  kaldir)
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null; rm -f "$PLIST"; echo "Kaldırıldı.";;
  durum)
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|last exit|runs" || echo "Kurulu değil.";;
esac
