
import json
import re
import unicodedata
from io import BytesIO
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"
CIKTI = "ilanlar.json"

KABUL = [
    "personel", "memur", "işçi", "isci", "zabıta", "itfaiye",
    "sözleşmeli", "sozlesmeli", "uzman yardımcısı",
    "müfettiş", "kaymakam adayı", "öğretim görevlisi",
    "araştırma görevlisi", "öğretim üyesi",
    "akademik personel", "restoratör", "destek personeli",
    "işçi alım", "personel alım", "memur alım"
]

RED = [
    "düzeltme ilanı", "ilan düzeltme", "iptal ilanı",
    "ilan iptali", "sonuç ilanı", "danışmanlık hizmeti",
    "bireysel danışmanlık", "hizmet alımı", "mal alımı",
    "yapım işi", "satış ihalesi", "kiralama ihalesi"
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
    "OSMANİYE", "DÜZCE"
]


def temizle(s):
    return re.sub(r"\s+", " ", s or "").strip()


def norm(s):
    s = temizle(s).lower()
    s = unicodedata.normalize("NFKD", s)
    return "".join(
        c for c in s
        if not unicodedata.combining(c)
    )


def uygun_ilan(baslik):
    b = norm(baslik)

    if any(norm(x) in b for x in RED):
        return False

    return any(norm(x) in b for x in KABUL)


def tablo_oku(sayfa):
    tablolar = []

    for tablo in sayfa.locator("table").all():
        satirlar = []

        for satir in tablo.locator("tr").all():
            hucreler = [
                temizle(x)
                for x in satir.locator("th, td").all_inner_texts()
            ]

            if any(hucreler):
                satirlar.append(hucreler)

        if satirlar:
            tablolar.append(satirlar)

    return tablolar


def baslik_indeksi(basliklar, kelimeler):
    for i, hucre in enumerate(basliklar):
        h = norm(hucre)

        if any(norm(k) in h for k in kelimeler):
            return i

    return None


def tablo_bilgisi(tablolar):
    sonuc = {
        "pozisyon_detayi": None,
        "egitim": None,
        "cinsiyet": None,
        "kontenjan": None,
        "ozel_sart": None
    }

    for tablo in tablolar:
        for i, satir in enumerate(tablo):
            poz = baslik_indeksi(
                satir, ["pozisyon", "unvan", "kadro"]
            )
            adet = baslik_indeksi(
                satir, ["adet", "kontenjan", "kişi sayısı"]
            )
            egitim = baslik_indeksi(
                satir, ["mezuniyet", "öğrenim", "eğitim"]
            )
            cinsiyet = baslik_indeksi(
                satir, ["cinsiyet"]
            )
            ozel = baslik_indeksi(
                satir, ["özel şart", "açıklama", "niteliği"]
            )

            bulunan = [poz, adet, egitim, cinsiyet, ozel]

            if sum(x is not None for x in bulunan) < 2:
                continue

            for veri in tablo[i + 1:]:
                hucreler = [temizle(x) for x in veri]

                def hucre(indeks):
                    if indeks is not None and indeks < len(hucreler):
                        return hucreler[indeks]
                    return ""

                pozisyon = hucre(poz)
                egitim_degeri = hucre(egitim)
                cins_degeri = hucre(cinsiyet)
                adet_degeri = hucre(adet)
                ozel_degeri = hucre(ozel)

                if pozisyon and not sonuc["pozisyon_detayi"]:
                    p = norm(pozisyon)

                    kod_mu = re.fullmatch(
                        r"[A-ZÇĞİÖŞÜ]{2,8}[-/]?\d{1,5}",
                        pozisyon.strip(),
                        re.I
                    )

                    yasak = [
                        "pozisyon", "unvan", "kadro",
                        "hizmet sinifi", "sira no"
                    ]

                    if (
                        not any(x in p for x in yasak)
                        and not re.fullmatch(r"\d+", pozisyon)
                        and not kod_mu
                    ):
                        sonuc["pozisyon_detayi"] = pozisyon

                if egitim_degeri and not sonuc["egitim"]:
                    sonuc["egitim"] = egitim_degeri

                c = norm(cins_degeri)

                if not sonuc["cinsiyet"]:
                    if c == "kadin":
                        sonuc["cinsiyet"] = "Kadın"
                    elif c == "erkek":
                        sonuc["cinsiyet"] = "Erkek"

                if adet_degeri and sonuc["kontenjan"] is None:
                    m = re.fullmatch(r"\s*(\d{1,4})\s*", adet_degeri)

                    if m:
                        sonuc["kontenjan"] = int(m.group(1))

                if ozel_degeri and not sonuc["ozel_sart"]:
                    sonuc["ozel_sart"] = ozel_degeri

    return sonuc


