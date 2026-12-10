
import json
import re
from playwright.sync_api import sync_playwright

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"

def temiz(metin):
    return re.sub(r"[ \t]+", " ", metin or "").strip()

def satir_degeri(metin, etiket):
    satirlar = [temiz(x) for x in metin.splitlines() if temiz(x)]

    for i, satir in enumerate(satirlar):
        if satir.lower().strip(":") == etiket.lower():
            if i + 1 < len(satirlar):
                return satirlar[i + 1]

        if satir.lower().startswith(etiket.lower() + ":"):
            return temiz(satir.split(":", 1)[1])

    return None

def tarih_bul(metin, etiket):
    sonuc = re.search(
        etiket + r"\s*[:\-]?\s*(\d{2}\.\d{2}\.\d{4})",
        metin,
        re.I
    )
    return sonuc.group(1) if sonuc else None

def sartlari_oku(metin):
    kucuk = metin.lower()

    # Şehir
    sehir = satir_degeri(metin, "Şehir")

    # Kurum
    kurum = satir_degeri(metin, "İlan Sahibi")

    # Pozisyon tablosu
    pozisyon = satir_degeri(metin, "POZİSYON")
    egitim_yazi = satir_degeri(metin, "MEZUNİYET")
    cinsiyet = satir_degeri(metin, "CİNSİYET")
    adet_yazi = satir_degeri(metin, "ADET")

    # Eğitim
    egitim = None
    egitim_kontrol = (egitim_yazi or "").lower()

    if "ortaöğretim" in egitim_kontrol or "lise" in egitim_kontrol:
        egitim = "Lise"
    elif "ön lisans" in egitim_kontrol:
        egitim = "Ön Lisans"
    elif "lisans" in egitim_kontrol:
        egitim = "Lisans"

    if not egitim:
        if re.search(r"ön lisans mezunu", kucuk):
            egitim = "Ön Lisans"
        elif re.search(r"lise ve dengi|ortaöğretim mezunu", kucuk):
            egitim = "Lise"
        elif re.search(r"lisans mezunu", kucuk):
            egitim = "Lisans"

    # Cinsiyet
    cinsiyet = cinsiyet.title() if cinsiyet else None

    if cinsiyet not in ["Kadın", "Erkek"]:
        cinsiyet = None
        if re.search(r"sadece kadın|yalnızca kadın|kadın olmak", kucuk):
            cinsiyet = "Kadın"
        elif re.search(r"sadece erkek|yalnızca erkek|erkek olmak", kucuk):
            cinsiyet = "Erkek"

    # KPSS puan türü
    tur_eslesme = re.search(r"KPSS\s*\(?\s*(P\d{2})", metin, re.I)
    kpss_turu = tur_eslesme.group(1).upper() if tur_eslesme else None

    # KPSS en az puanı
    kpss = None
    puan_eslesme = re.search(
        r"KPSS.{0,150}?(?:en az|asgari)\s*(\d{2,3})\s*puan",
        metin,
        re.I
    )

    if puan_eslesme:
        puan = int(puan_eslesme.group(1))
        if 0 <= puan <= 100:
            kpss = puan

    # Yaş
    min_yas = None
    max_yas = None

    min_eslesme = re.search(
        r"(\d{2})\s*yaşını\s*doldurmuş",
        kucuk
    )
    if min_eslesme:
        min_yas = int(min_eslesme.group(1))

    max_eslesme = re.search(
        r"(\d{2})\s*yaş(?:ından|ını)\s*"
        r"(?:gün almamış|küçük|doldurmamış)",
        kucuk
    )
    if max_eslesme:
        max_yas = int(max_eslesme.group(1)) - 1

    # Kontenjan
    kontenjan = None
    if adet_yazi:
        sayi = re.search(r"\d+", adet_yazi)
        if sayi:
            kontenjan = int(sayi.group())

    if kontenjan is None:
        sayi = re.search(
            r"(\d+)\s*\(\s*iki\s*\)\s*adet",
            kucuk
        )
        if sayi:
            kontenjan = int(sayi.group(1))

    # Başvuru tarihleri
    baslangic = tarih_bul(metin, "Başvuru başlangıç tarihi")
    son_basvuru = tarih_bul(metin, "Son başvuru tarihi")

    # Belge ve ehliyet: yalnızca açık şart varsa
    sertifika = None
    belge = None
    ehliyet = None

    if re.search(r"sertifikasına sahip olmak|sertifika sahibi olmak", kucuk):
        sertifika = "Var"

    if re.search(r"belgesine sahip olmak|belge sahibi olmak", kucuk):
        belge = "Var"

    if re.search(
        r"sürücü belgesine sahip olmak|ehliyet sahibi olmak|"
        r"[bce]\s*sınıfı sürücü belgesi",
        kucuk
    ):
        ehliyet = "Var"

    return {
        "kurum_yeni": kurum,
        "sehir_yeni": sehir,
        "pozisyon_detayi": pozisyon,
        "egitim": egitim,
        "kpss": kpss,
        "kpss_turu": kpss_turu,
        "cinsiyet": cinsiyet,
        "min_yas": min_yas,
        "max_yas": max_yas,
        "kontenjan": kontenjan,
        "baslangic_tarihi": baslangic,
        "son_basvuru": son_basvuru,
        "sertifika": sertifika,
        "belge": belge,
        "ehliyet": ehliyet
    }

