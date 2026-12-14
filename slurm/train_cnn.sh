#!/bin/bash
#SBATCH --job-name=C0_CNN
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=04:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=slurm/%x-%j.out

set -e

cd /data/teams/team13/homesound
source /data/teams/team13/venv/bin/activate

python -u -m src.models.train_cnn \
    --epochs 50 \
    --batch-size 16 \
    --learning-rate 0.001 \
    --patience 7 \
    --weighted \
    --device cuda \
    --threads 4 \
    --seed 42 \
    --run-name C0_weighted_seed42
