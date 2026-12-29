"""BİLGEBOX çekirdeği: belge okuma, kişisel bilgi gizleme, istem yazma, modelle konuşma.

Ek Python paketi gerekmez. PDF için poppler-utils, fotoğraf için tesseract kullanılır.
Bütün işlemler cihazda yapılır; yalnızca 127.0.0.1 üzerindeki Ollama'ya bağlanılır.
Yapay zekâ desteğiyle yazılmıştır.
"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from xml.etree import ElementTree
from xml.sax.saxutils import escape

OLLAMA = os.environ.get("BILGEBOX_OLLAMA", "http://127.0.0.1:11434")
MODEL_DOSYASI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.txt")


def _model_adi():
    """Kullanılacak model: ortam değişkeni, yoksa kurulumun yazdığı model.txt, yoksa bilge."""
    try:
        with open(MODEL_DOSYASI) as f:
            dosyadan = f.read().strip()
    except OSError:
        dosyadan = ""
    return os.environ.get("BILGEBOX_MODEL") or dosyadan or "bilge"


MODEL = _model_adi()
BAGLAM = 2048          # test programıyla aynı; büyütmek 8 GB bellekte modeli yavaşlatır
PARCA = 1300           # belge parçasının en çok karakter sayısı
SIGAN = 2700           # tek istekte modele verilen en çok belge karakteri
OZET_EN_COK = 10       # özetlenecek en çok bölüm
OCR_EN_COK = 15        # taranmış PDF'te okunacak en çok sayfa

RESIM = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")
BELGE = (".pdf", ".docx", ".odt", ".txt", ".md", ".csv")


class Hata(Exception):
    """Kullanıcıya olduğu gibi gösterilecek, anlaşılır hata."""


def _model_hatasi(ayrinti):
    ayrinti = str(ayrinti)
    if "memory" in ayrinti.lower():
        return Hata("Bellek yetmedi. Açık programları (Firefox gibi) kapatıp yeniden deneyin.")
    return Hata("Model yanıt veremedi. " + ayrinti[:150])


# ------------------------------------------------------------------ 1. Gizleme
# Kurallar BILGEBOX_Ekran.py ile aynıdır. Sıra önemlidir: IBAN ve telefon, kimlik numarasından önce.
KURALLAR = [
    ("[IBAN]",      r"(?<!\w)TR(?:[ ]?\d){24}(?!\d)"),
    ("[E-POSTA]",   r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    ("[TELEFON]",   r"(?<!\d)(?:\+90|0)[ -]?\(?\d{3}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"),
    ("[KİMLİK NO]", r"(?<!\d)\d{11}(?!\d)"),
]


def gizle(metin):
    """Kişisel bilgileri etiketle değiştirir; yeni metni ve gizlenen alan sayısını döndürür."""
    toplam = 0
    for etiket, kural in KURALLAR:
        metin, n = re.subn(kural, etiket, metin)
        toplam += n
    return metin, toplam


def kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


# ------------------------------------------------------------------ 2. Belge okuma
def _calistir(komut, sure=180):
    if not shutil.which(komut[0]):
        raise Hata("Gerekli parça eksik: %s. Kurulumu (kur.sh) yeniden çalıştırın." % komut[0])
    try:
        p = subprocess.run(komut, capture_output=True, timeout=sure,
                           env=dict(os.environ, OMP_THREAD_LIMIT="3"))
    except subprocess.TimeoutExpired:
        raise Hata("Belge çok büyük, okunması çok uzun sürdü.")
    if p.returncode:
        raise Hata("Belge okunamadı. Dosya bozuk veya şifreli olabilir.")
    return p.stdout.decode("utf-8", "replace")


def _duzelt(metin):
    metin = metin.replace("\r", "").replace("\x0c", "\n").replace("\u00ad", "").replace("\x00", "")
    metin = "\n".join(re.sub(r"[ \t\u00a0]+", " ", s).strip() for s in metin.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", metin).strip()


def _resim_oku(dosya, klasor):
    try:                      # telefon fotoğrafı yan duruyorsa çevir, çok büyükse küçült
        from PIL import Image, ImageOps
        with Image.open(dosya) as r:
            r = ImageOps.exif_transpose(r).convert("L")
            r.thumbnail((3500, 3500))
            dosya = os.path.join(klasor, "resim.png")
            r.save(dosya)
    except ImportError:
        pass
    except Exception:
        raise Hata("Fotoğraf açılamadı. JPG veya PNG biçiminde deneyin.")
    return _calistir(["tesseract", dosya, "-", "-l", "tur"])


def _pdf_oku(dosya, klasor, bildir):
    metin = _calistir(["pdftotext", "-enc", "UTF-8", dosya, "-"])
    sayfa = max(metin.count("\x0c"), 1)
    if len(re.sub(r"\s", "", metin)) >= 30 * min(sayfa, 5):
        return metin, ""
    bildir("Taranmış belge, yazılar okunuyor…")
    _calistir(["pdftoppm", "-r", "200", "-gray", "-png", "-l", str(OCR_EN_COK), dosya,
               os.path.join(klasor, "s")], 300)
    resimler = sorted(a for a in os.listdir(klasor) if a.endswith(".png"))
    parca = []
    for i, ad in enumerate(resimler, 1):
        bildir("Sayfa okunuyor: %d / %d" % (i, len(resimler)))
        parca.append(_calistir(["tesseract", os.path.join(klasor, ad), "-", "-l", "tur"]))
    uyari = "Belge uzun: yalnızca ilk %d sayfa okundu." % OCR_EN_COK if sayfa > OCR_EN_COK else ""
    return "\n\n".join(parca), uyari


def _zip_xml(dosya, ic):
    try:
        with zipfile.ZipFile(dosya) as z:
            if z.getinfo(ic).file_size > 60_000_000:
                raise Hata("Belge çok büyük.")
            return ElementTree.fromstring(z.read(ic))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError):
        raise Hata("Belge açılamadı. Dosya bozuk veya şifreli olabilir.")


def _docx_oku(dosya):
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    satirlar = []
    for p in _zip_xml(dosya, "word/document.xml").iter(w + "p"):
        s = ""
        for e in p.iter():
            if e.tag == w + "t":
                s += e.text or ""
            elif e.tag == w + "tab":
                s += " "
            elif e.tag in (w + "br", w + "cr"):
                s += "\n"
        satirlar.append(s)
    return "\n".join(satirlar)


def _odt_oku(dosya):
    t = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    return "\n".join("".join(p.itertext()) for p in _zip_xml(dosya, "content.xml").iter()
                     if p.tag in (t + "p", t + "h"))


def _duz_oku(dosya):
    with open(dosya, "rb") as f:
        ham = f.read(20_000_000)
    for kod in ("utf-8-sig", "cp1254"):
        try:
            return ham.decode(kod)
        except UnicodeDecodeError:
            pass
    return ham.decode("utf-8", "replace")


def belge_oku(dosya, bildir=lambda s: None):
    """Dosyadaki yazıyı döndürür: (metin, uyarı)."""
    dosya = os.path.abspath(dosya)
    uzanti = os.path.splitext(dosya)[1].lower()
    if not os.path.isfile(dosya):
        raise Hata("Dosya bulunamadı.")
    uyari = ""
    with tempfile.TemporaryDirectory(prefix="bilgebox_") as klasor:
        if uzanti == ".pdf":
            metin, uyari = _pdf_oku(dosya, klasor, bildir)
        elif uzanti in RESIM:
            bildir("Fotoğraftaki yazı okunuyor…")
            metin = _resim_oku(dosya, klasor)
        elif uzanti == ".docx":
            metin = _docx_oku(dosya)
        elif uzanti == ".odt":
            metin = _odt_oku(dosya)
        elif uzanti in BELGE:
            metin = _duz_oku(dosya)
        elif uzanti == ".doc":
            raise Hata("Eski Word dosyası (.doc) açılamıyor. Word'de .docx olarak kaydedip deneyin.")
        else:
            raise Hata("Bu dosya türü açılamıyor. PDF, Word (.docx), metin veya fotoğraf seçin.")
    metin = _duzelt(metin)
    if not metin:
        raise Hata("Bu dosyada okunabilen yazı bulunamadı.")
    return metin, uyari


# ------------------------------------------------------------------ 3. Uzun belgeyi bölme
def bol(metin, boy=PARCA):
    """Metni cümle sınırlarından, en çok `boy` karakterlik parçalara böler."""
    parcalar, simdi = [], ""
    for c in re.split(r"(?<=[.!?:;])\s+|\n+", metin):
        c = " ".join(c.split())
        while len(c) > boy:
            kes = c.rfind(" ", 1, boy)
            kes = kes if kes > 0 else boy
            if simdi:
                parcalar.append(simdi)
                simdi = ""
            parcalar.append(c[:kes])
            c = c[kes:].strip()
        if not c:
            continue
        if simdi and len(simdi) + 1 + len(c) > boy:
            parcalar.append(simdi)
            simdi = c
        else:
            simdi = (simdi + " " + c).strip()
    if simdi:
        parcalar.append(simdi)
    return parcalar


def _kokler(s):
    # Türkçe ekleri kabaca atmak için kelimenin ilk 5 harfi alınır.
    return {k[:5] for k in re.findall(r"\w+", kucuk(s)) if len(k) > 2 or k.isdigit()}


def ilgili_bolum(metin, soru):
    """Belge uzunsa soruyla en ilgili parçaları seçer: (bölüm, tamamı_mı)."""
    duz = " ".join(metin.split())
    if len(duz) <= SIGAN:
        return duz, True
    parcalar = bol(metin)
    kok = [_kokler(p) for p in parcalar]
    aranan = _kokler(soru)
    agirlik = {k: math.log(1 + len(parcalar) / (1 + sum(k in x for x in kok))) for k in aranan}
    puan = [sum(agirlik[k] for k in aranan & x) for x in kok]
    secilen, boy = [], 0
    for i in sorted(range(len(parcalar)), key=lambda i: (-puan[i], i)):
        if boy + len(parcalar[i]) + 1 <= SIGAN:
            secilen.append(i)
            boy += len(parcalar[i]) + 1
    return " ".join(parcalar[i] for i in sorted(secilen)), False


# ------------------------------------------------------------------ 4. İstemler
# Bilge-9B-base temel modeldir, komut izlemez; bu yüzden her isteğin başına çözülmüş örnek konur.
ORNEK_SORU = [
    ("Belediye otobüsü 7 Mart'ta sefere başlayacaktır.", "Otobüs hangi tarihte sefere başlayacaktır?", "7 Mart"),
    ("Parkta yeni oyun alanı açılmıştır.", "Oyun alanının maliyeti ne kadardır?", "Belgede yok"),
    ("Dernek 60 aileye gıda kolisi dağıtmıştır.", "Kaç aileye koli dağıtılmıştır?", "60")]

ORNEK_OZET = [
    ("Mahalle kütüphanesi tadilat nedeniyle 3 Haziran'da kapanacaktır. Çalışmalar yaklaşık iki ay sürecektir. "
     "Bu sürede ödünç alınan kitaplar kültür merkezine teslim edilebilir. Çocuk etkinlikleri de aynı yerde yapılacaktır.",
     "Kütüphane tadilat için 3 Haziran'da yaklaşık iki ay kapanacak; kitap teslimi ve çocuk etkinlikleri kültür merkezinde yapılacak."),
    ("Yüzme kursuna bu yıl 120 kişi başvurmuştur. Havuzun kapasitesi 80 kişi olduğundan kayıtlar kura ile belirlenecektir. "
     "Kura 12 Nisan'da çekilecek, sonuçlar ilan panosunda duyurulacaktır.",
     "120 başvuruya karşı 80 kişilik yer olduğu için yüzme kursu kayıtları 12 Nisan'daki kura ile belirlenecek.")]

ORNEK_GENEL = [
    ("Su kaç derecede kaynar?", "Su, deniz seviyesinde 100 santigrat derecede kaynar."),
    ("Geri dönüşüm neden önemlidir?",
     "Geri dönüşüm, atık miktarını azaltır, ham madde ve enerji tasarrufu sağlar, çevre kirliliğini düşürür."),
    ("Toplantıya nasıl hazırlanılır?",
     "Önce gündem belirlenir, ilgili belgeler okunur, sorular not edilir ve toplantıya zamanında katılınır.")]

ORNEK_YAZI = {
    "Dilekçe": ("sokak lambası bozuk, onarılsın", """[İLGİLİ KURUM] MÜDÜRLÜĞÜNE

