# BİLGEBOX masaüstü programı

Jetson Orin Nano üzerinde, internetsiz çalışan Türkçe yapay zekâ programı. Dil modeli: Bilge (Ollama ile).

## Kurulum ve güncelleme

```bash
git clone -b claude/sweet-tesla-0ggmnj https://github.com/gencbeyinlernet/orinnano ~/orinnano
bash ~/orinnano/kur.sh
```

Model (ikisinden biri):

- Küçük, belleğe rahat sığar: `python3 ~/orinnano/kucuk_kur.py` (Bilge-1B)
- Büyük, 8 GB'a sığması zor: `bash ~/orinnano/model_kur.sh` (Bilge-9B)

Program, en son başarıyla kurulan modeli kullanır (`model.txt`).

Güncelleme: `git -C ~/orinnano pull && bash ~/orinnano/kur.sh`

## Özellikler

- Belgeye soru sorma ve belgeyi özetleme (PDF, Word .docx, .odt, metin, fotoğraf)
- Dilekçe, resmî yazı, e-posta ve tutanak taslağı
- Kimlik no, telefon, e-posta ve IBAN gizleme (metin modele gitmeden önce)
- Fotoğraftan ve taranmış belgeden yazı okuma (Tesseract)
- Sonucu Word dosyası olarak kaydetme (`~/BilgeBox Belgeleri`)

## Sınırlar

- Yapay zekâ yanılabilir; son kararı kullanıcı verir.
- Ad, soyad ve adres gizlenmez.
- Uzun belgede soruyla en ilgili bölümlere bakılır; özet ilk 10 bölümle sınırlıdır.
- Fotoğrafın içeriği yorumlanmaz, yalnızca üzerindeki yazı okunur.

## Dosyalar

`bilgebox.py` ekran, `cekirdek.py` işlemler, `kur.sh` kurulum, `testler/` otomatik testler.
Kod yapay zekâ desteğiyle yazılmıştır.
