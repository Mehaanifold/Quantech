"""Load repository configuration without relying on the working directory."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANNUALIZATION = 252
SEED = 42