ilanlar = []
gorulen = set()
eski_ilanlar = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(locale="tr-TR")

    try:
        try:
            with open("ilanlar.json", encoding="utf-8") as dosya:
                eski_ilanlar = json.load(dosya).get("ilanlar", [])
        except Exception:
            eski_ilanlar = []

        urls = []

        for sayfa_no in range(5):
            adres = KAYNAK if sayfa_no == 0 else (
                KAYNAK + f"?currentPage={sayfa_no}"
            )

            page.goto(adres, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            bulunan = page.locator("a[href]").evaluate_all("""
                links => links.map(a => a.href).filter(h =>
                    /\\/ilan\\/\\d+\\//.test(new URL(h).pathname)
                )
            """)

            for url in bulunan:
                if url not in gorulen:
                    gorulen.add(url)
                    urls.append(url)

        print("Bulunan ilan bağlantısı:", len(urls))

        for sira, url in enumerate(urls, 1):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(1500)

                metin = page.locator("body").inner_text()
                baslik = temiz(page.title())

                if len(metin) < 100:
                    print("Metin yetersiz:", url)
                    continue

                sartlar = sartlari_oku(metin)

                eski = next(
                    (x for x in eski_ilanlar if x.get("url") == url),
                    {}
                )

                pozisyon = (
                    sartlar["pozisyon_detayi"]
                    or eski.get("pozisyon")
                    or baslik
                )

                kurum = sartlar.pop("kurum_yeni") or eski.get("kurum")
                sehir = sartlar.pop("sehir_yeni") or eski.get("sehir")

                kayit = {
                    "pozisyon": pozisyon,
                    "kurum": kurum,
                    "sehir": sehir,
                    **sartlar,
                    "kaynak": "İlan.gov.tr",
                    "url": url
                }

                ilanlar.append(kayit)
                print(f"{sira}/{len(urls)} incelendi: {pozisyon[:70]}")

            except Exception as hata:
                print("İlan okunamadı:", url, str(hata))

    except Exception as hata:
        print("GENEL HATA:", str(hata))

    finally:
        browser.close()

if ilanlar:
    with open("ilanlar.json", "w", encoding="utf-8") as dosya:
        json.dump(
            {"ilanlar": ilanlar},
            dosya,
            ensure_ascii=False,
            indent=2
        )

    print("Kaydedilen ilan:", len(ilanlar))
else:
    print("Yeni ilan çıkarılamadı. Eski dosya korundu.")
print("NOBETCI_YENI_KOD_2026")
