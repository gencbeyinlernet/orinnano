#!/bin/bash
# BİLGEBOX masaüstü programını kurar veya günceller.  Çalıştırma: bash kur.sh
cd "$(dirname "$0")" || exit 1
K=$(pwd)
[ "$(id -u)" -ne 0 ] || { echo "sudo yazmadan çalıştırın: bash kur.sh"; exit 1; }
echo "Gerekli parçalar kuruluyor (parola sorarsa cihazın parolasını yazın)..."
sudo apt-get update -qq
sudo apt-get install -y python3-tk python3-pil poppler-utils tesseract-ocr tesseract-ocr-tur zenity fonts-dejavu-core \
  || { echo "DUR: Parçalar kurulamadı. İnternet bağlantısına bakın."; exit 1; }

KISAYOL="[Desktop Entry]
Type=Application
Name=BilgeBox
Comment=İnternetsiz yapay zekâ
Exec=/usr/bin/python3 \"$K/bilgebox.py\"
Path=$K
Icon=$K/simge.png
Terminal=false
StartupWMClass=BilgeBox
Categories=Office;"
mkdir -p ~/.local/share/applications
printf '%s\n' "$KISAYOL" > ~/.local/share/applications/bilgebox.desktop
M=$(xdg-user-dir DESKTOP 2>/dev/null); M=${M:-$HOME/Desktop}
if [ "$M" != "$HOME" ]; then
  mkdir -p "$M"
  printf '%s\n' "$KISAYOL" > "$M/bilgebox.desktop"
  chmod +x "$M/bilgebox.desktop"
  gio set "$M/bilgebox.desktop" metadata::trusted true 2>/dev/null
fi
echo
if command -v ollama >/dev/null && ollama list 2>/dev/null | grep -q '^bilge'; then echo "Bilge modeli: kurulu"
else echo "Bilge modeli: HENÜZ YOK (küçük model: python3 kucuk_kur.py, büyük model: bash model_kur.sh)"; fi
echo "PROGRAM KURULDU. Masaüstündeki BilgeBox simgesine çift tıklayın."
