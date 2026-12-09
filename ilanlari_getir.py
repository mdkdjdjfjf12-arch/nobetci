
from urllib.request import Request, urlopen
from html.parser import HTMLParser
from urllib.parse import urljoin
import re

adres = "https://kariyerkapisi.gov.tr/isealim"
istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=30) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

class Scriptler(HTMLParser):
    def __init__(self):
        super().__init__()
        self.adresler = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            src = dict(attrs).get("src")
            if src:
                self.adresler.append(urljoin(adres, src))

parser = Scriptler()
parser.feed(html)

print("Bulunan JS dosyası:", len(parser.adresler))

for js in parser.adresler:
    try:
        istek = Request(js, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(istek, timeout=20) as cevap:
            kod = cevap.read().decode("utf-8", errors="ignore")

        eslesmeler = list(re.finditer(
            r"apiURL|SearchIlanPublic|GetIseAlimPage|ilanObject|searchIlan|fillIseAlimPageAsync",
            kod,
            re.I
        ))

        if eslesmeler:
            print("\nDOSYA:", js)
            for eslesme in eslesmeler[:20]:
                bas = max(0, eslesme.start() - 250)
                son = min(len(kod), eslesme.end() + 500)
                print(kod[bas:son])

    except Exception as hata:
        print("HATA:", js, hata)

print("HTML içinde ilan kelimesi:", html.lower().count("ilan"))
print("HTML içinde API kelimesi:", html.lower().count("api"))
print("HTML içinde ilan detay bağlantısı:", html.count("IlanDetay"))
