from datetime import datetime
import os
import re
import subprocess
import sys
import ast
import time

try:
    from google import genai
    from google.genai import types
    from google.genai.errors import APIError as GeminiAPIError
except ImportError:
    genai = None
    types = None
    GeminiAPIError = Exception


KLASOR = os.path.dirname(os.path.abspath(__file__))
VARSAYILAN_HEDEF = os.path.join(KLASOR, "hedef.py")
TEST_DOSYA = os.path.join(KLASOR, "test_uretilen.py")
RAPOR_DOSYA = os.path.join(KLASOR, "rapor.txt")
GEMINI_MODEL = "gemini-3.5-flash-lite"


def baslik_yaz(aktif_hedef: str) -> None:
    print("\n" + "=" * 64)
    print(" YAPAY ZEKÂ DESTEKLİ OTOMATİK BİRİM TEST VE HATA ANALİZ SİSTEMİ")
    print("=" * 64)
    print(f" Aktif Hedef Dosya: {os.path.basename(aktif_hedef)}")
    print("-" * 64)
    print("1 - Kaynak kodu göster")
    print("2 - Kaynak kodu sözdizimi kontrolü yap")
    print("3 - Yapay zekâ ile test üret")
    print("4 - Üretilen testleri göster")
    print("5 - Testleri çalıştır")
    print("6 - Test sonuçlarını analiz et")
    print("7 - Yapay zekâ ile hata analizi yap")
    print("8 - Rapor oluştur / göster")
    print("9 - Tüm işlemleri sırayla otomatik çalıştır")
    print("10 - Test edilecek .py dosyasını seç")
    print("0 - Çıkış")
    print("-" * 64)


def hedef_dosya_sec(mevcut_hedef: str) -> str:
    py_dosyalar = sorted(
        f for f in os.listdir(KLASOR)
        if f.endswith(".py") and f not in {"main.py", os.path.basename(TEST_DOSYA)}
    )
    if py_dosyalar:
        print("\nKlasördeki Python dosyaları:")
        for idx, ad in enumerate(py_dosyalar, start=1):
            print(f"  {idx} - {ad}")
    secim = input("Dosya numarası veya dosya adı girin (iptal için Enter): ").strip()
    if not secim:
        return mevcut_hedef
    if secim.isdigit() and 1 <= int(secim) <= len(py_dosyalar):
        secilen = os.path.join(KLASOR, py_dosyalar[int(secim) - 1])
        print(f"[OK] Hedef dosya değiştirildi: {os.path.basename(secilen)}")
        return secilen
    aday = secim if secim.endswith(".py") else f"{secim}.py"
    tam_yol = aday if os.path.isabs(aday) else os.path.join(KLASOR, aday)
    if os.path.isfile(tam_yol):
        print(f"[OK] Hedef dosya değiştirildi: {os.path.basename(tam_yol)}")
        return tam_yol
    print(f"[HATA] '{aday}' bulunamadı. Mevcut dosya korundu.")
    return mevcut_hedef


def kaynak_kodu_oku(dosya_yolu: str = VARSAYILAN_HEDEF) -> str | None:
    print(f"[AŞAMA] {os.path.basename(dosya_yolu)} okunuyor...")
    if not os.path.isfile(dosya_yolu):
        print(f"[HATA] {dosya_yolu} bulunamadı.")
        return None
    try:
        with open(dosya_yolu, "r", encoding="utf-8") as f:
            icerik = f.read()
        if not icerik.strip():
            print(f"[UYARI] {os.path.basename(dosya_yolu)} boş.")
            return None
        print("[OK] Kaynak kod okundu.")
        return icerik
    except OSError as exc:
        print(f"[HATA] Dosya okunamadı: {exc}")
        return None


def kod_kontrol(kaynak_kod: str) -> tuple[bool, str]:
    print("[AŞAMA] Python sözdizimi kontrol ediliyor...")
    try:
        ast.parse(kaynak_kod)
        print("[OK] Sözdizimi geçerli.")
        return True, "Sözdizimi hatası bulunamadı."
    except SyntaxError as exc:
        mesaj = f"SyntaxError (Satır {exc.lineno}): {exc.msg}"
        print(f"[HATA] {mesaj}")
        return False, mesaj


