"""Explicit random generator ownership for reproducible research."""

import random

from quantech.config import SEED


def python_rng(seed: int = SEED) -> random.Random:
    """Create an isolated generator without changing global random state."""
    return random.Random(seed)
