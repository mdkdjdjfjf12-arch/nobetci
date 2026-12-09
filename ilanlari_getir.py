
from urllib.request import Request, urlopen

adres = "https://kariyerkapisi.gov.tr/js/Index/Main.dit3odhcc9.js"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=30) as cevap:
    kod = cevap.read().decode("utf-8", errors="ignore")

for aranan in ["getIlanlar", "getAsyncFetchResult", "fillIseAlimPageAsync"]:
    print("\n==========", aranan, "==========")
    baslangic = 0
    bulunan = 0

    while True:
        konum = kod.find(aranan, baslangic)
        if konum == -1 or bulunan >= 3:
            break

        print(kod[max(0, konum-500):konum+1200])
        baslangic = konum + len(aranan)
        bulunan += 1

print("\nTEST TAMAMLANDI")
