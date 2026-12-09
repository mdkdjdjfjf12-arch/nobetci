import json

with open("ilanlar.json", "w", encoding="utf-8") as dosya:
    json.dump({"ilanlar": []}, dosya, ensure_ascii=False, indent=2)

print("NÖBETÇİ ilan dosyası hazır.")