Oturduğum sokaktaki sokak lambası bir süredir yanmamaktadır. Bu durum akşam saatlerinde güvenlik sorununa yol açmaktadır.

Lambanın onarılması için gereğini saygılarımla arz ederim.

[TARİH]
[AD SOYAD]
[İMZA]
Adres: [ADRES]"""),
    "Resmî yazı": ("personele yangın tatbikatı yapılacağı bildirilsin", """T.C.
[KURUM ADI]

Sayı: [SAYI]
Konu: Yangın Tatbikatı

[İLGİLİ BİRİME]

Kurumumuzda çalışanların acil durumlara hazırlanması amacıyla yangın tatbikatı yapılacaktır. Tatbikat [TARİH] günü saat [SAAT]'te başlayacaktır.

Bütün personelin tatbikata katılması hususunda gereğini rica ederim.

[AD SOYAD]
[UNVAN]"""),
    "E-posta": ("toplantının ertelendiği haber verilsin", """Konu: Toplantının ertelenmesi

Sayın [AD SOYAD],

Planladığımız toplantı ileri bir tarihe ertelenmiştir. Yeni tarih kesinleştiğinde size ayrıca bilgi verilecektir.

Anlayışınız için teşekkür ederiz.

Saygılarımızla,
[AD SOYAD]"""),
    "Tutanak": ("depoda su sızıntısı görüldü, iki koli ıslandı", """TUTANAK

