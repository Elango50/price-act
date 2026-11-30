from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

import screener
from screener import (
    NSE_TZ,
    Setup,
    adx,
    atr,
    backtest_daily_frame,
    completed_daily_history,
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


def test_daily_backtest_enters_next_open_and_prefers_stop_if_both_levels_hit(monkeypatch):
    index = pd.date_range("2024-01-01", periods=225, freq="B", tz=NSE_TZ)
    frame = pd.DataFrame(
        {
            "open": [100.0] * len(index),
            "high": [101.0] * len(index),
            "low": [99.0] * len(index),
            "close": [100.0] * len(index),
            "volume": [1000] * len(index),
        },
        index=index,
    )
    entry_index = 220
    frame.iloc[entry_index, frame.columns.get_loc("high")] = 111.0
    frame.iloc[entry_index, frame.columns.get_loc("low")] = 94.0

    def fake_classify_setup(history: pd.DataFrame) -> Setup | None:
        if len(history) != 220:
            return None
        return Setup(
            symbol="TEST",
            setup="20-bar breakout",
            score=70,
            direction="Long",
            close=100.0,
            change_pct=1.0,
            volume_ratio=1.5,
            atr=5.0,
            entry_low=100.0,
            entry_high=101.0,
            stop=95.0,
            target1=105.0,
            target2=110.0,
            invalidation="test",
            exit_rule="test",
            trend="Strong uptrend",
            reason="test",
        )

    monkeypatch.setattr(screener, "classify_setup", fake_classify_setup)
    trades = backtest_daily_frame(
        frame,
        "TEST",
        period="6mo",
        minimum_score=55,
        market_now=datetime(2025, 2, 1, 16, 0, tzinfo=NSE_TZ),
    )

    assert len(trades) == 1
    trade = trades.iloc[0]
    assert trade["entry_date"] == index[entry_index]
    assert trade["entry_price"] == 100.0
    assert trade["target_2r"] == 110.0
    assert trade["exit_price"] == 95.0
    assert trade["exit_reason"] == "Stop"
    assert trade["result_r"] == -1.0


def test_completed_daily_history_excludes_current_incomplete_market_bar():
    market_now = datetime(2026, 11, 30, 12, 0, tzinfo=NSE_TZ)
    frame = pd.DataFrame(
        {
            "open": [100.0, 101.0],
            "high": [101.0, 102.0],
            "low": [99.0, 100.0],
            "close": [100.0, 101.0],
            "volume": [1000, 1000],
        },
        index=pd.DatetimeIndex(["2026-11-27", "2026-11-30"]),
    )

    completed = completed_daily_history(frame, market_now=market_now)

    assert len(completed) == 1
    assert completed.index[-1].date().isoformat() == "2026-11-27"


@pytest.mark.parametrize(("score", "expected_match"), [(54, False), (55, True)])
def test_scan_default_minimum_score_remains_55(monkeypatch, score, expected_match):
    frame = trend_frame()
    setup = Setup(
        symbol="TEST",
        setup="20-bar breakout",
        score=score,
        direction="Long",
        close=100.0,
        change_pct=1.0,
        volume_ratio=1.5,
        atr=5.0,
        entry_low=100.0,
        entry_high=101.0,
        stop=95.0,
        target1=105.0,
        target2=110.0,
        invalidation="test",
        exit_rule="test",
        trend="Strong uptrend",
        reason="test",
    )
    monkeypatch.setattr(screener, "fetch_history", lambda *args, **kwargs: frame.copy())
    monkeypatch.setattr(screener, "classify_setup", lambda _frame: setup)
    monkeypatch.setattr(screener, "search_symbol_news", lambda _symbol: ([], []))
    monkeypatch.setattr(
        screener,
        "sentiment_for_symbol",
        lambda _symbol, _items: {"news_sentiment": "No matching news"},
    )

    results, errors = screener.scan_symbols(["TEST"])

    assert results.empty is (not expected_match)
    assert errors == []


def test_scan_progress_callback_reports_price_and_headline_stages(monkeypatch):
    frame = trend_frame()
    progress: list[tuple[str, int, int, str]] = []
    monkeypatch.setattr(screener, "fetch_history", lambda *args, **kwargs: frame.copy())
    monkeypatch.setattr(screener, "search_symbol_news", lambda _symbol: ([], []))
    monkeypatch.setattr(
        screener,
        "sentiment_for_symbol",
        lambda _symbol, _items: {"news_sentiment": "No matching news"},
    )

    results, errors = screener.scan_symbols(
        ["TEST1", "TEST2"],
        progress_callback=lambda phase, current, total, detail: progress.append(
            (phase, current, total, detail)
        ),
    )

    assert len(results) == 2
    assert errors == []
    assert progress[0] == ("prices", 1, 2, "TEST1.NS")
    assert progress[1] == ("prices", 2, 2, "TEST2.NS")
    assert progress[2] == ("news", 0, 2, "Searching candidate headlines")
    assert {event[:3] for event in progress if event[0] == "news" and event[1]} == {
        ("news", 1, 2),
        ("news", 2, 2),
    }
    assert progress[-1] == ("complete", 1, 1, "Scan complete")
