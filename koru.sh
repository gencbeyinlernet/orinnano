#!/bin/bash
# Bellek dolunca masaüstünün değil, gerekirse yalnızca modelin kapanmasını sağlar.  Çalıştırma: bash koru.sh
# Geri alma: aşağıda yazılan iki bilgebox-koru.conf dosyasını silip cihazı yeniden başlatın.
S=${KOK:-}/etc/systemd/system
echo "Son kapanmanın izleri (parola sorarsa cihazın parolasını yazın):"
sudo journalctl -b --no-pager 2>/dev/null | grep -iE 'killed process|systemd-oomd.*killed|gnome-shell.*(signal|dumped)|Xorg.*(signal|dumped)' | cut -c1-170 | tail -5
sudo mkdir -p "$S/ollama.service.d" || { echo "DUR: Ayar yazılamadı."; exit 1; }
printf '[Service]\nOOMScoreAdjust=900\nRestart=always\n' | sudo tee "$S/ollama.service.d/bilgebox-koru.conf" >/dev/null
if systemctl is-active -q systemd-oomd; then     # bellek baskısında masaüstü oturumunu topluca kapatabiliyor
  sudo mkdir -p "$S/user@.service.d"
  printf '[Service]\nManagedOOMMemoryPressure=auto\nManagedOOMSwap=auto\n' | sudo tee "$S/user@.service.d/bilgebox-koru.conf" >/dev/null
  echo "Oturum koruması: açıldı"
fi
sudo systemctl daemon-reload && sudo systemctl restart ollama || { echo "DUR: Ollama yeniden başlatılamadı."; exit 1; }
sleep 3
LC_ALL=C free -h | awk '/^Mem/{print "Boş bellek: " $7} /^Swap/{print "Takas: " $3 " / " $2}'
echo "KORUMA AÇIK"
