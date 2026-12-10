
import json
import re
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"

ilanlar = []
gorulen = set()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(locale="tr-TR")

    try:
        page.goto(KAYNAK, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(7000)

        # Sayfa numaralarını dolaş.
        for sayfa_no in range(5):
            if sayfa_no > 0:
                adres = KAYNAK + f"?currentPage={sayfa_no}"
                page.goto(adres, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(4000)

            baglantilar = page.locator("a[href]").evaluate_all("""
                els => els.map(a => {
                    let ust = a;
                    let metin = "";
                    for (let i = 0; i < 4 && ust; i++, ust = ust.parentElement) {
                        let t = (ust.innerText || "").trim();
                        if (t.length > metin.length && t.length < 1500) metin = t;
                    }
                    return {href: a.href, metin};
                })
            """)

            for item in baglantilar:
                adres = urljoin(KAYNAK, item["href"])
                yol = urlparse(adres).path

                if not re.search(r"/ilan/\d+/", yol):
                    continue

                if adres in gorulen:
                    continue

                satirlar = [
                    re.sub(r"\s+", " ", x).strip()
                    for x in item["metin"].splitlines()
                    if x.strip()
                ]

                satirlar = [
                    x for x in satirlar
                    if not re.fullmatch(r"(DPB|YOK)\d+", x)
                ]

                if len(satirlar) < 2:
                    continue

                baslik = satirlar[1]
                kurum = satirlar[0]

                if not any(k in (baslik + " " + kurum).lower() for k in [
                    "personel", "memur", "işçi", "isci", "destek",
                    "sözleşmeli", "sozlesmeli", "zabıta", "akademik",
                    "öğretim", "hemşire", "mühendis", "tekniker",
                    "şoför", "temizlik", "güvenlik"
                ]):
                    continue

                sehir = satirlar[-1] if len(satirlar) >= 3 else None

                gorulen.add(adres)
                ilanlar.append({
                    "pozisyon": baslik,
                    "kurum": kurum,
                    "sehir": sehir,
                    "egitim": None,
                    "kpss": None,
                    "kaynak": "İlan.gov.tr",
                    "url": adres
                })

        print("Bulunan gerçek ilan:", len(ilanlar))

    except Exception as hata:
        print("HATA:", hata)

    finally:
        browser.close()

if ilanlar:
    with open("ilanlar.json", "w", encoding="utf-8") as dosya:
        json.dump({"ilanlar": ilanlar}, dosya, ensure_ascii=False, indent=2)
    print("ilanlar.json kaydedildi.")
else:
    print("İlan bulunamadı. Eski dosya korundu.")
