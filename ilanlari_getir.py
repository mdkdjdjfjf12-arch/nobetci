
import json
import re
from io import BytesIO
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"
CIKTI = "ilanlar.json"

KABUL = [
    "personel", "memur", "işçi", "isci", "zabıta",
    "itfaiye", "sözleşmeli", "sozlesmeli",
    "uzman yardımcısı", "müfettiş", "kaymakam adayı",
    "öğretim görevlisi", "araştırma görevlisi",
    "öğretim üyesi", "akademik personel",
    "restoratör", "destek personeli", "işçi alım",
    "personel alım", "memur alım"
]

RED = [
    "düzeltme ilanı", "ilan düzeltme", "iptal ilanı",
    "ilan iptali", "sonuç ilanı", "danışmanlık hizmeti",
    "bireysel danışmanlık", "hizmet alımı",
    "mal alımı", "yapım işi", "satış ihalesi",
    "kiralama ihalesi"
]

SEHIRLER = [
    "ADANA", "ADIYAMAN", "AFYONKARAHİSAR", "AĞRI", "AMASYA",
    "ANKARA", "ANTALYA", "ARTVİN", "AYDIN", "BALIKESİR",
    "BİLECİK", "BİNGÖL", "BİTLİS", "BOLU", "BURDUR",
    "BURSA", "ÇANAKKALE", "ÇANKIRI", "ÇORUM", "DENİZLİ",
    "DİYARBAKIR", "EDİRNE", "ELAZIĞ", "ERZİNCAN", "ERZURUM",
    "ESKİŞEHİR", "GAZİANTEP", "GİRESUN", "GÜMÜŞHANE",
    "HAKKARİ", "HATAY", "ISPARTA", "MERSİN", "İSTANBUL",
    "İZMİR", "KARS", "KASTAMONU", "KAYSERİ", "KIRKLARELİ",
    "KIRŞEHİR", "KOCAELİ", "KONYA", "KÜTAHYA", "MALATYA",
    "MANİSA", "KAHRAMANMARAŞ", "MARDİN", "MUĞLA", "MUŞ",
    "NEVŞEHİR", "NİĞDE", "ORDU", "RİZE", "SAKARYA",
    "SAMSUN", "SİİRT", "SİNOP", "SİVAS", "TEKİRDAĞ",
    "TOKAT", "TRABZON", "TUNCELİ", "ŞANLIURFA", "UŞAK",
    "VAN", "YOZGAT", "ZONGULDAK", "AKSARAY", "BAYBURT",
    "KARAMAN", "KIRIKKALE", "BATMAN", "ŞIRNAK", "BARTIN",
    "ARDAHAN", "IĞDIR", "YALOVA", "KARABÜK", "KİLİS",
    "OSMANİYE", "DÜZCE", "KARABÜK"
]


def temizle(s):
    return re.sub(r"\s+", " ", s or "").strip()


def uygun_ilan(baslik):
    b = temizle(baslik).lower()

    if any(x in b for x in RED):
        return False

    return any(x in b for x in KABUL)


def tablo_oku(sayfa):
    tablolar = []

    for tablo in sayfa.locator("table").all():
        satirlar = []

        for satir in tablo.locator("tr").all():
            hucreler = satir.locator("th, td").all_inner_texts()
            hucreler = [temizle(x) for x in hucreler]

            if any(hucreler):
                satirlar.append(hucreler)

        if satirlar:
            tablolar.append(satirlar)

    return tablolar


def tablo_bilgisi(tablolar):
    sonuc = {
        "pozisyon_detayi": None,
        "egitim": None,
        "cinsiyet": None,
        "kontenjan": None,
        "ozel_sart": None
    }

    for tablo in tablolar:
        for i, basliklar in enumerate(tablo):
            baslik = [x.lower() for x in basliklar]

            poz = next(
                (j for j, x in enumerate(baslik)
                 if "pozisyon" in x or "unvan" in x),
                None
            )
            adet = next(
                (j for j, x in enumerate(baslik)
                 if "adet" in x or "kontenjan" in x),
                None
            )
            mezuniyet = next(
                (j for j, x in enumerate(baslik)
                 if "mezuniyet" in x or "öğrenim" in x or "eğitim" in x),
                None
            )
            cinsiyet = next(
                (j for j, x in enumerate(baslik)
                 if "cinsiyet" in x),
                None
            )
            ozel = next(
                (j for j, x in enumerate(baslik)
                 if "özel şart" in x or "açıklama" in x),
                None
            )

            if all(x is None for x in [poz, adet, mezuniyet, cinsiyet, ozel]):
                continue

            for veri in tablo[i + 1:]:
                if not veri:
                    continue

                def hucre(indeks):
                    if indeks is not None and indeks < len(veri):
                        return temizle(veri[indeks])
                    return ""

                pozisyon = hucre(poz)
                egitim = hucre(mezuniyet)
                cins = hucre(cinsiyet)
                ozel_sart = hucre(ozel)
                adet_metni = hucre(adet)

                if pozisyon and not sonuc["pozisyon_detayi"]:
                    sonuc["pozisyon_detayi"] = pozisyon

                if egitim and not sonuc["egitim"]:
                    sonuc["egitim"] = egitim

                if cins and not sonuc["cinsiyet"]:
                    if re.search(r"\bkadın\b", cins, re.I):
                        sonuc["cinsiyet"] = "Kadın"
                    elif re.search(r"\berkek\b", cins, re.I):
                        sonuc["cinsiyet"] = "Erkek"

                if adet_metni and not sonuc["kontenjan"]:
                    m = re.search(r"\b(\d{1,4})\b", adet_metni)
                    if m:
                        sonuc["kontenjan"] = int(m.group(1))

                if ozel_sart and not sonuc["ozel_sart"]:
                    sonuc["ozel_sart"] = ozel_sart

            if sonuc["pozisyon_detayi"]:
                return sonuc

    return sonuc


