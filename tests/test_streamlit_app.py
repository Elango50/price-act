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
