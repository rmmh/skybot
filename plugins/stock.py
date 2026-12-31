#!/usr/bin/env python3

from past.utils import old_div
from urllib.parse import quote

from util import hook, http

API = "https://api.eulerpool.com/api/1"


def human_price(x):
    if x > 1e9:
        return "{:,.2f}B".format(old_div(x, 1e9))
    elif x > 1e6:
        return "{:,.2f}M".format(old_div(x, 1e6))
    return "{:,.0f}".format(x)


def market_cap_dollars(value):
    if value is None:
        return None
    value = float(value)
    # Eulerpool market cap is published in millions.
    return value * 1e6 if value < 1e10 else value


@hook.api_key("eulerpool")
@hook.command
def stock(inp, api_key=None):
    """.stock <symbol> [info] -- retrieves a weeks worth of stats for given symbol. Optionally displays information about the company."""

    if not api_key:
        return "missing api key. IEX Cloud shut down on 31 Aug 2024; set an Eulerpool key."

    arguments = inp.split(" ")
    symbol = arguments[0].upper()
    ident = quote(symbol, safe=".")

    try:
        quote_row = http.get_json(
            "{}/market/quotes/latest".format(API),
            stocks=symbol,
            token=api_key,
        )
        profile = http.get_json(
            "{}/equity/profile/{}".format(API, ident),
            token=api_key,
        )
        candles = http.get_json(
            "{}/equity/candles/{}".format(API, ident),
            range="1m",
            token=api_key,
        )
        metrics = http.get_json(
            "{}/equity/metrics/{}".format(API, ident),
            token=api_key,
        )
    except http.HTTPError:
        return "{} is not a valid stock symbol.".format(symbol)

    row = quote_row.get(symbol) if isinstance(quote_row, dict) else None
    if not row or not isinstance(candles, list) or len(candles) < 2:
        return "{} is not a valid stock symbol.".format(symbol)

    last = candles[-1]
    prev_close = float(last["close"])
    price = float(row.get("price") or prev_close)
    # A live quote belongs to the session after the last completed candle.
    if abs(price - prev_close) > 1e-9:
        change = price - prev_close
        previous = prev_close
    else:
        previous = float(candles[-2]["close"])
        change = prev_close - previous
    percent_change = 100 * change / previous if previous else 0

    def maybe(name, value, fmt=human_price):
        if value:
            return " | {0}: {1}".format(name, fmt(float(value)))
        return ""

    pe = None
    mcap = None
    if isinstance(metrics, dict):
        valuation = metrics.get("valuation") or {}
        pe = valuation.get("pe")
        mcap = market_cap_dollars(valuation.get("marketCap"))
    if mcap is None and isinstance(profile, dict):
        mcap = market_cap_dollars(profile.get("mcap"))

    response = {
        "name": (profile or {}).get("name") or symbol,
        "change": change,
        "percent_change": percent_change,
        "symbol": (profile or {}).get("ticker") or symbol,
        "price": price,
        "color": "05" if change < 0 else "03",
        "high": last.get("high"),
        "low": last.get("low"),
        "average_volume": maybe("Volume", last.get("volume")),
        "market_cap": maybe("MCAP", mcap),
        "pe_ratio": maybe("P/E", pe, fmt="{:.2f}".format),
    }

    return (
        "{name} ({symbol}) ${price:,.2f} \x03{color}{change:,.2f} ({percent_change:,.2f}%)\x03"
        + (
            " | Day Range: ${low:,.2f} - ${high:,.2f}"
            if response["high"] and response["low"]
            else ""
        )
        + "{pe_ratio}{average_volume}{market_cap}"
    ).format(**response)


if __name__ == "__main__":
    import os, sys

    for arg in sys.argv[1:]:
        print(stock(arg, api_key=os.getenv("EULERPOOL_API_KEY") or os.getenv("KEY")))
