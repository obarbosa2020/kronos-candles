"""Métricas do baseline: erro de preço e acerto direcional."""
import numpy as np


def mae(pred, actual):
    return float(np.mean(np.abs(np.asarray(pred, float) - np.asarray(actual, float))))


def rmse(pred, actual):
    return float(np.sqrt(np.mean((np.asarray(pred, float) - np.asarray(actual, float)) ** 2)))


def directional_accuracy(pred_close, actual_close, anchor):
    """Fração de passos em que o sinal do movimento previsto bate com o real.
    anchor = último close conhecido (início da série). Ignora passos de movimento real nulo."""
    p = np.diff(np.r_[anchor, np.asarray(pred_close, float)])
    a = np.diff(np.r_[anchor, np.asarray(actual_close, float)])
    mask = a != 0
    if mask.sum() == 0:
        return float("nan")
    return float(np.mean(np.sign(p[mask]) == np.sign(a[mask])))


def backtest_return(direction, actual_final, anchor, cost_bps=5.0):
    """Retorno líquido de uma trade: entra na `direction` (+1 compra/-1 venda) em `anchor`,
    fecha em `actual_final`, paga custo de ida+volta em bps do anchor (corretagem+slippage)."""
    gross = direction * (actual_final - anchor) / anchor
    cost = 2 * cost_bps / 10000.0
    return float(gross - cost)


def walkforward_starts(n, val_ratio, lookback, pred_len):
    """Índices de início de blocos não sobrepostos dentro da cauda de validação (últimos
    `val_ratio` da série), cada um com `lookback` de contexto + `pred_len` de horizonte."""
    val_start = int(n * (1 - val_ratio))
    span = lookback + pred_len
    return list(range(val_start, n - span + 1, pred_len))
