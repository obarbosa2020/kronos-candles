"""Converte amostras de ~2-3s do Coletor (cm_sample) em candles OHLCV para o Kronos.

Fonte: coletor_buffer_profit.db (tabela cm_sample: ts_utc, ticker, valor, volume cumulativo).
Saída: CSV com colunas timestamps, open, high, low, close, volume, amount (formato exigido pelo Kronos).
"""
import sqlite3
import pandas as pd

PROFIT_DB = (r"C:\Users\obarb\Documents\Projetos\Coletor\Parceiro\dist"
             r"\coletor-parceiro-node-joao-012\coletor_buffer_profit.db")


def sanitize(df):
    """Remove valores não-positivos e spikes grosseiros (lixo ~1e9, zeros) via banda de mediana.
    # ponytail: banda [0.5*med, 2*med] pega lixo 5 ordens de grandeza fora sem clipar movimento real
    # (<±5% intraday nesses ativos em 40 dias). Se um ativo mover >2x na janela, apertar a banda.
    """
    df = df[df["valor"] > 0]
    med = df["valor"].median()
    return df[(df["valor"] >= 0.5 * med) & (df["valor"] <= 2 * med)]


def ticks_to_candles(df, freq="5min"):
    """df: colunas ts (datetime tz-aware), valor (preço), volume (cumulativo, pode ter NaN).
    Retorna DataFrame de candles OHLCV no formato do Kronos."""
    df = sanitize(df).sort_values("ts").set_index("ts")
    price = df["valor"].resample(freq)
    out = pd.DataFrame({
        "open": price.first(),
        "high": price.max(),
        "low": price.min(),
        "close": price.last(),
    })
    # volume por candle = delta do volume cumulativo entre candles (não intra-candle)
    cum_last = df["volume"].resample(freq).last().ffill()
    out["volume"] = cum_last.diff().clip(lower=0).fillna(0)
    out["amount"] = 0.0
    out = out.dropna(subset=["open", "high", "low", "close"])  # descarta candles sem negócio
    out.index.name = "timestamps"
    return out.reset_index()[["timestamps", "open", "high", "low", "close", "volume", "amount"]]


def load_ticks(ticker, db=PROFIT_DB):
    con = sqlite3.connect(db)
    try:
        df = pd.read_sql_query(
            "SELECT ts_utc, valor, volume FROM cm_sample "
            "WHERE ticker=? AND valor IS NOT NULL ORDER BY ts_utc",
            con, params=[ticker])
    finally:
        con.close()
    df["ts"] = pd.to_datetime(df["ts_utc"], utc=True, format="ISO8601")
    return df[["ts", "valor", "volume"]]


def build_csv(ticker, out_path, freq="5min", db=PROFIT_DB):
    candles = ticks_to_candles(load_ticks(ticker, db), freq)
    candles.to_csv(out_path, index=False)
    return candles


if __name__ == "__main__":
    import sys
    tk = sys.argv[1] if len(sys.argv) > 1 else "WINQ26"
    c = build_csv(tk, f"{tk}_5min.csv")
    print(f"{tk}: {len(c)} candles -> {tk}_5min.csv")
    print(c.head())
