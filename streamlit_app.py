from __future__ import annotations

import math
import struct
import wave
from io import BytesIO
from typing import Callable

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from screener import (
    NIFTY50,
    NIFTY_BANK,
    backtest_daily_symbols,
    fetch_history,
    now_nse,
    scan_symbols,
    to_nse_symbol,
)


st.set_page_config(
    page_title="NSE Price-Action Screener",
    page_icon=":material/candlestick_chart:",
    layout="wide",
)

nse_now = now_nse()
market_open = (
    nse_now.weekday() < 5
    and nse_now.hour * 60 + nse_now.minute >= 9 * 60 + 15
    and nse_now.hour * 60 + nse_now.minute <= 15 * 60 + 30
)
market_status = "Market session" if market_open else "Market closed"
market_badge_color = "green" if market_open else "gray"

st.html("""
<style>
.st-key-screener-hero {
    background: linear-gradient(120deg, #12141b 0%, #191c29 58%, #24263b 100%);
    border: 1px solid #35394e;
    border-radius: 18px;
    padding: 1.45rem 1.65rem 1.2rem;
    margin: 0.2rem 0 1.2rem;
    box-shadow: 0 16px 38px rgba(0, 0, 0, 0.24);
}
.st-key-screener-hero h1 {
    color: #f4f5fb;
    letter-spacing: -0.035em;
    margin-bottom: 0.35rem;
}
.st-key-screener-hero p {
    color: #c5c9d8;
    max-width: 850px;
}
.st-key-screener-hero [data-testid="stCaptionContainer"] {
    color: #b6bfdc;
}
.st-key-backtest-metrics [data-testid="stMetric"] {
    background: linear-gradient(145deg, #191b24, #202332);
    border: 1px solid #303447;
    border-radius: 14px;
    padding: 0.8rem 1rem;
}
.st-key-backtest-metrics [data-testid="stMetricLabel"] {
    color: #adb2c2;
}
.st-key-backtest-metrics [data-testid="stMetricValue"] {
    color: #a9beff;
}
[class*="st-key-candidate-card-"] {
    background: linear-gradient(155deg, #191b24 0%, #111218 100%);
    border: 1px solid #303447;
    border-top: 3px solid #9bb8ff;
    border-radius: 16px;
    padding: 0.9rem 1rem 0.7rem;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.2);
    transition: border-color 160ms ease, box-shadow 160ms ease, transform 160ms ease;
}
[class*="st-key-candidate-card-"]:hover {
    border-color: #a7a0ff;
    box-shadow: 0 14px 32px rgba(137, 151, 255, 0.14);
    transform: translateY(-2px);
}
[class*="st-key-candidate-card-"] [data-testid="stMetric"] {
    background: rgba(35, 38, 53, 0.76);
    border: 1px solid #303447;
    border-radius: 12px;
    padding: 0.55rem 0.7rem;
}
.st-key-run-screener button {
    background: linear-gradient(120deg, #536fd5, #7357c7);
    border: 1px solid #9aabff;
    color: #ffffff;
    font-weight: 600;
    box-shadow: 0 6px 18px rgba(94, 111, 218, 0.24);
    transition: background 160ms ease, box-shadow 160ms ease, transform 160ms ease;
}
.st-key-run-screener button:hover {
    background: linear-gradient(120deg, #6684f0, #896cdd);
    border-color: #c1caff;
    box-shadow: 0 8px 22px rgba(111, 128, 232, 0.34);
    transform: translateY(-1px);
}
.st-key-run-screener button:focus-visible {
    outline: 2px solid #c1caff;
    outline-offset: 2px;
}
.st-key-start-background-monitor button,
.st-key-run-daily-backtest button {
    background: linear-gradient(180deg, #1d202d, #171923);
    border: 1px solid #3a4058;
    color: #d7ddf0;
    transition: background 160ms ease, border-color 160ms ease, color 160ms ease;
}
.st-key-start-background-monitor button:hover,
.st-key-run-daily-backtest button:hover {
    background: linear-gradient(180deg, #272c3e, #1d2030);
    border-color: #8998d6;
    color: #ffffff;
}
.st-key-stop-background-monitor button {
    background: linear-gradient(180deg, #35202e, #241821);
    border: 1px solid #70445d;
    color: #ffd5e1;
}
.st-key-stop-background-monitor button:hover {
    background: linear-gradient(180deg, #48283a, #30202a);
    border-color: #bd6d91;
    color: #ffffff;
}
</style>
""")