def pdfleri_oku(sayfa, ilan_url):
    metinler = []
    gorulen_pdf = set()
    adaylar = []

    print("\nPDF KONTROLÜ:", ilan_url)

    # Normal bağlantılar
    for link in sayfa.locator("a[href]").all():
        try:
            href = link.get_attribute("href")
            yazi = temizle(link.inner_text())

            if not href:
                continue

            adres = urljoin(ilan_url, href)
            adres = adres.replace("\u00a0", "%C2%A0")

            ifade = norm(yazi + " " + adres)

            if (
                ".pdf" in ifade
                or "pdf" in ifade
                or "ilan metni" in ifade
                or "ilanin metni" in ifade
            ):
                adaylar.append((yazi, adres))

        except Exception as hata:
            print("Bağlantı okunamadı:", hata)

    # Sayfaya gömülü PDF dosyaları
    for secici, ozellik in [
        ("iframe[src]", "src"),
        ("embed[src]", "src"),
        ("object[data]", "data")
    ]:
        for eleman in sayfa.locator(secici).all():
            try:
                href = eleman.get_attribute(ozellik)

                if href:
                    adres = urljoin(ilan_url, href)
                    adres = adres.replace("\u00a0", "%C2%A0")
                    adaylar.append(("Gömülü PDF", adres))

            except Exception as hata:
                print("Gömülü dosya okunamadı:", hata)

    for yazi, adres in adaylar:
        if adres in gorulen_pdf:
            continue

        gorulen_pdf.add(adres)

        print("\nPDF ADAYI:", yazi, adres)

        try:
            cevap = sayfa.request.get(
                adres,
                timeout=30000
            )

            icerik_turu = cevap.headers.get(
                "content-type", ""
            )

            print(
                "HTTP:",
                cevap.status,
                "İçerik türü:",
                icerik_turu
            )

            if not cevap.ok:
                continue

            icerik = cevap.body()

            if not icerik.startswith(b"%PDF"):
                print("PDF DEĞİL: Dosya PDF başlığı taşımıyor.")
                continue

            okuyucu = PdfReader(BytesIO(icerik))

            pdf_sayfa_metinleri = []

            for pdf_sayfa in okuyucu.pages:
                sayfa_metni = pdf_sayfa.extract_text() or ""

                if sayfa_metni.strip():
                    pdf_sayfa_metinleri.append(sayfa_metni)

            bulunan = "\n".join(pdf_sayfa_metinleri)

            print(
                "PDF METİN KARAKTERİ:",
                len(bulunan)
            )

            if bulunan.strip():
                metinler.append(bulunan)

        except Exception as hata:
            print("PDF OKUMA HATASI:", hata)

    print("TOPLAM PDF ADAYI:", len(gorulen_pdf))
    print(
        "TOPLAM PDF METNİ:",
        sum(len(x) for x in metinler)
    )

    return "\n".join(metinler)


def egitim_normalize(egitim):
    if not egitim:
        return None

    e = norm(egitim)

    if re.search(r"on\s*lisans|iki yillik", e):
        return "Ön Lisans"

    if re.search(r"ortaogretim|lise|lise mezunu", e):
        return "Lise"

    if re.search(
        r"lisans|dort yillik egitim|"
        r"en az dort yillik|dort yillik fakulte",
        e
    ):
        return "Lisans"

    if re.search(r"ilkogretim|ilkokul|ortaokul", e):
        return "İlköğretim"

    return None


