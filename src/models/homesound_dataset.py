import csv
import soundfile as sf
import torch
from pathlib import Path
from torch.utils.data import Dataset

def read_manifest(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)

def select_split(records, split):
    selected = []
    for record in records:
        if record["split"] == split:
            selected.append(record)
    return selected


def load_audio(path):
    waveform, sample_rate = sf.read(path, dtype="float32")
    if sample_rate != 16000:
        raise ValueError("Səs 16000 Hz olmalıdır.")
    if waveform.ndim != 1:
        raise ValueError("Səs mono olmalıdır.")
    return waveform, sample_rate

class HomeSoundDataset(Dataset):
    def __init__(self, records, root):
        self.records = records
        self.root = Path(root)

    def __len__(self):
        return len(self.records)

    def __getitem__(self, index):
        record = self.records[index]
        audio_path = self.root / record["path"]
        waveform, _ = load_audio(audio_path)
        audio_tensor = torch.from_numpy(waveform)
        label_id = int(record["label_id"])
        return audio_tensor, label_id


def main():
    current_file = Path(__file__).resolve()
    print(current_file)
    ROOT = current_file.parents[2]
    print("Layihə qovluğu:", ROOT)

    manifest_path = ROOT / "manifest" / "data_manifest.csv"

    print("CSV ünvanı:", manifest_path)
    print("Fayl mövcuddur:", manifest_path.is_file())


    records = read_manifest(manifest_path)
    # with manifest_path.open("r", encoding="utf-8-sig", newline="") as file:
    #     reader = csv.DictReader(file)
    #     records = list(reader)

    print("Ümumi səs sayı:", len(records))

    # first_record = records[0]

    if not records:
        print("Manifestdə qeyd yoxdur.")
        return

    first_record = records[0]

    print("İlk qeyd:", first_record)
    print("Səsin yolu:", first_record["path"])
    print("Sinif:", first_record["label"])
    print("Bölgü:", first_record["split"])

    # train_records = select_split(records, "train")
    # val_records = select_split(records, "val")
    # print("Train səs sayı:", len(train_records))
    # print("Validation səs sayı:", len(val_records))

    train_records = select_split(records, "train")
    val_records = select_split(records, "val")
    train_dataset = HomeSoundDataset(train_records, ROOT)
    val_dataset = HomeSoundDataset(val_records, ROOT)
    print("Train dataset ölçüsü:", len(train_dataset))
    print("Validation dataset ölçüsü:", len(val_dataset))

    # train_records = []
    # val_records = []
    # for record in records:
    #     if record["split"] == "train":
    #         train_records.append(record)
    #     elif record["split"] == "val":
    #         val_records.append(record)
    # print("Train səs sayı:", len(train_records))
    # print("Validation səs sayı:", len(val_records))


    # sample = train_records[0]
    # audio_path = ROOT / sample["path"]
    # # waveform, sample_rate = sf.read(audio_path, dtype="float32")
    # waveform, sample_rate = load_audio(audio_path)
    # print("Səsin forması:", waveform.shape)
    # print("Nümunələmə tezliyi:", sample_rate)
    # print("Müddət:", len(waveform) / sample_rate)

    # audio_tensor = torch.from_numpy(waveform)
    # label_id = int(sample["label_id"])
    # print("İlk 10 qiymət:", audio_tensor[:10])
    # print("Tensorun ölçüsü:", audio_tensor.shape)
    # print("Məlumat tipi:", audio_tensor.dtype)
    # print("Sinfin nömrəsi:", label_id)

    # audio_tensor, label_id = train_dataset[0]
    # print("İlk 10 qiymət:", audio_tensor[:10])
    # print("Tensorun ölçüsü:", audio_tensor.shape)
    # print("Məlumat tipi:", audio_tensor.dtype)
    # print("Sinfin nömrəsi:", label_id)

    for index, record in enumerate(train_records):
        audio_path = ROOT / record["path"]
        if not audio_path.is_file():
            continue

        try:
            audio_tensor, label_id = train_dataset[index]
        except (sf.SoundFileError, OSError, ValueError):
            continue

        print("Nümunə səs:", record["file_id"])
        print("İlk 10 qiymət:", audio_tensor[:10])
        print("Tensorun ölçüsü:", audio_tensor.shape)
        print("Məlumat tipi:", audio_tensor.dtype)
        print("Sinfin nömrəsi:", label_id)
        break
    else:
        print("Oxuna bilən train səsi tapılmadı.")



    # selected_records = train_records + val_records
    # missing_files = []
    # for record in selected_records:
    #     file_path = ROOT / record["path"]
    #     if not file_path.is_file():
    #         missing_files.append(record["path"])
    # print("Yoxlanılan fayl sayı:", len(selected_records))
    # print("Çatışmayan fayl sayı:", len(missing_files))
    # print("İlk 5 çatışmayan fayl:", missing_files[:5])

    selected_records = train_records + val_records
    missing_files = []
    available_records = []

    for record in selected_records:
        file_path = ROOT / record["path"]
        if not file_path.is_file():
            missing_files.append(record["path"])
            continue

        available_records.append(record)

    print("Yoxlanılan fayl sayı:", len(selected_records))
    print("Mövcud fayl sayı:", len(available_records))
    print("Çatışmayan fayl sayı:", len(missing_files))
    print("İlk 5 çatışmayan fayl:", missing_files[:5])



    # problem_files = []
    # missing_durations = []
    # for record in selected_records:
    #     audio_path = ROOT / record["path"]
    #     info = sf.info(audio_path)
    #     has_problem = info.samplerate != 16000 or info.channels != 1
    #     duration_text = record["duration_s"].strip()
    #     if duration_text == "":
    #         missing_durations.append(record["file_id"])
    #     elif abs(info.duration - float(duration_text)) > 0.05:
    #         has_problem = True
    #     if has_problem:
    #         problem_files.append(record["file_id"])
    # print("Uyğunsuz fayl sayı:", len(problem_files))
    # print("İlk 5 uyğunsuz fayl:", problem_files[:5])
    # print("CSV-də müddəti boş olan:", len(missing_durations))
    # print("Müddəti müqayisə edilən:", len(selected_records) - len(missing_durations))

    problem_files = []
    missing_durations = []
    compared_count = 0

    for record in available_records:
        audio_path = ROOT / record["path"]
        duration_text = (record["duration_s"] or "").strip()

        if duration_text == "":
            missing_durations.append(record["file_id"])

        try:
            info = sf.info(audio_path)
            has_problem = info.samplerate != 16000 or info.channels != 1

            if duration_text != "":
                expected_duration = float(duration_text)
                compared_count += 1
                if abs(info.duration - expected_duration) > 0.05:
                    has_problem = True

        except (sf.SoundFileError, OSError, ValueError):
            has_problem = True

        if has_problem:
            problem_files.append(record["file_id"])

    print("Uyğunsuz fayl sayı:", len(problem_files))
    print("İlk 5 uyğunsuz fayl:", problem_files[:5])
    print("CSV-də müddəti boş olan:", len(missing_durations))
    print("Müddəti müqayisə edilən:", compared_count)



if __name__ == "__main__":
    main()