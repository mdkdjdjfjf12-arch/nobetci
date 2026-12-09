
from urllib.request import Request, urlopen
from html.parser import HTMLParser

adres = "https://kariyerkapisi.gov.tr/isealim"

istek = Request(adres, headers={
    "User-Agent": "Mozilla/5.0"
})

with urlopen(istek, timeout=30) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

class LinkBul(HTMLParser):
    def __init__(self):
        super().__init__()
        self.linkler = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            link = dict(attrs).get("href", "")
            if "IlanDetay" in link:
                self.linkler.append(link)

bulucu = LinkBul()
bulucu.feed(html)

print("Sayfa erişimi: BAŞARILI")
print("İlan bağlantısı:", len(bulucu.linkler))

for link in bulucu.linkler[:10]:
    print(link)

print("TEST TAMAMLANDI")
