import csv
from pathlib import Path

current_file = Path(__file__).resolve()
print(current_file)
ROOT = current_file.parents[2]
print("Layihə qovluğu:", ROOT)

manifest_path = ROOT / "manifest" / "data_manifest.csv"

print("CSV ünvanı:", manifest_path)
print("Fayl mövcuddur:", manifest_path.is_file())

with manifest_path.open("r", encoding="utf-8-sig", newline="") as file:
    reader = csv.DictReader(file)
    records = list(reader)  

print("Ümumi səs sayı:", len(records))

first_record = records[0]

print("İlk qeyd:", first_record)
print("Səsin yolu:", first_record["path"])
print("Sinif:", first_record["label"])
print("Bölgü:", first_record["split"])

train_records = []
val_records = []
for record in records:
    if record["split"] == "train":
        train_records.append(record)
    elif record["split"] == "val":
        val_records.append(record)
print("Train səs sayı:", len(train_records))
print("Validation səs sayı:", len(val_records))