
import json
import re
import time
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urljoin

KAYNAKLAR = [
    {
        "ad": "Kariyer Kapısı",
        "url": "https://kariyerkapisi.gov.tr/isealim"
    },
    {
        "ad": "Kamu İlan SBB",
        "url": "https://kamuilan.sbb.gov.tr/"
    },
    {
        "ad": "İlan.gov.tr",
        "url": "https://www.ilan.gov.tr/ilan/kategori/8/kamu-akademik-personel"
    }
]

ANAHTARLAR = [
    "personel", "memur", "işçi", "işci", "destek",
    "sözleşmeli", "sozlesmeli", "büro", "şoför",
    "mühendis", "tekniker", "hemşire", "akademik",
    "kamu", "alım", "alim", "başvuru", "basvuru",
    "ilan", "temizlik", "koruma", "güvenlik"
]

class LinkTopla(HTMLParser):
    def __init__(self):
        super().__init__()
        self.linkler = []
        self.aktif = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            adres = dict(attrs).get("href", "")
            if adres:
                self.aktif = {"adres": adres, "metin": ""}

    def handle_data(self, data):
        if self.aktif is not None:
            self.aktif["metin"] += " " + data.strip()

    def handle_endtag(self, tag):
        if tag == "a" and self.aktif is not None:
            self.linkler.append(self.aktif)
            self.aktif = None

ilanlar = []
gorulen = set()

for kaynak in KAYNAKLAR:
    print("\nKAYNAK:", kaynak["ad"])

    try:
        istek = Request(
            kaynak["url"],
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "text/html,application/xhtml+xml"
            }
        )

        with urlopen(istek, timeout=25) as cevap:
            html = cevap.read().decode("utf-8", errors="ignore")

        parser = LinkTopla()
        parser.feed(html)

        bulunan = 0

        for link in parser.linkler:
            baslik = re.sub(
                r"\s+", " ", link["metin"]
            ).strip()

            adres = urljoin(kaynak["url"], link["adres"])

            if len(baslik) < 8:
                continue

            if not adres.startswith("https://"):
                continue

            if not any(k in baslik.lower() for k in ANAHTARLAR):
                continue

            if adres in gorulen:
                continue

            gorulen.add(adres)

            ilanlar.append({
                "pozisyon": baslik,
                "kurum": kaynak["ad"],
                "sehir": "",
                "egitim": "",
                "kpss": 0,
                "kaynak": kaynak["ad"],
                "url": adres
            })

            bulunan += 1

        print("Bulunan bağlantı:", bulunan)

    except Exception as hata:
        print("Kaynak erişim hatası:", str(hata))

    time.sleep(2)

sonuc = {"ilanlar": ilanlar}

with open("ilanlar.json", "w", encoding="utf-8") as dosya:
    json.dump(sonuc, dosya, ensure_ascii=False, indent=2)

print("\nTOPLAM BULUNAN:", len(ilanlar))
print("ilanlar.json kaydedildi.")
