"""Purged expanding walk-forward splits measured on an explicit session calendar."""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray


@dataclass(frozen=True)
class PurgedWalkForward:
    n_splits: int = 6
    min_train_days: int = 504
    horizon: int = 20
    embargo: int = 20

    def __post_init__(self) -> None:
        if any(type(v) is not int or v < 1 for v in (
            self.n_splits, self.min_train_days, self.horizon, self.embargo,
        )):
            raise ValueError("Split settings must be positive integers.")
        if self.embargo < self.horizon:
            raise ValueError("Embargo must cover at least the label horizon.")

    def split(
        self, samples: pd.DataFrame, calendar: pd.DatetimeIndex,
    ) -> Iterator[tuple[NDArray[np.int64], NDArray[np.int64]]]:
        """Yield positional row indices, keeping all portfolios of a date together.

        Training d is allowed only when d+horizon < test_start-embargo in
        session positions. Explicit label_end, when supplied, can only tighten
        that rule. Training precedes testing, so no post-test embargo is needed.
        Test blocks contain equal counts of eligible dates, with durations saved
        separately when missing data creates unequal calendar spans.
        """
        if calendar.has_duplicates or not calendar.is_monotonic_increasing or calendar.empty:
            raise ValueError("Provide an ordered, unique session calendar.")
        dates = pd.DatetimeIndex(samples["date"])
        if dates.empty or dates.hasnans:
            raise ValueError("Sample dates must be present.")
        positions = calendar.get_indexer(dates)
        if (positions < 0).any():
            raise ValueError("Every sample date must belong to the session calendar.")
        label_end = positions + self.horizon
        if "label_end" in samples:
            explicit_end = calendar.get_indexer(pd.DatetimeIndex(samples["label_end"]))
            if (explicit_end < positions).any():
                raise ValueError("Label end must be a known session at or after the sample date.")
            label_end = np.maximum(label_end, explicit_end)
        if (label_end >= len(calendar)).any():
            raise ValueError("Sample labels must be fully realized in the supplied calendar.")
        unique_positions = np.unique(positions)
        first_test = unique_positions[0] + self.min_train_days + self.horizon + self.embargo
        eligible = unique_positions[unique_positions >= first_test]
        if len(eligible) < self.n_splits:
            raise ValueError("Insufficient eligible test dates for the requested folds.")
        for block in np.array_split(eligible, self.n_splits):
            train = np.flatnonzero(label_end < block[0] - self.embargo)
            test = np.flatnonzero(np.isin(positions, block))
            if not len(train):
                raise ValueError("Fold has no training samples after purging.")
            yield train, test


def naive_shuffled_kfold(samples: pd.DataFrame, n_splits: int = 6, seed: int = 42):
    """Deliberately leaky row split, reserved for comparison evidence."""
    from sklearn.model_selection import KFold

    return KFold(n_splits=n_splits, shuffle=True, random_state=seed).split(samples)


def development_holdout(
    samples: pd.DataFrame, calendar: pd.DatetimeIndex,
    fraction: float = 0.20, embargo: int = 20,
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Reserve the latest date fraction, purging training labels before its embargo."""
    if not 0 < fraction < 1 or type(embargo) is not int or embargo < 1:
        raise ValueError("Provide a holdout fraction in (0, 1) and positive embargo.")
    dates = pd.DatetimeIndex(samples["date"])
    unique_dates = dates.unique().sort_values()
    if len(unique_dates) < 2:
        raise ValueError("Holdout requires multiple sample dates.")
    start = unique_dates[int(len(unique_dates) * (1 - fraction))]
    start_position = calendar.get_indexer([start])[0]
    ends = calendar.get_indexer(pd.DatetimeIndex(samples["label_end"]))
    positions = calendar.get_indexer(dates)
    if (positions < 0).any() or (ends < positions).any():
        raise ValueError("Sample and realized label-end sessions must belong to the calendar.")
    train = np.flatnonzero(ends < start_position - embargo)
    test = np.flatnonzero(dates >= start)
    if not len(train) or not len(test):
        raise ValueError("Holdout leaves insufficient development or test observations.")
    return train, test
