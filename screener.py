from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Iterable
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yfinance as yf

from news_sentiment import search_symbol_news, sentiment_for_symbol


NIFTY50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BSE", "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL",
    "BHARTIARTL", "CIPLA", "COALINDIA", "DRREDDY", "EICHERMOT",
    "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE",
    "HINDALCO", "HINDUNILVR", "ICICIBANK", "ITC", "INFY",
    "INDIGO", "JSWSTEEL", "JIOFIN", "KOTAKBANK", "LT",
    "M&M", "MARUTI", "MAXHEALTH", "NTPC", "NESTLEIND",
    "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SHRIRAMFIN",
    "SBIN", "SUNPHARMA", "TCS", "TATACONSUM", "TMPV",
    "TATASTEEL", "TECHM", "TITAN", "TRENT", "ULTRACEMCO",
]

NIFTY100 = [
    "ABB", "ADANIENSOL", "ADANIENT", "ADANIGREEN", "ADANIPORTS",
    "ADANIPOWER", "AMBUJACEM", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BAJAJHLDNG", "BANKBARODA",
    "BEL", "BHARTIARTL", "BOSCHLTD", "BPCL", "BRITANNIA",
    "BSE", "CANBK", "CGPOWER", "CHOLAFIN", "CIPLA",
    "COALINDIA", "CUMMINSIND", "DLF", "DIVISLAB", "DMART",
    "DRREDDY", "EICHERMOT", "ENRIN", "ETERNAL", "GAIL",
    "GODREJCP", "GRASIM", "HCLTECH", "HDFCAMC", "HDFCBANK",
    "HDFCLIFE", "HAL", "HINDALCO", "HINDUNILVR", "HINDZINC",
    "HYUNDAI", "ICICIBANK", "IDEA", "INDIGO", "INFY",
    "IOC", "IRFC", "ITC", "JINDALSTEL", "JIOFIN",
    "JSWSTEEL", "KOTAKBANK", "LT", "LTM", "M&M",
    "MARUTI", "MAXHEALTH", "MAZDOCK", "MOTHERSON", "MUTHOOTFIN",
    "NESTLEIND", "NTPC", "ONGC", "PIDILITIND", "PNB",
    "POLYCAB", "POWERGRID", "POWERINDIA", "PFC", "RELIANCE",
    "SBILIFE", "SBIN", "SHRIRAMFIN", "SIEMENS", "SOLARINDS",
    "SUNPHARMA", "TATACAP", "TATACONSUM", "TATAPOWER", "TATASTEEL",
    "TCS", "TECHM", "TITAN", "TMCV", "TMPV",
    "TORNTPHARM", "TRENT", "TVSMOTOR", "ULTRACEMCO", "UNIONBANK",
    "VAML", "VBL", "VEDL", "WIPRO", "ZYDUSLIFE",
]

NIFTY_BANK = [
    "AXISBANK", "BANDHANBNK", "BANKBARODA", "CANBK", "FEDERALBNK",
    "HDFCBANK", "ICICIBANK", "IDFCFIRSTB", "INDUSINDBK", "KOTAKBANK",
    "PNB", "SBIN",
]

NSE_TZ = ZoneInfo("Asia/Kolkata")


def now_nse() -> datetime:
    return datetime.now(NSE_TZ)