def egitim_bul(metin):
    k = norm(metin)

    if re.search(r"on\s*lisans|iki yillik", k):
        return "Ön Lisans"

    if re.search(
        r"ortaogretim|lise mezunu|lise ogrenim",
        k
    ):
        return "Lise"

    if re.search(
        r"lisans mezunu|lisans ogrenim|"
        r"lisans duzey|en az dort yillik|"
        r"dort yillik egitim veren",
        k
    ):
        return "Lisans"

    if re.search(r"ilkogretim|ilkokul|ortaokul", k):
        return "İlköğretim"

    return None


def kpss_bul(metin):
    k = norm(metin)

    turler = re.findall(
        r"\bP\s?(\d{2,3})\b",
        k,
        re.I
    )

    kpss_turu = "P" + turler[0] if turler else None

    desenler = [
        r"kpss.{0,120}?(?:en az|asgari|en dusuk)"
        r"\s*[:\-]?\s*(\d{2,3})\s*puan",

        r"kpss.{0,120}?(?:taban puani|taban puan)"
        r"\s*[:\-]?\s*(\d{2,3})",

        r"kpss puani\s*[:\-]?\s*(\d{2,3})(?!\d)",

        r"kpss.{0,120}?(\d{2,3})\s*ve uzeri puan"
    ]

    puan = None

    for desen in desenler:
        m = re.search(desen, k, re.I | re.S)

        if m:
            deger = int(m.group(1))

            if 40 <= deger <= 100:
                puan = deger
                break

    return puan, kpss_turu


def yas_bul(metin):
    k = norm(metin)

    min_yas = None
    max_yas = None

    if re.search(
        r"18\s*yasini\s*(?:doldurmus|tamamlamis)|"
        r"18\s*yasindan\s*buyuk|"
        r"18\s*yasini\s*doldurmak",
        k
    ):
        min_yas = 18

    desenler = [
        r"(\d{2})\s*yasindan\s*gun\s*almamis",
        r"(\d{2})\s*yasini\s*doldurmamis",
        r"(\d{2})\s*yasini\s*bitirmemis",
        r"(\d{2})\s*yasa\s*girmemis"
    ]

    for desen in desenler:
        m = re.search(desen, k)

        if m:
            sinir = int(m.group(1))
            max_yas = sinir - 1
            break

    return min_yas, max_yas


def tarih_bul(metin, etiket):
    k = norm(metin)
    etiket = norm(etiket)

    m = re.search(
        etiket + r".{0,220}?"
        r"(\d{1,2}[./-]\d{1,2}[./-]\d{4})",
        k,
        re.I | re.S
    )

    return m.group(1) if m else None


def saat_bul(metin):
    saat_metni = re.sub(
        r"\b\d{1,2}[./-]\d{1,2}[./-]\d{4}\b",
        " ",
        metin
    )

    k = norm(saat_metni)

    etiketler = [
        r"son basvuru(?: tarihi)?",
        r"basvurularin son gunu",
        r"son basvuru saati",
        r"basvurularin sona erecegi tarih"
    ]

    for etiket in etiketler:
        desen = (
            etiket +
            r".{0,250}?"
            r"(?:saat\s*)?"
            r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b"
        )

        m = re.search(desen, k, re.I | re.S)

        if m:
            return f"{int(m.group(1)):02d}:{m.group(2)}"

    return None


def sehir_bul(metin):
    ust = norm(metin).upper()

    for sehir in SEHIRLER:
        aranacak = norm(sehir).upper()

        if re.search(
            r"\b" + re.escape(aranacak) + r"\b",
            ust
        ):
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


def cinsiyet_bul(metin):
    k = norm(metin)

    kadin = re.search(
        r"sadece kadin|yalnizca kadin|"
        r"kadin adaylar basvurabilir|"
        r"cinsiyeti kadin|cinsiyet kadin|"
        r"kadin personel alinacaktir|"
        r"kadin olmak|kadin",
        k
    )

    erkek = re.search(
        r"sadece erkek|yalnizca erkek|"
        r"erkek adaylar basvurabilir|"
        r"cinsiyeti erkek|cinsiyet erkek|"
        r"erkek personel alinacaktir|"
        r"erkek olmak",
        k
    )

    if kadin and not erkek:
        return "Kadın"

    if erkek and not kadin:
        return "Erkek"

    return None


