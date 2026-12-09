
from urllib.request import Request, urlopen

adres = "https://kariyerkapisi.gov.tr/js/Infrastructure.ncmia0gyd4.js"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=30) as cevap:
    kod = cevap.read().decode("utf-8", errors="ignore")

for aranan in ["localStorage.getItem", "token =", "requestVerificationToken"]:
    print("\n---", aranan, "---")
    baslangic = 0
    sayi = 0

    while True:
        konum = kod.find(aranan, baslangic)
        if konum < 0 or sayi >= 3:
            break

        print(kod[max(0, konum-400):konum+900])
        baslangic = konum + len(aranan)
        sayi += 1

print("\nTAMAMLANDI")
