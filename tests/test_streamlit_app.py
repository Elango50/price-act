from __future__ import annotations

from pathlib import Path

import pandas as pd

import screener
from streamlit.testing.v1 import AppTest


def test_stopping_background_monitor_removes_its_timer_fragment(monkeypatch):
    scan_calls = 0

    def fake_scan(*args, **kwargs):
        nonlocal scan_calls
        scan_calls += 1
        progress_callback = kwargs.get("progress_callback")
        if progress_callback:
            progress_callback("prices", 1, 1, "TEST.NS")
            progress_callback("complete", 1, 1, "Scan complete")
        return pd.DataFrame(), []

    monkeypatch.setattr(screener, "scan_symbols", fake_scan)

    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py",
        default_timeout=30,
    )
    app.session_state["background_monitor_active"] = True
    app.session_state["background_monitor_previous_signals"] = set()
    app.run()

    stop_button = next(
        button for button in app.button if button.label == "Stop background monitor"
    )
    stop_button.click().run()

    assert not app.exception
    assert app.session_state["background_monitor_active"] is False
    assert any(button.label == "Start background monitor" for button in app.button)
    assert not any(button.label == "Stop background monitor" for button in app.button)
    assert scan_calls == 1


def test_manual_scan_records_completion_time_without_results(monkeypatch):
    monkeypatch.setattr(
        screener,
        "scan_symbols",
        lambda *args, **kwargs: (pd.DataFrame(), []),
    )
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py",
        default_timeout=30,
    ).run()

    scan_button = next(button for button in app.button if button.label == "Run screener")
    scan_button.click().run()

    assert not app.exception
    assert app.session_state["scan_last_updated"] is not None


def test_monitor_flags_failed_breakout_when_watch_becomes_triggered(monkeypatch):
    setup = screener.Setup(
        symbol="TEST.NS",
        setup="Failed breakout reversal",
        score=80,
        direction="Short",
        close=99.0,
        change_pct=-1.0,
        volume_ratio=1.5,
        atr=2.0,
        entry_low=98.0,
        entry_high=98.0,
        stop=103.0,
        target1=93.0,
        target2=88.0,
        invalidation="test",
        exit_rule="test",
        trend="Range",
        reason="test",
        trade_status="Triggered",
        entry_trigger=98.0,
        trade_flag="SELL",
    )

    def fake_scan(*args, **kwargs):
        progress_callback = kwargs.get("progress_callback")
        if progress_callback:
            progress_callback("prices", 1, 1, "TEST.NS")
            progress_callback("complete", 1, 1, "Scan complete")
        return pd.DataFrame([setup.__dict__]), []

    history = pd.DataFrame(
        {
            "open": [100.0],
            "high": [102.0],
            "low": [98.0],
            "close": [99.0],
            "volume": [1000],
        },
        index=pd.date_range("2026-01-01", periods=1, tz=screener.NSE_TZ),
    )
    monkeypatch.setattr(screener, "scan_symbols", fake_scan)
    monkeypatch.setattr(
        screener,
        "fetch_history",
        lambda *args, **kwargs: history.copy(),
    )
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py",
        default_timeout=30,
    )
    app.session_state["background_monitor_active"] = True
    app.session_state["background_monitor_previous_signals"] = {
        ("TEST.NS", "Failed breakout reversal", "Neutral", "WATCH")
    }
    app.run()

    assert not app.exception
    new_signals = app.session_state["background_monitor_new_signals"]
    assert len(new_signals) == 1
    assert new_signals.iloc[0]["trade_flag"] == "SELL"


def test_watch_without_trade_levels_renders_and_does_not_alert(monkeypatch):
    setup = screener.Setup(
        symbol="TEST.NS",
        setup="Watch / no clear setup",
        score=60,
        direction="Neutral",
        close=100.0,
        change_pct=0.1,
        volume_ratio=1.0,
        atr=2.0,
        entry_low=None,
        entry_high=None,
        stop=None,
        target1=None,
        target2=None,
        invalidation="Wait for a confirmed directional setup",
        exit_rule="No trade plan until price confirms a setup",
        trend="Range",
        reason="No directional confirmation",
        trade_flag="WATCH",
    )
    history = pd.DataFrame(
        {
            "open": [100.0],
            "high": [102.0],
            "low": [98.0],
            "close": [100.0],
            "volume": [1000],
        },
        index=pd.date_range("2026-01-01", periods=1, tz=screener.NSE_TZ),
    )
    monkeypatch.setattr(
        screener,
        "scan_symbols",
        lambda *args, **kwargs: (pd.DataFrame([setup.__dict__]), []),
    )
    monkeypatch.setattr(
        screener,
        "fetch_history",
        lambda *args, **kwargs: history.copy(),
    )
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py",
        default_timeout=30,
    )
    app.session_state["background_monitor_active"] = True
    app.session_state["background_monitor_previous_signals"] = set()
    app.run()

    assert not app.exception
    assert app.session_state["background_monitor_new_signals"].empty
