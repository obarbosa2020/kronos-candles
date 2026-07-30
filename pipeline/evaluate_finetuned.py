"""P5 / Fase 4 — avaliação honesta do Kronos-small fine-tunado (P4).

Walk-forward na cauda de validação (últimos 15%) de cada CSV de futuros usado no
fine-tune, com as mesmas janelas do treino (lookback=128, predict=16). Essa cauda
não entrou no backprop, mas foi usada para escolher o checkpoint (early-stopping) —
não é um teste 100% cego (config não reserva um `test_ratio` separado), então há
leve viés otimista. Documentado aqui, não re-splitado: dado é o dado que tem.

Compara 3 estratégias por bloco: modelo fine-tunado, Kronos-small pré-treinado
(zero-shot, mesma janela) e persistência ('repete último close'). Inclui backtest
simples com custo de transação (corretagem+slippage) via `metrics.backtest_return`.
"""
import sys
import os
import numpy as np
import pandas as pd

KRONOS_DIR = os.path.join(os.path.dirname(__file__), "..", "Kronos")
sys.path.insert(0, os.path.abspath(KRONOS_DIR))
from model import Kronos, KronosTokenizer, KronosPredictor  # noqa: E402
from metrics import mae, rmse, directional_accuracy, backtest_return, walkforward_starts  # noqa: E402

FT_BASE = os.path.join(KRONOS_DIR, "finetune_csv", "finetuned", "coletor_futuros_5min")
DATA_DIR = os.path.join(KRONOS_DIR, "finetune_csv", "data", "futuros")

LOOKBACK = 128
PRED_LEN = 2
VAL_RATIO = 0.15
COST_BPS = 5.0  # ponytail: custo fixo de referência (corretagem+slippage), calibrar por ativo se decidir operar de fato
COLS = ["open", "high", "low", "close", "volume", "amount"]


def load_predictor(tokenizer_path, model_path):
    tok = KronosTokenizer.from_pretrained(tokenizer_path)
    mdl = Kronos.from_pretrained(model_path)
    return KronosPredictor(mdl, tok, device="cpu", max_context=512)


def eval_csv(predictor_ft, predictor_pre, csv_path):
    df = pd.read_csv(csv_path)
    df["timestamps"] = pd.to_datetime(df["timestamps"])
    starts = walkforward_starts(len(df), VAL_RATIO, LOOKBACK, PRED_LEN)
    if not starts:
        return None

    a_close, ft_close, pre_close, p_close = [], [], [], []
    dir_ft, dir_pre, dir_persist = [], [], []
    bt_ft, bt_pre, bt_long = [], [], []
    for s in starts:
        ctx = df.iloc[s:s + LOOKBACK]
        fut = df.iloc[s + LOOKBACK:s + LOOKBACK + PRED_LEN]
        x_df = ctx[COLS].reset_index(drop=True)
        x_ts = ctx["timestamps"].reset_index(drop=True)
        y_ts = fut["timestamps"].reset_index(drop=True)
        anchor = float(ctx["close"].iloc[-1])
        actual = fut["close"].to_numpy(float)
        persist = np.full(PRED_LEN, anchor)

        pred_ft = predictor_ft.predict(df=x_df, x_timestamp=x_ts, y_timestamp=y_ts,
                                        pred_len=PRED_LEN, T=1.0, top_p=0.9, sample_count=1, verbose=False)
        pred_pre = predictor_pre.predict(df=x_df, x_timestamp=x_ts, y_timestamp=y_ts,
                                          pred_len=PRED_LEN, T=1.0, top_p=0.9, sample_count=1, verbose=False)
        ft_c = pred_ft["close"].to_numpy(float)
        pre_c = pred_pre["close"].to_numpy(float)

        a_close += list(actual); ft_close += list(ft_c); pre_close += list(pre_c); p_close += list(persist)

        dir_ft.append(directional_accuracy(ft_c, actual, anchor))
        dir_pre.append(directional_accuracy(pre_c, actual, anchor))
        dir_persist.append(directional_accuracy(persist, actual, anchor))

        actual_final = actual[-1]
        bt_ft.append(backtest_return(1.0 if ft_c[-1] >= anchor else -1.0, actual_final, anchor, COST_BPS))
        bt_pre.append(backtest_return(1.0 if pre_c[-1] >= anchor else -1.0, actual_final, anchor, COST_BPS))
        bt_long.append(backtest_return(1.0, actual_final, anchor, COST_BPS))

    def nanmean(xs):
        xs = [x for x in xs if not np.isnan(x)]
        return float(np.mean(xs)) if xs else float("nan")

    return {
        "blocks": len(starts),
        "mae_ft": mae(ft_close, a_close), "mae_pre": mae(pre_close, a_close), "mae_persist": mae(p_close, a_close),
        "rmse_ft": rmse(ft_close, a_close), "rmse_pre": rmse(pre_close, a_close), "rmse_persist": rmse(p_close, a_close),
        "dir_ft": nanmean(dir_ft), "dir_pre": nanmean(dir_pre), "dir_persist": nanmean(dir_persist),
        "bt_ft": float(np.mean(bt_ft)), "bt_pre": float(np.mean(bt_pre)), "bt_long": float(np.mean(bt_long)),
    }


def main():
    out_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    csvs = [f for f in sorted(os.listdir(DATA_DIR)) if f.endswith("_5min.csv")]
    print("Carregando modelo fine-tunado (P4)...")
    predictor_ft = load_predictor(os.path.join(FT_BASE, "tokenizer", "best_model"),
                                   os.path.join(FT_BASE, "basemodel", "best_model"))
    print("Carregando Kronos-small pré-treinado (zero-shot)...")
    predictor_pre = load_predictor("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-small")

    rows = []
    for f in csvs:
        tk = f.replace("_5min.csv", "")
        print(f"Avaliando {tk}...", flush=True)
        r = eval_csv(predictor_ft, predictor_pre, os.path.join(DATA_DIR, f))
        if r is None:
            print(f"  pulado: cauda de validação curta demais p/ 1 bloco (lookback+predict=144)")
            continue
        r["ativo"] = tk
        rows.append(r)
        print(f"  blocks={r['blocks']} MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f} "
              f"| dir ft={r['dir_ft']:.1%} pre={r['dir_pre']:.1%} | bt ft={r['bt_ft']:+.3%} long={r['bt_long']:+.3%}",
              flush=True)

    out = pd.DataFrame(rows)[["ativo", "blocks", "mae_ft", "mae_pre", "mae_persist",
                               "rmse_ft", "rmse_pre", "rmse_persist",
                               "dir_ft", "dir_pre", "dir_persist", "bt_ft", "bt_pre", "bt_long"]]
    out_path = os.path.join(out_dir, "finetune_eval_resultados.csv")
    out.to_csv(out_path, index=False)
    print("\n=== Fase 4 — avaliação fine-tuned vs pré-treinado vs persistência ===")
    print(out.to_string(index=False))
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    main()
