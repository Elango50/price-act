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


def failed_breakout_frame(
    *,
    bars_since_signal: int = 0,
    follow_through: bool = False,
) -> tuple[pd.DataFrame, float]:
    frame = trend_frame()
    signal_position = len(frame) - 1 - bars_since_signal
    prior_high = float(frame["high"].iloc[signal_position - 20:signal_position].max())
    signal_values = {
        "open": prior_high + 1,
        "high": prior_high + 3,
        "low": prior_high - 2,
        "close": prior_high - 1,
        "volume": 100000,
    }
    frame.iloc[signal_position] = pd.Series(signal_values)
    trigger = float(frame["low"].iloc[signal_position])

    if bars_since_signal:
        current_position = len(frame) - 1
        current_values = {
            "open": trigger + 1,
            "high": trigger + 1.5,
            "low": trigger - 0.5 if follow_through else trigger + 0.5,
            "close": trigger - 0.25 if follow_through else trigger + 0.75,
            "volume": 100000,
        }
        frame.iloc[current_position] = pd.Series(current_values)
    frame.attrs["symbol"] = "TEST"
    return frame, trigger


def failed_breakdown_frame(
    *,
    follow_through: bool = False,
) -> tuple[pd.DataFrame, float]:
    frame = trend_frame()
    signal_position = len(frame) - 1
    prior_low = float(frame["low"].iloc[signal_position - 20:signal_position].min())
    signal_values = {
        "open": prior_low - 1,
        "high": prior_low + 2,
        "low": prior_low - 3,
        "close": prior_low + 1,
        "volume": 100000,
    }
    frame.iloc[signal_position] = pd.Series(signal_values)
    trigger = float(frame["high"].iloc[signal_position])

    if follow_through:
        signal_position -= 1
        prior_low = float(frame["low"].iloc[signal_position - 20:signal_position].min())
        signal_values = {
            "open": prior_low - 1,
            "high": prior_low + 2,
            "low": prior_low - 3,
            "close": prior_low + 1,
            "volume": 100000,
        }
        frame.iloc[signal_position] = pd.Series(signal_values)
        trigger = float(frame["high"].iloc[signal_position])
        current_values = {
            "open": trigger + 0.4,
            "high": trigger + 0.5,
            "low": trigger - 1,
            "close": trigger + 0.25,
            "volume": 100000,
        }
        frame.iloc[-1] = pd.Series(current_values)

    frame.attrs["symbol"] = "TEST"
    return frame, trigger


def test_nse_symbol_normalization():
    assert to_nse_symbol("reliance") == "RELIANCE.NS"
    assert to_nse_symbol("hdfcbank.ns") == "HDFCBANK.NS"


def test_nifty100_universe_has_100_unique_symbols():
    assert len(screener.NIFTY50) == 50
    assert len(screener.NIFTY100) == 100
    assert len(set(screener.NIFTY100)) == 100
    assert set(screener.NIFTY50).issubset(screener.NIFTY100)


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
    assert result.trade_flag == "BUY"
    assert result.entry_low <= result.entry_high
    risk = result.entry_trigger - result.stop
    assert result.stop < result.entry_trigger == result.close
    assert result.target1 == pytest.approx(result.entry_trigger + risk)
    assert result.target2 == pytest.approx(result.entry_trigger + 2 * risk)


def test_downtrend_pullback_flags_sell_with_symmetric_risk_levels():
    close = [200 - index * 0.2 for index in range(250)]
    close[-1] = close[-2] - 1.0
    open_prices = [value + 0.1 for value in close]
    frame = pd.DataFrame({
        "open": open_prices,
        "high": [value + 0.8 for value in open_prices],
        "low": [value - 0.9 for value in open_prices],
        "close": close,
        "volume": [100000] * len(close),
    })
    frame.loc[frame.index[-5], "low"] = close[-1] - 0.2
    frame.attrs["symbol"] = "TEST"

    result = classify_setup(frame)

    assert result is not None
    assert result.setup == "Trend pullback"
    assert result.direction == "Short"
    assert result.trade_flag == "SELL"
    assert result.entry_low <= result.entry_high
    assert result.stop > result.close
    risk = result.stop - result.close
    assert result.target1 == pytest.approx(result.close - risk)
    assert result.target2 == pytest.approx(result.close - 2 * risk)


