#!/bin/bash
# Поставить читалку на расписание (раз в 30 минут): bash install.sh telegram|whatsapp|messenger
# Снять: launchctl bootout gui/$(id -u)/messengers.<имя>, затем удалить plist из ~/Library/LaunchAgents
set -euo pipefail
case "${1:-}" in
  telegram) script=tg_reader.py ;;
  whatsapp) script=wa_reader.py ;;
  messenger) script=fb_reader.py ;;
  *) echo "назовите: telegram, whatsapp или messenger" >&2; exit 64 ;;
esac
home="$HOME/messengers"
label="messengers.$1"
plist="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$home/log" "$HOME/Library/LaunchAgents"
chmod 700 "$home/log"
cat > "$plist" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array>
    <string>$home/.venv/bin/python</string>
    <string>$home/$script</string>
  </array>
  <key>StartInterval</key><integer>1800</integer>
  <key>StandardOutPath</key><string>$home/log/$1.log</string>
  <key>StandardErrorPath</key><string>$home/log/$1.log</string>
</dict></plist>
XML
[ "${DRY_RUN:-}" ] && exit 0
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
launchctl kickstart "gui/$(id -u)/$label"
echo "запущено, журнал: $home/log/$1.log"
