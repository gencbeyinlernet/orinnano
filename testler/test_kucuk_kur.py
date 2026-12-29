import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cekirdek as c
import kucuk_kur as k

IZ = hashlib.sha256(b"model").hexdigest()


def al(yol):
    if yol.startswith("/api/models?"):
        return [{"id": i} for i in ("a/Bilge-embedding-1B-GGUF", "a/Bilge-9B-base-GGUF", "a/bilge-1b-rag-gguf",
                                    "a/Bilge-11B-GGUF", "a/Bilge-1B-base-GGUF")]
    return {"siblings": [{"rfilename": "README.md"}] + [{"rfilename": f, "lfs": {"sha256": IZ, "size": 1}}
                                                        for f in ("m-Q4_K_M.gguf", "m-Q8_0.gguf")]}


class Testler(unittest.TestCase):
    def kos(self, yanitlar):
        komutlar = []

        def run(komut, **_):
            komutlar.append(komut)
            if komut[0] == "curl":
                with open(komut[komut.index("-o") + 1], "wb") as f:
                    f.write(b"model")
            return subprocess.CompletedProcess(komut, 0)
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(k, al=al, KLASOR=d), \
                mock.patch.object(k.subprocess, "run", run), mock.patch.object(c, "MODEL", "bilge"), \
                mock.patch.object(c, "MODEL_DOSYASI", d + "/model.txt"), \
                mock.patch.object(c, "uret", lambda *a: iter([yanitlar.pop(0)])), mock.patch("builtins.print"):
            try:
                k.main()
            finally:
                self.url = [x[-1] for x in komutlar if x[0] == "curl"]
                self.secilen = open(d + "/model.txt").read().strip() if os.path.exists(d + "/model.txt") else None

    def test_once_base_ve_q8(self):
        self.kos(["40", "Kütüphanede"])
        self.assertEqual(self.secilen, "bilge-1b")
        self.assertEqual(self.url, [k.HF + "/a/Bilge-1B-base-GGUF/resolve/main/m-Q8_0.gguf"])

    def test_yanlis_yanitta_siradaki(self):
        self.kos(["abc", "abc", "40", "kütüphane"])
        self.assertEqual(self.secilen, "bilge-1b")

    def test_hicbiri_olmazsa_ayar_degismez(self):
        with self.assertRaises(SystemExit):
            self.kos(["x"] * 4)
        self.assertIsNone(self.secilen)


if __name__ == "__main__":
    unittest.main()
