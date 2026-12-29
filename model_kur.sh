#!/bin/bash
# Bilge modelini Ollama'ya elle yükler. "ollama pull" işin sonunda "no Location header" hatası verirse kullanılır.
# Önce daha önce inmiş dosyayı arar; yoksa doğrudan indirir.  Çalıştırma: bash model_kur.sh
cd "$(dirname "$0")" || exit 1
D="$(pwd)/indirilen"; G="$D/bilge.gguf"
DEPO=${DEPO:-/usr/share/ollama/.ollama/models/blobs}
dur(){ echo; echo "DUR: $*"; exit 1; }
# parmak izinin başı | kaynak | dosya adı (boşsa yalnızca inmiş dosya aranır)
ADAYLAR=(
  "56b2bd6c5933|xymoxy/Moxy-Bilge-9B-Base-TR-GGUF|Moxy-Bilge-9B-Base-TR-Q4-uyumlu.gguf"
  "cfb6730d1618|BEG19/BEG19-Bilge-9B-Base-GGUF|"
)
curl -fs http://127.0.0.1:11434/api/version >/dev/null || dur "Ollama çalışmıyor. Cihazı yeniden başlatıp tekrar deneyin."
mkdir -p "$D"
var(){ ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -qx bilge:latest; }
dene(){
  echo "Model deneniyor, ilk açılış biraz sürer..."
  python3 -c '
import sys, threading, time
import cekirdek as c
t = time.time()
try:
    y = "".join(c.uret(c.istem_soru("Kırtasiye bir günde 40 defter satmıştır.", "Kaç defter satılmıştır?"), 20, ["\n"], threading.Event())).strip()
except c.Hata as e:
    sys.exit("  " + str(e))
print("  Yanıt: %s | beklenen: 40 | %.0f sn" % (y or "(boş)", time.time() - t))
sys.exit(0 if y else 1)'
}
tamam(){
  rm -f "$D/bilge.gguf"
  echo "  Yük: $(ollama ps 2>/dev/null | awk 'NR==2')"
  echo; echo "BİLGE HAZIR"; exit 0
}

if var; then echo "Bilge zaten yüklü."; dene && tamam; dur "Bilge yüklü ama yanıt vermiyor. Bu ekranın yazısını gönderin."; fi
for A in "${ADAYLAR[@]}"; do
  IFS='|' read -r IZ KAYNAK AD <<< "$A"
  echo; echo "Kaynak: $KAYNAK"
  B=$(sudo find "$DEPO" -maxdepth 1 -type f -name "sha256-$IZ*" 2>/dev/null | grep -E '/sha256-[0-9a-f]{64}$' | head -1)
  if [ -n "$B" ]; then
    echo "İnmiş dosya bulundu, kopyalanıyor..."
    sudo cp "$B" "$G" && sudo chown "$(id -u):$(id -g)" "$G" || dur "Dosya kopyalanamadı (disk dolu olabilir)."
  elif [ -n "$AD" ]; then
    echo "İnmiş dosya yok, doğrudan indiriliyor (yaklaşık 5,5 GB)..."
    curl -fL --retry 5 -C - -o "$G.yarim" "https://huggingface.co/$KAYNAK/resolve/main/$AD" || { echo "İndirilemedi."; continue; }
    mv "$G.yarim" "$G"
  else echo "İnmiş dosya yok."; continue; fi
  echo "Dosya sağlam mı bakılıyor..."
  case "$(sha256sum < "$G")" in "$IZ"*) ;; *) echo "Dosya eksik veya bozuk."; continue;; esac
  printf 'FROM %s\n' "$G" > "$D/Modelfile"
  ollama create bilge -f "$D/Modelfile" || { echo "Yüklenemedi."; continue; }
  if dene; then echo "  Kullanılan dosya: $KAYNAK ($IZ)"; tamam; fi
  ollama rm bilge >/dev/null 2>&1
done
dur "Bilge yüklenemedi. Bu ekranın yazısını gönderin."
