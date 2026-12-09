
import json
import re
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urljoin
from pathlib import Path
from datetime import datetime, timezone

KAYNAKLAR = [
    ("Kariyer Kapısı", "https://kariyerkapisi.gov.tr/isealim"),
    ("Kamu İlan SBB", "https://kamuilan.sbb.gov.tr/"),
    ("İlan.gov.tr", "https://www.ilan.gov.tr/ilan/kategori/8/kamu-akademik-personel")
]

ANAHTARLAR = re.compile(
    r"personel|memur|işçi|isci|sözleşmeli|sozlesmeli|"
    r"destek|temizlik|büro|mühendis|akademik|alım|alim|ilan",
    re.I
)

class Linkler(HTMLParser):
    def __init__(self):
        super().__init__()
        self.veriler = []
        self.href = None
        self.metin = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.metin = []

    def handle_data(self, data):
        if self.href:
            self.metin.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            baslik = " ".join(x for x in self.metin if x)
            if baslik:
                self.veriler.append((self.href, baslik))
            self.href = None
            self.metin = []

ilanlar = []
gorulen = set()

for kurum, adres in KAYNAKLAR:
    try:
        istek = Request(adres, headers={
            "User-Agent": "Mozilla/5.0"
        })
        with urlopen(istek, timeout=20) as cevap:
            html = cevap.read().decode("utf-8", errors="ignore")

        parser = Linkler()
        parser.feed(html)

        for href, baslik in parser.veriler:
            link = urljoin(adres, href)

            if not ANAHTARLAR.search(baslik):
                continue
            if link in gorulen:
                continue

            gorulen.add(link)
            ilanlar.append({
                "id": len(ilanlar) + 1,
                "kurum": kurum,
                "pozisyon": baslik,
                "sehir": "Belirtilmemiş",
                "egitim": "Belirtilmemiş",
                "kpss": 0,
                "link": link
            })

        print(kurum, "kontrol edildi.")

    except Exception as hata:
        print(kurum, "okunamadı:", hata)

if ilanlar:
    Path("ilanlar.json").write_text(
        json.dumps({
            "son_guncelleme": datetime.now(timezone.utc).isoformat(),
            "ilanlar": ilanlar
        }, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print("Bulunan bağlantı:", len(ilanlar))
else:
    raise Exception(
        "İlan bulunamadı. Mevcut ilanlar.json korunmuştur."
    )
    
