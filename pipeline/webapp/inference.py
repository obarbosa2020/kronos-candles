"""Inferencia real (fora da amostra) com um modelo Kronos ja fine-tunado: descobre quais
runs de treino existem por ativo (lendo os configs YAML gerados pelo pipeline) e projeta os
proximos N candles a partir do fim dos dados coletados. Isso e um teste academico - ver
disclaimer na pagina/no retorno da API, nao e recomendacao de investimento.
"""
import os
import re
import sys

import pandas as pd
import yaml

KRONOS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Kronos")
sys.path.insert(0, KRONOS_DIR)
from model import Kronos, KronosTokenizer, KronosPredictor  # noqa: E402

MODEL_LABELS = {
    "NeoQuasar/Kronos-mini": "Mini (4,1M)",
    "NeoQuasar/Kronos-small": "Small (24,7M)",
    "NeoQuasar/Kronos-base": "Base (102,3M)",
}
COLS = ["open", "high", "low", "close", "volume", "amount"]

_QUOTES_RE = re.compile(r"data[\\/]([^\\/]+)[\\/]quotes\.csv$", re.IGNORECASE)


def parse_asset_folder_from_data_path(data_path):
    """Extrai a pasta do ativo (`data/<PASTA>/quotes.csv`); None se nao seguir esse padrao
    (ex.: dataset multi-instrumento dos futuros B3, que aponta pra um diretorio)."""
    m = _QUOTES_RE.search(data_path)
    return m.group(1) if m else None


def synthetic_future_timestamps(last_timestamps, n):
    """Projeta `n` timestamps futuros a partir do delta mediano observado (cadencia real dos
    dados, seja diaria ou intradiaria) - aproximacao, nao segue calendario de feriados/pregao."""
    ts = pd.DatetimeIndex(last_timestamps)
    deltas = ts.to_series().diff().dropna()
    delta = deltas.median()
    return pd.DatetimeIndex([ts[-1] + delta * (i + 1) for i in range(n)])


def discover_runs(configs_dir, finetuned_dir):
    """Varre os configs YAML gerados e retorna {pasta_do_ativo: [runs treinados, mais recente primeiro]}."""
    by_asset = {}
    for fn in os.listdir(configs_dir):
        if not fn.endswith(".yaml"):
            continue
        with open(os.path.join(configs_dir, fn), "r", encoding="utf-8") as f:
            try:
                cfg = yaml.safe_load(f)
            except yaml.YAMLError:
                continue
        if not cfg:
            continue
        folder = parse_asset_folder_from_data_path(cfg.get("data", {}).get("data_path", ""))
        if not folder:
            continue
        exp_name = cfg.get("model_paths", {}).get("exp_name")
        if not exp_name:
            continue
        tok_path = os.path.join(finetuned_dir, exp_name, "tokenizer", "best_model")
        model_path = os.path.join(finetuned_dir, exp_name, "basemodel", "best_model")
        if not (os.path.isdir(tok_path) and os.path.isdir(model_path)):
            continue
        trained_at = os.path.getmtime(model_path)
        predictor_id = cfg.get("model_paths", {}).get("pretrained_predictor", "")
        run = {
            "exp_name": exp_name,
            "model_id": predictor_id,
            "model_label": MODEL_LABELS.get(predictor_id, predictor_id),
            "predict_window": cfg.get("data", {}).get("predict_window"),
            "lookback_window": cfg.get("data", {}).get("lookback_window"),
            "trained_at": trained_at,
            "tokenizer_path": tok_path,
            "model_path": model_path,
        }
        by_asset.setdefault(folder, []).append(run)

    for runs in by_asset.values():
        runs.sort(key=lambda r: r["trained_at"], reverse=True)
    return by_asset


def run_inference(run, quotes_path, cycles, context_len=40):
    """Roda a previsao real (fora da amostra) a partir do fim de `quotes_path`, usando o
    lookback_window da run escolhida como contexto e projetando `cycles` candles a frente."""
    df = pd.read_csv(quotes_path)
    df["timestamps"] = pd.to_datetime(df["timestamps"])

    lookback = run["lookback_window"] or 128
    ctx = df.iloc[-lookback:]
    x_df = ctx[COLS].reset_index(drop=True)
    x_ts = ctx["timestamps"].reset_index(drop=True)
    y_ts = synthetic_future_timestamps(ctx["timestamps"], cycles)

    tok = KronosTokenizer.from_pretrained(run["tokenizer_path"])
    mdl = Kronos.from_pretrained(run["model_path"])
    predictor = KronosPredictor(mdl, tok, device="cpu", max_context=512)
    pred = predictor.predict(df=x_df, x_timestamp=x_ts, y_timestamp=pd.Series(y_ts),
                              pred_len=cycles, T=1.0, top_p=0.9, sample_count=1, verbose=False)

    context_tail = df.iloc[-context_len:]
    return {
        "context_timestamps": context_tail["timestamps"].dt.strftime("%Y-%m-%d %H:%M").tolist(),
        "context_open": context_tail["open"].tolist(),
        "context_high": context_tail["high"].tolist(),
        "context_low": context_tail["low"].tolist(),
        "context_close": context_tail["close"].tolist(),
        "pred_timestamps": [t.strftime("%Y-%m-%d %H:%M") for t in y_ts],
        "pred_open": pred["open"].tolist(),
        "pred_high": pred["high"].tolist(),
        "pred_low": pred["low"].tolist(),
        "pred_close": pred["close"].tolist(),
    }
