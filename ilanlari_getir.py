import json
import re
import urllib.request
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, timezone
from urllib.parse import urljoin

KAYNAKLAR = [
    ("Kariyer Kapısı", "https://kariyerkapisi.gov.tr/"),
    ("Kamu İlan SBB", "https://kamuilan.sbb.gov.tr/"),
    ("İlan.gov.tr", "https://www.ilan.gov.tr/")
]

class Sayfa(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            a = dict(attrs)
            href = a.get("href", "")
            if href:
                self.current = href

    def handle_data(self, data):
        text = " ".join(data.split())
        if self.current and len(text) > 12:
            self.links.append((self.current, text))
            self.current = None

ilanlar = []
gorulen = set()

for kurum, adres in KAYNAKLAR:
    try:
        istek = urllib.request.Request(
            adres,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(istek, timeout=25) as cevap:
            html = cevap.read().decode("utf-8", errors="ignore")

        sayfa = Sayfa()
        sayfa.feed(html)

        for link, baslik in sayfa.links:
            tam_link = urljoin(adres, link)
            anahtar = (kurum, tam_link)

            if anahtar in gorulen:
                continue

            gorulen.add(anahtar)

            if re.search(r"personel|memur|işçi|isci|sözleşmeli|sozlesmeli|alım|alim|başvuru|basvuru|ilan", baslik, re.I):
                ilanlar.append({
                    "kurum": kurum,
                    "pozisyon": baslik,
                    "sehir": "İlanda kontrol edilecek",
                    "egitim": "",
                    "kpss": 0,
                    "link": tam_link
                })

        print(kurum, "sayfası kontrol edildi.")

    except Exception as hata:
        print(kurum, "kaynağı okunamadı:", hata)

Path("ilanlar.json").write_text(
    json.dumps({
        "son_guncelleme": datetime.now(timezone.utc).isoformat(),
        "ilanlar": ilanlar
    }, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("Bulunan bağlantı sayısı:", len(ilanlar))
