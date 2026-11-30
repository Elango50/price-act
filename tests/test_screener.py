from __future__ import annotations

import pandas as pd

from screener import (
    NSE_TZ,
    adx,
    atr,
    classify_setup,
    normalize_ohlcv,
    to_nse_symbol,
    true_range,
)


def trend_frame(length: int = 250) -> pd.DataFrame:
    close = [100 + index * 0.25 for index in range(length)]
    close[-1] = max(close[-1], float(close[-2] + 3.0))
    frame = pd.DataFrame({
        "open": [value - 0.2 for value in close],
        "high": [value + 0.8 for value in close],
        "low": [value - 0.8 for value in close],
        "close": close,
        "volume": [100000] * length,
    })
    frame.loc[frame.index[-1], "high"] = close[-1] + 3
    frame.loc[frame.index[-1], "volume"] = 180000
    frame.attrs["symbol"] = "TEST"
    return frame


def test_nse_symbol_normalization():
    assert to_nse_symbol("reliance") == "RELIANCE.NS"
    assert to_nse_symbol("hdfcbank.ns") == "HDFCBANK.NS"


def test_indicator_series_have_expected_lengths():
    frame = trend_frame()
    assert len(true_range(frame)) == len(frame)
    assert len(atr(frame)) == len(frame)
    assert len(adx(frame)) == len(frame)


def test_breakout_classification():
    frame = trend_frame()
    result = classify_setup(frame)
    assert result is not None
    assert result.score >= 55
    assert result.setup == "20-bar breakout"
    assert result.direction == "Long"
    assert result.entry_low <= result.entry_high
    assert result.stop < result.close < result.target1 < result.target2


def test_normalizer_ignores_missing_ohlcv():
    assert normalize_ohlcv(pd.DataFrame({"close": [100]})).empty


def test_normalized_market_index_uses_nse_timezone():
    frame = pd.DataFrame(
        {
            "open": [100],
            "high": [101],
            "low": [99],
            "close": [100],
            "volume": [1000],
        },
        index=pd.DatetimeIndex(["2026-11-30 09:15:00"]),
    )
    normalized = normalize_ohlcv(frame)
    assert normalized.index.tz == NSE_TZ
