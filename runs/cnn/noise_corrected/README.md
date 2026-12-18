# C0 CNN — Corrected Noise Robustness Evaluation

## Dataset

- Main dataset: 5653 clips (unchanged)
- Noise dataset: 561 clips
- Noise train: 370
- Noise validation: 34
- Noise test: 157
- Eligible final test noise: 127
- Robust validation: 2782 samples

The previous 2831-sample robustness evaluation is superseded
following noise split leakage correction and duplicate removal.

## Evaluation conditions

- Clean: 687
- SNR 20 dB: 687
- SNR 10 dB: 687
- SNR 0 dB: 687
- Noise only: 34

## Models

All three CNN variants were re-evaluated using their existing
checkpoints. No CNN retraining was performed.

| Weighting | Clean F1 | 20 dB | 10 dB | 0 dB |
|---|---:|---:|---:|---:|
| Weighted | 0.759 | 0.704 | 0.655 | 0.493 |
| Unweighted | 0.743 | 0.572 | 0.532 | 0.356 |
| Sqrt weighted | 0.745 | 0.632 | 0.562 | 0.337 |

Weighted CNN (seed 42, epoch 50) remains the primary C0 model
based on validation macro-F1.

## Evaluation integrity

- Exact prediction coverage
- Duplicate manifest and prediction ID rejection
- Class ID validation
- Probability validation
- Label and split consistency when metadata is available
- One-to-one manifest/prediction merge
- 14 evaluation regression tests passed
- 31 total tests passed

## Limitations

None of the evaluated thresholds simultaneously achieved
event recall >= 85% and false alerts <= 2/hour.

False alerts/hour is a clip-level proxy, not a measured
real-time notification rate.

Noise-only validation contains approximately 8 minutes
of background audio.

The final test split has not been evaluated in this experiment.

## Reproducibility

See evaluation_provenance.json for manifest, checkpoint,
prediction and evaluation script SHA256 hashes.

The legacy robustness result paths have also been updated.
Historical results remain available in Git history.
