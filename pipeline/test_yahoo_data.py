from yahoo_data import parse_yahoo_chart, parse_yahoo_search


def _payload(timestamps, opens, highs, lows, closes, volumes):
    return {
        "chart": {
            "result": [{
                "timestamp": timestamps,
                "indicators": {"quote": [{
                    "open": opens, "high": highs, "low": lows,
                    "close": closes, "volume": volumes,
                }]},
            }],
            "error": None,
        }
    }


def test_parse_yahoo_chart_basic():
    payload = _payload(
        [1609770600, 1609857000],
        [130.0, 131.0], [132.0, 133.0], [129.0, 130.5], [131.5, 132.5],
        [1000, 2000],
    )
    df = parse_yahoo_chart(payload)
    assert list(df.columns) == ["timestamps", "open", "high", "low", "close", "volume", "amount"]
    assert len(df) == 2
    assert df["close"].tolist() == [131.5, 132.5]
    assert (df["amount"] == 0).all()


def test_parse_yahoo_chart_drops_null_rows():
    # dia sem pregão: Yahoo retorna None em todos os campos daquele timestamp
    payload = _payload(
        [1609770600, 1609857000, 1609943400],
        [130.0, None, 133.0], [132.0, None, 135.0], [129.0, None, 132.0],
        [131.5, None, 134.5], [1000, None, 3000],
    )
    df = parse_yahoo_chart(payload)
    assert len(df) == 2
    assert df["close"].tolist() == [131.5, 134.5]


def test_parse_yahoo_chart_sorted_by_time():
    payload = _payload(
        [1609857000, 1609770600],
        [131.0, 130.0], [133.0, 132.0], [130.5, 129.0], [132.5, 131.5],
        [2000, 1000],
    )
    df = parse_yahoo_chart(payload)
    assert df["timestamps"].is_monotonic_increasing
    assert df["close"].tolist() == [131.5, 132.5]


def test_parse_yahoo_chart_empty_result_raises():
    payload = {"chart": {"result": None, "error": {"description": "No data found"}}}
    try:
        parse_yahoo_chart(payload)
        assert False, "deveria levantar erro"
    except ValueError:
        pass


def test_parse_yahoo_search_basic():
    payload = {"quotes": [
        {"symbol": "PETR4.SA", "shortname": "PETROBRAS PN", "exchange": "SAO", "quoteType": "EQUITY"},
        {"symbol": "AAPL", "longname": "Apple Inc.", "exchange": "NMS", "quoteType": "EQUITY"},
    ]}
    results = parse_yahoo_search(payload)
    assert results == [
        {"symbol": "PETR4.SA", "name": "PETROBRAS PN", "exchange": "SAO", "type": "EQUITY"},
        {"symbol": "AAPL", "name": "Apple Inc.", "exchange": "NMS", "type": "EQUITY"},
    ]


def test_parse_yahoo_search_falls_back_to_symbol_when_no_name():
    payload = {"quotes": [{"symbol": "GC=F", "exchange": "CMX", "quoteType": "FUTURE"}]}
    results = parse_yahoo_search(payload)
    assert results[0]["name"] == "GC=F"


def test_parse_yahoo_search_skips_entries_without_symbol():
    payload = {"quotes": [{"shortname": "no symbol here"}, {"symbol": "IBM", "shortname": "IBM"}]}
    results = parse_yahoo_search(payload)
    assert len(results) == 1
    assert results[0]["symbol"] == "IBM"


def test_parse_yahoo_search_empty_quotes():
    assert parse_yahoo_search({"quotes": []}) == []
    assert parse_yahoo_search({}) == []
