"""Cotações via Yahoo Finance chart API (sem dependência extra: usa `requests`)."""
import pandas as pd
import requests

COLS = ["timestamps", "open", "high", "low", "close", "volume", "amount"]


def parse_yahoo_chart(payload):
    """Converte a resposta do endpoint /v8/finance/chart no formato CSV do Kronos."""
    result = payload.get("chart", {}).get("result")
    if not result:
        raise ValueError(f"Yahoo chart sem resultado: {payload.get('chart', {}).get('error')}")

    r = result[0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({
        "timestamps": pd.to_datetime(r["timestamp"], unit="s"),
        "open": q["open"], "high": q["high"], "low": q["low"],
        "close": q["close"], "volume": q["volume"],
    })
    df = df.dropna().sort_values("timestamps").reset_index(drop=True)
    df["amount"] = 0
    return df[COLS]


def fetch_yahoo_daily(symbol, range_="10y", interval="1d"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    resp = requests.get(url, params={"range": range_, "interval": interval},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    resp.raise_for_status()
    return parse_yahoo_chart(resp.json())


def parse_yahoo_search(payload):
    """Converte a resposta do endpoint /v1/finance/search numa lista de candidatos."""
    out = []
    for q in payload.get("quotes", []):
        symbol = q.get("symbol")
        if not symbol:
            continue
        out.append({
            "symbol": symbol,
            "name": q.get("shortname") or q.get("longname") or symbol,
            "exchange": q.get("exchange", ""),
            "type": q.get("quoteType", ""),
        })
    return out


def search_yahoo_symbols(query):
    url = "https://query1.finance.yahoo.com/v1/finance/search"
    resp = requests.get(url, params={"q": query, "quotesCount": 10, "newsCount": 0},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    resp.raise_for_status()
    return parse_yahoo_search(resp.json())
