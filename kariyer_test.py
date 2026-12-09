
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from html.parser import HTMLParser

ANA_SAYFA = "https://kariyerkapisi.gov.tr/isealim"
API = "https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage"

class TokenBul(HTMLParser):
    def __init__(self):
        super().__init__()
        self.token = ""

    def handle_starttag(self, tag, attrs):
        alan = dict(attrs)
        if alan.get("name") == "__RequestVerificationToken":
            self.token = alan.get("value", "")

try:
    sayfa = Request(
        ANA_SAYFA,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urlopen(sayfa, timeout=20) as cevap:
        html = cevap.read().decode("utf-8", errors="ignore")

    parser = TokenBul()
    parser.feed(html)

    veri = {
        "krM_ID": 0,
        "searchText": "",
        "il": "0",
        "ilanTuru": "0"
    }

    basliklar = {
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/json"
    }

    if parser.token:
        basliklar["RequestVerificationToken"] = parser.token

    istek = Request(
        API,
        data=json.dumps(veri).encode("utf-8"),
        headers=basliklar,
        method="POST"
    )

    with urlopen(istek, timeout=30) as cevap:
        sonuc = cevap.read().decode("utf-8", errors="ignore")
        print("API DURUMU:", cevap.status)
        print("CEVAP:")
        print(sonuc[:1500])

except HTTPError as hata:
    print("HTTP HATASI:", hata.code)
    print(hata.read().decode("utf-8", errors="ignore")[:1000])

except Exception as hata:
    print("BAĞLANTI HATASI:", hata)

print("TEST TAMAMLANDI")
