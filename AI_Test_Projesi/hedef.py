def siparis_tutari_hesapla(birim_fiyat: float, adet: int, indirim_orani: float = 0.0) -> float:
    """
    Birim fiyat, adet ve yüzde indirim oranına göre net tutarı hesaplar.
    1000 TL ve üzerindeki ara toplamda kargo ücretsizdir; altında 75 TL kargo eklenir.
    """
    if birim_fiyat < 0:
        raise ValueError("Birim fiyat negatif olamaz.")
    if adet <= 0:
        raise ValueError("Adet pozitif bir tam sayı olmalıdır.")
    if not (0 <= indirim_orani <= 100):
        raise ValueError("İndirim oranı 0 ile 100 arasında olmalıdır.")

    ara_toplam = birim_fiyat * adet
    indirimli_tutar = ara_toplam * (1 - indirim_orani / 100.0)
    kargo_ucreti = 0.0 if indirimli_tutar >= 1000.0 else 75.0
    return round(indirimli_tutar + kargo_ucreti, 2)