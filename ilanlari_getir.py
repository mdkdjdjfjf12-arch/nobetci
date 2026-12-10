
import json
import os
import re
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright

KAYNAKLAR = [
    {
        "ad": "Kariyer Kapısı",
        "url": "https://kariyerkapisi.gov.tr/isealim",
        "alan": "kariyerkapisi.gov.tr"
    },
    {
        "ad": "Kamu İlan SBB",
        "url": "https://kamuilan.sbb.gov.tr/",
        "alan": "kamuilan.sbb.gov.tr"
    },
    {
        "ad": "İlan.gov.tr",
        "url": "https://www.ilan.gov.tr/ilan/kategori/8/kamu-akademik-personel",
        "alan": "ilan.gov.tr"
    }
]

ANAHTARLAR = [
    "personel", "memur", "işçi", "isci", "destek",
    "sözleşmeli", "sozlesmeli", "büro", "şoför",
    "mühendis", "tekniker", "hemşire", "akademik",
    "kamu", "alım", "alim", "başvuru", "basvuru",
    "ilan", "temizlik", "koruma", "güvenlik"
]

def ilan_baglantilari(page, kaynak):
    page.goto(
        kaynak["url"],
        wait_until="domcontentloaded",
        timeout=60000
    )

    page.wait_for_timeout(8000)

    # Sayfanın aşağısına inerek yüklenen içerikleri de getir.
    for _ in range(3):
        page.evaluate(
            "window.scrollTo(0, document.body.scrollHeight)"
        )
        page.wait_for_timeout(1500)

    return page.evaluate("""() => {
        return Array.from(document.querySelectorAll('a[href]'))
          .map(a => {
            let metin = a.innerText || a.textContent || '';
            let ust = a.parentElement;
            for (let i = 0; i < 2 && ust; i++) {
              if ((ust.innerText || '').length > metin.length) {
                metin = ust.innerText;
              }
              ust = ust.parentElement;
            }
            return {
              href: a.href,
              metin: metin.trim()
            };
          });
    }""")

def anahtar_var(text):
    text = text.lower()
    return any(k in text for k in ANAHTARLAR)

ilanlar = []
gorulen = set()
basarili_kaynak = 0

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        locale="tr-TR",
        user_agent=(
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
    )

    for kaynak in KAYNAKLAR:
        print("\\nKAYNAK:", kaynak["ad"])

        try:
            baglantilar = ilan_baglantilari(page, kaynak)
            bulunan = 0

            for item in baglantilar:
                adres = urljoin(kaynak["url"], item["href"])
                metin = re.sub(
                    r"\\s+", " ", item["metin"]
                ).strip()

                alan = urlparse(adres).hostname or ""

                if not alan.endswith(kaynak["alan"]):
                    continue

                if adres in gorulen:
                    continue

                if len(metin) < 8 or len(metin) > 1500:
                    continue

                # Kariyer Kapısı'nın ilan detay bağlantıları.
                kariyer_detay = (
                    kaynak["ad"] == "Kariyer Kapısı"
                    and "ilandetay" in adres.lower()
                )

                if not kariyer_detay and not anahtar_var(metin):
                    continue

                gorulen.add(adres)

                ilanlar.append({
                    "pozisyon": metin[:300],
                    "kurum": kaynak["ad"],
                    "sehir": None,
                    "egitim": None,
                    "kpss": None,
                    "kaynak": kaynak["ad"],
                    "url": adres
                })

                bulunan += 1

            print("Bulunan ilan bağlantısı:", bulunan)
            basarili_kaynak += 1

        except Exception as hata:
            print("KAYNAK HATASI:", str(hata))

    browser.close()

print("\\nBaşarıyla taranan kaynak:", basarili_kaynak)
print("Toplam bulunan bağlantı:", len(ilanlar))

# Hiç ilan bulunmazsa eski dosyanın üzerine yazma.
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
    print("SIFIR İLAN: Eski ilanlar dosyası korundu.")
