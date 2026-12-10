import json
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import deque
from io import BytesIO
from urllib.parse import urljoin, urlparse, parse_qs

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


def sayfayi_ac(sayfa, adres, deneme=3):
    """Yavaş yanıt veren ilan.gov.tr sayfalarını birkaç kez güvenli aç."""
    son_hata = None
    for sira in range(1, deneme + 1):
        try:
            print(f"Sayfa açılıyor ({sira}/{deneme}): {adres}")
            # Önce normal DOM yüklemesini dene.
            sayfa.goto(adres, wait_until="domcontentloaded", timeout=90000)
            return True
        except Exception as hata:
            son_hata = hata
            print(f"Normal açılış başarısız ({sira}/{deneme}): {hata}")
            if sira < deneme:
                try:
                    # Bazı sayfalarda reklam/harici kaynaklar DOM olayını geciktirir.
                    # En azından ana yanıtı alıp DOM'un oluşmasını ayrıca bekle.
                    sayfa.goto(adres, wait_until="commit", timeout=60000)
                    sayfa.wait_for_load_state("domcontentloaded", timeout=45000)
                    return True
                except Exception as ikinci_hata:
                    son_hata = ikinci_hata
                    print(f"Alternatif açılış da başarısız: {ikinci_hata}")
    print(f"Sayfa {deneme} denemede açılamadı: {adres} | {son_hata}")
    return False


