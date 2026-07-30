import pandas as pd

from inference import parse_asset_folder_from_data_path, synthetic_future_timestamps


def test_parse_asset_folder_from_data_path_relative():
    assert parse_asset_folder_from_data_path("../../data/IBM/quotes.csv") == "IBM"


def test_parse_asset_folder_from_data_path_case_insensitive_quotes_name():
    assert parse_asset_folder_from_data_path("../../data/AMBEV/quotes.csv") == "AMBEV"


def test_parse_asset_folder_from_data_path_rejects_directory_paths():
    # dataset multi-instrumento (futuros B3): nao segue o padrao 1 ativo = 1 CSV
    assert parse_asset_folder_from_data_path("./data/futuros") is None


def test_parse_asset_folder_from_data_path_rejects_non_quotes_csv():
    assert parse_asset_folder_from_data_path("./data/WINQ26_5min.csv") is None


def test_synthetic_future_timestamps_daily_cadence():
    ts = pd.to_datetime(["2026-07-27", "2026-07-28", "2026-07-29"])
    future = synthetic_future_timestamps(ts, 3)
    assert list(future) == list(pd.to_datetime(["2026-07-30", "2026-07-31", "2026-08-01"]))


def test_synthetic_future_timestamps_uses_median_delta():
    # cadencia irregular (fins de semana pulados) - delta mediano deve ser 1 dia
    ts = pd.to_datetime(["2026-07-23", "2026-07-24", "2026-07-27", "2026-07-28"])  # sex, seg pula fds
    future = synthetic_future_timestamps(ts, 2)
    assert (future[1] - future[0]) == pd.Timedelta(days=1)
