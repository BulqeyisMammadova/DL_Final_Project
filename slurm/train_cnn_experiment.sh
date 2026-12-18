#!/bin/bash
#SBATCH --job-name=C0_EXP
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=04:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=slurm/%x-%j.out

set -euo pipefail

cd /data/teams/team13/homesound
source /data/teams/team13/venv/bin/activate

python -u -m src.models.train_cnn \
    --device cuda \
    --threads 4 \
    "$@"
