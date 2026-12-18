#!/bin/bash
#SBATCH --job-name=C0_final_test
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1g.20gb:1
#SBATCH --time=00:20:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --output=slurm/%x-%j.out

set -euo pipefail

cd /data/teams/team13/homesound
source /data/teams/team13/venv/bin/activate

python -u -m src.eval.predict_cnn \
    --manifest manifest/robust_test.csv \
    --checkpoint runs/cnn/C0_weighted_seed42/best.pt \
    --out runs/cnn/C0_weighted_seed42/predictions_robust_test.csv \
    --split test \
    --batch-size 16 \
    --device cuda \
    --threads 4

echo "C0 FINAL TEST PREDICTIONS COMPLETED"