def kayit_olustur(
    baslik,
    kurum,
    sehir,
    metin,
    tablolar,
    url
):
    tablo = tablo_bilgisi(tablolar)

    tablo_metin = "\n".join(
        " ".join(satir)
        for t in tablolar
        for satir in t
    )

    sart_metin = "\n".join([
        metin or "",
        tablo_metin or ""
    ])

    egitim = (
        egitim_normalize(tablo["egitim"])
        or egitim_bul(sart_metin)
    )

    kpss, kpss_turu = kpss_bul(sart_metin)

    min_yas, max_yas = yas_bul(sart_metin)

    cinsiyet = (
        tablo["cinsiyet"]
        or cinsiyet_bul(sart_metin)
    )

    ozel = norm(tablo["ozel_sart"] or "")

    sertifika = (
        "Var"
        if re.search(
            r"sertifika sahibi olmak|"
            r"sertifikasina sahip olmak",
            ozel
        )
        else None
    )

    ehliyet = (
        "Var"
        if re.search(
            r"ehliyet sahibi olmak|"
            r"surucu belgesi sahibi olmak|"
            r"b sinifi surucu belgesi",
            ozel
        )
        else None
    )

    belge = (
        "Var"
        if re.search(
            r"mesleki belge sahibi olmak|"
            r"ustalik belgesi|"
            r"yetki belgesi sahibi olmak",
            ozel
        )
        else None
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
            r"(?:basvuru baslangic tarihi|basvurularin baslangici)"
        ),
        "son_basvuru": tarih_bul(
            sart_metin,
            r"(?:son basvuru tarihi|son basvuru|basvurularin son gunu)"
        ),
        "son_basvuru_saati": saat_bul(sart_metin),
        "sonuc_tarihi": tarih_bul(
            sart_metin,
            r"(?:sonuc tarihi|sonuclarin aciklanacagi tarih)"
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
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120 Safari/537.36"
            )
        )

        baglantilar = []

        for no in range(1, 6):
            adres = (
                KAYNAK
                if no == 1
                else f"{KAYNAK}?page={no}"
            )

            try:
                sayfa.goto(
                    adres,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                sayfa.wait_for_timeout(1500)

                for link in sayfa.locator(
                    "a[href*='/ilan/']"
                ).all():

                    href = link.get_attribute("href")
                    baslik = temizle(link.inner_text())

                    if not href or not re.search(
                        r"/ilan/\d+",
                        href
                    ):
                        continue

                    tam_url = urljoin(
                        KAYNAK,
                        href.split("?")[0]
                    )

                    if tam_url not in gorulen:
                        gorulen.add(tam_url)
                        baglantilar.append(
                            (tam_url, baslik)
                        )

            except Exception as hata:
                print("Liste sayfası hatası:", hata)

        print("Bulunan bağlantı:", len(baglantilar))

        for url, liste_basligi in baglantilar:
            try:
                sayfa.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                sayfa.wait_for_timeout(1000)

                baslik = (
                    temizle(
                        sayfa.locator("h1").first.inner_text()
                    )
                    if sayfa.locator("h1").count()
                    else liste_basligi
                )

                if not uygun_ilan(baslik):
                    print("Atlandı:", baslik)
                    continue

                metin = sayfa.locator("body").inner_text()

                tablolar = tablo_oku(sayfa)

                pdf_metni = pdfleri_oku(
                    sayfa,
                    url
                )

                tum_metin = (
                    (metin or "")
                    + "\n"
                    + (pdf_metni or "")
                )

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
                print(
                    "İlan okunamadı:",
                    url,
                    hata
                )

        tarayici.close()

    with open(
        CIKTI,
        "w",
        encoding="utf-8"
    ) as dosya:

        json.dump(
            {"ilanlar": ilanlar},
            dosya,
            ensure_ascii=False,
            indent=2
        )

    print(
        "Toplam kaydedilen ilan:",
        len(ilanlar)
    )


if __name__ == "__main__":
    ana()
