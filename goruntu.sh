#!/bin/bash
# BilgeBox ekranını Mac'e paylaşır; kopar veya kapanırsa kendini yeniden açar.
# Çalıştırma: bash goruntu.sh      Bağlanma (Mac): open vnc://otonom1.local
SIFRE=~/.vnc/passwd
GUNLUK=~/.vnc/goruntu.log
[ -f "$SIFRE" ] || { echo "DUR: Ekran paylaşımı şifresi yok. Önce:  x11vnc -storepasswd"; exit 1; }
# Bu kullanıcının açık masaüstünü bul
S=$(find "${X_KLASOR:-/tmp/.X11-unix}" -maxdepth 1 -type s -user "$(id -un)" -name 'X[0-9]*' 2>/dev/null | sort -V | tail -1)
if [ -z "$S" ]; then
  echo "DUR: BilgeBox'ta masaüstü açık değil. BilgeBox'ın kendi ekranında şifrenizi girin, sonra yeniden deneyin."; exit 1
fi
EKRAN=":${S##*/X}"
YETKI="/run/user/$(id -u)/gdm/Xauthority";
AUTH=(); [ -f "$YETKI" ] && AUTH=(-auth "$YETKI")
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
