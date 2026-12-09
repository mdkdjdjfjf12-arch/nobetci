
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

adres = "https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage"

veri = {
    "krM_ID": 0,
    "searchText": "",
    "il": "0",
    "ilanTuru": "0"
}

istek = Request(
    adres,
    data=json.dumps(veri).encode("utf-8"),
    headers={
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "Referer": "https://kariyerkapisi.gov.tr/isealim"
    },
    method="POST"
)

try:
    with urlopen(istek, timeout=30) as cevap:
        sonuc = json.loads(cevap.read().decode("utf-8"))

    print("API DURUMU: BAŞARILI")
    print("Gelen alanlar:", list(sonuc.keys()))

    ilanlar = sonuc.get("searchIlan", [])
    print("İlan sayısı:", len(ilanlar) if isinstance(ilanlar, list) else "Liste değil")

    if isinstance(ilanlar, list) and ilanlar:
        print("İlk ilanın alanları:", list(ilanlar[0].keys()))
        print("İlk ilan:", json.dumps(ilanlar[0], ensure_ascii=False)[:2500])

except HTTPError as hata:
    print("HTTP HATASI:", hata.code)
    print(hata.read().decode("utf-8", errors="ignore")[:1500])

except Exception as hata:
    print("HATA:", hata)
