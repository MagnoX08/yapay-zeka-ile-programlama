import json
import os
import re
import google.generativeai as genai

API_KEY = "AIzaSyBxw2u026c4WpaKWIVwQCL85Myx5xNJ9AY"
genai.configure(api_key=API_KEY)

HEDEF_URUN_SAYISI = 50

SISTEM_MESAJI = f"""Sen kıdemli bir full-stack web ve e-ticaret mimarısın.
Kullanıcının mağaza konseptine göre eksiksiz, hatasız ve modern (HTML5, CSS3, ES6+ JavaScript) bir e-ticaret vitrini üret.

YANIT FORMATI KURALI (ÇOK ÖNEMLİ):
Yanıtında başka hiçbir açıklama veya metin yazma. Yalnızca şu 4 ayıraç etiketini sırasıyla kullan:
===PRODUCTS.JSON===
===INDEX.HTML===
===PRODUCT.HTML===
===CONTACT.HTML===

1) ===PRODUCTS.JSON===
- Geçerli bir JSON dizisi (array) olmalı ve TAM OLARAK {HEDEF_URUN_SAYISI} FARKLI ÜRÜN (id: 1'den {HEDEF_URUN_SAYISI}'ye kadar) içermelidir. Asla 50'den az ürün üretme veya "..." ile kısaltma yapma.
- En az 5-6 farklı kategoriye dengeli dağıt.
- Her ürün nesnesi şu alanlara sahip olmalıdır:
  {{
    "id": 1,
    "ad": "Ürün Adı",
    "kategori": "Kategori",
    "fiyat": 2450,
    "eski_fiyat": 2900,
    "stok": 14,
    "puan": 4.8,
    "gorsel": "https://placehold.co/600x400/1a1a2e/00f5d4?text=Urun+Adi",
    "kisa_aciklama": "Kısa ve öz ürün açıklaması.",
    "ozellikler": ["Özellik 1", "Özellik 2", "Özellik 3"]
  }}
- Token tasarrufu ve geçerli JSON için "kisa_aciklama" alanını 1 cümle ile sınırlı tut; 50 ürünün tamamını eksiksiz yaz.
- "gorsel" alanlarında yalnızca https://placehold.co/600x400/... formatında ürüne özel URL kullan.

2) ===INDEX.HTML===
- Ortak üst menü (navbar): Marka logosu, sayfa linkleri (Ana Sayfa, İletişim, Sepetim) ve sağ üstte canlı ürün sayacı rozeti taşıyan Sepet ikonu (id="sepet-sayac").
- Sepet durumunu localStorage üzerinde hem index.html hem product.html hem contact.html arasında senkronize tut (sepete tıklanınca açılan basit bir sepet çekmecesi/modalı da ekle).
- Hero Banner: Kampanya duyurusu, mağaza sloganı ve ürünlere kaydırma butonu.
- Arama & Filtreleme: Ürün adına göre anlık arama kutusu (input eventi) ve products.json içindeki kategorilere göre dinamik filtreleme butonları (Tümü, ...).
- Dinamik Kart Gridi: fetch('products.json') ile 50 ürünün tamamını okuyup kartları oluştur. Her kartta indirim oranı rozeti, stok < 5 ise "Son X ürün!" uyarısı, "Detaylar" linki (product.html?id=...) ve "Sepete Ekle" butonu olsun.
- Ortak alt bilgi (footer) ve mobil uyumlu (responsive) tasarım.

3) ===PRODUCT.HTML===
- index.html ile aynı navbar ve footer tasarımını paylaş.
- URL parametresinden id değerini oku: new URLSearchParams(window.location.search).get('id')
- products.json içinden ilgili ürünü bul; geçersiz veya eksik ID durumunda net bir "Ürün bulunamadı" uyarısı göster.
- Geçerli üründe: büyük ürün görseli, kategori etiketi, yıldız puanı, eski/yeni fiyat, teknik özellikler listesi (<ul>) ve stok bilgisi göster.
- Stok adedini aşmayacak şekilde sınırlandırılmış (- / +) adet seçici ve "Sepete Ekle" butonu ekle.

4) ===CONTACT.HTML===
- index.html ve product.html ile aynı navbar ve footer tasarımını paylaş.
- Mağaza Bilgileri: Kargo süresi, garanti koşulları ve müşteri memnuniyeti bilgi kartları.
- SSS (Akordeon): En az 4 sorudan oluşan, tıklandığında açılıp kapanan Sıkça Sorulan Sorular bölümü.
- İletişim Formu: Ad Soyad, E-posta, Konu ve Mesaj alanları; boş alan kontrolü ve e-posta format kontrolü yapan JavaScript doğrulaması.
"""


