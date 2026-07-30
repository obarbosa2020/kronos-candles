import pandas as pd
from candles import ticks_to_candles, sanitize


def _ts(*xs):
    return pd.to_datetime(list(xs), utc=True)


def test_ohlc_and_volume():
    df = pd.DataFrame({
        "ts": _ts("2026-01-01 10:00:00", "2026-01-01 10:01:00", "2026-01-01 10:04:59",
                  "2026-01-01 10:05:30", "2026-01-01 10:06:00"),
        "valor": [100, 110, 90, 105, 108],
        "volume": [1000, 1010, 1020, 1030, 1035],
    })
    out = ticks_to_candles(df, "5min")
    c1, c2 = out.iloc[0], out.iloc[1]
    assert (c1.open, c1.high, c1.low, c1.close) == (100, 110, 90, 90)
    assert (c2.open, c2.high, c2.low, c2.close) == (105, 108, 105, 108)
    assert c1.volume == 0            # first candle has no prior cumulative
    assert c2.volume == 15           # 1035 - 1020
    assert list(out.columns) == ["timestamps", "open", "high", "low", "close", "volume", "amount"]


def test_sanitize_drops_garbage_spikes_and_nonpositive():
    df = pd.DataFrame({
        "ts": _ts("2026-01-01 10:00:00", "2026-01-01 10:01:00", "2026-01-01 10:02:00", "2026-01-01 10:03:00"),
        "valor": [5180.0, 1e9, 5185.0, 0.0],
        "volume": [1, 2, 3, 4],
    })
    kept = sanitize(df)
    assert list(kept["valor"]) == [5180.0, 5185.0]      # 1e9 spike and 0 removed
    out = ticks_to_candles(df, "5min")
    assert out.iloc[0].high < 6000 and out.iloc[0].low > 5000


def test_empty_candles_dropped():
    # gap: no ticks between 10:05 and 10:15 -> no empty candle rows
    df = pd.DataFrame({
        "ts": _ts("2026-01-01 10:00:00", "2026-01-01 10:16:00"),
        "valor": [100, 101],
        "volume": [10, 20],
    })
    out = ticks_to_candles(df, "5min")
    assert len(out) == 2
