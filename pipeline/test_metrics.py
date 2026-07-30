import numpy as np
from metrics import mae, rmse, directional_accuracy, backtest_return, walkforward_starts


def test_mae_rmse():
    assert abs(mae([1, 2, 3], [1, 2, 5]) - 2 / 3) < 1e-9
    assert abs(rmse([0, 0], [3, 4]) - np.sqrt(12.5)) < 1e-9


def test_directional_accuracy():
    # anchor=10; pred sobe->desce, actual sobe->sobe => 1 acerto de 2
    assert directional_accuracy([11, 10], [11, 12], 10) == 0.5
    # perfeito
    assert directional_accuracy([11, 12, 11], [11, 13, 12], 10) == 1.0


def test_directional_ignores_flat_actual():
    # actual sem movimento => NaN (nada a acertar)
    assert np.isnan(directional_accuracy([11, 12], [10, 10], 10))


def test_backtest_return_correct_direction():
    # comprado, preço sobe: ganho bruto 10% menos custo de ida+volta
    r = backtest_return(1, actual_final=110, anchor=100, cost_bps=5.0)
    assert abs(r - (0.10 - 0.001)) < 1e-9


def test_backtest_return_wrong_direction():
    # comprado, preço cai: perda bruta 10% + custo
    r = backtest_return(1, actual_final=90, anchor=100, cost_bps=5.0)
    assert abs(r - (-0.10 - 0.001)) < 1e-9


def test_backtest_return_short():
    r = backtest_return(-1, actual_final=90, anchor=100, cost_bps=5.0)
    assert abs(r - (0.10 - 0.001)) < 1e-9


def test_walkforward_starts_basic():
    assert walkforward_starts(n=50, val_ratio=0.4, lookback=5, pred_len=5) == [30, 35, 40]


def test_walkforward_starts_empty_when_val_too_short():
    assert walkforward_starts(n=20, val_ratio=0.2, lookback=10, pred_len=5) == []
