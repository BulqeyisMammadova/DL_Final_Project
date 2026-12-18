import csv
import soundfile as sf
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# audit_path = ROOT / "docs" / "data_audit" / "dinleme_yeni_sesler.csv"
# with audit_path.open("r", encoding="utf-8-sig", newline="") as file:
#     audit_records = list(csv.DictReader(file))
# accepted_records = []
# for record in audit_records:
#     if record["qerar"] == "accept":
#         accepted_records.append(record)
# print("Qəbul edilmiş səs sayı:", len(accepted_records))
# print("İlk qəbul edilmiş səs:", accepted_records[0]["file_id"])


# missing_sources = []
# for record in accepted_records:
#     source_path = ROOT / "data" / record["path"]
#     if not source_path.is_file():
#         missing_sources.append(record["path"])
# print("Tapılan səs sayı:", len(accepted_records) - len(missing_sources))
# print("Çatışmayan səs sayı:", len(missing_sources))
# print("İlk 5 çatışmayan:", missing_sources[:5])


# copy_records = []
# trim_records = []
# for record in accepted_records:
#     if record["zeng_baslayir_s"] == "":
#         copy_records.append(record)
#     else:
#         trim_records.append(record)
# print("Bütöv köçürüləcək:", len(copy_records))
# print("Kəsiləcək:", len(trim_records))


# output_dir = ROOT / "data" / "processed" / "wav16k"
# output_dir.mkdir(parents=True, exist_ok=True)

# for record in trim_records:
#     source_path = ROOT / "data" / record["path"]
#     waveform, sample_rate = sf.read(source_path, dtype="float32")
#     start_seconds = float(record["zeng_baslayir_s"])
#     end_seconds = float(record["zeng_bitir_s"])
#     start_sample = round(start_seconds * sample_rate)
#     end_sample = round(end_seconds * sample_rate)
#     trimmed_waveform = waveform[start_sample:end_sample]
#     output_path = output_dir / (record["file_id"] + ".wav")
#     sf.write(output_path, trimmed_waveform, sample_rate, subtype="PCM_16")
# print("Kəsilib saxlanılan səs sayı:", len(trim_records))


# for record in copy_records:
#     source_path = ROOT / "data" / record["path"]
#     output_path = output_dir / (record["file_id"] + ".wav")
#     shutil.copy2(source_path, output_path)
# print("Bütöv köçürülən səs sayı:", len(copy_records))



# problem_files = []
# for record in selected_records:
#     audio_path = ROOT / record["path"]
#     info = sf.info(audio_path)
#     expected_duration = float(record["duration_s"])
#     duration_difference = abs(info.duration - expected_duration)
#     if info.samplerate != 16000 or info.channels != 1 or duration_difference > 0.05:
#         problem_files.append(record["file_id"])
# print("Parametrləri uyğun gəlməyən fayl sayı:", len(problem_files))
# print("İlk 5 problemli fayl:", problem_files[:5])


def main(check_only=False):
    audit_path = ROOT / "docs" / "data_audit" / "dinleme_yeni_sesler.csv"
    output_dir = ROOT / "data" / "processed" / "wav16k"

    with audit_path.open("r", encoding="utf-8-sig", newline="") as file:
        audit_records = list(csv.DictReader(file))

    missing_sources = []
    problem_files = []
    existing_count = 0
    copy_count = 0
    trim_count = 0

    if not check_only:
        output_dir.mkdir(parents=True, exist_ok=True)

    for record in audit_records:
        if record["qerar"] != "accept":
            continue

        file_id = record["file_id"]
        source_path = ROOT / "data" / record["path"]
        output_path = output_dir / (file_id + ".wav")

        exists = output_path.exists()
        if not exists and not source_path.is_file():
            missing_sources.append(file_id)
            continue

        try:
            info = sf.info(output_path if exists else source_path)
            if info.samplerate != 16000 or info.channels != 1 or info.frames == 0:
                problem_files.append(file_id)
                continue

            if exists:
                existing_count += 1
                continue

            start = record["zeng_baslayir_s"].strip()
            end = record["zeng_bitir_s"].strip()

            if start == "" and end == "":
                if not check_only:
                    shutil.copy2(source_path, output_path)
                copy_count += 1
                continue

            first = round(float(start) * info.samplerate)
            last = round(float(end) * info.samplerate)

            if not 0 <= first < last <= info.frames:
                problem_files.append(file_id)
                continue

            if not check_only:
                waveform, rate = sf.read(source_path, start=first, stop=last, dtype="float32")
                sf.write(output_path, waveform, rate, subtype="PCM_16")
            trim_count += 1

        except (sf.SoundFileError, OSError, ValueError, OverflowError):
            problem_files.append(file_id)

    print("Artıq mövcud olan:", existing_count)
    print("Bütöv köçürmə:", copy_count)
    print("Kəsmə:", trim_count)
    print("Çatışmayan mənbələr:", missing_sources)
    print("Problemli fayllar:", problem_files)



if __name__ == "__main__":
    main()