def _markdown_temizle(metin: str) -> str:
    temiz = re.sub(r"^```(?:python)?\s*\n", "", metin.strip(), flags=re.IGNORECASE)
    temiz = re.sub(r"\n```\s*$", "", temiz.strip())
    return temiz.strip() + "\n"


def _gemini_istemci_al():
    if genai is None or types is None:
        print("[HATA] 'google-genai' paketi kurulu değil. 'pip install google-genai' çalıştırın.")
        return None
    api_key = "API-ANAHTARI-BURAYA-GİRİLECEK"
    if not api_key:
        print("[HATA] GEMINI_API_KEY ortam değişkeni tanımlı değil.")
        return None
    return genai.Client(api_key=api_key)


def _icerik_uret_retry(istemci, contents: str, system_instruction: str | None = None) -> str:
    config_args = {"temperature": 0.2}
    if system_instruction:
        config_args["system_instruction"] = system_instruction

    son_hata = None
    for deneme in range(1, 3):
        try:
            yanit = istemci.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(**config_args),
            )
            return getattr(yanit, "text", "") or ""
        except GeminiAPIError as exc:
            son_hata = exc
            if "503" in str(exc) and deneme < 2:
                print("[UYARI] Sunucu yoğun (503), 3 saniye bekleyip tekrar deneniyor...")
                time.sleep(3)
                continue
            raise
    if son_hata:
        raise son_hata
    return ""


def test_kodu_uret(kaynak_kod: str, hedef_modul_adi: str = "hedef") -> str | None:
    print("[AŞAMA] Yapay zekâ testleri üretiyor...")
    istemci = _gemini_istemci_al()
    if istemci is None:
        return None

    system_instruction = (
        "Sen kıdemli bir QA otomasyon mühendisisin. "
        "Verilen Python modülü için standart kütüphane 'unittest' kullanan kapsamlı birim testleri üret. "
        "En az 8 anlamlı test metodu yaz. "
        "Şu senaryoları kapsa: normal durum, sınır değer (%0, %100, eşik değerler), "
        "hatalı girdi (negatif fiyat, adet<=0), geçersiz oran (<0 veya >100), "
        "ondalıklı değer, ValueError istisna testi, kargo kuralı ve büyük değer. "
        f"Hedef modülü '{hedef_modul_adi}' adıyla içe aktar. "
        "Yalnızca çalıştırılabilir saf Python kodu döndür; Markdown bloğu veya açıklama ekleme."
    )

    try:
        ham_kod = _icerik_uret_retry(istemci, kaynak_kod, system_instruction)
        test_kodu = _markdown_temizle(ham_kod)
        if not test_kodu.strip():
            print("[HATA] Yapay zekâ boş test kodu döndürdü.")
            return None

        try:
            ast.parse(test_kodu)
        except SyntaxError as exc:
            print(f"[UYARI] Üretilen test kodunda sözdizimi hatası (Satır {exc.lineno}); AI'dan 1 kez düzeltme isteniyor...")
            duzeltme_istegi = (
                f"Aşağıdaki unittest kodunda Satır {exc.lineno} konumunda SyntaxError ({exc.msg}) var. "
                "Sadece hatayı düzeltip çalıştırılabilir saf Python kodu döndür:\n\n"
                f"{test_kodu}"
            )
            ham_kod = _icerik_uret_retry(istemci, duzeltme_istegi, system_instruction)
            test_kodu = _markdown_temizle(ham_kod)
            ast.parse(test_kodu)

        print("[AI] [OK] Test kodu üretildi ve sözdizimi doğrulandı.")
        return test_kodu
    except SyntaxError as exc:
        print(f"[HATA] Düzeltme sonrası da test kodunda sözdizimi hatası (Satır {exc.lineno}): {exc.msg}")
        return None
    except GeminiAPIError as exc:
        print(f"[HATA] Gemini API hatası: {exc}")
        return None
    except Exception as exc:
        print(f"[HATA] Beklenmeyen hata (test üretimi): {exc}")
        return None


