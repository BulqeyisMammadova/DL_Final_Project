# D0 Noise Augmentation — W2

## Experimental protocol

- Model: frozen YAMNet encoder + MeanMLP (D0).
- Training samples: 3842.
- Clean training samples: 1921.
- Noise-augmented training samples: 1921.
- Augmentation ratio: 50%.
- SNR levels: 0, 10 and 20 dB.
- Augmentation seed: 42.
- Training seeds: 17, 42 and 2026.
- Noise mixing performed before YAMNet feature extraction.
- Only training-split noise was used for augmentation.
- Validation data remained unchanged.
- Robustness validation: 2782 samples.

## Results

| Seed | Clean F1 | 20 dB | 10 dB | 0 dB |
|------|----------|-------|-------|------|
| 17   | 0.751    | 0.738 | 0.715 | 0.577 |
| 42   | 0.758    | 0.715 | 0.688 | 0.612 |
| 2026 | 0.739    | 0.715 | 0.676 | 0.602 |
| Mean | 0.749    | 0.723 | 0.693 | 0.597 |

Original D0 mean clean validation Macro-F1: 0.80749.
Augmented D0 mean clean validation Macro-F1: 0.74929.

## Conclusion

Noise augmentation reduced clean validation Macro-F1
by approximately 5.82 percentage points.

The original D0 remains the selected model.
The augmented variant is retained as an ablation study.

No held-out test data was used for augmentation training
or model selection.

## Verification

- Noise augmentation unit tests: 10/10 passed.
- Audio augmentation audit: 1921/1921 passed.
- Best checkpoints and evaluation results are retained.
- Large embedding caches are excluded from Git.
