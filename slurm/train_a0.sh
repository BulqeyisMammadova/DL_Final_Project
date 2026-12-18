#!/bin/bash
#SBATCH --job-name=W5_A0
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=slurm/%x-%j.out
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source /data/teams/team13/venv/bin/activate

echo "Job $SLURM_JOB_ID | $PWD"
if [[ ! -s checkpoints/yamnet.h5 ]]; then
    echo "checkpoints/yamnet.h5 tapılmadı və ya boşdur." >&2
    exit 1
fi
python -u -m src.models.train_a0 --require-gpu --seeds 42 17 2026 --resume