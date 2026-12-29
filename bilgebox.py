#!/usr/bin/env python3
"""BİLGEBOX masaüstü programı. Çalıştırma: python3 bilgebox.py
Yapay zekâ desteğiyle yazılmıştır."""
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

import cekirdek as c

try:
    import tkinter as tk
    from tkinter import filedialog
except ModuleNotFoundError:
    sys.exit("Ekran bileşeni eksik. Kurulumu çalıştırın: bash kur.sh")

LACI, MAVI, ACIK, YAZI, SOLUK, ZEMIN, KIRMIZI = (
    "#17365d", "#2b5a96", "#e8eef6", "#1c1c1c", "#5a6472", "#ffffff", "#a32020")

# Sayfa: (başlık, ana sayfadaki açıklama, düğme, yönlendirme)
SAYFALAR = {
    "soru":  ("Belgeye soru sor", "Belgeyi seç, merak ettiğini yaz", "Sor", "Belge seçin, sorunuzu yazıp Sor'a basın."),
    "ozet":  ("Belgeyi özetle", "Uzun yazıyı kısaltır", "Özetle", "Belge seçin, sonra Özetle'ye basın."),
    "yazi":  ("Yazı hazırla", "Dilekçe, resmî yazı, e-posta", "Hazırla", "Türü seçin, ne istediğinizi kısaca yazın."),
    "gizle": ("Bilgileri gizle", "Kimlik no, telefon, IBAN, e-posta", "Gizle", "Belge seçin, sonra Gizle'ye basın."),
    "oku":   ("Fotoğraftan yazı oku", "Evrak fotoğrafını yazıya çevirir", "Fotoğraf seç", "Fotoğrafı seçin, yazısı sağda çıkar."),
    "genel": ("Serbest soru", "Belge olmadan soru sor", "Sor", "Sorunuzu yazın. Yanıt yanlış olabilir, kontrol edin."),
}