[TARİH] günü saat [SAAT]'te depoda yapılan kontrolde su sızıntısı olduğu görülmüştür. Sızıntı nedeniyle iki kolinin ıslandığı tespit edilmiştir.

İşbu tutanak tarafımızca düzenlenerek imza altına alınmıştır.

[AD SOYAD]          [AD SOYAD]
[İMZA]              [İMZA]"""),
}


def _temiz(metin):
    """Modele giden metin: önce tek satıra indirilir, sonra gizlenir (satıra bölünmüş IBAN da yakalanır)."""
    return gizle(" ".join(metin.split()))[0]


def istem_soru(bolum, soru):
    return ("Sorular yalnızca verilen metne göre kısa yanıtlanır. Yanıt metinde yoksa \"Belgede yok\" yazılır.\n\n" +
            "".join("Metin: %s\nSoru: %s\nYanıt: %s\n\n" % o for o in ORNEK_SORU) +
            "Metin: " + _temiz(bolum) + "\nSoru: " + _temiz(soru) + "\nYanıt:")


def istem_ozet(bolum):
    return ("Her metin, yalnızca içindeki bilgilerle kısaca özetlenir.\n\n" +
            "".join("Metin: %s\nÖzet: %s\n\n" % o for o in ORNEK_OZET) +
            "Metin: " + _temiz(bolum) + "\nÖzet:")


def istem_genel(soru):
    return ("Sorular Türkçe, doğru ve kısa biçimde yanıtlanır.\n\n" +
            "".join("Soru: %s\nYanıt: %s\n\n" % o for o in ORNEK_GENEL) +
            "Soru: " + _temiz(soru)[:1500] + "\nYanıt:")


def istem_yazi(tur, istek):
    konu, ornek = ORNEK_YAZI[tur]
    return ("Aşağıda istenen konularda yazılmış, düzgün Türkçeyle hazırlanmış yazılar vardır. "
            "Verilmeyen bilgiler köşeli ayraç içinde boş bırakılır.\n\n"
            "Tür: %s\nİstek: %s\nYazı:\n%s\n###\n\nTür: %s\nİstek: %s\nYazı:\n"
            % (tur, konu, ornek, tur, _temiz(istek)[:1200]))


# ------------------------------------------------------------------ 5. Model
def model_durumu():
    """Boş dize: hazır. Değilse kullanıcıya gösterilecek açıklama."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            adlar = [m["name"] for m in json.load(r).get("models", [])]
    except (OSError, ValueError):
        return "Yapay zekâ servisi çalışmıyor. Cihazı yeniden başlatın."
    if MODEL not in adlar and MODEL + ":latest" not in adlar:
        return "Bilge modeli henüz kurulmamış."
    return ""


