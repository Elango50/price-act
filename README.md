# NSE price-action momentum screener

This project implements a reusable Python momentum screener and Streamlit dashboard for NSE-listed stocks.
It is inspired by bar-by-bar price-action concepts: trend structure, moving-average alignment,
range breaks, pullbacks, failed breaks, volume expansion, and ATR-based risk.

## Run

```powershell
D:\trade\.venv\Scripts\python.exe -m streamlit run D:\trade\gemini-book\streamlit_app.py
```

Or run the CLI:

```powershell
D:\trade\.venv\Scripts\python.exe D:\trade\gemini-book\cli.py --universe nifty50 --interval 1d --minimum-score 55
```

## Features

- Nifty 50 and Bank Nifty preset universes
- Custom comma-separated NSE symbols
- 30-minute, hourly, and daily bars
- Breakout, pullback, and failed-breakout reversal labels
- Momentum score with transparent evidence
- Proposed ATR-derived stop and 2R target
- Candlestick chart for the selected candidate
- Cached market data refresh every five minutes

## Methodology

- Strong uptrend: close above 20-bar average, which is above 50-bar average, which is above 200-bar average.
- Breakout: close exceeds the prior 20-bar high.
- Pullback: established uptrend with close holding above the 20-bar average.
- Failed breakout reversal: a recent bar reaches above the prior range high but closes back inside and bearish.
- Volume confirmation: current bar volume versus 20-bar average.
- Risk: 2R target; proposed stops adapt to recent swing levels and ATR.

These are heuristics, not a promise of profitability. The user should verify price quality,
auction/market context, earnings and corporate actions, spreads, liquidity, gap risk, and position sizing.

## Data

The app uses `yfinance` for NSE `.NS` OHLCV data. It is suitable for screening and research, but
Yahoo Finance data may be delayed or changed. Verify live execution prices and official NSE data
for trading decisions. yfinance and Streamlit documentation:

- https://ranaroussi.github.io/yfinance/
- https://docs.streamlit.io/