def normalize_market_index(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    frame = frame.copy()
    index = pd.DatetimeIndex(frame.index)
    if index.tz is None:
        frame.index = index.tz_localize(NSE_TZ, nonexistent="shift_forward", ambiguous="NaT")
    else:
        frame.index = index.tz_convert(NSE_TZ)
    return frame


@dataclass
class Setup:
    symbol: str
    setup: str
    score: int
    direction: str
    close: float
    change_pct: float
    volume_ratio: float
    atr: float
    entry_low: float | None
    entry_high: float | None
    stop: float | None
    target1: float | None
    target2: float | None
    invalidation: str
    exit_rule: str
    trend: str
    reason: str
    trade_status: str = "—"
    entry_trigger: float | None = None
    trade_flag: str = "WATCH"


def to_nse_symbol(value: str) -> str:
    value = value.strip().upper()
    if not value:
        return ""
    if "." in value:
        return value
    if value.endswith(".NS") or value.endswith(".BO"):
        return value
    return f"{value}.NS"


def normalize_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    frame = frame.copy()
    frame.columns = [str(column).lower() for column in frame.columns]
    required = {"open", "high", "low", "close"}
    if not required.issubset(frame.columns):
        return pd.DataFrame()
    frame = frame[
        [column for column in ("open", "high", "low", "close", "volume") if column in frame.columns]
    ].sort_index()
    if "volume" in frame.columns:
        frame["volume"] = pd.to_numeric(frame["volume"], errors="coerce").fillna(0)
    else:
        frame["volume"] = 0
    for column in ("open", "high", "low", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["open", "high", "low", "close"])
    return normalize_market_index(frame)


def fetch_history(symbol: str, interval: str = "1d", period: str = "1y") -> pd.DataFrame:
    try:
        frame = yf.Ticker(symbol).history(
            period=period,
            interval=interval,
            auto_adjust=True,
            actions=False,
        )
    except Exception:
        return pd.DataFrame()
    return normalize_ohlcv(frame)


def completed_daily_history(
    frame: pd.DataFrame,
    market_now: datetime | None = None,
) -> pd.DataFrame:
    frame = normalize_ohlcv(frame)
    if frame.empty:
        return frame

    market_now = market_now or now_nse()
    latest_date = frame.index[-1].date()
    market_minutes = market_now.hour * 60 + market_now.minute
    if latest_date == market_now.date() and market_minutes < 15 * 60 + 30:
        frame = frame.iloc[:-1]
    return frame


def resolve_daily_exit(
    frame: pd.DataFrame,
    entry_index: int,
    direction: str,
    stop: float,
    target: float,
) -> tuple[int, float, str]:
    for bar_index in range(entry_index, len(frame)):
        bar = frame.iloc[bar_index]
        open_price = float(bar["open"])
        high = float(bar["high"])
        low = float(bar["low"])

        if direction == "Long":
            if open_price <= stop:
                return bar_index, open_price, "Stop gap"
            if low <= stop:
                return bar_index, stop, "Stop"
            if high >= target:
                return bar_index, target, "2R target"
        else:
            if open_price >= stop:
                return bar_index, open_price, "Stop gap"
            if high >= stop:
                return bar_index, stop, "Stop"
            if low <= target:
                return bar_index, target, "2R target"

    last_index = len(frame) - 1
    return last_index, float(frame["close"].iloc[last_index]), "End of data"


def backtest_daily_frame(
    frame: pd.DataFrame,
    symbol: str,
    period: str = "1y",
    minimum_score: int = 80,
    market_now: datetime | None = None,
) -> pd.DataFrame:
    months_by_period = {"6mo": 6, "1y": 12, "2y": 24}
    if period not in months_by_period:
        raise ValueError(f"Unsupported backtest period: {period}")

    market_now = market_now or now_nse()
    history = completed_daily_history(frame, market_now=market_now)
    if len(history) < 220:
        return pd.DataFrame()

    evaluation_start = market_now - pd.DateOffset(months=months_by_period[period])
    normalized_symbol = to_nse_symbol(symbol).removesuffix(".NS")
    actionable_setups = {
        "20-bar breakout",
        "20-bar breakdown",
        "Trend pullback",
        "Failed breakout reversal",
        "Failed breakdown reversal",
    }
    trades: list[dict[str, object]] = []
    signal_index = 219

    while signal_index < len(history) - 1:
        signal_frame = history.iloc[: signal_index + 1].copy()
        signal_frame.attrs["symbol"] = normalized_symbol
        setup = classify_setup(signal_frame)
        if (
            setup is None
            or setup.setup not in actionable_setups
            or setup.score < minimum_score
            or setup.trade_flag not in {"BUY", "SELL"}
            or setup.stop is None
        ):
            signal_index += 1
            continue

        entry_index = signal_index + 1
        entry_time = history.index[entry_index]
        if entry_time < evaluation_start:
            signal_index += 1
            continue

        entry_price = float(history["open"].iloc[entry_index])
        stop = float(setup.stop)
        risk = entry_price - stop if setup.direction == "Long" else stop - entry_price
        if not np.isfinite(entry_price) or not np.isfinite(risk) or risk <= 0:
            signal_index += 1
            continue

        target = (
            entry_price + 2 * risk
            if setup.direction == "Long"
            else entry_price - 2 * risk
        )
        exit_index, exit_price, exit_reason = resolve_daily_exit(
            history,
            entry_index,
            setup.direction,
            stop,
            target,
        )
        result_r = (
            (exit_price - entry_price) / risk
            if setup.direction == "Long"
            else (entry_price - exit_price) / risk
        )
        trades.append({
            "symbol": normalized_symbol,
            "setup": setup.setup,
            "trade_flag": setup.trade_flag,
            "direction": setup.direction,
            "score": setup.score,
            "signal_date": history.index[signal_index],
            "entry_date": entry_time,
            "entry_price": entry_price,
            "stop": stop,
            "target_2r": target,
            "exit_date": history.index[exit_index],
            "exit_price": exit_price,
            "exit_reason": exit_reason,
            "result_r": result_r,
            "holding_bars": exit_index - entry_index + 1,
        })
        signal_index = exit_index + 1

    return pd.DataFrame(trades)


def backtest_daily_symbols(
    symbols: Iterable[str],
    period: str = "1y",
    minimum_score: int = 80,
) -> tuple[pd.DataFrame, list[str]]:
    history_period_by_period = {"6mo": "2y", "1y": "2y", "2y": "5y"}
    if period not in history_period_by_period:
        raise ValueError(f"Unsupported backtest period: {period}")

    market_now = now_nse()
    trades: list[pd.DataFrame] = []
    errors: list[str] = []
    for raw_symbol in symbols:
        symbol = to_nse_symbol(raw_symbol)
        frame = fetch_history(
            symbol,
            interval="1d",
            period=history_period_by_period[period],
        )
        if frame.empty:
            errors.append(f"{symbol}: no daily data")
            continue
        if len(completed_daily_history(frame, market_now=market_now)) < 220:
            errors.append(f"{symbol}: fewer than 220 completed daily bars")
            continue

        symbol_trades = backtest_daily_frame(
            frame,
            symbol,
            period=period,
            minimum_score=minimum_score,
            market_now=market_now,
        )
        if not symbol_trades.empty:
            trades.append(symbol_trades)

    if not trades:
        return pd.DataFrame(), errors
    results = pd.concat(trades, ignore_index=True)
    return results.sort_values(["entry_date", "symbol"]).reset_index(drop=True), errors


def true_range(frame: pd.DataFrame) -> pd.Series:
    previous_close = frame["close"].shift(1)
    return pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def atr(frame: pd.DataFrame, periods: int = 14) -> pd.Series:
    return true_range(frame).rolling(periods).mean()


def adx(frame: pd.DataFrame, periods: int = 14) -> pd.Series:
    high = frame["high"]
    low = frame["low"]
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    tr = true_range(frame)
    trn = tr.rolling(periods).sum()
    plus_di = 100 * (plus_dm.rolling(periods).sum() / trn)
    minus_di = 100 * (minus_dm.rolling(periods).sum() / trn)
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    return dx.rolling(periods).mean().fillna(0)


def sma(frame: pd.DataFrame, periods: int) -> pd.Series:
    return frame["close"].rolling(periods).mean()


def classify_setup(frame: pd.DataFrame) -> Setup | None:
    if len(frame) < 220:
        return None

    symbol = str(frame.attrs.get("symbol", ""))
    close = float(frame["close"].iloc[-1])
    open_price = float(frame["open"].iloc[-1])
    last_atr = float(atr(frame).iloc[-1])
    if not np.isfinite(last_atr) or last_atr <= 0:
        return None

    sma20 = float(sma(frame, 20).iloc[-1])
    sma50 = float(sma(frame, 50).iloc[-1])
    sma200 = float(sma(frame, 200).iloc[-1])
    prior20_high = float(frame["high"].iloc[-21:-1].max())
    prior20_low = float(frame["low"].iloc[-21:-1].min())
    recent_swing_low = float(frame["low"].iloc[-6:-1].min())
    recent_swing_high = float(frame["high"].iloc[-6:-1].max())
    previous_close = float(frame["close"].iloc[-2])
    previous_high = float(frame["high"].iloc[-2])
    previous_low = float(frame["low"].iloc[-2])
    change_pct = (close / previous_close - 1) * 100
    volume_ratio = (
        float(frame["volume"].iloc[-1])
        / float(frame["volume"].iloc[-21:-1].replace(0, np.nan).mean())
    )
    if not np.isfinite(volume_ratio):
        volume_ratio = 0.0
    trend_strength = float(adx(frame).iloc[-1])

    if close > sma20 > sma50 > sma200:
        trend = "Strong uptrend"
    elif close > sma50:
        trend = "Upside bias"
    elif close < sma20 < sma50 < sma200:
        trend = "Strong downtrend"
    elif close < sma50:
        trend = "Downside bias"
    else:
        trend = "Range"

    long_score = 0
    short_score = 0
    long_reasons: list[str] = []
    short_reasons: list[str] = []
    if close > sma20:
        long_score += 12
        long_reasons.append("Close above 20-bar average")
    elif close < sma20:
        short_score += 12
        short_reasons.append("Close below 20-bar average")
    if sma20 > sma50:
        long_score += 12
        long_reasons.append("20-bar average above 50-bar average")
    elif sma20 < sma50:
        short_score += 12
        short_reasons.append("20-bar average below 50-bar average")
    if close > sma200:
        long_score += 10
        long_reasons.append("Close above 200-bar average")
    elif close < sma200:
        short_score += 10
        short_reasons.append("Close below 200-bar average")
    if close > prior20_high:
        long_score += 25
        long_reasons.append("Close above prior 20-bar high")
    elif close < prior20_low:
        short_score += 25
        short_reasons.append("Close below prior 20-bar low")
    if change_pct >= 1.0:
        long_score += 12
        long_reasons.append("Recent bar change >= 1%")
    elif change_pct <= -1.0:
        short_score += 12
        short_reasons.append("Recent bar change <= -1%")
    if volume_ratio >= 1.5:
        long_score += 18
        short_score += 18
        long_reasons.append("Volume >= 1.5x 20-bar average")
        short_reasons.append("Volume >= 1.5x 20-bar average")
    elif volume_ratio >= 1.2:
        long_score += 10
        short_score += 10
        long_reasons.append("Volume >= 1.2x 20-bar average")
        short_reasons.append("Volume >= 1.2x 20-bar average")
    if trend_strength >= 25:
        long_score += 11
        short_score += 11
        long_reasons.append("Trend strength (ADX) >= 25")
        short_reasons.append("Trend strength (ADX) >= 25")

    failed_signal = None
    failed_side = None
    follow_through = False
    for bars_since_signal in range(4):
        signal_position = len(frame) - 1 - bars_since_signal
        signal_bar = frame.iloc[signal_position]
        signal_prior_high = float(
            frame["high"].iloc[signal_position - 20:signal_position].max()
        )
        signal_prior_low = float(
            frame["low"].iloc[signal_position - 20:signal_position].min()
        )
        failed_upside = (
            float(signal_bar["high"]) > signal_prior_high
            and float(signal_bar["close"]) < signal_prior_high
            and float(signal_bar["close"]) < float(signal_bar["open"])
        )
        failed_downside = (
            float(signal_bar["low"]) < signal_prior_low
            and float(signal_bar["close"]) > signal_prior_low
            and float(signal_bar["close"]) > float(signal_bar["open"])
        )
        if not failed_upside and not failed_downside:
            continue

        later_bars = frame.iloc[signal_position + 1:]
        failed_side = "Short" if failed_upside else "Long"
        invalidated = (
            (later_bars["close"] > float(signal_bar["high"])).any()
            if failed_side == "Short"
            else (later_bars["close"] < float(signal_bar["low"])).any()
        )
        if invalidated:
            break
        failed_signal = signal_bar
        follow_through = bool(
            (later_bars["low"] < float(signal_bar["low"])).any()
            if failed_side == "Short"
            else (later_bars["high"] > float(signal_bar["high"])).any()
        )
        break

    setup = "Watch / no clear setup"
    direction = "Neutral"
    trade_flag = "WATCH"
    trade_status = "—"
    entry_trigger = None
    planned_entry = None
    plan_direction = None
    entry_low = None
    entry_high = None
    stop = None
    invalidation = "Wait for a confirmed directional setup"
    exit_rule = "No trade plan until price confirms a setup"
    reasons: list[str] = []
    score = max(long_score, short_score)

    if failed_signal is not None:
        plan_direction = failed_side
        direction = failed_side if follow_through else "Neutral"
        setup = (
            "Failed breakout reversal"
            if failed_side == "Short"
            else "Failed breakdown reversal"
        )
        entry_trigger = (
            float(failed_signal["low"])
            if failed_side == "Short"
            else float(failed_signal["high"])
        )
        planned_entry = entry_trigger
        entry_low = entry_trigger
        entry_high = entry_trigger
        stop = (
            float(failed_signal["high"]) + 0.1 * last_atr
            if failed_side == "Short"
            else float(failed_signal["low"]) - 0.1 * last_atr
        )
        trade_flag = (
            ("SELL" if failed_side == "Short" else "BUY")
            if follow_through
            else "WATCH"
        )
        score = min(
            100,
            (short_score if failed_side == "Short" else long_score) + 16,
        )
        trade_status = "Triggered" if follow_through else "Watch"
        reasons.insert(
            0,
            (
                "Failed upside break confirmed below signal-bar low"
                if follow_through and failed_side == "Short"
                else "Failed downside break confirmed above signal-bar high"
                if follow_through
                else "Failed break detected; waiting for signal-bar follow-through"
            ),
        )
        reasons.extend(
            short_reasons if failed_side == "Short" else long_reasons
        )
        invalidation = (
            "Setup invalid if price closes above the failed-breakout high"
            if failed_side == "Short"
            else "Setup invalid if price closes below the failed-breakdown low"
        )
    elif close > prior20_high:
        setup = "20-bar breakout"
        direction = "Long"
        trade_flag = "BUY"
        trade_status = "Triggered"
        plan_direction = "Long"
        planned_entry = close
        entry_trigger = close
        entry_low = close
        entry_high = close + 0.1 * last_atr
        stop = max(recent_swing_low, prior20_high - 0.1 * last_atr)
        reasons = long_reasons + ["20-bar range breakout confirmed at close"]
        invalidation = "Setup invalid if price closes back below the breakout level"
    elif close < prior20_low:
        setup = "20-bar breakdown"
        direction = "Short"
        trade_flag = "SELL"
        trade_status = "Triggered"
        plan_direction = "Short"
        planned_entry = close
        entry_trigger = close
        entry_low = close - 0.1 * last_atr
        entry_high = close
        stop = min(recent_swing_high, prior20_low + 0.1 * last_atr)
        reasons = short_reasons + ["20-bar range breakdown confirmed at close"]
        invalidation = "Setup invalid if price closes back above the breakdown level"
    else:
        prior_lows = frame["low"].iloc[-6:-1]
        tested_trend_support = (
            sma20 > sma50 > sma200
            and float(prior_lows.min()) <= sma20 + 0.25 * last_atr
        )
        bullish_reclaim = (
            close > open_price
            and close > previous_high
            and close > sma20
            and float(frame["low"].iloc[-1]) >= recent_swing_low
        )
        prior_highs = frame["high"].iloc[-6:-1]
        tested_trend_resistance = (
            sma20 < sma50 < sma200
            and float(prior_highs.max()) >= sma20 - 0.25 * last_atr
        )
        bearish_rejection = (
            close < open_price
            and close < previous_low
            and close < sma20
            and float(frame["high"].iloc[-1]) <= recent_swing_high
        )
        if tested_trend_support and bullish_reclaim:
            setup = "Trend pullback"
            direction = "Long"
            trade_flag = "BUY"
            trade_status = "Triggered"
            plan_direction = "Long"
            planned_entry = close
            entry_trigger = close
            entry_low = close
            entry_high = close + 0.1 * last_atr
            stop = recent_swing_low - 0.1 * last_atr
            reasons = long_reasons + [
                "Pullback tested rising averages and reclaimed prior-bar high"
            ]
            invalidation = "Setup invalid if price closes below the pullback swing low"
        elif tested_trend_resistance and bearish_rejection:
            setup = "Trend pullback"
            direction = "Short"
            trade_flag = "SELL"
            trade_status = "Triggered"
            plan_direction = "Short"
            planned_entry = close
            entry_trigger = close
            entry_low = close - 0.1 * last_atr
            entry_high = close
            stop = recent_swing_high + 0.1 * last_atr
            reasons = short_reasons + [
                "Rally tested falling averages and closed below prior-bar low"
            ]
            invalidation = "Setup invalid if price closes above the pullback swing high"
        else:
            reasons = (
                long_reasons
                if long_score >= short_score
                else short_reasons
            )

    target1 = None
    target2 = None
    if plan_direction is not None and planned_entry is not None and stop is not None:
        risk = (
            planned_entry - stop
            if plan_direction == "Long"
            else stop - planned_entry
        )
        if not np.isfinite(risk) or risk <= 0:
            setup = "Watch / no clear setup"
            direction = "Neutral"
            trade_flag = "WATCH"
            trade_status = "Watch"
            plan_direction = None
            planned_entry = None
            entry_trigger = None
            entry_low = None
            entry_high = None
            stop = None
            reasons.insert(0, "No valid entry-to-stop risk; waiting for a clearer setup")
            invalidation = "Wait for a confirmed directional setup"
            exit_rule = "No trade plan until price confirms a setup"
        else:
            target1 = (
                planned_entry + risk
                if plan_direction == "Long"
                else planned_entry - risk
            )
            target2 = (
                planned_entry + 2 * risk
                if plan_direction == "Long"
                else planned_entry - 2 * risk
            )
            exit_rule = "Consider a partial exit at 1R; exit the balance at 2R or invalidation"
    score = min(100, max(0, score))
    return Setup(
        symbol=symbol,
        setup=setup,
        score=score,
        direction=direction,
        close=close,
        change_pct=change_pct,
        volume_ratio=volume_ratio,
        atr=last_atr,
        entry_low=entry_low,
        entry_high=entry_high,
        stop=stop,
        target1=target1,
        target2=target2,
        invalidation=invalidation,
        exit_rule=exit_rule,
        trend=trend,
        reason="; ".join(reasons) if reasons else "Insufficient confirming evidence",
        trade_status=trade_status,
        entry_trigger=entry_trigger,
        trade_flag=trade_flag,
    )


def scan_symbols(
    symbols: Iterable[str],
    interval: str = "1d",
    period: str = "1y",
    minimum_score: int = 55,
    progress_callback: Callable[[str, int, int, str], None] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    rows: list[Setup] = []
    errors: list[str] = []
    symbol_list = list(symbols)
    total_symbols = max(len(symbol_list), 1)
    for symbol_index, raw_symbol in enumerate(symbol_list, start=1):
        symbol = to_nse_symbol(raw_symbol)
        frame = fetch_history(symbol, interval=interval, period=period)
        if frame.empty:
            errors.append(f"{symbol}: no data")
        else:
            frame.attrs["symbol"] = symbol.removesuffix(".NS")
            result = classify_setup(frame)
            if result and result.score >= minimum_score:
                rows.append(result)
        if progress_callback:
            progress_callback("prices", symbol_index, total_symbols, symbol)

    if not rows:
        if progress_callback:
            progress_callback("complete", 1, 1, "Scan complete")
        return pd.DataFrame(), errors

    ordered_rows = sorted(rows, key=lambda item: item.score, reverse=True)
    total_news_items = len(ordered_rows)
    if progress_callback:
        progress_callback("news", 0, total_news_items, "Searching candidate headlines")
    with ThreadPoolExecutor(max_workers=min(4, len(ordered_rows))) as executor:
        news_results = []
        for news_index, row_result in enumerate(
            executor.map(search_symbol_news, [row.symbol for row in ordered_rows]),
            start=1,
        ):
            news_results.append(row_result)
            if progress_callback:
                progress_callback(
                    "news",
                    news_index,
                    total_news_items,
                    ordered_rows[news_index - 1].symbol,
                )

    result_rows = []
    for row, (news_items, news_errors) in zip(ordered_rows, news_results):
        errors.extend(news_errors)
        result_rows.append({
            **row.__dict__,
            **sentiment_for_symbol(row.symbol, news_items),
        })
    frame = pd.DataFrame(result_rows)
    if progress_callback:
        progress_callback("complete", 1, 1, "Scan complete")
    return frame, errors
