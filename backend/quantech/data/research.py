"""One reviewed session panel for offline descriptive and experimental research."""

import json

import pandas as pd
import yaml

from quantech.config import ROOT
from quantech.data.quality import load_research_prices
from quantech.data.validation import nse_2026_sessions


def load_research_panel(tickers: list[str]) -> pd.DataFrame:
    prices = pd.concat([load_research_prices(ticker) for ticker in tickers], axis=1, sort=True)
    calendar = yaml.safe_load((ROOT / "config/calendar_2026.yaml").read_text())
    expected = nse_2026_sessions(str(prices.index[-1].date()), calendar)
    reference = json.loads((ROOT / "data/reference_manifest.json").read_text())
    confirmed = pd.to_datetime([r["date"] for r in reference["sources"] if r["status"] == "ok"])
    sessions = prices.index.union(expected).union(confirmed)
    sessions = sessions[(sessions.year != 2026) | sessions.isin(expected)]
    return prices.reindex(sessions)
