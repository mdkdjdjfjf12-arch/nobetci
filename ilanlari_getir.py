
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

ilanlar = []
gorulen = set()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(locale="tr-TR")

    try:
        for sayfa_no in range(5):
            adres = KAYNAK if sayfa_no == 0 else (
                KAYNAK + f"?currentPage={sayfa_no}"
            )

            page.goto(
                adres,
                wait_until="domcontentloaded",
                timeout=60000
            )
            page.wait_for_timeout(5000)

            kartlar = page.locator("a[href]").evaluate_all("""
                anchors => anchors.map(a => {
                    const detay = /\\/ilan\\/\\d+\\//;

                    let secilen = null;
                    let ust = a;

                    // Yalnızca bu ilana ait en küçük kartı bul.
                    for (let i = 0; i < 7 && ust; i++) {
                        const linkler = [
                            ...ust.querySelectorAll('a[href]')
                        ];

                        const ilanLinkleri = [
                            ...new Set(
                                linkler
                                  .map(x => x.href)
                                  .filter(x => detay.test(
                                      new URL(x, location.href).pathname
                                  ))
                            )
                        ];

                        const metin = (ust.innerText || '').trim();

                        if (
                            ilanLinkleri.length === 1 &&
                            metin.length >= 15 &&
                            metin.length <= 1000
                        ) {
                            secilen = {
                                href: ilanLinkleri[0],
                                metin: metin
                            };
                            break;
                        }

                        ust = ust.parentElement;
                    }

                    return secilen;
                }).filter(Boolean)
            """)

            for kart in kartlar:
                ilan_url = kart["href"]
                yol = urlparse(ilan_url).path

                if not re.search(r"/ilan/\d+/", yol):
                    continue

                if ilan_url in gorulen:
                    continue

                satirlar = [
                    re.sub(r"\s+", " ", x).strip()
                    for x in kart["metin"].splitlines()
                    if x.strip()
                ]

                satirlar = [
                    x for x in satirlar
                    if not re.fullmatch(r"(DPB|YOK)\d+", x)
                ]

                if len(satirlar) < 2:
                    continue

                kurum = satirlar[0]
                pozisyon = satirlar[1]

                if not any(
                    kelime in (kurum + " " + pozisyon).lower()
                    for kelime in ANAHTARLAR
                ):
                    continue

                # Şehri şimdilik tahmin etmiyoruz.
                sehir = None

                gorulen.add(ilan_url)

                ilanlar.append({
                    "pozisyon": pozisyon[:300],
                    "kurum": kurum[:200],
                    "sehir": sehir,
                    "egitim": None,
                    "kpss": None,
                    "kaynak": "İlan.gov.tr",
                    "url": ilan_url
                })

        print("Bulunan ilan:", len(ilanlar))

    except Exception as hata:
        print("HATA:", str(hata))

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

    print("ilanlar.json güncellendi.")
else:
    print("İlan bulunamadı. Eski dosya korundu.")
