"""Observed session calendar until official NSE holiday validation is added."""

from collections.abc import Sequence
from datetime import date


def sessions_through(sessions: Sequence[date], as_of: date) -> tuple[date, ...]:
    """Return ordered distinct observed sessions available at the cutoff."""
    return tuple(sorted({session for session in sessions if session <= as_of}))
