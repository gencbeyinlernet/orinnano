#!/bin/bash
# Bilge modelini Ollama'ya elle yükler, 8 GB belleğe sığması için ayar yapar ve dener.
# Çalıştırma: bash model_kur.sh      Yarıda kalırsa yeniden çalıştırılabilir; inen dosya silinmez.
cd "$(dirname "$0")" || exit 1
D="$(pwd)/indirilen"
DEPO=${DEPO:-/usr/share/ollama/.ollama/models/blobs}
bitir(){ echo; echo "DUR: $*"; exit 1; }
# parmak izinin başı | kaynak | dosya adı (boşsa yalnızca inmiş dosya aranır)
ADAYLAR=(
  "56b2bd6c5933|xymoxy/Moxy-Bilge-9B-Base-TR-GGUF|Moxy-Bilge-9B-Base-TR-Q4-uyumlu.gguf"
  "cfb6730d1618|BEG19/BEG19-Bilge-9B-Base-GGUF|"
)
# Sırayla denenen ayarlar: soldaki en hızlısı, sağa doğru bellek kullanımı azalır, hız düşer.
AYARLAR=("" "num_batch 128" "num_batch 128;num_gpu 28" "num_batch 64;num_gpu 16")

bekle(){ for _ in $(seq 60); do curl -fs http://127.0.0.1:11434/api/version >/dev/null && return 0; sleep "${BEKLE:-1}"; done; return 1; }
yer_ac(){ sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; }
bellek(){ LC_ALL=C free -m | awk '/^Mem/{printf "Boş bellek: %.1f / %.1f GB\n", $7/1024, $2/1024}'; }
dene(){
  python3 -c '
import sys, threading, time
import cekirdek as c
t = time.time()
try:
    y = "".join(c.uret(c.istem_soru("Kırtasiye bir günde 40 defter satmıştır.", "Kaç defter satılmıştır?"), 20, ["\n"], threading.Event())).strip()
except c.Hata as e:
    sys.exit("  Olmadı: " + str(e)[:160])
print("  Yanıt: %s | beklenen: 40 | %.0f sn (ilk açılış dahil)" % (y or "(boş)", time.time() - t))
sys.exit(0 if y else 1)'
}

echo "1/3 Bellek hazırlanıyor (parola sorarsa cihazın parolasını yazın)..."
sudo -v || bitir "Parola kabul edilmedi."
if pgrep -f 'firefox|thunderbird|chrom(e|ium)' >/dev/null && [ -t 0 ]; then
  read -rp "BilgeBox'ta Firefox veya e-posta programı açık. Kapatın, sonra Enter'a basın: " _
fi
# Masaüstü gerektiğinde diske taşınabilsin diye SSD üzerinde takas alanı
if ! swapon --show=TYPE --noheadings 2>/dev/null | grep -q file; then
  if sudo fallocate -l 12G /bilgebox.swap && sudo chmod 600 /bilgebox.swap && sudo mkswap -q /bilgebox.swap && sudo swapon -p 200 /bilgebox.swap; then
    grep -q '^/bilgebox.swap' /etc/fstab || echo '/bilgebox.swap none swap sw,pri=200 0 0' | sudo tee -a /etc/fstab >/dev/null
  else echo "Takas alanı açılamadı, onsuz sürüyor."; fi
fi
sudo mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment="OLLAMA_NUM_PARALLEL=1"\nEnvironment="OLLAMA_MAX_LOADED_MODELS=1"\nEnvironment="OLLAMA_FLASH_ATTENTION=1"\n' |
  sudo tee /etc/systemd/system/ollama.service.d/bilgebox.conf >/dev/null
sudo systemctl daemon-reload; sudo systemctl restart ollama
bekle || bitir "Ollama çalışmıyor. Cihazı yeniden başlatıp tekrar deneyin."

mkdir -p "$D"
if [ -f "$D/bilge.gguf" ]; then mv "$D/bilge.gguf" "$D/$(sha256sum < "$D/bilge.gguf" | cut -c1-12).gguf"; fi
for A in "${ADAYLAR[@]}"; do
  IFS='|' read -r IZ KAYNAK AD <<< "$A"; G="$D/$IZ.gguf"
  echo; echo "2/3 Model dosyası: $KAYNAK"
  if [ ! -f "$G" ]; then
    B=$(sudo find "$DEPO" -maxdepth 1 -type f -name "sha256-$IZ*" 2>/dev/null | grep -E '/sha256-[0-9a-f]{64}$' | head -1)
    if [ -n "$B" ]; then
      echo "İnmiş dosya bulundu, kopyalanıyor..."
      sudo cp "$B" "$G.yarim" && sudo chown "$(id -u):$(id -g)" "$G.yarim" || bitir "Dosya kopyalanamadı (disk dolu olabilir)."
    elif [ -n "$AD" ]; then
      echo "İndiriliyor (yaklaşık 5,5 GB)..."
      curl -fL --retry 5 -C - -o "$G.yarim" "https://huggingface.co/$KAYNAK/resolve/main/$AD" || { echo "İndirilemedi."; continue; }
    else echo "İnmiş dosya yok."; continue; fi
    echo "Dosya sağlam mı bakılıyor..."
    case "$(sha256sum < "$G.yarim")" in
      "$IZ"*) mv "$G.yarim" "$G";;
      *) echo "Dosya eksik veya bozuk."; mv "$G.yarim" "$G.bozuk"; continue;;
    esac
  fi
  printf 'FROM %s\n' "$G" > "$D/Modelfile"
  ollama create bilge -f "$D/Modelfile" || { echo "Yüklenemedi."; continue; }
  echo; echo "3/3 Model deneniyor, her deneme birkaç dakika sürebilir..."
  for Y in "${AYARLAR[@]}"; do
    { echo "FROM $G"; [ -z "$Y" ] || tr ';' '\n' <<< "$Y" | sed 's/^/PARAMETER /'; } > "$D/Modelfile"
    [ -z "$Y" ] || ollama create bilge -f "$D/Modelfile" >/dev/null 2>&1
    yer_ac; echo "Ayar: ${Y:-olağan}. $(bellek)"
    if dene; then
      echo "  Yük: $(ollama ps 2>/dev/null | awk 'NR==2')"
      echo "  Dosya: $KAYNAK ($IZ), ayar: ${Y:-olağan}"
      rm -f "$D"/*.gguf "$D"/*.bozuk "$D/Modelfile"
      echo; echo "BİLGE HAZIR"; exit 0
    fi
    bekle || { sudo systemctl restart ollama; bekle; }
  done
done
echo; echo "--- Bilgi ---"; bellek; swapon --show 2>/dev/null
ps -eo rss,comm --sort=-rss | awk 'NR>1&&NR<9{printf "%6.0f MB  %s\n",$1/1024,$2}'
sudo journalctl -u ollama -n 400 --no-pager 2>/dev/null | grep -iE 'error|fail|memory|unknown|kill' | cut -c1-220 | tail -12
bitir "Bilge çalıştırılamadı. '--- Bilgi ---' satırından sonrasını gönderin."
