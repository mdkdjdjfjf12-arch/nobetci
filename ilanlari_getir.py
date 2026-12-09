
from urllib.request import Request, urlopen
from html.parser import HTMLParser
from urllib.parse import urljoin

adres = "https://kariyerkapisi.gov.tr/IlanDetay?i=6119f52b-afb3-478d-aeb0-23fda9009aa5"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=25) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

print("Sayfa uzunluğu:", len(html))
print("Başlık:", html[:500])

class Scriptler(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag == "script":
            src = dict(attrs).get("src")
            if src:
                print("SCRIPT:", urljoin(adres, src))

parser = Scriptler()
parser.feed(html)