def test_failed_breakout_stays_on_watch_until_signal_low_breaks():
    watch_frame, trigger = failed_breakout_frame()
    watch = classify_setup(watch_frame)

    assert watch is not None
    assert watch.setup == "Failed breakout reversal"
    assert watch.direction == "Neutral"
    assert watch.trade_flag == "WATCH"
    assert watch.trade_status == "Watch"
    assert watch.entry_trigger == trigger

    triggered_frame, trigger = failed_breakout_frame(
        bars_since_signal=1,
        follow_through=True,
    )
    triggered = classify_setup(triggered_frame)

    assert triggered is not None
    assert triggered.setup == "Failed breakout reversal"
    assert triggered.direction == "Short"
    assert triggered.trade_flag == "SELL"
    assert triggered.trade_status == "Triggered"
    assert triggered.entry_trigger == trigger
    assert triggered.entry_low == triggered.entry_high == trigger
    assert triggered.stop > triggered.entry_trigger
    assert triggered.target1 == pytest.approx(
        triggered.entry_trigger - (triggered.stop - triggered.entry_trigger)
    )
    assert triggered.target2 == pytest.approx(
        triggered.entry_trigger - 2 * (triggered.stop - triggered.entry_trigger)
    )


def test_failed_breakout_does_not_trigger_without_follow_through():
    frame, _ = failed_breakout_frame(
        bars_since_signal=1,
        follow_through=False,
    )

    result = classify_setup(frame)

    assert result is not None
    assert result.setup == "Failed breakout reversal"
    assert result.direction == "Neutral"
    assert result.trade_flag == "WATCH"
    assert result.trade_status == "Watch"


def test_failed_breakdown_requires_follow_through_and_flags_buy():
    watch_frame, trigger = failed_breakdown_frame()
    watch = classify_setup(watch_frame)
    assert watch is not None
    assert watch.setup == "Failed breakdown reversal"
    assert watch.trade_flag == "WATCH"
    assert watch.entry_trigger == trigger

    confirmed_frame, trigger = failed_breakdown_frame(follow_through=True)
    confirmed = classify_setup(confirmed_frame)
    assert confirmed is not None
    assert confirmed.setup == "Failed breakdown reversal"
    assert confirmed.direction == "Long"
    assert confirmed.trade_flag == "BUY"
    assert confirmed.entry_trigger == trigger
    assert confirmed.stop < confirmed.entry_trigger
    assert confirmed.target1 == pytest.approx(
        confirmed.entry_trigger + (confirmed.entry_trigger - confirmed.stop)
    )
    assert confirmed.target2 == pytest.approx(
        confirmed.entry_trigger + 2 * (confirmed.entry_trigger - confirmed.stop)
    )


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
            trade_flag="BUY",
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


@pytest.mark.parametrize(
    ("trade_status", "expected_trades"),
    [("Watch", 0), ("Triggered", 1)],
)
def test_daily_backtest_only_takes_confirmed_failed_breakouts(
    monkeypatch,
    trade_status,
    expected_trades,
):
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

    def fake_classify_setup(history: pd.DataFrame) -> Setup | None:
        if len(history) != 220:
            return None
        return Setup(
            symbol="TEST",
            setup="Failed breakout reversal",
            score=80,
            direction="Short",
            close=100.0,
            change_pct=-1.0,
            volume_ratio=1.5,
            atr=5.0,
            entry_low=99.0,
            entry_high=99.0,
            stop=105.0,
            target1=95.0,
            target2=90.0,
            invalidation="test",
            exit_rule="test",
            trend="Range",
            reason="test",
            trade_status=trade_status,
            entry_trigger=99.0,
            trade_flag="SELL" if trade_status == "Triggered" else "WATCH",
        )

    monkeypatch.setattr(screener, "classify_setup", fake_classify_setup)
    trades = backtest_daily_frame(
        frame,
        "TEST",
        period="6mo",
        minimum_score=55,
        market_now=datetime(2025, 2, 1, 16, 0, tzinfo=NSE_TZ),
    )

    assert len(trades) == expected_trades
    if expected_trades:
        trade = trades.iloc[0]
        assert trade["trade_flag"] == "SELL"
        assert trade["direction"] == "Short"
        assert trade["entry_date"] == index[220]
        assert trade["entry_price"] == 100.0
        assert trade["target_2r"] == 90.0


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
