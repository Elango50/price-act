from __future__ import annotations

import argparse

from screener import NIFTY100, NIFTY50, NIFTY_BANK, scan_symbols


def main() -> None:
    parser = argparse.ArgumentParser(description="NSE momentum and price-action screener")
    parser.add_argument(
        "--universe",
        choices=["nifty50", "nifty100", "bank", "custom"],
        default="nifty50",
    )
    parser.add_argument("--symbols", nargs="*", default=[])
    parser.add_argument("--interval", choices=["1d", "1h", "30m"], default="1d")
    parser.add_argument("--period", default="1y")
    parser.add_argument("--minimum-score", type=int, default=55)
    parser.add_argument("--csv", default="")
    args = parser.parse_args()

    if args.universe == "bank":
        symbols = NIFTY_BANK
    elif args.universe == "nifty100":
        symbols = NIFTY100
    elif args.universe == "custom":
        symbols = args.symbols
    else:
        symbols = NIFTY50

    results, errors = scan_symbols(
        symbols,
        interval=args.interval,
        period=args.period,
        minimum_score=args.minimum_score,
    )
    if results.empty:
        print("No setup passed the selected score threshold.")
    else:
        print(results.to_string(index=False))
    if args.csv:
        results.to_csv(args.csv, index=False)
    if errors:
        print("\nData warnings:")
        print("\n".join(errors))


if __name__ == "__main__":
    main()
