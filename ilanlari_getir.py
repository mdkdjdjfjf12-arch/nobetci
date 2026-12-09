
from urllib.request import Request, urlopen

adresler = [
    "https://kariyerkapisi.gov.tr/isealim",
    "https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage"
]

for adres in adresler:
    try:
        istek = Request(
            adres,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urlopen(istek, timeout=20) as cevap:
            print(adres, "DURUM:", cevap.status)
    except Exception as hata:
        print(adres, "HATA:", hata)

print("TEST TAMAMLANDI")