def blok_temizle(ham_metin: str, dil_etiketi: str | None = None) -> str:
    temiz = ham_metin.strip()
    temiz = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", temiz)
    temiz = re.sub(r"\n?```\s*$", "", temiz)
    if dil_etiketi:
        temiz = re.sub(rf"^{re.escape(dil_etiketi)}\s*\n", "", temiz, flags=re.IGNORECASE)
    return temiz.strip()


def ciktiyi_ayristir(ham_cikti: str) -> dict[str, str]:
    pattern = re.compile(
        r"===PRODUCTS\.JSON===\s*(.*?)\s*"
        r"===INDEX\.HTML===\s*(.*?)\s*"
        r"===PRODUCT\.HTML===\s*(.*?)\s*"
        r"===CONTACT\.HTML===\s*(.*)",
        re.DOTALL,
    )
    eslesme = pattern.search(ham_cikti)
    if not eslesme:
        raise ValueError(
            "Model çıktısı beklenen 4 ayıraç etiketini içermiyor (Yanıt token sınırında kesilmiş olabilir)."
        )

    products_raw = blok_temizle(eslesme.group(1), "json")
    index_html = blok_temizle(eslesme.group(2), "html")
    product_html = blok_temizle(eslesme.group(3), "html")
    contact_html = blok_temizle(eslesme.group(4), "html")

    parsed_products = json.loads(products_raw)
    if not isinstance(parsed_products, list) or len(parsed_products) < HEDEF_URUN_SAYISI:
        bulunan = len(parsed_products) if isinstance(parsed_products, list) else type(parsed_products).__name__
        raise ValueError(
            f"products.json en az {HEDEF_URUN_SAYISI} ürün içermelidir. Bulunan: {bulunan}"
        )

    valid_products_json = json.dumps(parsed_products, ensure_ascii=False, indent=2)

    return {
        "products.json": valid_products_json,
        "index.html": index_html,
        "product.html": product_html,
        "contact.html": contact_html,
    }


def dosyalari_kaydet(dosyalar: dict[str, str], cikti_klasoru: str | None = None) -> str:
    if cikti_klasoru is None:
        cikti_klasoru = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(cikti_klasoru, exist_ok=True)
    for dosya_adi, icerik in dosyalar.items():
        if not icerik.strip():
            raise ValueError(f"{dosya_adi} içeriği boş olamaz.")
        tam_yol = os.path.join(cikti_klasoru, dosya_adi)
        with open(tam_yol, "w", encoding="utf-8") as f:
            f.write(icerik)
    return cikti_klasoru


def main() -> None:
    if API_KEY == "GEMINI_API_ANAHTARINIZI_BURAYA_YAZIN" or not API_KEY.strip():
        raise RuntimeError(
            "Lütfen GEMINI_API_ANAHTARINIZI tanımlayın veya GEMINI_API_KEY ortam değişkenini ayarlayın."
        )

    magaza_talebi = input("E-ticaret mağaza konseptinizi tanımlayın: ").strip()
    if not magaza_talebi:
        magaza_talebi = (
            "Modern, fütüristik bir oyuncu ekipmanları ve teknoloji mağazası (CyberGear) oluştur. "
            "Koyu tema (Dark Mode) üzerine neon turkuaz ve mor vurgular kullan."
        )

    model = genai.GenerativeModel(model_name="gemini-3.5-flash-lite")
    prompt = f"{SISTEM_MESAJI}\n\nKullanıcı Mağaza Talebi:\n{magaza_talebi}"

    print(f"Gemini API'den {HEDEF_URUN_SAYISI} ürün ve 3 HTML sayfası üretiliyor...")
    response = model.generate_content(
        prompt,
        generation_config={
            "temperature": 0.4,
            "max_output_tokens": 65536,
        },
    )

    ham_cikti = getattr(response, "text", "") or ""
    if not ham_cikti.strip():
        raise RuntimeError("Gemini API boş yanıt döndürdü.")

    dosyalar = ciktiyi_ayristir(ham_cikti)
    kayit_dizini = dosyalari_kaydet(dosyalar)

    urun_sayisi = len(json.loads(dosyalar["products.json"]))
    print(f"Başarılı: {urun_sayisi} ürünlü products.json, index.html, product.html ve contact.html oluşturuldu.")
    print(f"Kayıt klasörü: {kayit_dizini}")


if __name__ == "__main__":
    main()
