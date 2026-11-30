from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from screener import (
    NIFTY50,
    NIFTY_BANK,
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

st.title("NSE price-action momentum screener")
st.caption(
    "All timestamps use NSE market time (IST, Asia/Kolkata). Daily/30-minute signals derive from trend, breakout, pullback, failed-breakout, "
    "volume expansion, and ATR risk concepts."
)

nse_now = now_nse()
market_open = (
    nse_now.weekday() < 5
    and nse_now.hour * 60 + nse_now.minute >= 9 * 60 + 15
    and nse_now.hour * 60 + nse_now.minute <= 15 * 60 + 30
)
market_status = "Market session" if market_open else "Market closed"
st.caption(f"NSE time: {nse_now.strftime('%d %b %Y, %H:%M:%S')} IST | {market_status}")

with st.sidebar:
    st.header("Screener settings")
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
    minimum_score = st.slider("Minimum score", 0, 100, 55, 5)
    scan = st.button(
        "Scan NSE",
        type="primary",
        icon=":material/search:",
        width="stretch",
    )

@st.cache_data(ttl="5m", max_entries=100)
def cached_scan_v4(
    symbols: tuple[str, ...],
    interval: str,
    period: str,
    minimum_score: int,
):
    return scan_symbols(
        symbols,
        interval=interval,
        period=period,
        minimum_score=minimum_score,
    )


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

if scan:
    with st.spinner(f"Scanning {len(symbols)} NSE symbols..."):
        st.session_state.scan_results, st.session_state.scan_errors = cached_scan_v4(
            tuple(symbols),
            interval,
            period,
            minimum_score,
        )

results = st.session_state.scan_results.copy()
errors = st.session_state.scan_errors

results = ensure_trade_level_columns(results)

if not results.empty:
    kpi_row = st.container(horizontal=True)
    kpi_row.metric("Candidates", len(results), border=True)
    kpi_row.metric(
        "Breakouts",
        int((results["setup"] == "20-bar breakout").sum()),
        border=True,
    )
    kpi_row.metric(
        "Pullbacks",
        int((results["setup"] == "Trend pullback").sum()),
        border=True,
    )
    kpi_row.metric(
        "Reversals",
        int((results["setup"] == "Failed breakout reversal").sum()),
        border=True,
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
            for _, candidate in results.iterrows():
                with st.container(border=True):
                    st.markdown(f"**{candidate['symbol']}** · score {int(candidate['score'])}/100")
                    st.caption(
                        f"{candidate['setup']} · {candidate['direction']} · {candidate['trend']}"
                    )
                    with st.container(horizontal=True):
                        st.metric("Close", f"₹{candidate['close']:.2f}")
                        st.metric("News", candidate["news_sentiment"])
                    with st.container(horizontal=True):
                        st.metric(
                            "Entry zone",
                            f"₹{candidate['entry_low']:.2f}–₹{candidate['entry_high']:.2f}",
                        )
                        st.metric("Stop", f"₹{candidate['stop']:.2f}")
                    st.caption(
                        f"1R ₹{candidate['target1']:.2f} · "
                        f"2R ₹{candidate['target2']:.2f} · "
                        f"{int(candidate['news_count'])} headlines"
                    )

    selected = st.selectbox(
        "Chart a candidate",
        results["symbol"].tolist(),
    )
    selected_row = results.loc[results["symbol"] == selected].iloc[0]
    with st.container(border=True):
        st.subheader(f"{selected} trade plan")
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
                )
            ]
        )
        level_shapes = [
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_low"]), y1=float(selected_row["entry_low"]), line=dict(color="#2ca58d", width=1, dash="dot")),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_high"]), y1=float(selected_row["entry_high"]), line=dict(color="#2ca58d", width=1, dash="dot")),
            dict(type="rect", xref="paper", x0=0, x1=1, y0=float(selected_row["entry_low"]), y1=float(selected_row["entry_high"]), fillcolor="rgba(44,165,141,0.08)", line=dict(width=0)),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["stop"]), y1=float(selected_row["stop"]), line=dict(color="#d62728", width=2)),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["target1"]), y1=float(selected_row["target1"]), line=dict(color="#5cb85c", width=1, dash="dash")),
            dict(type="line", xref="paper", x0=0, x1=1, y0=float(selected_row["target2"]), y1=float(selected_row["target2"]), line=dict(color="#1f77b4", width=2, dash="dash")),
        ]
        fig.update_layout(
            height=420,
            margin=dict(l=8, r=36, t=24, b=16),
            xaxis_rangeslider_visible=False,
            xaxis=dict(tickformat="%d %b %H:%M", ticklabelmode="period"),
            yaxis=dict(tickformat="₹,.2f"),
            shapes=level_shapes,
            annotations=[
                dict(x=0.99, xref="paper", y=float(selected_row["entry_high"]), text="Entry", showarrow=False, xanchor="right", font=dict(size=9)),
                dict(x=0.99, xref="paper", y=float(selected_row["stop"]), text="Stop", showarrow=False, xanchor="right", font=dict(size=9, color="#d62728")),
                dict(x=0.99, xref="paper", y=float(selected_row["target1"]), text="1R", showarrow=False, xanchor="right", font=dict(size=9, color="#5cb85c")),
                dict(x=0.99, xref="paper", y=float(selected_row["target2"]), text="2R", showarrow=False, xanchor="right", font=dict(size=9, color="#1f77b4")),
            ],
        )
        st.plotly_chart(fig, alt=f"Candlestick chart for {selected}")
elif scan:
    st.info("No candidate passed the selected score threshold.")

if errors:
    with st.expander("Data and news warnings"):
        st.write("\n".join(errors))

st.caption(
    "Educational screening tool, not investment advice. Signals can be false and "
    "need confirmation with market context, liquidity, news, and personal risk limits."
)