def test_dosyasini_kaydet(test_kodu: str, dosya_yolu: str = TEST_DOSYA) -> bool:
    print(f"[AŞAMA] {os.path.basename(dosya_yolu)} kaydediliyor...")
    if not test_kodu or not test_kodu.strip():
        print("[HATA] Kaydedilecek test kodu boş.")
        return False
    try:
        with open(dosya_yolu, "w", encoding="utf-8") as f:
            f.write(test_kodu)
        if os.path.getsize(dosya_yolu) == 0:
            print(f"[HATA] {os.path.basename(dosya_yolu)} boş oluşturuldu.")
            return False
        print(f"[OK] {os.path.basename(dosya_yolu)} kaydedildi.")
        return True
    except OSError as exc:
        print(f"[HATA] Test dosyası yazılamadı: {exc}")
        return False


def testleri_calistir(test_dosyasi: str = TEST_DOSYA) -> dict | None:
    print("[AŞAMA] Testler çalıştırılıyor...")
    if not os.path.isfile(test_dosyasi) or os.path.getsize(test_dosyasi) == 0:
        print(f"[HATA] Çalıştırılacak geçerli {os.path.basename(test_dosyasi)} bulunamadı.")
        return None

    calisma_klasoru = os.path.dirname(os.path.abspath(test_dosyasi))
    modul_adi = os.path.splitext(os.path.basename(test_dosyasi))[0]

    env = os.environ.copy()
    env["PYTHONPATH"] = calisma_klasoru + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    try:
        sonuc = subprocess.run(
            [sys.executable, "-m", "unittest", modul_adi, "-v"],
            capture_output=True,
            text=True,
            cwd=calisma_klasoru,
            env=env,
            timeout=30,
        )
        return {
            "returncode": sonuc.returncode,
            "stdout": sonuc.stdout,
            "stderr": sonuc.stderr,
            "basarili": sonuc.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        print("[HATA] Test çalıştırma zaman aşımına uğradı.")
        return None
    except OSError as exc:
        print(f"[HATA] Süreç başlatılamadı: {exc}")
        return None


def test_sonucu_analiz_et(sonuc: dict) -> dict:
    print("[AŞAMA] Test sonuçları analiz ediliyor...")
    birlesik_cikti = f"{sonuc.get('stdout', '')}\n{sonuc.get('stderr', '')}"

    ran_eslesme = re.search(r"Ran\s+(\d+)\s+tests?", birlesik_cikti)
    fail_eslesme = re.search(r"failures=(\d+)", birlesik_cikti)
    err_eslesme = re.search(r"errors=(\d+)", birlesik_cikti)

    toplam = int(ran_eslesme.group(1)) if ran_eslesme else 0
    basarisiz = int(fail_eslesme.group(1)) if fail_eslesme else 0
    hata_sayisi = int(err_eslesme.group(1)) if err_eslesme else 0
    toplam_bozuk = basarisiz + hata_sayisi
    gecen = max(toplam - toplam_bozuk, 0) if toplam > 0 else 0

    if sonuc["returncode"] == 0 and toplam > 0:
        ozet = f"{toplam} testin {gecen}'i geçti, 0'ı başarısız."
        print(f"[OK] {ozet}")
    elif toplam > 0:
        ozet = f"{toplam} testin {gecen}'i geçti, {toplam_bozuk}'i başarısız/hatalı (failures={basarisiz}, errors={hata_sayisi})."
        print(f"[UYARI] {ozet}")
    else:
        ozet = f"Test koşumu tamamlandı (returncode={sonuc['returncode']})."
        print(f"[UYARI] {ozet}")

    return {
        "toplam": toplam,
        "gecen": gecen,
        "basarisiz": basarisiz,
        "hata_sayisi": hata_sayisi,
        "ozet": ozet,
        "cikti": birlesik_cikti.strip(),
    }


def hata_analizi(kaynak_kod: str, test_cikti: str) -> str:
    print("[AŞAMA] Yapay zekâ hata analizi yapıyor...")
    istemci = _gemini_istemci_al()
    if istemci is None:
        return "AI analizi yapılamadı (istemci/API anahtarı eksik)."

    prompt = (
        "Aşağıdaki kaynak kodu ve başarısız/hatalı unittest çıktısını incele.\n"
        "1. Hata kaynak kodda mı, testte mi, yoksa her ikisinde mi? Açıkça belirt.\n"
        "2. Kök nedeni kısa ve net açıkla.\n"
        "3. Somut düzeltme önerisi sun.\n\n"
        f"--- KAYNAK KOD ---\n{kaynak_kod}\n\n"
        f"--- TEST ÇIKTISI ---\n{test_cikti}"
    )

    try:
        analiz_metni = _icerik_uret_retry(istemci, prompt).strip()
        if not analiz_metni:
            return "[AI] Boş analiz yanıtı alındı."
        print("[AI] [OK] Hata analizi tamamlandı.")
        return analiz_metni
    except GeminiAPIError as exc:
        msg = f"Gemini API hata analizi sırasında başarısız oldu: {exc}"
        print(f"[HATA] {msg}")
        return msg
    except Exception as exc:
        msg = f"Beklenmeyen hata (hata analizi): {exc}"
        print(f"[HATA] {msg}")
        return msg


def rapor_olustur(
    hedef_ad: str,
    analiz_dict: dict,
    ai_analiz_metni: str | None = None,
    rapor_yolu: str = RAPOR_DOSYA,
) -> bool:
    print(f"[AŞAMA] {os.path.basename(rapor_yolu)} güncelleniyor...")
    zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    bolum = (
        "\n" + "=" * 60 + "\n"
        f"Tarih/Saat : {zaman}\n"
        f"Hedef Dosya: {os.path.basename(hedef_ad)}\n"
        f"Özet       : {analiz_dict.get('ozet', 'Bilgi yok')}\n"
        "-" * 60 + "\n"
        f"Test Çıktısı:\n{analiz_dict.get('cikti', '')}\n"
        "-" * 60 + "\n"
        f"AI Hata Analizi:\n{ai_analiz_metni if ai_analiz_metni else 'Hata oluşmadığı için AI analizi gerekmedi.'}\n"
        + "=" * 60 + "\n"
    )
    try:
        with open(rapor_yolu, "a", encoding="utf-8") as f:
            f.write(bolum)
        print(f"[OK] Rapor {os.path.basename(rapor_yolu)} dosyasına eklendi.")
        return True
    except OSError as exc:
        print(f"[HATA] Rapor yazılamadı: {exc}")
        return False


def rapor_goster(rapor_yolu: str = RAPOR_DOSYA) -> None:
    if not os.path.isfile(rapor_yolu):
        print(f"[UYARI] Henüz {os.path.basename(rapor_yolu)} oluşturulmamış.")
        return
    with open(rapor_yolu, "r", encoding="utf-8") as f:
        print(f.read())


def tumunu_calistir(durum: dict) -> None:
    hedef = durum["hedef_dosya"]
    modul_adi = os.path.splitext(os.path.basename(hedef))[0]

    kaynak = kaynak_kodu_oku(hedef)
    if kaynak is None:
        return
    durum["kaynak_kod"] = kaynak

    gecerli, _ = kod_kontrol(kaynak)
    durum["sozdizimi_tamam"] = gecerli
    if not gecerli:
        print("[UYARI] Sözdizimi hatası nedeniyle işlem durduruldu.")
        return

    test_kodu = test_kodu_uret(kaynak, modul_adi)
    if not test_kodu or not test_dosyasini_kaydet(test_kodu, TEST_DOSYA):
        print("[UYARI] Test üretimi/kaydı başarısız; sonraki aşamalar durduruldu.")
        return
    durum["test_kodu"] = test_kodu
    durum["test_hazir"] = True

    sonuc = testleri_calistir(TEST_DOSYA)
    if sonuc is None:
        return
    durum["test_sonuc"] = sonuc

    analiz = test_sonucu_analiz_et(sonuc)
    durum["analiz"] = analiz

    ai_yorum = None
    if not sonuc["basarili"]:
        ai_yorum = hata_analizi(kaynak, analiz["cikti"])
    durum["ai_analiz"] = ai_yorum

    rapor_olustur(hedef, analiz, ai_yorum, RAPOR_DOSYA)


def menu() -> None:
    durum = {
        "hedef_dosya": VARSAYILAN_HEDEF,
        "kaynak_kod": None,
        "sozdizimi_tamam": False,
        "test_kodu": None,
        "test_hazir": False,
        "test_sonuc": None,
        "analiz": None,
        "ai_analiz": None,
    }

    while True:
        hedef = durum["hedef_dosya"]
        modul_adi = os.path.splitext(os.path.basename(hedef))[0]
        baslik_yaz(hedef)
        secim = input("Seçiminiz: ").strip()

        if secim == "0":
            print("[OK] Programdan çıkılıyor.")
            break
        elif secim == "1":
            kod = kaynak_kodu_oku(hedef)
            if kod is not None:
                durum["kaynak_kod"] = kod
                durum["sozdizimi_tamam"] = False
                print(f"\n--- {os.path.basename(hedef)} ---\n" + kod)
        elif secim == "2":
            if not durum["kaynak_kod"]:
                durum["kaynak_kod"] = kaynak_kodu_oku(hedef)
            if durum["kaynak_kod"]:
                durum["sozdizimi_tamam"], _ = kod_kontrol(durum["kaynak_kod"])
        elif secim == "3":
            if not durum["kaynak_kod"]:
                print("[UYARI] Önce 1 ile kaynak kodu okumalısınız.")
                continue
            if not durum["sozdizimi_tamam"]:
                print("[UYARI] Önce 2 ile sözdizimi kontrolünü geçmelisiniz.")
                continue
            test_kodu = test_kodu_uret(durum["kaynak_kod"], modul_adi)
            if test_kodu and test_dosyasini_kaydet(test_kodu, TEST_DOSYA):
                durum["test_kodu"] = test_kodu
                durum["test_hazir"] = True
        elif secim == "4":
            if os.path.isfile(TEST_DOSYA) and os.path.getsize(TEST_DOSYA) > 0:
                with open(TEST_DOSYA, "r", encoding="utf-8") as f:
                    print("\n--- test_uretilen.py ---\n" + f.read())
            else:
                print("[UYARI] Henüz üretilmiş bir test dosyası yok. Önce 3. adımı çalıştırın.")
        elif secim == "5":
            if not durum["test_hazir"] and not os.path.isfile(TEST_DOSYA):
                print("[UYARI] Test üretilmeden testler çalıştırılamaz. Önce 3. adımı çalıştırın.")
                continue
            sonuc = testleri_calistir(TEST_DOSYA)
            if sonuc is not None:
                durum["test_sonuc"] = sonuc
                durum["analiz"] = None
        elif secim == "6":
            if not durum["test_sonuc"]:
                print("[UYARI] Önce 5 ile testleri çalıştırmalısınız.")
                continue
            durum["analiz"] = test_sonucu_analiz_et(durum["test_sonuc"])
        elif secim == "7":
            if not durum["kaynak_kod"] or not durum["analiz"]:
                print("[UYARI] Hata analizi için kaynak kodun okunmuş ve test sonuçlarının analiz edilmiş olması gerekir.")
                continue
            if durum["test_sonuc"]["basarili"]:
                print("[OK] Tüm testler başarılı; hata analizi gerekmiyor.")
                continue
            durum["ai_analiz"] = hata_analizi(durum["kaynak_kod"], durum["analiz"]["cikti"])
        elif secim == "8":
            if durum["analiz"]:
                rapor_olustur(hedef, durum["analiz"], durum.get("ai_analiz"), RAPOR_DOSYA)
            rapor_goster(RAPOR_DOSYA)
        elif secim == "9":
            tumunu_calistir(durum)
        elif secim == "10":
            yeni_hedef = hedef_dosya_sec(hedef)
            if yeni_hedef != hedef:
                durum.update({
                    "hedef_dosya": yeni_hedef,
                    "kaynak_kod": None,
                    "sozdizimi_tamam": False,
                    "test_kodu": None,
                    "test_hazir": False,
                    "test_sonuc": None,
                    "analiz": None,
                    "ai_analiz": None,
                })
        else:
            print("[UYARI] Geçersiz seçim. Lütfen 0-10 arasında bir değer girin.")


def main() -> None:
    menu()


if __name__ == "__main__":
    main()