def norm(s):
    s = temizle(s).lower()
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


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
            poz = baslik_indeksi(satir, ["pozisyon", "unvan", "kadro"])
            adet = baslik_indeksi(satir, ["adet", "kontenjan", "kişi sayısı"])
            egitim = baslik_indeksi(satir, ["mezuniyet", "öğrenim", "eğitim"])
            cinsiyet = baslik_indeksi(satir, ["cinsiyet"])
            ozel = baslik_indeksi(satir, ["özel şart", "açıklama", "niteliği"])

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
                        pozisyon.strip(), re.I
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
    pdf_icerikleri = []
    gorulen_adresler = set()
    gorulen_icerikler = set()
    context = sayfa.context

    print("\nPDF KONTROLÜ:", ilan_url)

    def pdf_ekle(adres, icerik):
        if not icerik or not icerik.startswith(b"%PDF"):
            return
        imza = hash(icerik[:2000] + icerik[-2000:])
        if imza not in gorulen_icerikler:
            gorulen_icerikler.add(imza)
            pdf_icerikleri.append(icerik)
            print("GERÇEK PDF YAKALANDI:", adres)

    def yanit_yakala(cevap):
        try:
            adres = cevap.url
            if cevap.status != 200:
                return
            if any(x in adres.lower() for x in (
                "google.com", "doubleclick", "recaptcha",
                "adtrafficquality"
            )):
                return

            tur = cevap.headers.get("content-type", "").lower()
            if "pdf" not in tur and ".pdf" not in adres.lower():
                return

            icerik = cevap.body()
            if icerik.startswith(b"%PDF"):
                if adres not in gorulen_adresler:
                    gorulen_adresler.add(adres)
                    pdf_ekle(adres, icerik)
        except Exception as hata:
            print("PDF yanıtı incelenemedi:", hata)

    context.on("response", yanit_yakala)

    try:
        # Sayfada doğrudan görünen PDF adreslerini dene.
        for secici, ozellik in [
            ("iframe[src]", "src"),
            ("embed[src]", "src"),
            ("object[data]", "data"),
            ("a[href]", "href")
        ]:
            for eleman in sayfa.locator(secici).all():
                try:
                    adres = eleman.get_attribute(ozellik)
                    if not adres:
                        continue
                    if adres.startswith(("javascript:", "blob:", "data:")):
                        continue

                    adres = urljoin(ilan_url, adres)
                    alt = adres.lower()
                    if any(x in alt for x in (
                        "google.com", "doubleclick", "recaptcha",
                        "adtrafficquality"
                    )):
                        continue

                    yazi = ""
                    if secici == "a[href]":
                        yazi = temizle(eleman.inner_text())

                    if ".pdf" not in alt and "pdf" not in yazi.lower():
                        continue

                    print("PDF BAĞLANTISI ADAYI:", adres)
                    cevap = context.request.get(adres, timeout=30000)
                    if cevap.ok:
                        pdf_ekle(adres, cevap.body())
                except Exception as hata:
                    print("PDF bağlantısı denenemedi:", hata)

        # JavaScript ile açılan ilan metni düğmesini bulup tıkla.
        dugme_secicileri = [
            "text=İlan Metni",
            "text=İlanın Metni",
            "text=Tam Ekran"
        ]

        tiklandi = False
        for secici in dugme_secicileri:
            try:
                dugmeler = sayfa.locator(secici)
                for i in range(min(dugmeler.count(), 4)):
                    dugme = dugmeler.nth(i)
                    if dugme.is_visible():
                        print("DÜĞME TIKLANIYOR:", secici)
                        dugme.click(timeout=8000)
                        tiklandi = True
                        sayfa.wait_for_timeout(5000)
                        break
                if tiklandi:
                    break
            except Exception as hata:
                print("Düğme tıklama denemesi:", hata)

        # Açılan yeni sekme/pencerelerdeki PDF adreslerini ve gömülü
        # görüntüleyici kaynaklarını tara.
        for acik_sayfa in context.pages:
            try:
                acik_sayfa.wait_for_timeout(1000)

                for cerceve in acik_sayfa.frames:
                    adres = cerceve.url
                    if not adres.startswith("http"):
                        continue
                    if any(x in adres.lower() for x in (
                        "google.com", "doubleclick", "recaptcha",
                        "adtrafficquality"
                    )):
                        continue

                    if ".pdf" in adres.lower():
                        try:
                            cevap = context.request.get(adres, timeout=30000)
                            if cevap.ok:
                                pdf_ekle(adres, cevap.body())
                        except Exception:
                            pass

                for secici, ozellik in [
                    ("iframe[src]", "src"),
                    ("embed[src]", "src"),
                    ("object[data]", "data")
                ]:
                    for eleman in acik_sayfa.locator(secici).all():
                        try:
                            adres = eleman.get_attribute(ozellik)
                            if not adres:
                                continue
                            adres = urljoin(acik_sayfa.url, adres)
                            if any(x in adres.lower() for x in (
                                "google.com", "doubleclick", "recaptcha",
                                "adtrafficquality"
                            )):
                                continue
                            if ".pdf" in adres.lower():
                                cevap = context.request.get(
                                    adres, timeout=30000
                                )
                                if cevap.ok:
                                    pdf_ekle(adres, cevap.body())
                        except Exception:
                            pass
            except Exception as hata:
                print("Açılan pencere incelenemedi:", hata)

        sayfa.wait_for_timeout(1500)

    finally:
        try:
            context.remove_listener("response", yanit_yakala)
        except Exception:
            pass

    for icerik in pdf_icerikleri:
        try:
            okuyucu = PdfReader(BytesIO(icerik))
            parcalar = []
            for pdf_sayfa in okuyucu.pages:
                parca = pdf_sayfa.extract_text() or ""
                if parca.strip():
                    parcalar.append(parca)

            bulunan = "\n".join(parcalar)
            print("PDF METİN KARAKTERİ:", len(bulunan))
            if bulunan.strip():
                metinler.append(bulunan)
        except Exception as hata:
            print("PDF OKUMA HATASI:", hata)

    print("TOPLAM GERÇEK PDF:", len(pdf_icerikleri))
    print("TOPLAM PDF METNİ:", sum(len(x) for x in metinler))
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
        r"lisans|dort yillik egitim|en az dort yillik|dort yillik fakulte",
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
    if re.search(r"ortaogretim|lise mezunu|lise ogrenim", k):
        return "Lise"
    if re.search(
        r"lisans mezunu|lisans ogrenim|lisans duzey|"
        r"en az dort yillik|dort yillik egitim veren",
        k
    ):
        return "Lisans"
    if re.search(r"ilkogretim|ilkokul|ortaokul", k):
        return "İlköğretim"
    return None


