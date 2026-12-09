from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
from html.parser import HTMLParser

adres = "https://kariyerkapisi.gov.tr/isealim"

class TokenBul(HTMLParser):
    token = ""

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            alanlar = dict(attrs)
            if alanlar.get("name") == "__RequestVerificationToken":
                self.token = alanlar.get("value", "")

cerezler = CookieJar()
acici = build_opener(HTTPCookieProcessor(cerezler))

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with acici.open(istek, timeout=30) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

bulucu = TokenBul()
bulucu.feed(html)

print("Sayfa erişimi: BAŞARILI")
print("Doğrulama anahtarı bulundu:", bool(bulucu.token))
print("Çerez sayısı:", len(cerezler))
print("TEST TAMAMLANDI")
