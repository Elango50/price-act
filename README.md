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
D:\trade\.venv\Scripts\python.exe D:\trade\gemini-book\cli.py --universe nifty100 --interval 1d --minimum-score 55
```

## Features

- Nifty 50, Nifty 100, and Bank Nifty preset universes
- Custom comma-separated NSE symbols
- Screener minimum score defaults to 55; daily backtest minimum score defaults to 80
- 30-minute, hourly, and daily bars
- Breakout, breakdown, trend-pullback, and failed-break reversal labels
- Momentum score with transparent evidence
- Proposed ATR-derived stop and 2R target
- Candlestick chart for the selected candidate
- Fresh market-data retrieval on every screener run
- Daily historical backtest with next-session-open entries and conservative stop-first exits
- Optional one-minute background monitoring with scan progress, new-setup alerts and a soft browser sound attempt
- Dynamic, per-stock news discovery from Google News and Yahoo Finance
- VADER headline sentiment and linked news evidence per candidate
- Responsive candidate cards with BUY, SELL or WATCH flags, scores and sentiment, plus a compact table for mobile screens
- Premium graphite theme with metallic blue-violet accents, market-session status and highlighted performance metrics

Nifty 50 and Nifty 100 presets use snapshots of the official
[Nifty 50](https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv) and
[Nifty 100](https://www.niftyindices.com/IndexConstituent/ind_nifty100list.csv) constituents.
Update the symbol lists when index membership changes.

## Methodology

- Strong uptrend: close above 20-bar average, which is above 50-bar average, which is above 200-bar average.
- BUY breakout: close exceeds the prior 20-bar high; SELL breakdown: close falls below the prior 20-bar low.
- Trend pullbacks: BUY after an established rising-average trend tests support and reclaims the previous bar's high; SELL uses the mirror conditions in a falling-average trend after resistance rejection below the previous bar's low.
- Failed upside break: a bearish bar breaks above the prior 20-bar high but closes back below it. It remains WATCH until a later bar breaks the signal bar's low, then becomes SELL. A failed downside break uses the mirrored conditions and becomes BUY only after price breaks the signal bar's high.
- Directional BUY and SELL flags include a proposed entry, invalidation stop and targets calculated as 1R and 2R from planned entry. WATCH setups without a valid direction show no trade levels.
- Volume confirmation: current bar volume versus 20-bar average.
- News sentiment: VADER scores dynamically discovered, symbol-matched headlines; sentiment is shown separately and does not change the technical score.
- Risk: 2R target; proposed stops adapt to recent swing levels and ATR.
- Daily backtest: classify completed bars after a 220-bar warm-up, enter at the next session open, and recalculate the 2R target from the actual entry. If a daily bar touches both stop and target, the stop is assumed first. Trades still open at the end of the data are marked to the final close. Fees, taxes, slippage, and position sizing are excluded; only one trade per symbol is held at a time.

These are heuristics, not a promise of profitability. The user should verify price quality,
auction/market context, earnings and corporate actions, spreads, liquidity, gap risk, and position sizing.
VADER is a lightweight general-purpose sentiment model rather than a finance-specific model.
Headlines are discovered for each qualifying ticker and matched using known company aliases;
provider coverage, false matches, context, sarcasm, and financial-language nuances can affect results.
News sentiment is an additional research signal, not investment advice.

## Data

The app uses `yfinance` for NSE `.NS` OHLCV data. It is suitable for screening and research, but
Yahoo Finance data may be delayed or changed. Verify live execution prices and official NSE data
for trading decisions. The daily backtest downloads additional history for its indicator warm-up
and ignores the current unfinished daily candle using NSE market time. Backtest results are
historical simulations, not forecasts. yfinance and Streamlit documentation:

- https://ranaroussi.github.io/yfinance/
- https://docs.streamlit.io/

Market scans and backtests are not cached by the app; each run requests data directly from the
provider. The app displays the scan completion time in NSE market time. Yahoo Finance can delay
or change its data, so fresh requests do not guarantee real-time quotes. The
background monitor runs inside the active Streamlit browser session, not as a server daemon.
It checks every minute while the session remains connected; closing the page or a sleeping
free host stops the checks. Browser autoplay policies can block the notification tone, in which
case new setups remain visible in the monitor panel and the audio control can be used manually.
