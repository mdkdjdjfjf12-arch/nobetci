
from urllib.request import Request, urlopen
from html.parser import HTMLParser

adres = "https://kariyerkapisi.gov.tr/isealim"

istek = Request(
    adres,
    headers={"User-Agent": "Mozilla/5.0"}
)

with urlopen(istek, timeout=30) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

print("SAYFA BAŞARILI")
print("HTML UZUNLUĞU:", len(html))
print("İLAN DETAY LİNKLERİ:")

class IlanLinkleri(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for anahtar, deger in attrs:
                if anahtar == "href" and deger and "IlanDetay" in deger:
                    print(deger)

parser = IlanLinkleri()
parser.feed(html)

print("TEST TAMAMLANDI")
