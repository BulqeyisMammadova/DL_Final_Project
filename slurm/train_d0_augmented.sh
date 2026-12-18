#!/bin/bash
#SBATCH --job-name=D0_aug_train
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=slurm/%x-%j.out

set -euo pipefail

cd /data/teams/team13/W2_D0_Augmentation

source /data/teams/team13/venv/bin/activate

python -u -m src.models.train_d0_augmented \
    --seeds 17 42 2026