class Uygulama:
    def __init__(self, kok):
        self.kok = kok
        self.kuyruk = queue.Queue()
        self.iptal = threading.Event()
        self.is_no = 0
        self.mesgul = False
        self.sayfa = None
        self.belge = ""            # sayfalar arasında ortak belge metni
        self.belge_adi = ""
        self.yazi_istegi = ""
        self.tur = tk.StringVar(value="Dilekçe")

        en, boy = kok.winfo_screenwidth(), kok.winfo_screenheight()
        o = max(0.72, min(1.25, min(en / 1024, boy / 600)))
        self.f = lambda n, kalin=False: ("DejaVu Sans", max(8, round(n * o)), "bold" if kalin else "normal")
        self.b = lambda n: max(1, round(n * o))
        kok.title("BİLGEBOX")
        kok.configure(bg=ZEMIN)
        kok.geometry("%dx%d+0+0" % (min(en, 1280), min(boy, 800) - 30))
        kok.minsize(min(en, 600), min(boy - 30, 380))
        if en <= 1100:
            try:
                kok.attributes("-zoomed", True)
            except tk.TclError:
                pass

        ust = tk.Frame(kok, bg=LACI)
        ust.pack(fill="x")
        self.geri = self.dugme(ust, "‹ Ana sayfa", self.ana_sayfa, renk=MAVI)
        self.baslik = tk.Label(ust, bg=LACI, fg="white", font=self.f(16, True))
        self.baslik.pack(side="left", padx=self.b(12), pady=self.b(8))
        tk.Label(ust, text="İnternetsiz çalışır", bg=LACI, fg="white", font=self.f(10)).pack(side="right", padx=self.b(12))

        alt = tk.Frame(kok, bg=ACIK)
        alt.pack(side="bottom", fill="x")
        tk.Label(alt, text="Model: %s  ·  Built with Bilge — bilge.gov.tr/license" % c.MODEL, bg=ACIK, fg=SOLUK, font=self.f(8)).pack(side="right", padx=self.b(8))
        self.bilgi = tk.Label(alt, bg=ACIK, fg=YAZI, font=self.f(11), anchor="w", justify="left")
        self.bilgi.pack(side="left", fill="x", expand=True, padx=self.b(10), pady=self.b(5))

        self.govde = tk.Frame(kok, bg=ZEMIN)
        self.govde.pack(fill="both", expand=True)
        kok.protocol("WM_DELETE_WINDOW", self.kapat)
        self.ana_sayfa()
        self.kok.after(80, self.bak)
        self.durum_sor()

    # ---------------------------------------------------------- yardımcılar
    def dugme(self, yer, ad, is_, renk=LACI, boy=12):
        return tk.Button(yer, text=ad, command=is_, font=self.f(boy, True), bg=renk, fg="white",
                         activebackground=MAVI, activeforeground="white", disabledforeground="#b9c4d3",
                         relief="flat", bd=0, highlightthickness=0, padx=self.b(12), pady=self.b(7), cursor="hand2")

    def yaz(self, metin, hata=False):
        self.bilgi.configure(text=metin, fg=KIRMIZI if hata else YAZI)

    def kutu(self, yer, renk="white"):
        cerceve = tk.Frame(yer, bg="#9aa7b8", padx=1, pady=1)
        kaydir = tk.Scrollbar(cerceve, width=self.b(16))
        kaydir.pack(side="right", fill="y")
        t = tk.Text(cerceve, font=self.f(12), wrap="word", width=10, height=3, bg=renk, fg=YAZI, bd=0, undo=True,
                    highlightthickness=0, padx=self.b(8), pady=self.b(6), yscrollcommand=kaydir.set)
        t.pack(side="left", fill="both", expand=True)
        kaydir.configure(command=t.yview)
        t.bind("<Control-a>", lambda _: (t.tag_add("sel", "1.0", "end"), "break")[1])
        return cerceve, t

    def temizle_govde(self):
        self.durdur()
        self.sakla()
        for w in self.govde.winfo_children():
            w.destroy()

    def sakla(self):
        """Sayfa değişirken kullanıcının yazdığını kaybetme."""
        if self.sayfa in ("soru", "ozet", "gizle"):
            self.belge = self.giris.get("1.0", "end").strip()
            if not self.belge:
                self.belge_adi = ""
        elif self.sayfa == "yazi":
            self.yazi_istegi = self.giris.get("1.0", "end").strip()

    def kapat(self):
        self.iptal.set()
        self.kok.destroy()
        c.bosalt()

    # ---------------------------------------------------------- ana sayfa
    def ana_sayfa(self):
        self.temizle_govde()
        self.sayfa = None
        self.geri.pack_forget()
        self.baslik.configure(text="BİLGEBOX")
        self.yaz("Ne yapmak istiyorsunuz? Bir kutuya dokunun.")
        ic = tk.Frame(self.govde, bg=ZEMIN)
        ic.pack(fill="both", expand=True, padx=self.b(10), pady=self.b(10))
        for i, (ad, (baslik, aciklama, _, _)) in enumerate(SAYFALAR.items()):
            s, k = divmod(i, 3)
            ic.rowconfigure(s, weight=1, uniform="s")
            ic.columnconfigure(k, weight=1, uniform="k")
            kart = tk.Frame(ic, bg=LACI, cursor="hand2")
            kart.grid(row=s, column=k, sticky="nsew", padx=self.b(6), pady=self.b(6))
            yazi = tk.Frame(kart, bg=LACI)
            yazi.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.92)
            a = tk.Label(yazi, text=baslik, bg=LACI, fg="white", font=self.f(16, True))
            b = tk.Label(yazi, text=aciklama, bg=LACI, fg="#d5e0ee", font=self.f(11))
            a.pack(fill="x")
            b.pack(fill="x", pady=(self.b(6), 0))
            parca = (kart, yazi, a, b)
            kart.bind("<Configure>", lambda e, a=a, b=b: [x.configure(wraplength=int(e.width * 0.9)) for x in (a, b)])
            for w in parca:
                w.bind("<Button-1>", lambda _, ad=ad: self.ac(ad))
                w.bind("<Enter>", lambda _, p=parca: [x.configure(bg=MAVI) for x in p])
                w.bind("<Leave>", lambda _, p=parca: [x.configure(bg=LACI) for x in p])

    # ---------------------------------------------------------- çalışma sayfası
    def ac(self, ad):
        self.temizle_govde()
        self.sayfa = ad
        baslik, _, eylem, yon = SAYFALAR[ad]
        self.geri.pack(side="left", padx=(self.b(8), 0), pady=self.b(6), before=self.baslik)
        self.baslik.configure(text=baslik)
        self.yaz(yon)
        p = self.b(8)
        g = tk.Frame(self.govde, bg=ZEMIN)
        g.pack(fill="both", expand=True, padx=p, pady=p)
        g.columnconfigure((0, 1), weight=1, uniform="s")
        g.rowconfigure(1, weight=1)

        # Sol: kullanıcının verdiği
        sol = tk.Frame(g, bg=ZEMIN)
        sol.grid(row=0, column=0, sticky="ew", padx=(0, p))
        self.belge_etiketi = None
        self.giris = None
        if ad in ("soru", "ozet", "gizle"):
            self.dugme(sol, "Belge seç", self.belge_sec, renk=MAVI).pack(side="left")
            self.dugme(sol, "Temizle", self.giris_temizle, renk=SOLUK, boy=10).pack(side="right")
            self.belge_etiketi = tk.Label(sol, text=self.belge_adi or "veya aşağıya yapıştırın", bg=ZEMIN, fg=SOLUK,
                                          font=self.f(10), anchor="w", width=1)
            self.belge_etiketi.pack(side="left", padx=p, fill="x", expand=True)
        elif ad == "yazi":
            for t in c.ORNEK_YAZI:
                tk.Radiobutton(sol, text=t, value=t, variable=self.tur, indicatoron=False, font=self.f(10, True),
                               bg=ACIK, fg=LACI, selectcolor="#ffd966", activebackground=ACIK, relief="flat", bd=0,
                               highlightthickness=0, padx=self.b(7), pady=self.b(8)).pack(side="left", padx=(0, self.b(4)))
        else:
            tk.Label(sol, text="Fotoğraf" if ad == "oku" else "Sorunuz", bg=ZEMIN, fg=LACI,
                     font=self.f(12, True), pady=self.b(7)).pack(side="left")
        if ad == "oku":
            self.belge_etiketi = tk.Label(g, text="Henüz fotoğraf seçilmedi.\n\nNet, düz ve aydınlık çekilmiş\nfotoğraflar daha doğru okunur.",
                                          bg=ACIK, fg=SOLUK, font=self.f(12), wraplength=self.b(420))
            self.belge_etiketi.grid(row=1, column=0, sticky="nsew", padx=(0, p), pady=p)
        else:
            cer, self.giris = self.kutu(g)
            cer.grid(row=1, column=0, sticky="nsew", padx=(0, p), pady=p)
            self.giris.insert("1.0", {"yazi": self.yazi_istegi, "genel": ""}.get(ad, self.belge))

        # Sağ: sonuç
        sag = tk.Frame(g, bg=ZEMIN)
        sag.grid(row=0, column=1, sticky="ew")
        tk.Label(sag, text="Sonuç", bg=ZEMIN, fg=LACI, font=self.f(12, True), pady=self.b(7)).pack(side="left")
        self.dugme(sag, "Kaydet", self.kaydet, renk=SOLUK, boy=10).pack(side="right")
        self.dugme(sag, "Kopyala", self.kopyala, renk=SOLUK, boy=10).pack(side="right", padx=self.b(6))
        cer, self.sonuc = self.kutu(g, ACIK)
        cer.grid(row=1, column=1, sticky="nsew", pady=p)

        # Alt: soru ve eylem düğmesi
        s = tk.Frame(g, bg=ZEMIN)
        s.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.eylem = self.dugme(s, eylem, self.calistir, boy=14)
        self.eylem.pack(side="right")
        self.soru = None
        if ad == "soru":
            tk.Label(s, text="Sorunuz:", bg=ZEMIN, fg=LACI, font=self.f(12, True)).pack(side="left", padx=(0, p))
            self.soru = tk.Entry(s, font=self.f(13), relief="solid", bd=1)
            self.soru.pack(side="left", fill="x", expand=True, ipady=self.b(6), padx=(0, p))
            self.soru.bind("<Return>", lambda _: self.calistir())
            self.soru.focus_set()
        elif ad == "oku":
            self.dugme(s, "Bu yazıyı özetle", lambda: self.devret("ozet"), renk=MAVI).pack(side="left")
            self.dugme(s, "Bu yazıya soru sor", lambda: self.devret("soru"), renk=MAVI).pack(side="left", padx=p)
        else:
            not_ = {"gizle": "Ad, soyad ve adres gizlenmez; paylaşmadan önce kontrol edin.",
                    "yazi": "Köşeli ayraçlı yerleri siz doldurun.",
                    "ozet": "Özeti belgeyle karşılaştırın.",
                    "genel": "Yapay zekâ yanılabilir. Önemli bilgileri doğrulayın."}[ad]
            tk.Label(s, text=not_, bg=ZEMIN, fg=SOLUK, font=self.f(10)).pack(side="left")
            self.giris.focus_set()

    def giris_temizle(self):
        self.giris.delete("1.0", "end")
        self.belge = self.belge_adi = ""
        self.belge_etiketi.configure(text="veya aşağıya yapıştırın")
        self.sonuc_koy("")

    def sonuc_koy(self, metin):
        self.sonuc.delete("1.0", "end")
        self.sonuc.insert("1.0", metin)

    def devret(self, ad):
        metin = self.sonuc.get("1.0", "end").strip()
        if self.mesgul or not metin:
            self.yaz("Önce bir fotoğraf seçin ve okunmasını bekleyin.")
            return
        self.belge, self.belge_adi = metin, "Fotoğraftan okunan yazı"
        self.ac(ad)

    # ---------------------------------------------------------- dosya seçme
    def dosya_sec(self, uzantilar, baslik):
        desen = " ".join("*%s *%s" % (u, u.upper()) for u in uzantilar)
        if shutil.which("zenity"):
            komut = ["zenity", "--file-selection", "--title=" + baslik,
                     "--file-filter=Uygun dosyalar | " + desen, "--filename=" + os.path.expanduser("~") + "/"]
            p = subprocess.Popen(komut, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            while p.poll() is None:       # pencere donmasın
                self.kok.update()
                time.sleep(0.03)
            yol = p.stdout.read().decode("utf-8", "surrogateescape").rstrip("\n")
            if p.returncode in (0, 1):
                return yol
        return filedialog.askopenfilename(parent=self.kok, title=baslik,
                                          filetypes=[("Uygun dosyalar", desen.split())]) or ""

    def belge_sec(self, uzantilar=c.BELGE + c.RESIM, baslik="Belge seçin"):
        if self.mesgul:
            return
        sayfa = self.sayfa
        self.mesgul = True
        try:
            yol = self.dosya_sec(uzantilar, baslik)
        except tk.TclError:               # seçim sırasında program kapatıldı
            return
        finally:
            self.mesgul = False
        if yol and self.sayfa == sayfa:
            self.belge_ac(yol)

    def belge_ac(self, yol):
        ad = os.path.basename(yol)

        def is_(no):
            metin, uyari = c.belge_oku(yol, lambda s: self.kuyruk.put(("bilgi", no, s)))
            self.kuyruk.put(("belge", no, (ad, metin, uyari)))
        self.baslat(is_, "Belge okunuyor…", sessiz_bitis=True)

    # ---------------------------------------------------------- işi yürütme
    def calistir(self):
        if self.mesgul:
            self.durdur()
            self.yaz("Durduruldu.")
            return
        ad = self.sayfa
        if ad == "oku":
            self.belge_sec(c.RESIM + (".pdf",), "Fotoğraf seçin")
            return
        metin = self.giris.get("1.0", "end").strip()
        if not metin:
            self.yaz({"yazi": "Önce ne istediğinizi yazın. Örnek: iki gün izin istiyorum",
                      "genel": "Önce sorunuzu yazın."}.get(ad, "Önce belge seçin veya metni yapıştırın."), True)
            return
        if ad == "gizle":
            yeni, n = c.gizle(metin)
            self.sonuc_koy(yeni)
            self.yaz("%d kişisel bilgi gizlendi." % n if n else "Gizlenecek kimlik no, telefon, e-posta veya IBAN bulunamadı.")
            return
        iptal = self.iptal = threading.Event()
        if ad == "soru":
            soru = self.soru.get().strip()
            if not soru:
                self.yaz("Önce sorunuzu yazın.", True)
                self.soru.focus_set()
                return
            uretici = lambda no: c.soru_yanitla(metin, soru, iptal)
        elif ad == "ozet":
            uretici = lambda no: c.ozetle(metin, iptal, lambda s: self.kuyruk.put(("bilgi", no, s)))
        elif ad == "yazi":
            tur = self.tur.get()
            uretici = lambda no: c.yazi_hazirla(tur, metin, iptal)
        else:
            uretici = lambda no: c.genel_yanitla(metin, iptal)

        def is_(no):
            durum = c.model_durumu()
            if durum:
                raise c.Hata(durum)
            for parca in uretici(no):
                self.kuyruk.put(("parca", no, parca))
        self.sonuc_koy("")
        self.baslat(is_, "Bilge düşünüyor… İlk yanıt biraz uzun sürebilir.")

    def baslat(self, is_, metin, sessiz_bitis=False):
        self.is_no += 1
        no = self.is_no
        self.mesgul = True
        self.eylem.configure(text="Durdur", bg=KIRMIZI)
        self.yaz(metin)
        t = time.time()

        def calis():
            try:
                is_(no)
                self.kuyruk.put(("bitti", no, None if sessiz_bitis else time.time() - t))
            except c.Hata as e:
                self.kuyruk.put(("hata", no, str(e)))
            except Exception as e:
                self.kuyruk.put(("hata", no, "Beklenmeyen bir sorun oldu: %s" % str(e)[:120]))
        threading.Thread(target=calis, daemon=True).start()

    def durdur(self):
        self.iptal.set()
        self.is_no += 1               # eski işin kalan iletileri yok sayılır
        self.bitir()

    def bitir(self):
        self.mesgul = False
        if self.sayfa and self.eylem.winfo_exists():
            self.eylem.configure(text=SAYFALAR[self.sayfa][2], bg=LACI)

    def durum_sor(self):
        def is_():
            d = c.model_durumu()
            if d:
                self.kuyruk.put(("durum", None, d))
        threading.Thread(target=is_, daemon=True).start()

    def bak(self):
        try:
            while True:
                tur, no, veri = self.kuyruk.get_nowait()
                if tur == "durum":
                    if self.sayfa is None:
                        self.yaz(veri + " Gizleme ve fotoğraftan okuma yine çalışır.", True)
                    continue
                if no != self.is_no:
                    continue
                if tur == "bilgi":
                    self.yaz(veri)
                elif tur == "parca":
                    if self.sonuc.compare("end-1c", "==", "1.0"):
                        veri = veri.lstrip()
                    self.sonuc.insert("end", veri)
                    self.sonuc.see("end")
                elif tur == "belge":
                    ad, metin, uyari = veri
                    if self.sayfa == "oku":
                        self.sonuc_koy(metin)
                        self.belge_etiketi.configure(text=ad)
                    else:
                        self.giris.delete("1.0", "end")
                        self.giris.insert("1.0", metin)
                        self.belge_adi = ad
                        self.belge_etiketi.configure(text=ad)
                        self.sonuc_koy("")
                    self.yaz(uyari or "Belge hazır.")
                elif tur == "hata":
                    self.bitir()
                    self.yaz(veri, True)
                elif tur == "bitti":
                    self.bitir()
                    if veri is not None:
                        if self.sonuc.get("1.0", "end").strip():
                            self.yaz(("Bitti (%.1f sn). Son kararı siz verin." % veri).replace(".", ",", 1))
                        else:
                            self.yaz("Model boş yanıt verdi. Başka türlü yazıp deneyin.", True)
        except queue.Empty:
            pass
        self.kok.after(80, self.bak)

    # ---------------------------------------------------------- sonuç
    def kopyala(self):
        metin = self.sonuc.get("1.0", "end").strip()
        if not metin:
            self.yaz("Henüz sonuç yok.")
            return
        self.kok.clipboard_clear()
        self.kok.clipboard_append(metin)
        self.yaz("Kopyalandı.")

    def kaydet(self):
        metin = self.sonuc.get("1.0", "end").strip()
        if not metin or self.mesgul:
            self.yaz("Kaydedilecek sonuç henüz hazır değil.")
            return
        klasor = os.path.join(os.path.expanduser("~"), "BilgeBox Belgeleri")
        ad = "%s %s.docx" % (SAYFALAR[self.sayfa][0], time.strftime("%d.%m.%Y %H-%M-%S"))
        try:
            os.makedirs(klasor, exist_ok=True)
            c.docx_yaz(os.path.join(klasor, ad), metin)
        except OSError:
            self.yaz("Kaydedilemedi. Diskte yer kalmamış olabilir.", True)
            return
        self.yaz("Kaydedildi: BilgeBox Belgeleri / " + ad)


def main():
    kok = tk.Tk(className="BilgeBox")
    Uygulama(kok)
    kok.mainloop()


if __name__ == "__main__":
    main()
