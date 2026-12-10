import numpy as np
import pandas as pd
import pytest

from quantech.ml.dataset import build_dataset, generate_portfolios
from quantech.ml.features import FeatureEngine
from quantech.ml.thresholds import fit_thresholds, label_volatility


def engine_fixture():
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2015-01-01", periods=800)
    returns = pd.DataFrame(rng.normal(0, 0.01, (800, 4)), index=dates, columns=list("ABCD"))
    benchmark = pd.Series(rng.normal(0, 0.01, 800), index=dates)
    vix = pd.Series(rng.uniform(10, 40, 800), index=dates)
    return FeatureEngine(returns, benchmark, vix)


def test_portfolio_generation_caps_and_determinism():
    assets = list("ABCDEFGHIJK")
    result = generate_portfolios(assets, 300)
    assert result == generate_portfolios(assets, 300)
    for weights in result.values():
        assert sum(weights.values()) == pytest.approx(1)
        assert max(weights.values()) <= 0.4
        assert min(weights.values()) >= 0


def test_twenty_random_feature_lookahead_checks():
    engine = engine_fixture()
    weights = dict.fromkeys("ABCD", 0.25)
    complete = engine.compute_features(weights)
    for position in np.random.default_rng(41).choice(np.arange(260, 790), 20, replace=False):
        truncated = FeatureEngine(engine.returns.iloc[:position + 1],
                                  engine.benchmark.iloc[:position + 1], engine.vix.iloc[:position + 1])
        pd.testing.assert_series_equal(complete.iloc[position], truncated.compute_features(weights).iloc[-1])


def test_forward_label_and_missing_session_are_honest():
    engine = engine_fixture()
    weights = dict.fromkeys("ABCD", 0.25)
    data = build_dataset(engine, {"p": weights}, stride=5)
    row = data.iloc[0]
    position = engine.returns.index.get_loc(row.date)
    expected = engine.portfolio_returns(weights).iloc[position + 1:position + 21].std() * np.sqrt(252)
    assert row.fwd_vol == pytest.approx(expected)
    assert row.label_end == engine.returns.index[position + 20]
    assert "tier" not in data and "label" not in data
    broken = engine.returns.copy()
    broken.iloc[position + 10, 0] = np.nan
    missing = FeatureEngine(broken, engine.benchmark, engine.vix)
    assert row.date not in build_dataset(missing, {"p": weights}, stride=5).date.values


def test_zero_weight_missing_asset_does_not_contaminate_portfolio():
    engine = engine_fixture()
    engine.returns.iloc[-1, 0] = np.nan
    weights = {"A": 0, "B": 1, "C": 0, "D": 0}
    assert np.isfinite(engine.portfolio_returns(weights).iloc[-1])
    assert engine.compute_features(weights).correlation_60.iloc[-1] == 0


def test_training_thresholds_ignore_test_values():
    train = np.linspace(0.05, 0.35, 100)
    thresholds = fit_thresholds(train)
    assert thresholds.tolist() == pytest.approx([0.15, 0.25])
    assert label_volatility(np.array([0.1, 0.2, 100]), thresholds).tolist() == [0, 1, 2]
    assert np.array_equal(thresholds, fit_thresholds(train))
    with pytest.raises(ValueError):
        fit_thresholds(np.ones(20))
