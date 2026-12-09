
from urllib.request import Request, urlopen
import re

adres = "https://kariyerkapisi.gov.tr/isealim"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=30) as cevap:
    html = cevap.read().decode("utf-8", errors="ignore")

dosyalar = re.findall(
    r'<script[^>]+src=["\']([^"\']+\.js[^"\']*)',
    html,
    re.I
)

print("JAVASCRIPT DOSYALARI:", len(dosyalar))

for dosya in dosyalar:
    if dosya.startswith("/"):
        dosya = "https://kariyerkapisi.gov.tr" + dosya
    elif not dosya.startswith("http"):
        dosya = "https://kariyerkapisi.gov.tr/" + dosya

    print(dosya)
