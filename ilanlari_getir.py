
import json
import re
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"

ANAHTARLAR = [
    "personel", "memur", "işçi", "isci", "destek",
    "sözleşmeli", "sozlesmeli", "zabıta", "akademik",
    "öğretim", "hemşire", "mühendis", "tekniker",
    "şoför", "temizlik", "güvenlik", "uzman yardımcısı"
]

def temiz(metin):
    return re.sub(r"\s+", " ", metin or "").strip()

def sayi_bul(metin, desen):
    eslesme = re.search(desen, metin, re.I)
    if eslesme:
        try:
            return int(eslesme.group(1))
        except:
            return None
    return None

def sartlari_oku(metin):
    kucuk = metin.lower()

    # Eğitim
    egitim = None
    if "ön lisans" in kucuk or "on lisans" in kucuk:
        egitim = "Ön Lisans"
    elif "lisans mezunu" in kucuk or "lisans program" in kucuk:
        egitim = "Lisans"
    elif "lise mezunu" in kucuk or "ortaöğretim" in kucuk:
        egitim = "Lise"

    # KPSS
    kpss = None
    desenler = [
        r"KPSS.{0,100}?(?:P\d{2}\s*)?(?:puanı|puanından|puan)",
        r"(?:en az|asgari)\s*(\d{2,3})\s*puan",
        r"KPSS\s*(?:P\d{2})?\s*[:\-]?\s*(\d{2,3})"
    ]

    for desen in desenler:
        eslesme = re.search(desen, metin, re.I)
        if eslesme:
            sayilar = re.findall(r"\b\d{2,3}\b", eslesme.group(0))
            if sayilar:
                puan = int(sayilar[-1])
                if 0 <= puan <= 100:
                    kpss = puan
                    break

    # Cinsiyet: yalnızca açıkça belirtilmişse
    cinsiyet = None
    if re.search(r"\ yalnızca kadın|sadece kadın|kadın olmak", kucuk):
        cinsiyet = "Kadın"
    elif re.search(r"\ yalnızca erkek|sadece erkek|erkek olmak", kucuk):
        cinsiyet = "Erkek"

    # Yaş sınırları
    min_yas = None
    max_yas = None

    yas_eslesme = re.search(
        r"(\d{2})\s*yaşından\s*(?:gün almamış|küçük)",
        kucuk
    )
    if yas_eslesme:
        max_yas = int(yas_eslesme.group(1)) - 1

    yas_eslesme = re.search(
        r"(\d{2})\s*yaşını\s*(?:doldurmuş|tamamlamış)",
        kucuk
    )
    if yas_eslesme:
        min_yas = int(yas_eslesme.group(1))

    # Bölüm bilgisi: ham metinden tahmin etmiyoruz
    bolum = None

    # Sertifika / belge / ehliyet
    sertifika = None
    belge = None
    ehliyet = None

    if "sertifika" in kucuk:
        sertifika = "Var"
    if "belge" in kucuk:
        belge = "Var"
    if "ehliyet" in kucuk or "sürücü belgesi" in kucuk:
        ehliyet = "Var"

    # KPSS şartı açıkça yoksa
    if re.search(r"KPSS\s*şartı\s*aranmamaktadır|KPSS\s*puanı\s*aranmaz", kucuk):
        kpss = None

    return {
        "egitim": egitim,
        "kpss": kpss,
        "cinsiyet": cinsiyet,
        "min_yas": min_yas,
        "max_yas": max_yas,
        "bolum": bolum,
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
        # Önce eski kayıtları yedekle
        try:
            with open("ilanlar.json", encoding="utf-8") as dosya:
                eski_ilanlar = json.load(dosya).get("ilanlar", [])
        except:
            eski_ilanlar = []

        # İlan bağlantılarını topla
        urls = []

        for sayfa_no in range(5):
            adres = KAYNAK if sayfa_no == 0 else (
                KAYNAK + f"?currentPage={sayfa_no}"
            )

            page.goto(adres, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)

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

        # Her ilanın kendi sayfasını incele
        for sira, url in enumerate(urls, 1):
            try:
                page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=60000
                )
                page.wait_for_timeout(1500)

                metin = temiz(page.locator("body").inner_text())
                baslik = temiz(page.title())

                if len(metin) < 100:
                    print("Sayfa metni yetersiz:", url)
                    continue

                sartlar = sartlari_oku(metin)

                # Başlık için sayfa başlığı; bulunamazsa eski kart bilgisi
                eski = next(
                    (x for x in eski_ilanlar if x.get("url") == url),
                    {}
                )

                pozisyon = eski.get("pozisyon") or baslik
                kurum = eski.get("kurum")
                sehir = eski.get("sehir")

                ilanlar.append({
                    "pozisyon": pozisyon,
                    "kurum": kurum,
                    "sehir": sehir,
                    **sartlar,
                    "kaynak": "İlan.gov.tr",
                    "url": url
                })

                print(f"{sira}/{len(urls)} incelendi:", pozisyon[:80])

            except Exception as hata:
                print("İlan okunamadı:", url, str(hata))

    except Exception as hata:
        print("GENEL HATA:", str(hata))

    finally:
        browser.close()

# Yeni tarama boşsa eski dosyayı silme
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
