"""Baseline zero-treino do Kronos-small em CPU, ativo IBM (candles diários, Yahoo Finance).

Reusa load_predictor/eval_csv de baseline.py (mesma metodologia: 12 blocos walk-forward
de 12 candles na cauda, lookback=256). Aqui 1 candle = 1 dia, não 5min.
"""
import os
from baseline import load_predictor, eval_csv

CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "IBM", "quotes.csv")


def main():
    print("Carregando Kronos-small (CPU)...")
    predictor = load_predictor()
    print("Avaliando IBM (candles diários)...")
    r = eval_csv(predictor, CSV_PATH)
    print(f"blocks={r['blocks']} steps={r['steps']}")
    print(f"MAE modelo={r['mae_model']:.4f} vs repete-último={r['mae_persist']:.4f}")
    print(f"RMSE modelo={r['rmse_model']:.4f} vs repete-último={r['rmse_persist']:.4f}")
    print(f"Dir. modelo={r['dir_model']:.1%} vs repete-último={r['dir_persist']:.1%} (RW=50%)")
    out_path = os.path.join(os.path.dirname(__file__), "..", "data", "IBM", "baseline_resultados.csv")
    import pandas as pd
    pd.DataFrame([r]).to_csv(out_path, index=False)
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    main()
