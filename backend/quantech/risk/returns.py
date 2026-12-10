"""Simple returns for weighted aggregation; missing prices remain missing."""

import pandas as pd


def simple_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change(fill_method=None)