with st.container(key="screener-hero"):
    st.title("Price action, with a plan", icon=":material/candlestick_chart:")
    st.markdown(
        "NSE momentum research across breakouts, pullbacks, and failed-breakout reversals."
    )
    with st.container(horizontal=True, vertical_alignment="center"):
        st.badge(
            market_status,
            icon=":material/circle:",
            color=market_badge_color,
        )
        st.caption(
            f"NSE market time · {nse_now.strftime('%d %b %Y, %H:%M:%S')} IST"
        )
        st.caption("Yahoo Finance · fresh request per scan · provider delays possible")


def signal_identity_set(results: pd.DataFrame) -> set[tuple[str, str, str]]:
    required = {"symbol", "setup", "direction"}
    if results.empty or not required.issubset(results.columns):
        return set()
    return {
        (str(row.symbol), str(row.setup), str(row.direction))
        for row in results[["symbol", "setup", "direction"]].itertuples(index=False)
    }


def notification_tone() -> bytes:
    sample_rate = 22050
    duration_seconds = 0.24
    frequency = 660
    amplitude = 0.08 * 32767
    sample_count = int(sample_rate * duration_seconds)
    samples = (
        struct.pack(
            "<h",
            int(
                amplitude
                * min(1.0, sample / 220, (sample_count - sample) / 660)
                * math.sin(2 * math.pi * frequency * sample / sample_rate)
            ),
        )
        for sample in range(sample_count)
    )
    with BytesIO() as output:
        with wave.open(output, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(sample_rate)
            audio.writeframes(b"".join(samples))
        return output.getvalue()


if "background_monitor_active" not in st.session_state:
    st.session_state.background_monitor_active = False
if "background_monitor_previous_signals" not in st.session_state:
    st.session_state.background_monitor_previous_signals = None
if "background_monitor_last_scan" not in st.session_state:
    st.session_state.background_monitor_last_scan = None
if "background_monitor_new_signals" not in st.session_state:
    st.session_state.background_monitor_new_signals = pd.DataFrame()
if "background_monitor_sound_pending" not in st.session_state:
    st.session_state.background_monitor_sound_pending = False


def stop_background_monitor() -> None:
    st.session_state.background_monitor_active = False


with st.sidebar:
    st.header("Workspace")
    st.caption("Configure the universe and research window.")
    universe = st.segmented_control(
        "Universe",
        ["Nifty 50", "Bank Nifty", "Custom"],
        default="Nifty 50",
    )
    if universe == "Custom":
        custom_text = st.text_area(
            "Symbols",
            value="RELIANCE, HDFCBANK, TCS",
            help="Comma-separated NSE symbols.",
        )
        symbols = [item.strip() for item in custom_text.split(",") if item.strip()]
    elif universe == "Bank Nifty":
        symbols = NIFTY_BANK
    else:
        symbols = NIFTY50

    interval = st.segmented_control(
        "Timeframe",
        ["1d", "1h", "30m"],
        default="1d",
    )
    period = st.selectbox(
        "History",
        ["6mo", "1y", "2y"],
        index=1,
    )
    minimum_score = st.slider("Screener minimum score", 0, 100, 55, 5)
    backtest_minimum_score = st.slider(
        "Backtest minimum score",
        0,
        100,
        80,
        5,
    )
    if st.session_state.background_monitor_active:
        st.button(
            "Stop background monitor",
            icon=":material/stop_circle:",
            width="stretch",
            on_click=stop_background_monitor,
            key="stop-background-monitor",
        )
        st.caption("Monitoring every minute while this app session stays open.")
    elif st.button(
        "Start background monitor",
        icon=":material/notifications_active:",
        width="stretch",
        help="Scan every minute and alert when new setups appear.",
        key="start-background-monitor",
    ):
        st.session_state.background_monitor_active = True
        st.session_state.background_monitor_previous_signals = signal_identity_set(
            st.session_state.get("scan_results", pd.DataFrame())
        )
        st.session_state.background_monitor_new_signals = pd.DataFrame()
        st.session_state.background_monitor_sound_pending = False

    scan = st.button(
        "Run screener",
        type="primary",
        icon=":material/search:",
        width="stretch",
        key="run-screener",
    )
    run_daily_backtest = st.button(
        "Run daily backtest",
        icon=":material/history:",
        width="stretch",
        help="Backtest daily setups over the selected history window.",
        key="run-daily-backtest",
    )

def run_scan(
    symbols: tuple[str, ...],
    interval: str,
    period: str,
    minimum_score: int,
    progress_callback: Callable[[str, int, int, str], None] | None = None,
):
    return scan_symbols(
        symbols,
        interval=interval,
        period=period,
        minimum_score=minimum_score,
        progress_callback=progress_callback,
    )


def run_daily_backtest_scan(
    symbols: tuple[str, ...],
    period: str,
    minimum_score: int,
):
    return backtest_daily_symbols(
        symbols,
        period=period,
        minimum_score=minimum_score,
    )


@st.fragment(run_every="1m")
def background_monitor_panel() -> None:
    if not st.session_state.background_monitor_active:
        return

    st.header("Background monitor", icon=":material/radar:")
    st.caption(
        "Checks every minute while this browser session remains connected. "
        "It stops when the session closes or the app host sleeps."
    )
    previous_scan = st.session_state.background_monitor_last_scan
    if previous_scan is not None:
        st.caption(
            f"Last completed check: {previous_scan.strftime('%d %b %Y, %H:%M:%S')} IST"
        )
    scan_progress = st.progress(0, text="Preparing fresh market-data scan")
    scan_detail = st.empty()

    def update_progress(
        phase: str,
        completed: int,
        total: int,
        detail: str,
    ) -> None:
        fraction = completed / max(total, 1)
        if phase == "prices":
            fraction *= 0.8
            message = f"Fetching daily/intraday bars · {completed}/{total}"
        elif phase == "news":
            fraction = 0.8 + 0.2 * fraction
            message = f"Checking candidate headlines · {completed}/{total}"
        else:
            fraction = 1.0
            message = "Scan complete"
        scan_progress.progress(fraction, text=message)
        scan_detail.caption(detail)

    monitor_results, monitor_errors = run_scan(
        tuple(symbols),
        interval,
        period,
        minimum_score,
        progress_callback=update_progress,
    )

    current_signals = signal_identity_set(monitor_results)
    previous_signals = st.session_state.background_monitor_previous_signals
    new_signals = (
        current_signals
        if previous_signals is None
        else current_signals - previous_signals
    )
    st.session_state.background_monitor_previous_signals = current_signals
    st.session_state.background_monitor_last_scan = now_nse()
    st.session_state.scan_last_updated = st.session_state.background_monitor_last_scan
    scan_progress.progress(1.0, text="Scan complete")
    scan_detail.caption(
        f"Last completed check: "
        f"{st.session_state.background_monitor_last_scan.strftime('%d %b %Y, %H:%M:%S')} IST"
    )
    st.session_state.background_monitor_new_signals = (
        monitor_results[
            monitor_results.apply(
                lambda row: (
                    str(row["symbol"]),
                    str(row["setup"]),
                    str(row["direction"]),
                ) in new_signals,
                axis=1,
            )
        ].copy()
        if new_signals and not monitor_results.empty
        else pd.DataFrame()
    )
    st.session_state.scan_results = monitor_results
    st.session_state.scan_errors = monitor_errors

    latest = st.session_state.background_monitor_new_signals
    if not latest.empty:
        st.session_state.background_monitor_sound_pending = True
        st.success(
            f"{len(latest)} new setup{'s' if len(latest) != 1 else ''} detected.",
            icon=":material/notifications_active:",
        )
        st.dataframe(
            latest[["symbol", "setup", "direction", "score", "close"]],
            hide_index=True,
            alt="New price-action setups found by the background monitor",
            column_config={
                "score": st.column_config.ProgressColumn(
                    "Score",
                    min_value=0,
                    max_value=100,
                ),
                "close": st.column_config.NumberColumn("Close", format="₹%.2f"),
            },
        )
        if st.session_state.background_monitor_sound_pending:
            st.audio(notification_tone(), format="audio/wav", autoplay=True)
            st.caption(
                "If your browser blocks autoplay, use the audio control above. "
                "New setups are also listed here."
            )
            st.session_state.background_monitor_sound_pending = False
    elif not monitor_results.empty:
        st.caption("No new setups since the previous check.")
        st.dataframe(
            monitor_results[["symbol", "setup", "direction", "score", "close"]],
            hide_index=True,
            alt="Current price-action setups found by the background monitor",
            column_config={
                "score": st.column_config.ProgressColumn(
                    "Score",
                    min_value=0,
                    max_value=100,
                ),
                "close": st.column_config.NumberColumn("Close", format="₹%.2f"),
            },
        )
    else:
        st.info("Monitoring is active; no candidates meet the current score threshold.")

    if monitor_errors:
        with st.expander("Background monitor warnings"):
            st.write("\n".join(monitor_errors))


def ensure_trade_level_columns(results: pd.DataFrame) -> pd.DataFrame:
    results = results.copy()
    if results.empty:
        return results
    defaults = {
        "direction": "Long",
        "entry_low": results["close"] if "close" in results else 0.0,
        "entry_high": results["close"] if "close" in results else 0.0,
        "target1": results["target"] if "target" in results else results["close"],
        "target2": results["target"] if "target" in results else results["close"],
        "invalidation": "Cancel or exit if the setup stop is breached",
        "exit_rule": "Trim at 1R and trail the balance",
        "news_sentiment": "No matching news",
        "news_score": None,
        "news_count": 0,
        "news_summary": "",
        "news_articles": [[] for _ in results.index],
    }
    for column, fallback in defaults.items():
        if column not in results:
            results[column] = fallback
    return results


if "scan_results" not in st.session_state:
    st.session_state.scan_results = pd.DataFrame()
    st.session_state.scan_errors = []
if "scan_last_updated" not in st.session_state:
    st.session_state.scan_last_updated = None
if "daily_backtest_results" not in st.session_state:
    st.session_state.daily_backtest_results = pd.DataFrame()
if "daily_backtest_errors" not in st.session_state:
    st.session_state.daily_backtest_errors = []
if "daily_backtest_settings" not in st.session_state:
    st.session_state.daily_backtest_settings = None

if scan:
    with st.spinner(f"Scanning {len(symbols)} NSE symbols..."):
        st.session_state.scan_results, st.session_state.scan_errors = run_scan(
            tuple(symbols),
            interval,
            period,
            minimum_score,
        )
        st.session_state.scan_last_updated = now_nse()

if run_daily_backtest:
    with st.spinner(f"Backtesting daily bars for {len(symbols)} NSE symbols..."):
        (
            st.session_state.daily_backtest_results,
            st.session_state.daily_backtest_errors,
        ) = run_daily_backtest_scan(
            tuple(symbols),
            period,
            backtest_minimum_score,
        )
        st.session_state.daily_backtest_settings = (
            universe,
            tuple(symbols),
            period,
            backtest_minimum_score,
        )

results = st.session_state.scan_results.copy()
errors = st.session_state.scan_errors

results = ensure_trade_level_columns(results)

if not results.empty:
    st.header("Market candidates", icon=":material/monitoring:")
    st.caption(
        f"{len(results)} candidates meet the score threshold of {minimum_score}."
    )
    if st.session_state.scan_last_updated is not None:
        st.caption(
            "Last data request completed: "
            f"{st.session_state.scan_last_updated.strftime('%d %b %Y, %H:%M:%S')} IST · "
            "Yahoo Finance may delay quotes; this is not guaranteed real-time data."
        )
    kpi_row = st.container(horizontal=True)
    kpi_row.metric("Candidates", len(results), border=True, height="stretch")
    kpi_row.metric(
        "Breakouts",
        int((results["setup"] == "20-bar breakout").sum()),
        border=True,
        height="stretch",
    )
    kpi_row.metric(
        "Pullbacks",
        int((results["setup"] == "Trend pullback").sum()),
        border=True,
        height="stretch",
    )
    kpi_row.metric(
        "Reversals",
        int((results["setup"] == "Failed breakout reversal").sum()),
        border=True,
        height="stretch",
    )

    results_view = st.segmented_control(
        "Results view",
        ["Cards", "Table"],
        default="Cards",
        key="results_view_mode",
        required=True,
    )
    if results_view == "Table":
        compact_table = pd.DataFrame({
            "Symbol": results["symbol"],
            "Setup": results["setup"],
            "Score": results["score"],
            "Close": results["close"],
            "Entry zone": [
                f"₹{low:.2f}–₹{high:.2f}"
                for low, high in zip(results["entry_low"], results["entry_high"])
            ],
            "Stop": results["stop"],
            "2R target": results["target2"],
            "News": results["news_sentiment"],
        })
        st.dataframe(
            compact_table,
            hide_index=True,
            alt="Compact NSE momentum screening results",
            column_config={
                "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100),
                "Close": st.column_config.NumberColumn(format="₹%.2f"),
                "Stop": st.column_config.NumberColumn(format="₹%.2f"),
                "2R target": st.column_config.NumberColumn(format="₹%.2f"),
            },
        )
    else:
        with st.grid("auto", min_column_width=260, gap="small"):
            for card_index, (_, candidate) in enumerate(results.iterrows()):
                score = int(candidate["score"])
                setup_colors = {
                    "20-bar breakout": "green",
                    "Trend pullback": "blue",
                    "Failed breakout reversal": "violet",
                }
                sentiment_colors = {
                    "Positive": "green",
                    "Negative": "red",
                    "Neutral": "gray",
                }
                with st.container(
                    border=True,
                    key=f"candidate-card-{card_index}",
                ):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.subheader(str(candidate["symbol"]))
                        st.badge(
                            f"{score}/100",
                            icon=":material/bolt:",
                            color="blue" if score >= 80 else "gray",
                        )
                    with st.container(horizontal=True):
                        st.badge(
                            str(candidate["setup"]),
                            color=setup_colors.get(candidate["setup"], "gray"),
                        )
                        direction_color = (
                            "green" if candidate["direction"] == "Long" else "red"
                        )
                        st.badge(
                            str(candidate["direction"]),
                            color=direction_color,
                        )
                    st.progress(score, text="Signal strength")
                    st.caption(
                        f"{candidate['trend']} · "
                        f"{int(candidate['news_count'])} matching headlines"
                    )
                    with st.container(horizontal=True):
                        st.metric("Close", f"₹{candidate['close']:.2f}")
                        news_sentiment = str(candidate["news_sentiment"])
                        st.badge(
                            f"News: {news_sentiment}",
                            color=sentiment_colors.get(news_sentiment, "gray"),
                        )
                    with st.container(horizontal=True):
                        st.metric(
                            "Entry zone",
                            f"₹{candidate['entry_low']:.2f}–₹{candidate['entry_high']:.2f}",
                        )
                        st.metric("Stop", f"₹{candidate['stop']:.2f}")
                    st.caption(
                        f"1R ₹{candidate['target1']:.2f} · "
                        f"2R ₹{candidate['target2']:.2f}"
                    )

    st.header("Trade plan", icon=":material/analytics:")
    selected = st.selectbox("Select a candidate", results["symbol"].tolist())
    selected_row = results.loc[results["symbol"] == selected].iloc[0]
    with st.container(border=True):
        st.subheader(f"{selected} levels")
        with st.container(horizontal=True):
            st.metric(
                "Entry zone",
                f"₹{selected_row['entry_low']:.2f}–₹{selected_row['entry_high']:.2f}",
            )
            st.metric("Stop", f"₹{selected_row['stop']:.2f}")
            st.metric("1R target", f"₹{selected_row['target1']:.2f}")
            st.metric("2R target", f"₹{selected_row['target2']:.2f}")
        st.caption(str(selected_row["invalidation"]))
        st.caption(str(selected_row["exit_rule"]))
        st.caption(f"Setup evidence: {selected_row['reason']}")
    with st.expander(f"News sentiment and headlines for {selected}"):
        st.caption(
            f"{selected_row['news_sentiment']} sentiment "
            f"(score {selected_row['news_score'] if pd.notna(selected_row['news_score']) else 'n/a'}; "
            f"{selected_row['news_count']} matching items). VADER scores headlines discovered "
            "from Yahoo Finance and Google News; it does not alter the technical setup score."
        )
        for article_index, article in enumerate(selected_row.get("news_articles", [])):
            st.caption(f"{article['source']} · {article['published']}")
            if article["link"].startswith(("https://", "http://")):
                st.link_button(
                    article["title"],
                    article["link"],
                    key=f"news_{selected}_{article_index}",
                )
            else:
                st.write(article["title"])
        if not selected_row.get("news_articles"):
            st.write("No matching headlines found in the selected feeds.")
    chart_frame = fetch_history(
        to_nse_symbol(selected),
        interval=interval,
        period=period,
    )
    if not chart_frame.empty:
        chart_frame = chart_frame.tail(120)
        fig = go.Figure(
            data=[
                go.Candlestick(
                    x=chart_frame.index,
                    open=chart_frame["open"],
                    high=chart_frame["high"],
                    low=chart_frame["low"],
                    close=chart_frame["close"],
                    name=selected,
                    increasing_line_color="#9bb8ff",
                    decreasing_line_color="#e7799c",
                )
            ]
        )
        level_shapes = [
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_low"]), y1=float(selected_row["entry_low"]), line=dict(color="#8f9ee8", width=1, dash="dot")),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_high"]), y1=float(selected_row["entry_high"]), line=dict(color="#8f9ee8", width=1, dash="dot")),
            dict(type="rect", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_low"]), y1=float(selected_row["entry_high"]), fillcolor="rgba(155,184,255,0.08)", line=dict(width=0)),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["stop"]), y1=float(selected_row["stop"]), line=dict(color="#e7799c", width=2)),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["target1"]), y1=float(selected_row["target1"]), line=dict(color="#8da7ed", width=1, dash="dash")),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["target2"]), y1=float(selected_row["target2"]), line=dict(color="#b4a1ff", width=2, dash="dash")),
        ]
        fig.update_layout(
            height=420,
            margin=dict(l=8, r=36, t=24, b=16),
            xaxis_rangeslider_visible=False,
            paper_bgcolor="#0b0c10",
            plot_bgcolor="#101117",
            font=dict(color="#dfe2ec"),
            xaxis=dict(
                tickformat="%d %b %H:%M",
                ticklabelmode="period",
                gridcolor="#252835",
                linecolor="#343849",
            ),
            yaxis=dict(
                tickformat="₹,.2f",
                gridcolor="#252835",
                linecolor="#343849",
            ),
            shapes=level_shapes,
            annotations=[
                dict(x=0.99, xref="paper", y=float(selected_row["entry_high"]), text="Entry", showarrow=False, xanchor="right", font=dict(size=9)),
                dict(x=0.99, xref="paper", y=float(selected_row["stop"]), text="Stop", showarrow=False, xanchor="right", font=dict(size=9, color="#e7799c")),
                dict(x=0.99, xref="paper", y=float(selected_row["target1"]), text="1R", showarrow=False, xanchor="right", font=dict(size=9, color="#8da7ed")),
                dict(x=0.99, xref="paper", y=float(selected_row["target2"]), text="2R", showarrow=False, xanchor="right", font=dict(size=9, color="#b4a1ff")),
            ],
        )
        st.plotly_chart(fig, alt=f"Candlestick chart for {selected}")
elif scan:
    completed_at = st.session_state.scan_last_updated.strftime(
        "%d %b %Y, %H:%M:%S"
    )
    st.info(
        f"No candidate met the minimum score of {minimum_score}. "
        f"Scan completed at {completed_at} IST. "
        "Yahoo Finance may delay updates, so fresh requests are not guaranteed real time."
    )

if errors:
    with st.expander("Data and news warnings"):
        st.write("\n".join(errors))

if st.session_state.background_monitor_active:
    background_monitor_panel()

backtest_results = st.session_state.daily_backtest_results
backtest_errors = st.session_state.daily_backtest_errors
backtest_settings = st.session_state.daily_backtest_settings
if backtest_settings is not None:
    st.header("Daily backtest", icon=":material/query_stats:")
    run_universe, run_symbols, run_period, run_minimum_score = backtest_settings
    st.caption(
        f"Last run: {run_universe} · {len(run_symbols)} symbols · "
        f"{run_period} · minimum score {run_minimum_score}."
    )
    current_settings = (universe, tuple(symbols), period, backtest_minimum_score)
    if current_settings != backtest_settings:
        st.warning("Settings have changed since this backtest. Run it again to refresh.")
    if not backtest_results.empty:
        returns_r = backtest_results["result_r"].astype(float)
        with st.container(horizontal=True, key="backtest-metrics"):
            st.metric("Trades", len(backtest_results), border=True, height="stretch")
            st.metric(
                "Win rate",
                f"{(returns_r > 0).mean():.1%}",
                border=True,
                height="stretch",
            )
            st.metric("Total R", f"{returns_r.sum():.2f}R", border=True, height="stretch")
            st.metric("Average R", f"{returns_r.mean():.2f}R", border=True, height="stretch")
        st.dataframe(
            backtest_results,
            hide_index=True,
            alt="Daily historical backtest trades",
            column_config={
                "entry_price": st.column_config.NumberColumn("Entry", format="₹%.2f"),
                "stop": st.column_config.NumberColumn("Stop", format="₹%.2f"),
                "target_2r": st.column_config.NumberColumn("2R target", format="₹%.2f"),
                "exit_price": st.column_config.NumberColumn("Exit", format="₹%.2f"),
                "result_r": st.column_config.NumberColumn("Result (R)", format="%.2f"),
            },
        )
    else:
        st.info("No qualifying daily trades were found for the selected settings.")
    st.caption(
        "Model: signal on a completed daily bar, entry at the next session open, "
        "fixed 2R target, and stop-first when a daily bar touches both stop and target. "
        "Open trades at the end of the data are marked to the final close. "
        "Fees, taxes, slippage, and position sizing are excluded; historical data comes "
        "from Yahoo Finance and may be delayed or changed."
    )
    if backtest_errors:
        with st.expander("Backtest data warnings"):
            st.write("\n".join(backtest_errors))

st.caption(
    "Educational screening tool, not investment advice. Signals can be false and "
    "need confirmation with market context, liquidity, news, and personal risk limits."
)
