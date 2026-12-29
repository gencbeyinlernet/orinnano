#!/usr/bin/env python3
"""Küçük Bilge-1B modelini bulur, indirir, dener ve programı ona ayarlar.  Çalıştırma: python3 kucuk_kur.py
Resmî GGUF dosyası olmadığından Hugging Face'teki topluluk çevirileri sırayla denenir;
yalnızca deneme sorularını doğru yanıtlayan kullanılır."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

import cekirdek as c

HF = os.environ.get("HF", "https://huggingface.co")
KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "indirilen")
AD = "bilge-1b"
NICEM = ("q8_0", "f16", "q6_k", "q5_k_m", "q4_k_m")        # soldan sağa tercih sırası
DENEME = [("Kırtasiye bir günde 40 defter satmıştır.", "Kaç defter satılmıştır?", "40"),
          ("Toplantı 4 Eylül günü kütüphanede yapılacaktır.", "Toplantı nerede yapılacaktır?", "kütüphane")]


def al(yol):
    with urllib.request.urlopen(HF + yol, timeout=30) as r:
        return json.load(r)


def adaylar():
    """Uygun depolar: önce adında 'base' geçenler, sonra çok indirilenler."""
    liste = al("/api/models?search=bilge&filter=gguf&sort=downloads&direction=-1&limit=500")
    uygun = [m["id"] for m in liste if re.search(r"(?<!\d)1b", m["id"].lower())
             and not re.search(r"embed|rerank|draft", m["id"].lower())]
    return sorted(uygun, key=lambda i: "base" not in i.lower())


def dosya_sec(depo):
    d = [(f["rfilename"], f["lfs"]["sha256"], f["lfs"].get("size", 0)) for f in al("/api/models/%s?blobs=true" % depo)["siblings"]
         if f["rfilename"].endswith(".gguf") and f.get("lfs") and "mmproj" not in f["rfilename"].lower()]
    # adında "uyumlu" geçenler yamasız Ollama ile çalışacak biçimde hazırlanmıştır
    d.sort(key=lambda x: ("uyumlu" not in x[0].lower(),
                          next((i for i, n in enumerate(NICEM) if n in x[0].lower().replace("-", "_")), 9)))
    return d[0] if d else None


def ozet(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def dene():
    dogru = 0
    for metin, soru, beklenen in DENEME:
        t = time.time()
        try:
            y = "".join(c.uret(c.istem_soru(metin, soru), 30, ["\n"], threading.Event())).strip()
        except c.Hata as e:
            print("   Olmadı:", e)
            return False
        print("   Soru: %s  Yanıt: %s  (%.1f sn)" % (soru, y or "(boş)", time.time() - t))
        dogru += beklenen in c.kucuk(y)
    return dogru == len(DENEME)


def main():
    # Büyük model denemesi hâlâ sürüyorsa durdur, belleği boşalt
    subprocess.run(["pkill", "-f", "model_kur.sh"], stderr=subprocess.DEVNULL)
    subprocess.run(["ollama", "stop", "bilge"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    c.MODEL = AD
    os.makedirs(KLASOR, exist_ok=True)
    print("1/2 Küçük Bilge modelleri aranıyor...", flush=True)
    try:
        liste = adaylar()
    except (OSError, ValueError) as e:
        sys.exit("DUR: Arama yapılamadı, internete bakın. (%s)" % e)
    if not liste:
        sys.exit("DUR: Uygun Bilge-1B dosyası bulunamadı.")
    print("    Bulunan: " + ", ".join(liste[:5]))
    for depo in liste[:5]:
        try:
            sec = dosya_sec(depo)
        except (OSError, ValueError, KeyError):
            sec = None
        if not sec:
            continue
        ad, iz, boy = sec
        yol = os.path.join(KLASOR, iz[:12] + ".gguf")
        print("\n2/2 %s / %s (%.1f GB)" % (depo, ad, boy / 1e9), flush=True)
        if not (os.path.exists(yol) and ozet(yol) == iz):
            if subprocess.run(["curl", "-fL", "--retry", "5", "-o", yol, "%s/%s/resolve/main/%s" % (HF, depo, ad)]).returncode:
                print("   İndirilemedi.")
                continue
            if ozet(yol) != iz:
                print("   Dosya eksik indi.")
                continue
        mf = os.path.join(KLASOR, "Modelfile-1b")
        with open(mf, "w") as f:
            f.write("FROM %s\n" % yol)
        if subprocess.run(["ollama", "create", AD, "-f", mf], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            print("   Yüklenemedi.")
            continue
        print("   Deneniyor...", flush=True)
        if dene():
            with open(c.MODEL_DOSYASI, "w") as f:
                f.write(AD + "\n")
            os.remove(yol)
            print("\n   Dosya: %s / %s (%s)" % (depo, ad, iz[:12]))
            print("\nKÜÇÜK BİLGE HAZIR. Masaüstündeki BilgeBox simgesine çift tıklayın.")
            return
        print("   Doğru yanıt vermedi, sıradakine geçiliyor.")
    sys.exit("\nDUR: Hiçbiri doğru çalışmadı. Bu ekranın yazısını gönderin.")


if __name__ == "__main__":
    main()