def kpss_bul(metin):
    k = norm(metin)
    turler = re.findall(r"\bP\s?(\d{2,3})\b", k, re.I)
    kpss_turu = "P" + turler[0] if turler else None

    desenler = [
        r"kpss.{0,120}?(?:en az|asgari|en dusuk)\s*[:\-]?\s*(\d{2,3})\s*puan",
        r"kpss.{0,120}?(?:taban puani|taban puan)\s*[:\-]?\s*(\d{2,3})",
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
        r"18\s*yasindan\s*buyuk|18\s*yasini\s*doldurmak",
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
            max_yas = int(m.group(1)) - 1
            break
    return min_yas, max_yas


def tarih_bul(metin, etiket):
    k = norm(metin)
    etiket = norm(etiket)
    m = re.search(
        etiket + r".{0,220}?(\d{1,2}[./-]\d{1,2}[./-]\d{4})",
        k, re.I | re.S
    )
    return m.group(1) if m else None


def saat_bul(metin):
    saat_metni = re.sub(
        r"\b\d{1,2}[./-]\d{1,2}[./-]\d{4}\b", " ", metin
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
            etiket + r".{0,250}?(?:saat\s*)?"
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
        if re.search(r"\b" + re.escape(aranacak) + r"\b", ust):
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
        r"sadece kadin|yalnizca kadin|kadin adaylar basvurabilir|"
        r"cinsiyeti kadin|cinsiyet kadin|kadin personel alinacaktir|"
        r"kadin olmak|kadin",
        k
    )
    erkek = re.search(
        r"sadece erkek|yalnizca erkek|erkek adaylar basvurabilir|"
        r"cinsiyeti erkek|cinsiyet erkek|erkek personel alinacaktir|"
        r"erkek olmak",
        k
    )
    if kadin and not erkek:
        return "Kadın"
    if erkek and not kadin:
        return "Erkek"
    return None


def kayit_olustur(baslik, kurum, sehir, metin, tablolar, url):
    tablo = tablo_bilgisi(tablolar)
    tablo_metin = "\n".join(
        " ".join(satir) for t in tablolar for satir in t
    )
    sart_metin = "\n".join([metin or "", tablo_metin or ""])

    egitim = egitim_normalize(tablo["egitim"]) or egitim_bul(sart_metin)
    kpss, kpss_turu = kpss_bul(sart_metin)
    min_yas, max_yas = yas_bul(sart_metin)
    cinsiyet = tablo["cinsiyet"] or cinsiyet_bul(sart_metin)

    ozel = norm(tablo["ozel_sart"] or "")

    sertifika = (
        "Var" if re.search(
            r"sertifika sahibi olmak|sertifikasina sahip olmak", ozel
        ) else None
    )
    ehliyet = (
        "Var" if re.search(
            r"ehliyet sahibi olmak|surucu belgesi sahibi olmak|"
            r"b sinifi surucu belgesi", ozel
        ) else None
    )
    belge = (
        "Var" if re.search(
            r"mesleki belge sahibi olmak|ustalik belgesi|"
            r"yetki belgesi sahibi olmak", ozel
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


def son_basvuru_tarihi_gecmis_mi(deger):
    """Son başvuru tarihi geçmiş mi? Tarih okunamıyorsa None döndürür."""
    if not deger:
        return None
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", str(deger))
    if not m:
        return None
    try:
        son = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
        bugun = datetime.now(ZoneInfo("Europe/Istanbul")).date()
        return son < bugun
    except ValueError:
        return None


def ana():
    ilanlar = []
    gorulen_ilanlar = set()
    ziyaret_edilen_sayfalar = set()
    kuyruk = deque([KAYNAK])
    baglantilar = []

    with sync_playwright() as p:
        tarayici = p.chromium.launch(
            headless=True,
            args=["--disable-dev-shm-usage", "--no-sandbox"]
        )
        context = tarayici.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120 Safari/537.36"
            )
        )
        sayfa = context.new_page()

        # Sabit 5 sayfa yerine kategori sayfalarındaki sayfalama bağlantılarını
        # kuyrukla takip et. Tekrarlanan adresler ve sonsuz döngüler engellenir.
        while kuyruk and len(ziyaret_edilen_sayfalar) < 250:
            liste_adresi = kuyruk.popleft()
            if liste_adresi in ziyaret_edilen_sayfalar:
                continue
            ziyaret_edilen_sayfalar.add(liste_adresi)
            try:
                if not sayfayi_ac(sayfa, liste_adresi):
                    continue
                sayfa.wait_for_timeout(1800)

                # Kaynak sayfa sıfır ilan bağlantısı döndürürse, nedenini
                # Actions günlüğüne yaz: gerçek sayfa mı, engel/boş yanıt mı?
                if len(ziyaret_edilen_sayfalar) == 1:
                    try:
                        print("KONTROL - son URL:", sayfa.url)
                        print("KONTROL - sayfa başlığı:", temizle(sayfa.title()))
                        govde = temizle(sayfa.locator("body").inner_text())
                        print("KONTROL - sayfa metni (ilk 1800 karakter):", govde[:1800])
                        html = sayfa.content()
                        print("KONTROL - HTML uzunluğu:", len(html))
                        print("KONTROL - HTML içinde /ilan/ sayısı:", html.count("/ilan/"))
                        print("KONTROL - olası servis adresleri:")
                        servisler = re.findall(r"[\"\']([^\"\']*(?:api|ilan|search|kategori)[^\"\']*)[\"\']", html, re.I)
                        for servis in list(dict.fromkeys(servisler))[:20]:
                            print("  SERVİS:", servis[:300])
                    except Exception as kontrol_hatasi:
                        print("KONTROL bilgisi alınamadı:", kontrol_hatasi)

                for link in sayfa.locator("a[href*='/ilan/']").all():
                    href = link.get_attribute("href")
                    baslik = temizle(link.inner_text())
                    if not href or not re.search(r"/ilan/\d+", href):
                        continue
                    tam_url = urljoin(liste_adresi, href.split("?")[0])
                    if tam_url not in gorulen_ilanlar:
                        gorulen_ilanlar.add(tam_url)
                        baglantilar.append((tam_url, baslik))

                # Sayısal sayfa bağlantılarını ve Sonraki bağlantısını yakala.
                for link in sayfa.locator("a[href]").all():
                    href = link.get_attribute("href")
                    if not href:
                        continue
                    tam = urljoin(liste_adresi, href)
                    parsed = urlparse(tam)
                    qs = parse_qs(parsed.query)
                    ayni_kategori = "/ilan/kategori/44/" in parsed.path
                    sayfalama_parametresi = any(
                        k.lower() in {"page", "sayfa", "p", "pageno", "pageindex"}
                        for k in qs
                    )
                    yazi = norm(temizle(link.inner_text()))
                    aria = norm(link.get_attribute("aria-label") or "")
                    title = norm(link.get_attribute("title") or "")
                    sonraki = (
                        yazi in {"sonraki", "next", ">", "›", "»"}
                        or "sonraki sayfa" in aria
                        or "sonraki sayfa" in title
                    )
                    if (ayni_kategori and sayfalama_parametresi) or sonraki:
                        if tam not in ziyaret_edilen_sayfalar and tam not in kuyruk:
                            kuyruk.append(tam)

                print(
                    f"Liste sayfası {len(ziyaret_edilen_sayfalar)}: "
                    f"{len(gorulen_ilanlar)} ilan bağlantısı bulundu."
                )
            except Exception as hata:
                print("Liste sayfası okunamadı:", liste_adresi, hata)

        print("Taranan kategori sayfası:", len(ziyaret_edilen_sayfalar))
        print("Bulunan ilan bağlantısı:", len(baglantilar))

        # Kategori zaten kamu personel alımları kategorisi. Başlıkta belli
        # anahtar kelime yok diye ilan eleme; yalnızca açıkça sonuç/iptal/ihale
        # duyurusu olanları atla.
        for url, liste_basligi in baglantilar:
            try:
                if not sayfayi_ac(sayfa, url):
                    continue
                sayfa.wait_for_timeout(1200)

                baslik = (
                    temizle(sayfa.locator("h1").first.inner_text())
                    if sayfa.locator("h1").count()
                    else liste_basligi
                )
                if any(norm(x) in norm(baslik) for x in RED):
                    print("Alım ilanı olmayan duyuru atlandı:", baslik)
                    continue

                metin = sayfa.locator("body").inner_text()
                tablolar = tablo_oku(sayfa)
                pdf_metni = pdfleri_oku(sayfa, url)
                tum_metin = (metin or "") + "\n" + (pdf_metni or "")

                kayit = kayit_olustur(
                    baslik,
                    kurum_bul(tum_metin),
                    sehir_bul(baslik) or sehir_bul(tum_metin),
                    tum_metin,
                    tablolar,
                    url
                )

                # Yalnızca son başvuru tarihi bugüne eşit veya ileri olanları
                # yayımla. Tarih bulunamayan kayıtlar açık olduğu doğrulanamadığı
                # için otomatik listeye alınmaz.
                son = kayit.get("son_basvuru")
                gecmis = son_basvuru_tarihi_gecmis_mi(son)
                if son is None or gecmis is None:
                    print("Son başvuru tarihi doğrulanamadı, atlandı:", baslik)
                    continue
                if gecmis:
                    print("Başvuru süresi bitmiş, atlandı:", baslik, son)
                    continue

                ilanlar.append(kayit)
                print("Açık başvurulu ilan kaydedildi:", baslik, son)

            except Exception as hata:
                print("İlan okunamadı:", url, hata)

        tarayici.close()

    # Çok önemli güvenlik: siteye erişim/pagination bozulursa mevcut JSON'u
    # boş dosyayla ezme. En az bir açık ilan bulunmadan dosyaya dokunma.
    if not ilanlar:
        raise RuntimeError(
            "Hiç doğrulanmış açık başvurulu ilan bulunamadı. "
            "Mevcut ilanlar.json korunuyor; site sayfalaması/tarih biçimi kontrol edilmeli."
        )

    with open(CIKTI, "w", encoding="utf-8") as dosya:
        json.dump({"ilanlar": ilanlar}, dosya, ensure_ascii=False, indent=2)

    print("Toplam açık başvurulu ilan:", len(ilanlar))


if __name__ == "__main__":
    ana()
