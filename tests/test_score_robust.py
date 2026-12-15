import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sample_data():
    manifest = pd.DataFrame({
        "file_id": ["a", "b", "c", "d", "e"],
        "label_id": [0, 1, 2, 3, 4],
        "split": ["val"] * 5,
        "condition": ["clean"] * 5,
        "duration_s": [2.0] * 5,
        "environment": [""] * 5,
    })

    predictions = pd.DataFrame({
        "file_id": ["a", "b", "c", "d", "e"],
        "true_id": [0, 1, 2, 3, 4],
        "pred_id": [0, 1, 2, 3, 4],
        "split": ["val"] * 5,
    })

    classes = [
        "other", "door_knock", "doorbell",
        "alarm", "baby_cry"
    ]

    for i, name in enumerate(classes):
        predictions[f"p_{name}"] = [
            float(j == i) for j in range(5)
        ]

    return manifest, predictions


def run_score(tmp_path, manifest, predictions, extra=None):
    m = tmp_path / "manifest.csv"
    p = tmp_path / "predictions.csv"

    manifest.to_csv(m, index=False)
    predictions.to_csv(p, index=False)

    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "src/eval/score_robust.py"),
            "--manifest", str(m),
            "--pred", str(p),
        ] + (extra or []),
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_valid_predictions(tmp_path, sample_data):
    m, p = sample_data
    result = run_score(tmp_path, m, p)

    assert result.returncode == 0, result.stderr
    assert "Validation passed: 5" in result.stdout

    scores = pd.read_csv(tmp_path / "robust_val.csv")
    assert scores.loc[0, "n"] == 5
    assert scores.loc[0, "macro_f1"] == 1.0
    assert scores.loc[0, "event_recall"] == 1.0
    assert scores.loc[0, "fa_per_hour"] == 0.0


@pytest.mark.parametrize("case,expected", [
    ("duplicate_pred", "duplicate file_id"),
    ("duplicate_manifest", "duplicate file_id"),
    ("missing_pred", "missing predictions=1"),
    ("extra_pred", "extra predictions=1"),
    ("wrong_label", "true_id mismatch"),
    ("wrong_split", "split mismatch"),
    ("invalid_class", "invalid class IDs"),
    ("invalid_probability", "outside [0, 1]"),
    ("wrong_probability_sum", "do not sum to 1"),
    ("nan_probability", "non-finite probabilities"),
    ("missing_probability", "missing probability columns"),
    ("invalid_duration", "invalid audio duration"),
    ("invalid_threshold", "threshold must be"),
])
def test_invalid_inputs(
    tmp_path, sample_data, case, expected
):
    m, p = sample_data
    extra = []

    if case == "duplicate_pred":
        p = pd.concat([p, p.iloc[[0]]], ignore_index=True)

    elif case == "duplicate_manifest":
        m = pd.concat([m, m.iloc[[0]]], ignore_index=True)

    elif case == "missing_pred":
        p = p.iloc[:-1]

    elif case == "extra_pred":
        row = p.iloc[[0]].copy()
        row["file_id"] = "extra"
        p = pd.concat([p, row], ignore_index=True)

    elif case == "wrong_label":
        p.loc[0, "true_id"] = 1

    elif case == "wrong_split":
        p.loc[0, "split"] = "test"

    elif case == "invalid_class":
        p.loc[0, "pred_id"] = 99

    elif case == "invalid_probability":
        p.loc[0, "p_other"] = 1.5

    elif case == "wrong_probability_sum":
        p.loc[0, "p_other"] = 0.5

    elif case == "nan_probability":
        p.loc[0, "p_other"] = float("nan")

    elif case == "missing_probability":
        p = p.drop(columns=["p_other"])

    elif case == "invalid_duration":
        m.loc[0, "duration_s"] = 0.0

    elif case == "invalid_threshold":
        extra = ["--threshold", "1.5"]

    result = run_score(tmp_path, m, p, extra)

    assert result.returncode != 0
    assert expected in result.stderr, result.stderr
    assert not (tmp_path / "robust_val.csv").exists()