def pdfleri_oku(sayfa, ilan_url):
    metinler = []

    for link in sayfa.locator("a[href]").all():
        href = link.get_attribute("href")
        yazi = temizle(link.inner_text()).lower()

        if not href:
            continue

        adres = urljoin(ilan_url, href)

        if ".pdf" not in adres.lower() and "pdf" not in yazi:
            continue

        try:
            cevap = sayfa.request.get(adres, timeout=30000)

            if not cevap.ok:
                continue

            okuyucu = PdfReader(BytesIO(cevap.body()))

            for pdf_sayfa in okuyucu.pages:
                metinler.append(pdf_sayfa.extract_text() or "")

        except Exception as hata:
            print("PDF okunamadı:", adres, hata)

    return temizle(" ".join(metinler))


def egitim_bul(metin):
    k = metin.lower()

    if re.search(r"ön\s*lisans|önlisans|iki yıllık", k):
        return "Ön Lisans"

    if re.search(r"lisans mezunu|lisans öğrenim|lisans düzey", k):
        return "Lisans"

    if re.search(r"ortaöğretim|lise mezunu|lise öğrenim", k):
        return "Lise"

    if re.search(r"ilköğretim|ilkokul|ortaokul", k):
        return "İlköğretim"

    return None


def kpss_bul(metin):
    tur = re.search(r"\bP\s?(\d{2,3})\b", metin, re.I)
    puan = None

    desenler = [
        r"KPSS\s*[\(\[]?\s*P?\d{0,3}\s*[\)\]]?.{0,100}?"
        r"(?:en az|asgari|en düşük)\s*(\d{2,3})",
        r"(?:en az|asgari)\s*(\d{2,3})\s*KPSS"
    ]

    for desen in desenler:
        m = re.search(desen, metin, re.I)
        if m:
            deger = int(m.group(1))
            if 40 <= deger <= 100:
                puan = deger
                break

    return puan, ("P" + tur.group(1) if tur else None)


def yas_bul(metin):
    k = metin.lower()
    min_yas = None
    max_yas = None

    if re.search(r"18 yaşını doldurmuş|18 yaşını tamamlamış", k):
        min_yas = 18

    m = re.search(
        r"(\d{2})\s*yaşından gün almamış|"
        r"(\d{2})\s*yaşını doldurmamış",
        k
    )

    if m:
        sinir = int(m.group(1) or m.group(2))
        max_yas = sinir - 1

    return min_yas, max_yas


def tarih_bul(metin, etiket):
    m = re.search(
        etiket + r".{0,180}?(\d{1,2}[./-]\d{1,2}[./-]\d{4})",
        metin,
        re.I
    )
    return m.group(1) if m else None


def sehir_bul(metin):
    ust = metin.upper()

    for sehir in SEHIRLER:
        if re.search(r"\b" + re.escape(sehir) + r"\b", ust):
            return sehir

    return None


def kurum_bul(metin):
    desen = (
        r"([A-ZÇĞİÖŞÜ0-9][A-ZÇĞİÖŞÜ0-9 .,'’()-]{4,100}"
        r"(?:ÜNİVERSİTESİ|BAKANLIĞI|BELEDİYE BAŞKANLIĞI|"
        r"GENEL MÜDÜRLÜĞÜ|REKTÖRLÜĞÜ|KURUMU))"
    )

    m = re.search(desen, metin)
    return temizle(m.group(1)) if m else None


