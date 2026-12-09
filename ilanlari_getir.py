
from urllib.request import Request, urlopen
import re

adres = "https://kariyerkapisi.gov.tr/js/Ilan/IlanTemplate.bssvvieua3.js"

istek = Request(adres, headers={"User-Agent": "Mozilla/5.0"})

with urlopen(istek, timeout=25) as cevap:
    kod = cevap.read().decode("utf-8", errors="ignore")

for kelime in ["fetch(", "getAsyncFetchResult", "url:", "IlanListe", "IlanAra"]:
    print("\n---", kelime, "---")
    for eslesme in list(re.finditer(re.escape(kelime), kod, re.I))[:5]:
        bas = max(0, eslesme.start() - 250)
        son = min(len(kod), eslesme.end() + 500)
        print(kod[bas:son])
