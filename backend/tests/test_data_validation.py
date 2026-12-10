import pandas as pd

from quantech.data.validation import nse_2026_sessions, validate_frame


def test_detects_injected_bad_rows():
    dates = pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-02"])
    frame = pd.DataFrame({
        "Open": [10, 10, 10], "High": [12, 8, 12], "Low": [9, 9, 9],
        "Close": [11, 11, 11], "Adj Close": [11, float("nan"), 11],
        "price": [11, 11, 11], "Volume": [0, -1, 1.5],
    }, index=dates)
    report = validate_frame(frame, pd.date_range("2026-01-01", periods=3))
    assert report["duplicate_dates"] == ["2026-01-02"]
    assert report["invalid_price_dates"] == ["2026-01-02"]
    assert report["invalid_volume_dates"] == ["2026-01-02", "2026-01-02"]
    assert report["zero_volume_dates"] == ["2026-01-01"]
    assert report["missing_expected_dates"] == ["2026-01-03"]
    assert report["structurally_valid"] is False


def test_calendar_includes_special_sessions_and_excludes_amendment():
    calendar = {
        "holidays": ["2026-01-15", "2026-01-26"],
        "special_sessions": ["2026-02-01", "2026-11-08"],
    }
    sessions = nse_2026_sessions("2026-02-02", calendar)
    assert pd.Timestamp("2026-02-01") in sessions
    assert pd.Timestamp("2026-11-08") not in sessions
    assert pd.Timestamp("2026-01-15") not in sessions
    assert pd.Timestamp("2026-01-26") not in sessions


def test_missing_schema_and_infinite_volume():
    assert validate_frame(pd.DataFrame(), pd.DatetimeIndex([]))["structurally_valid"] is False
    frame = pd.DataFrame(dict.fromkeys(
        ["Open", "High", "Low", "Close", "Adj Close", "price"], [10.0]),
        index=pd.to_datetime(["2026-01-01"]))
    frame["Volume"] = float("inf")
    assert validate_frame(frame, frame.index)["invalid_volume_dates"] == ["2026-01-01"]
