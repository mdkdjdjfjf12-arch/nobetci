
import json
import re
from urllib.parse import urljoin, urlparse, urldefrag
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
                adres = urldefrag(adres)[0]

                alan = urlparse(adres).hostname or ""

                if not (
                    alan == kaynak["alan"]
                    or alan.endswith("." + kaynak["alan"])
                ):
                    continue

                if adres in gorulen:
                    continue

                ham_metin = item["metin"]
                metin = re.sub(r"\\s+", " ", ham_metin).strip()

                if len(metin) < 8 or len(metin) > 1500:
                    continue

                # Kariyer Kapısı: yalnızca ilan detay sayfaları.
                if kaynak["ad"] == "Kariyer Kapısı":
                    if "ilandetay" not in adres.lower():
                        continue

                # İlan.gov.tr: yalnızca numaralı gerçek ilan sayfaları.
                elif kaynak["ad"] == "İlan.gov.tr":
                    yol = urlparse(adres).path

                    if not re.search(r"/ilan/\\d+/", yol):
                        continue

                    satirlar = [
                        re.sub(r"\\s+", " ", x).strip()
                        for x in ham_metin.splitlines()
                        if x.strip()
                    ]

                    satirlar = [
                        x for x in satirlar
                        if not re.fullmatch(r"(DPB|YOK)\\d+", x)
                    ]

                    if satirlar:
                        metin = " — ".join(satirlar)

                # SBB: şimdilik anahtar kelime kontrolü.
                elif kaynak["ad"] == "Kamu İlan SBB":
                    if not anahtar_var(metin):
                        continue

                if len(metin) < 8:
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

# Sıfır sonuçta mevcut ilanlar dosyasını silme.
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
