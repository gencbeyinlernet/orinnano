"""Çalıştırma: python3 -m unittest discover -s testler   (model gerekmez, sahte sunucu kullanılır)"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cekirdek as c


class Sahte(http.server.BaseHTTPRequestHandler):
    istekler, modeller = [], ["bilge:latest"]

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._yaz([{"models": [{"name": m} for m in self.modeller]}])

    def do_POST(self):
        self.istekler.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._yaz([{"response": " 7 "}, {"response": "Mart"}, {"response": "", "done": True}])

    def _yaz(self, satirlar):
        self.send_response(200)
        self.end_headers()
        for s in satirlar:
            self.wfile.write(json.dumps(s).encode() + b"\n")


class Testler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Sahte)
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()
        c.OLLAMA = "http://127.0.0.1:%d" % cls.s.server_port
        cls.d = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()
        shutil.rmtree(cls.d)

    def setUp(self):
        Sahte.istekler.clear()

    def yol(self, ad):
        return os.path.join(self.d, ad)

    def test_gizle(self):
        m, n = c.gizle("No 10765432101, tel 0500 000 10 20, a@example.com, TR000000000000000000001021")
        self.assertEqual((m, n), ("No [KİMLİK NO], tel [TELEFON], [E-POSTA], [IBAN]", 4))

    def test_modele_kisisel_bilgi_gitmez(self):
        metin = "Hesap: TR00 0000 0000 0000\n0000 0010 21 ve 10765432101."
        list(c.soru_yanitla(metin, "0500 000 10 20 kimin?", threading.Event()))
        list(c.ozetle(metin, threading.Event()))
        list(c.yazi_hazirla("Dilekçe", metin, threading.Event()))
        list(c.genel_yanitla(metin, threading.Event()))
        self.assertEqual(len(Sahte.istekler), 4)
        for i in Sahte.istekler:
            for gizli in ("10765432101", "0010 21", "0500 000"):
                self.assertNotIn(gizli, i["prompt"])

    def test_uzun_belgede_dogru_bolum(self):
        dolgu = "\n".join("Madde %d: Genel hükümler ve idari esaslar burada anlatılır." % i for i in range(400))
        metin = dolgu + "\nPansiyon ücretinin son ödeme tarihi 15 Şubat olarak belirlenmiştir.\n" + dolgu
        bolum, tamam = c.ilgili_bolum(metin, "Pansiyon ücreti ne zaman ödenecek?")
        self.assertFalse(tamam)
        self.assertIn("15 Şubat", bolum)
        self.assertLessEqual(len(bolum), c.SIGAN)

    def test_bol_metni_kaybetmez(self):
        metin = "x" * 5000 + " son. " + "Kısa cümle. " * 500
        p = c.bol(metin)
        self.assertTrue(all(0 < len(x) <= c.PARCA for x in p))
        self.assertEqual("".join("".join(p).split()), "".join(metin.split()))

    def test_istem_baglama_sigar(self):
        # Türkçede en kötü durumda yaklaşık 2,2 karakter/token varsayılır.
        for istem, n in ((c.istem_soru("a" * c.SIGAN, "b" * 100), 120), (c.istem_ozet("a" * c.SIGAN), 160),
                         *((c.istem_yazi(t, "a" * 1200), 450) for t in c.ORNEK_YAZI)):
            self.assertLess(len(istem) / 2.2 + n, c.BAGLAM)

    def test_word_yaz_oku(self):
        m = "Sayın İlgili,\n\nA < B & C ğüşıöç"
        c.docx_yaz(self.yol("a.docx"), m)
        self.assertEqual(c.belge_oku(self.yol("a.docx"))[0], m)

    def test_eski_kodlama(self):
        with open(self.yol("a.txt"), "wb") as f:
            f.write("Şubat ığdır".encode("cp1254"))
        self.assertEqual(c.belge_oku(self.yol("a.txt"))[0], "Şubat ığdır")

    def test_anlasilir_hatalar(self):
        for ad in ("b.doc", "b.xyz", "b.docx", "b.pdf", "b.txt", "b.jpg"):
            open(self.yol(ad), "wb").close()
            with self.assertRaises(c.Hata, msg=ad):
                c.belge_oku(self.yol(ad))

    @unittest.skipUnless(shutil.which("tesseract") and shutil.which("pdftoppm"), "tesseract/poppler yok")
    def test_fotograf_ve_taranmis_pdf(self):
        from PIL import Image, ImageDraw, ImageFont
        r = Image.new("L", (1650, 700), 255)
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
        ImageDraw.Draw(r).text((80, 80), "Toplantı 4 Eylül günü kütüphanede\nyapılacaktır. Katılım zorunludur.", 0, f)
        r.save(self.yol("f.png"))
        r.save(self.yol("f.pdf"), resolution=200)
        for ad in ("f.png", "f.pdf"):
            self.assertIn("4 Eylül günü kütüphanede", c.belge_oku(self.yol(ad))[0], ad)

    def test_bosalt(self):
        c.bosalt()
        self.assertEqual(Sahte.istekler, [{"model": c.MODEL, "keep_alive": 0}])

    def test_model_durumu_ve_iptal(self):
        self.assertEqual(c.model_durumu(), "")
        self.assertEqual("".join(c.genel_yanitla("?", threading.Event())), " 7 Mart")
        dur = threading.Event()
        dur.set()
        self.assertEqual("".join(c.genel_yanitla("?", dur)), "")
        Sahte.modeller = []
        self.assertIn("kurulmamış", c.model_durumu())
        Sahte.modeller = ["bilge:latest"]


if __name__ == "__main__":
    unittest.main()
