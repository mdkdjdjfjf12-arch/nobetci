
import json
import re
import os
from io import BytesIO
from urllib.parse import urljoin
from pypdf import PdfReader
from playwright.sync_api import sync_playwright

KAYNAK = "https://www.ilan.gov.tr/ilan/kategori/44/kamu-personel-alim-ve-sinavlari"
CIKTI = "ilanlar.json"

KABUL = [
    "personel", "memur", "işçi", "isci", "zabıta", "itfaiye",
    "sözleşmeli", "sozlesmeli", "uzman yardımcısı",
    "müfettiş", "kaymakam adayı", "öğretim görevlisi",
    "araştırma görevlisi", "öğretim üyesi", "akademik personel"
]

RED = [
    "düzeltme ilanı", "ilan düzeltme", "iptal ilanı",
    "ilan iptali", "sonuç ilanı", "ihale", "mal alımı",
    "hizmet alımı", "danışmanlık hizmeti", "taşıt kiralama",
    "satış ihalesi", "yapım işi"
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


def ilan_basligi_uygun(baslik):
    b = temizle(baslik).lower()
    if any(x in b for x in RED):
        return False
    return any(x in b for x in KABUL)


def pdf_metnini_oku(sayfa, url):
    try:
        cevap = sayfa.request.get(url, timeout=30000)
        if not cevap.ok:
            return ""
        veri = cevap.body()
        okuyucu = PdfReader(BytesIO(veri))
        metin = []
        for sayfa_pdf in okuyucu.pages:
            metin.append(sayfa_pdf.extract_text() or "")
        return temizle(" ".join(metin))
    except Exception as hata:
        print("PDF okunamadı:", url, hata)
        return ""


def tarih_bul(metin, etiketler):
    for etiket in etiketler:
        desen = etiket + r".{0,150}?(\d{1,2}[./-]\d{1,2}[./-]\d{4})"
        eslesme = re.search(desen, metin, re.I)
        if eslesme:
            return eslesme.group(1)
    return None


def sartlari_oku(metin, tablo_satirlari):
    tum = temizle(metin + " " + " ".join(tablo_satirlari))
    k = tum.lower()

    sonuc = {
        "pozisyon_detayi": None,
        "egitim": None,
        "bolum": None,
        "kpss": None,
        "kpss_turu": None,
        "cinsiyet": None,
        "min_yas": None,
        "max_yas": None,
        "kontenjan": None,
        "baslangic_tarihi": None,
        "son_basvuru": None,
        "son_basvuru_saati": None,
        "sonuc_tarihi": None,
        "sertifika": None,
        "belge": None,
        "ehliyet": None
    }

    # Pozisyon ve tablo bilgileri
    for satir in tablo_satirlari:
        if re.search(r"pozisyon|unvan|kadrosu", satir, re.I):
            sonuc["pozisyon_detayi"] = satir[:500]
            break

    # Eğitim
    if re.search(r"ön\s*lisans|önlisans|iki yıllık", k):
        sonuc["egitim"] = "Ön Lisans"
    elif re.search(r"lisans|dört yıllık", k):
        sonuc["egitim"] = "Lisans"
    elif re.search(r"ortaöğretim|lise mezunu|lise öğrenim", k):
        sonuc["egitim"] = "Lise"
    elif re.search(r"ilköğretim|ilkokul|ortaokul", k):
        sonuc["egitim"] = "İlköğretim"

    # KPSS türü ve puanı
    tur = re.search(r"\bP\s?(\d{2,3})\b", tum, re.I)
    if tur:
        sonuc["kpss_turu"] = "P" + tur.group(1)

    puan = re.search(
        r"(?:KPSS|puanı|puanından).{0,100}?"
        r"(?:en az|asgari|en düşük)?\s*(\d{2,3})(?:[,.]\d+)?\s*(?:puan)?",
        tum, re.I
    )
    if puan:
        deger = int(puan.group(1))
        if 40 <= deger <= 100:
            sonuc["kpss"] = deger

    # Cinsiyet: açıkça belirtilmiş şart
    if re.search(r"sadece kadın|yalnızca kadın|kadın olmak|kadın aday", k):
        sonuc["cinsiyet"] = "Kadın"
    elif re.search(r"sadece erkek|yalnızca erkek|erkek olmak|erkek aday", k):
        sonuc["cinsiyet"] = "Erkek"

    # Tabloda cinsiyet sütunu varsa
    for satir in tablo_satirlari:
        if re.search(r"\bkadın\b", satir, re.I) and re.search(r"cinsiyet", satir, re.I):
            sonuc["cinsiyet"] = "Kadın"
        elif re.search(r"\berkek\b", satir, re.I) and re.search(r"cinsiyet", satir, re.I):
            sonuc["cinsiyet"] = "Erkek"

    # Yaş
    if re.search(r"18 yaşını doldurmuş|18 yaşını tamamlamış", k):
        sonuc["min_yas"] = 18

    yas_kurallari = [
        (35, 34), (30, 29), (40, 39), (45, 44),
        (36, 35), (31, 30), (41, 40), (50, 49)
    ]
    for sinir, sonuc_yas in yas_kurallari:
        if re.search(
            rf"{sinir}\s*yaşından gün almamış|"
            rf"{sinir}\s*yaşını doldurmamış",
            k
        ):
            sonuc["max_yas"] = sonuc_yas
            break

    # Kontenjan
    for satir in tablo_satirlari:
        eslesme = re.search(
            r"(?:adet|kontenjan|kişi sayısı)\s*[:\-]?\s*(\d+)",
            satir, re.I
        )
        if eslesme:
            sonuc["kontenjan"] = int(eslesme.group(1))
            break

    # Tablodaki adet sütunu
    for satir in tablo_satirlari:
        hucreler = [temizle(x) for x in satir.split("|")]
        if len(hucreler) >= 3 and re.search(r"pozisyon|unvan", hucreler[1], re.I):
            if hucreler[2].isdigit():
                sonuc["kontenjan"] = int(hucreler[2])

    # Tarihler
    sonuc["baslangic_tarihi"] = tarih_bul(
        tum, [r"başvuruların başlangıcı", r"başvuru başlangıç", r"başvurular .* başlar"]
    )
    sonuc["son_basvuru"] = tarih_bul(
        tum, [r"son başvuru tarihi", r"son başvuru", r"başvuruların son günü"]
    )
    sonuc["sonuc_tarihi"] = tarih_bul(
        tum, [r"sonuç açıklama tarihi", r"sonuç tarihi", r"sonuçlar .* açıklan"]
    )

    saat = re.search(
        r"(?:son başvuru saati|saatine kadar|saat)\s*[:\-]?\s*(\d{1,2}[:.]\d{2})",
        tum, re.I
    )
    if saat:
        sonuc["son_basvuru_saati"] = saat.group(1).replace(".", ":")

    # Zorunlu özel şartlar
    if re.search(
        r"zorunlu sertifika|sertifika sahibi olmak|"
        r"sertifikasına sahip olmak zorundadır",
        k
    ):
        sonuc["sertifika"] = "Var"

    if re.search(
        r"b sınıfı sürücü belgesi|ehliyet sahibi olmak|"
        r"sürücü belgesi sahibi olmak",
        k
    ):
        sonuc["ehliyet"] = "Var"

    if re.search(
        r"belgeye sahip olmak zorundadır|"
        r"belgesini ibraz etmek zorundadır",
        k
    ):
        sonuc["belge"] = "Var"

    return sonuc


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
    eslesme = re.search(desen, metin)
    return temizle(eslesme.group(1)) if eslesme else None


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

                    if href and re.search(r"/ilan/\d+", href):
                        tam = urljoin(KAYNAK, href.split("?")[0])
                        if tam not in gorulen:
                            gorulen.add(tam)
                            baglantilar.append((tam, baslik))
            except Exception as hata:
                print("Liste sayfası hatası:", hata)

        print("Bulunan ilan bağlantısı:", len(baglantilar))

        for url, liste_basligi in baglantilar:
            try:
                sayfa.goto(url, wait_until="domcontentloaded", timeout=60000)
                sayfa.wait_for_timeout(1000)

                baslik = (
                    temizle(sayfa.locator("h1").first.inner_text())
                    if sayfa.locator("h1").count()
                    else liste_basligi
                )

                if not ilan_basligi_uygun(baslik):
                    continue

                metin = temizle(sayfa.locator("body").inner_text())

                tablo_satirlari = []
                for satir in sayfa.locator("table tr").all():
                    hucreler = satir.locator("th, td").all_inner_texts()
                    hucreler = [temizle(x) for x in hucreler if temizle(x)]
                    if hucreler:
                        tablo_satirlari.append(" | ".join(hucreler))

                # PDF eklerini bul ve metinlerini oku
                pdf_metinleri = []
                for link in sayfa.locator("a[href]").all():
                    href = link.get_attribute("href")
                    if not href:
                        continue

                    tam_url = urljoin(url, href)
                    aciklama = temizle(link.inner_text()).lower()

                    if (
                        ".pdf" in tam_url.lower()
                        or "pdf" in aciklama
                        or "ek dosya" in aciklama
                    ):
                        pdf_metni = pdf_metnini_oku(sayfa, tam_url)
                        if pdf_metni:
                            pdf_metinleri.append(pdf_metni)

                tum_metin = temizle(metin + " " + " ".join(pdf_metinleri))
                sartlar = sartlari_oku(tum_metin, tablo_satirlari)

                kayit = {
                    "pozisyon": baslik,
                    "kurum": kurum_bul(tum_metin),
                    "sehir": sehir_bul(tum_metin),
                    **sartlar,
                    "kaynak": "İlan.gov.tr",
                    "url": url
                }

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
