#!/bin/bash
#SBATCH --job-name=W3_D1
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=W3_D1-%j.out
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
exec /data/teams/team13/venv/bin/python -B -u train_d1.py --worker
