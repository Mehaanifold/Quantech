import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from quantech.validation.splitters import PurgedWalkForward, development_holdout


def samples(calendar, stride=1, portfolios=4, horizon=20):
    dates = calendar[:-horizon:stride]
    return pd.DataFrame({
        "date": np.repeat(dates, portfolios),
        "label_end": np.repeat(calendar[horizon::stride][:len(dates)], portfolios),
    })


def test_date_groups_purge_embargo_and_expanding_train():
    calendar = pd.bdate_range("2010-01-01", periods=1200)
    data = samples(calendar, stride=5)
    folds = list(PurgedWalkForward().split(data, calendar))
    assert len(folds) == 6
    prior_train = set()
    last_test = -1
    for train, test in folds:
        train_positions = calendar.get_indexer(pd.DatetimeIndex(data.iloc[train].date))
        test_positions = calendar.get_indexer(pd.DatetimeIndex(data.iloc[test].date))
        assert train_positions.max() + 20 < test_positions.min() - 20
        assert set(train).issuperset(prior_train)
        assert test_positions.min() > last_test
        for date in data.iloc[test].date.unique():
            assert set(np.flatnonzero(data.date == date)).issubset(test)
        assert not set(data.iloc[train].date).intersection(data.iloc[test].date)
        prior_train, last_test = set(train), test_positions.max()


@settings(max_examples=20, deadline=None)
@given(stride=st.integers(1, 7), portfolios=st.integers(1, 6), embargo=st.integers(20, 45))
def test_splitter_properties(stride, portfolios, embargo):
    calendar = pd.bdate_range("2010-01-01", periods=1200)
    data = samples(calendar, stride=stride, portfolios=portfolios)
    for train, test in PurgedWalkForward(embargo=embargo).split(data, calendar):
        positions = calendar.get_indexer(pd.DatetimeIndex(data.date))
        assert positions[train].max() + 20 < positions[test].min() - embargo
        assert len(train) and len(test)


def test_explicit_longer_label_end_tightens_purge():
    calendar = pd.bdate_range("2020-01-01", periods=200)
    data = samples(calendar)
    data.loc[0, "label_end"] = calendar[150]
    train, _ = next(PurgedWalkForward(2, 40).split(data, calendar))
    assert 0 not in train


def test_splitter_rejects_unrealized_and_invalid_calendars():
    calendar = pd.bdate_range("2020-01-01", periods=100)
    with pytest.raises(ValueError, match="fully realized"):
        list(PurgedWalkForward(2, 10).split(pd.DataFrame({"date": calendar[-5:]}), calendar))
    with pytest.raises(ValueError):
        list(PurgedWalkForward().split(samples(calendar), calendar[::-1]))
    with pytest.raises(ValueError):
        PurgedWalkForward(embargo=19)


def test_final_holdout_purges_label_end_and_keeps_dates_together():
    calendar = pd.bdate_range("2010-01-01", periods=1200)
    data = samples(calendar, stride=5)
    train, test = development_holdout(data, calendar)
    start = calendar.get_indexer([data.iloc[test].date.min()])[0]
    ends = calendar.get_indexer(pd.DatetimeIndex(data.iloc[train].label_end))
    assert ends.max() < start - 20
    assert not set(data.iloc[train].date).intersection(data.iloc[test].date)
