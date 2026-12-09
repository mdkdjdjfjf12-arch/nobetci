import json
from pathlib import Path

dosya = Path("ilanlar.json")

if not dosya.exists():
    raise FileNotFoundError("ilanlar.json bulunamadı.")

with dosya.open("r", encoding="utf-8") as f:
    veri = json.load(f)

if not isinstance(veri.get("ilanlar"), list):
    raise ValueError("İlan dosyasının biçimi hatalı.")

print("Mevcut ilan sayısı:", len(veri["ilanlar"]))
print("İlanlar korundu.")
