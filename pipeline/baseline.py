"""P3 / Fase 1 — baseline zero-treino do Kronos-small em CPU.

Roda blocos walk-forward na cauda de cada CSV e compara o modelo pré-treinado (sem fine-tune)
contra dois baselines burros: 'repete último close' (persistência) e random walk (direcional=50%).
"""
import sys
import os
import numpy as np
import pandas as pd

KRONOS_DIR = os.path.join(os.path.dirname(__file__), "..", "Kronos")
sys.path.insert(0, os.path.abspath(KRONOS_DIR))
from model import Kronos, KronosTokenizer, KronosPredictor  # noqa: E402
from metrics import mae, rmse, directional_accuracy  # noqa: E402

LOOKBACK = 256
PRED_LEN = 12          # 12 candles de 5min = 1h de horizonte
N_BLOCKS = 12          # blocos não sobrepostos na cauda (região de teste)
COLS = ["open", "high", "low", "close", "volume", "amount"]


def load_predictor():
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
    mdl = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    return KronosPredictor(mdl, tok, device="cpu", max_context=512)


def eval_csv(predictor, csv_path):
    df = pd.read_csv(csv_path)
    df["timestamps"] = pd.to_datetime(df["timestamps"])
    span = LOOKBACK + PRED_LEN
    # blocos na cauda: usa os últimos N_BLOCKS*PRED_LEN candles como teste
    end = len(df)
    starts = [end - span - k * PRED_LEN for k in range(N_BLOCKS)]
    starts = [s for s in starts if s >= 0][::-1]

    m_close, p_close, a_close = [], [], []      # modelo, persistência, real
    dir_model, dir_persist = [], []
    for s in starts:
        ctx = df.iloc[s:s + LOOKBACK]
        fut = df.iloc[s + LOOKBACK:s + LOOKBACK + PRED_LEN]
        x_df = ctx[COLS].reset_index(drop=True)
        pred = predictor.predict(
            df=x_df, x_timestamp=ctx["timestamps"].reset_index(drop=True),
            y_timestamp=fut["timestamps"].reset_index(drop=True),
            pred_len=PRED_LEN, T=1.0, top_p=0.9, sample_count=1, verbose=False)
        anchor = float(ctx["close"].iloc[-1])
        actual = fut["close"].to_numpy(float)
        pc = pred["close"].to_numpy(float)
        persist = np.full(PRED_LEN, anchor)     # 'repete último close'

        m_close += list(pc); p_close += list(persist); a_close += list(actual)
        da_m = directional_accuracy(pc, actual, anchor)
        da_p = directional_accuracy(persist, actual, anchor)
        if not np.isnan(da_m):
            dir_model.append(da_m)
        if not np.isnan(da_p):
            dir_persist.append(da_p)

    return {
        "blocks": len(starts),
        "steps": len(a_close),
        "mae_model": mae(m_close, a_close),
        "mae_persist": mae(p_close, a_close),
        "rmse_model": rmse(m_close, a_close),
        "rmse_persist": rmse(p_close, a_close),
        "dir_model": float(np.mean(dir_model)) if dir_model else float("nan"),
        "dir_persist": float(np.mean(dir_persist)) if dir_persist else float("nan"),
    }


def main():
    data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    csvs = [f for f in sorted(os.listdir(data_dir)) if f.endswith("_5min.csv")]
    print("Carregando Kronos-small (CPU)...")
    predictor = load_predictor()
    rows = []
    for f in csvs:
        tk = f.replace("_5min.csv", "")
        print(f"Avaliando {tk}...")
        r = eval_csv(predictor, os.path.join(data_dir, f))
        r["ativo"] = tk
        rows.append(r)
        print(f"  MAE modelo={r['mae_model']:.4f} vs repete-último={r['mae_persist']:.4f} "
              f"| dir modelo={r['dir_model']:.1%} (RW=50%)")
    out = pd.DataFrame(rows)[["ativo", "blocks", "steps", "mae_model", "mae_persist",
                              "rmse_model", "rmse_persist", "dir_model", "dir_persist"]]
    out_path = os.path.join(data_dir, "baseline_resultados.csv")
    out.to_csv(out_path, index=False)
    print("\n=== Baseline zero-treino (Kronos-small, CPU) ===")
    print(out.to_string(index=False))
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    main()
