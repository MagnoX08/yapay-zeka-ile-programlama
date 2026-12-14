import unittest
import hedef

class TestSiparisTutariHesapla(unittest.TestCase):

    def test_normal_durum(self):
        sonuc = hedef.siparis_tutari_hesapla(100.0, 5, 10.0)
        self.assertEqual(sonuc, 525.0)

    def test_sinir_deger_indirim_yok(self):
        sonuc = hedef.siparis_tutari_hesapla(100.0, 10, 0.0)
        self.assertEqual(sonuc, 1000.0)

    def test_sinir_deger_tam_indirim(self):
        sonuc = hedef.siparis_tutari_hesapla(100.0, 10, 100.0)
        self.assertEqual(sonuc, 75.0)

    def test_kargo_esik_deger_alti(self):
        sonuc = hedef.siparis_tutari_hesapla(999.0, 1, 0.0)
        self.assertEqual(sonuc, 1074.0)

    def test_kargo_esik_deger_uzeri(self):
        sonuc = hedef.siparis_tutari_hesapla(1000.0, 1, 0.0)
        self.assertEqual(sonuc, 1000.0)

    def test_hatali_girdi_negatif_fiyat(self):
        with self.assertRaises(ValueError):
            hedef.siparis_tutari_hesapla(-10.0, 5, 0.0)

    def test_hatali_girdi_sifir_adet(self):
        with self.assertRaises(ValueError):
            hedef.siparis_tutari_hesapla(100.0, 0, 0.0)

    def test_hatali_girdi_negatif_adet(self):
        with self.assertRaises(ValueError):
            hedef.siparis_tutari_hesapla(100.0, -1, 0.0)

    def test_gecersiz_oran_kucuk(self):
        with self.assertRaises(ValueError):
            hedef.siparis_tutari_hesapla(100.0, 5, -0.1)

    def test_gecersiz_oran_buyuk(self):
        with self.assertRaises(ValueError):
            hedef.siparis_tutari_hesapla(100.0, 5, 100.1)

    def test_ondalikli_degerler(self):
        sonuc = hedef.siparis_tutari_hesapla(33.33, 3, 15.5)
        self.assertAlmostEqual(sonuc, 159.29, places=2)

    def test_buyuk_deger(self):
        sonuc = hedef.siparis_tutari_hesapla(15000.0, 50, 10.0)
        self.assertEqual(sonuc, 675000.0)

if __name__ == '__main__':
    unittest.main()
