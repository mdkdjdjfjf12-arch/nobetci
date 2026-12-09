
from urllib.request import Request, urlopen
import re

dosyalar = [
    "https://kariyerkapisi.gov.tr/js/Ilan/IlanTemplate.bssvvieua3.js",
    "https://kariyerkapisi.gov.tr/js/Infrastructure.ncmia0gyd4.js"
]

for adres in dosyalar:
    print("\nDOSYA:", adres)
    istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(istek, timeout=25) as cevap:
        kod = cevap.read().decode("utf-8", errors="ignore")

    bulunan = re.findall(
        r'.{0,150}(?:ajax|fetch|api/|IlanListe|IlanAra|GetIlan).{0,200}',
        kod,
        re.I
    )

    for satir in bulunan[:15]:
        print("BULUNDU:", satir[:350])
