
from urllib.request import Request, urlopen

adres = "https://kariyerkapisi.gov.tr/js/Infrastructure.ncmia0gyd4.js"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=30) as cevap:
    kod = cevap.read().decode("utf-8", errors="ignore")

for aranan in ["getAsyncFetchResult", "localStorage.getItem", "Authorization"]:
    konum = kod.find(aranan)
    print("\n---", aranan, "---")
    if konum >= 0:
        print(kod[max(0, konum-700):konum+1800])
    else:
        print("Bulunamadı")