def kayit_olustur(baslik, kurum, sehir, metin, tablolar, url):
    tablo = tablo_bilgisi(tablolar)

    # Tablo hücreleri ve özel şartlar da genel metne eklenir.
    tablo_metin = " ".join(
        " ".join(satir)
        for t in tablolar
        for satir in t
    )

    sart_metin = temizle(metin + " " + tablo_metin)

    egitim = tablo["egitim"] or egitim_bul(sart_metin)

    # Tablo hücresinde "Ortaöğretim" yazıyorsa Lise olarak göster.
    if egitim and re.search(r"ortaöğretim", egitim, re.I):
        egitim = "Lise"
    elif egitim and re.search(r"ön\s*lisans|önlisans", egitim, re.I):
        egitim = "Ön Lisans"
    elif egitim and re.search(r"lisans", egitim, re.I):
        egitim = "Lisans"

    kpss, kpss_turu = kpss_bul(sart_metin)
    min_yas, max_yas = yas_bul(sart_metin)

    cinsiyet = tablo["cinsiyet"]
    if not cinsiyet:
        k = sart_metin.lower()
        if re.search(r"sadece kadın|yalnızca kadın|kadın aday", k):
            cinsiyet = "Kadın"
        elif re.search(r"sadece erkek|yalnızca erkek|erkek aday", k):
            cinsiyet = "Erkek"

    ozel = (tablo["ozel_sart"] or "").lower()

    sertifika = (
        "Var" if re.search(
            r"sertifika sahibi olmak|sertifikasına sahip olmak",
            ozel
        ) else None
    )

    ehliyet = (
        "Var" if re.search(
            r"ehliyet sahibi olmak|sürücü belgesi sahibi olmak|"
            r"b sınıfı sürücü belgesi",
            ozel
        ) else None
    )

    belge = (
        "Var" if re.search(
            r"mesleki belge sahibi olmak|ustalık belgesi|"
            r"yetki belgesi sahibi olmak",
            ozel
        ) else None
    )

    return {
        "pozisyon": baslik,
        "kurum": kurum,
        "sehir": sehir,
        "pozisyon_detayi": tablo["pozisyon_detayi"],
        "egitim": egitim,
        "bolum": None,
        "kpss": kpss,
        "kpss_turu": kpss_turu,
        "cinsiyet": cinsiyet,
        "min_yas": min_yas,
        "max_yas": max_yas,
        "kontenjan": tablo["kontenjan"],
        "baslangic_tarihi": tarih_bul(
            sart_metin,
            r"(?:başvuru başlangıç tarihi|başvuruların başlangıcı|başvurular)"
        ),
        "son_basvuru": tarih_bul(
            sart_metin,
            r"(?:son başvuru tarihi|son başvuru|başvuruların son günü)"
        ),
        "son_basvuru_saati": (
            re.search(
                r"(?:son başvuru saati|saatine kadar)\s*[:\-]?\s*(\d{1,2}[:.]\d{2})",
                sart_metin,
                re.I
            ).group(1).replace(".", ":")
            if re.search(
                r"(?:son başvuru saati|saatine kadar)\s*[:\-]?\s*(\d{1,2}[:.]\d{2})",
                sart_metin,
                re.I
            ) else None
        ),
        "sonuc_tarihi": tarih_bul(
            sart_metin,
            r"(?:sonuç tarihi|sonuçların açıklanacağı tarih)"
        ),
        "sertifika": sertifika,
        "belge": belge,
        "ehliyet": ehliyet,
        "kaynak": "İlan.gov.tr",
        "url": url
    }


def ana():
    ilanlar = []
    gorulen = set()

    with sync_playwright() as p:
        tarayici = p.chromium.launch(headless=True)
        sayfa = tarayici.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
        )

        baglantilar = []

        for no in range(1, 6):
            adres = KAYNAK if no == 1 else f"{KAYNAK}?page={no}"

            try:
                sayfa.goto(adres, wait_until="domcontentloaded", timeout=60000)
                sayfa.wait_for_timeout(1500)

                for link in sayfa.locator("a[href*='/ilan/']").all():
                    href = link.get_attribute("href")
                    baslik = temizle(link.inner_text())

                    if not href or not re.search(r"/ilan/\d+", href):
                        continue

                    tam_url = urljoin(KAYNAK, href.split("?")[0])

                    if tam_url not in gorulen:
                        gorulen.add(tam_url)
                        baglantilar.append((tam_url, baslik))

            except Exception as hata:
                print("Liste sayfası hatası:", hata)

        print("Bulunan bağlantı:", len(baglantilar))

        for url, liste_basligi in baglantilar:
            try:
                sayfa.goto(url, wait_until="domcontentloaded", timeout=60000)
                sayfa.wait_for_timeout(1000)

                baslik = (
                    temizle(sayfa.locator("h1").first.inner_text())
                    if sayfa.locator("h1").count()
                    else liste_basligi
                )

                if not uygun_ilan(baslik):
                    print("Atlandı:", baslik)
                    continue

                metin = temizle(sayfa.locator("body").inner_text())
                tablolar = tablo_oku(sayfa)

                pdf_metni = pdfleri_oku(sayfa, url)
                tum_metin = temizle(metin + " " + pdf_metni)

                kayit = kayit_olustur(
                    baslik,
                    kurum_bul(tum_metin),
                    sehir_bul(baslik) or sehir_bul(tum_metin),
                    tum_metin,
                    tablolar,
                    url
                )

                ilanlar.append(kayit)
                print("Kaydedildi:", baslik)

            except Exception as hata:
                print("İlan okunamadı:", url, hata)

        tarayici.close()

    with open(CIKTI, "w", encoding="utf-8") as dosya:
        json.dump(
            {"ilanlar": ilanlar},
            dosya,
            ensure_ascii=False,
            indent=2
        )

    print("Toplam kaydedilen ilan:", len(ilanlar))


if __name__ == "__main__":
    ana()