def bosalt():
    """Modeli bellekten çıkarır; masaüstüne yaklaşık 6 GB yer açılır."""
    try:
        urllib.request.urlopen(urllib.request.Request(
            OLLAMA + "/api/generate", json.dumps({"model": MODEL, "keep_alive": 0}).encode(),
            {"Content-Type": "application/json"}), timeout=5).close()
    except (OSError, ValueError):
        pass


def uret(istem, en_cok, dur, iptal):
    """Modelin yanıtını parça parça verir. `iptal` (threading.Event) kurulursa durur."""
    govde = {"model": MODEL, "prompt": istem, "stream": True, "raw": True, "keep_alive": "30m",
             "options": {"temperature": 0, "seed": 1, "repeat_penalty": 1.0, "num_ctx": BAGLAM,
                         "num_predict": en_cok, "stop": dur}}
    istek = urllib.request.Request(OLLAMA + "/api/generate", json.dumps(govde).encode(),
                                   {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=600) as r:
            for satir in r:
                if iptal.is_set():
                    return
                p = json.loads(satir)
                if p.get("error"):
                    raise _model_hatasi(p["error"])
                if p.get("response"):
                    yield p["response"]
                if p.get("done"):
                    return
    except urllib.error.HTTPError as e:
        try:
            ayrinti = json.loads(e.read()).get("error", "")
        except ValueError:
            ayrinti = ""
        raise _model_hatasi(ayrinti)
    except (OSError, ValueError):
        raise Hata("Yapay zekâ servisine ulaşılamadı. Cihazı yeniden başlatıp deneyin.")


def soru_yanitla(metin, soru, iptal):
    bolum, tamam = ilgili_bolum(metin, soru)
    yield from uret(istem_soru(bolum, soru), 120, ["\n"], iptal)
    if not tamam and not iptal.is_set():
        yield "\n\nNot: Belge uzun olduğu için yalnızca soruyla en ilgili bölümlerine bakıldı."


def ozetle(metin, iptal, bildir=lambda s: None):
    parcalar = bol(metin, SIGAN)
    toplam, parcalar = len(parcalar), parcalar[:OZET_EN_COK]
    for i, p in enumerate(parcalar, 1):
        if iptal.is_set():
            return
        if len(parcalar) > 1:
            bildir("Özetleniyor: bölüm %d / %d" % (i, len(parcalar)))
            yield ("\n\n" if i > 1 else "") + "• "
        yield from uret(istem_ozet(p), 160, ["\n"], iptal)
    if toplam > OZET_EN_COK and not iptal.is_set():
        yield "\n\nNot: Belge uzun. %d bölümün ilk %d bölümü özetlendi." % (toplam, OZET_EN_COK)


def yazi_hazirla(tur, istek, iptal):
    yield from uret(istem_yazi(tur, istek), 450, ["###", "\nTür:", "\nİstek:"], iptal)


def genel_yanitla(soru, iptal):
    yield from uret(istem_genel(soru), 200, ["\n"], iptal)


# ------------------------------------------------------------------ 6. Kaydetme
def docx_yaz(dosya, metin):
    """Metni sade bir Word dosyası olarak kaydeder."""
    metin = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", metin)
    govde = "".join('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % escape(s) for s in metin.split("\n"))
    bas = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    with zipfile.ZipFile(dosya, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", bas +
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", bas +
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", bas +
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' +
                   govde + "</w:body></w:document>")
