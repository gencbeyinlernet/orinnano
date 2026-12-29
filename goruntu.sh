#!/bin/bash
# BilgeBox ekranını Mac'e paylaşır; kopar veya kapanırsa kendini yeniden açar.
# Çalıştırma: bash goruntu.sh      Bağlanma (Mac): open vnc://otonom1.local
SIFRE=~/.vnc/passwd
GUNLUK=~/.vnc/goruntu.log
[ -f "$SIFRE" ] || { echo "DUR: Ekran paylaşımı şifresi yok. Önce:  x11vnc -storepasswd"; exit 1; }
# Bağlanabildiğimiz masaüstünü bul (Xorg bazı kartlarda root olarak çalıştığından dosya sahibine bakılmaz)
YETKI="/run/user/$(id -u)/gdm/Xauthority"
AUTH=(); [ -f "$YETKI" ] && { AUTH=(-auth "$YETKI"); export XAUTHORITY="$YETKI"; }
EKRAN=
for S in $(find "${X_KLASOR:-/tmp/.X11-unix}" -maxdepth 1 -type s -name 'X[0-9]*' 2>/dev/null | sort -rV); do
  if DISPLAY=":${S##*/X}" timeout 10 python3 -c 'import tkinter; tkinter.Tk().destroy()' >/dev/null 2>&1; then EKRAN=":${S##*/X}"; break; fi
done
if [ -z "$EKRAN" ]; then
  echo "DUR: BilgeBox'ta masaüstü açık değil. BilgeBox'ın kendi ekranında şifrenizi girin, sonra yeniden deneyin."
  echo "--- Bilgi ---"
  echo "Cihaz $(uptime -p 2>/dev/null) süredir açık."; loginctl --no-legend 2>/dev/null
  journalctl -b --no-pager 2>/dev/null | grep -iE 'killed process|oom-kill|gnome-shell.*(crash|signal|dumped)' | cut -c1-160 | tail -4
  exit 1
fi
# Yeniden açılışta da bu betik çalışsın
mkdir -p ~/.config/autostart
printf '[Desktop Entry]\nType=Application\nName=Ekran Paylasimi\nExec=/bin/bash "%s"\n' "$(realpath "$0")" > ~/.config/autostart/x11vnc.desktop
pkill -u "$(id -u)" -x x11vnc; sleep 1; pkill -9 -u "$(id -u)" -x x11vnc
setsid x11vnc -loop2000 -display "$EKRAN" "${AUTH[@]}" -rfbauth "$SIFRE" -rfbport 5900 -forever -shared \
  </dev/null >"$GUNLUK" 2>&1 &
for _ in $(seq 15); do
  sleep 1
  if ss -ltn | grep -q ':5900 '; then echo "GÖRÜNTÜ HAZIR (ekran $EKRAN)"; LC_ALL=C free -h | awk '/^Mem/{print "Boş bellek: " $7}'; exit 0; fi
done
echo "DUR: Paylaşım açılamadı:"; grep -v '^$' "$GUNLUK" | tail -8; exit 1
