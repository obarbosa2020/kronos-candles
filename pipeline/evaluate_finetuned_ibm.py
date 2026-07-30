"""Avaliação honesta do Kronos-small fine-tunado no IBM (candles diários, Yahoo Finance).

Reusa load_predictor/eval_csv de evaluate_finetuned.py (mesma metodologia da Fase 4: walk-forward
na cauda de validação, fine-tuned vs pré-treinado zero-shot vs persistência, com backtest de custo).
"""
import os
from evaluate_finetuned import load_predictor, eval_csv

KRONOS_DIR = os.path.join(os.path.dirname(__file__), "..", "Kronos")
FT_BASE = os.path.join(KRONOS_DIR, "finetune_csv", "finetuned", "IBM")
CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "IBM", "quotes.csv")


def main():
    print("Carregando modelo fine-tunado (IBM)...")
    predictor_ft = load_predictor(os.path.join(FT_BASE, "tokenizer", "best_model"),
                                   os.path.join(FT_BASE, "basemodel", "best_model"))
    print("Carregando Kronos-small pré-treinado (zero-shot)...")
    predictor_pre = load_predictor("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-small")

    print("Avaliando IBM (candles diários)...")
    r = eval_csv(predictor_ft, predictor_pre, CSV_PATH)
    print(f"blocks={r['blocks']}")
    print(f"MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f}")
    print(f"RMSE ft={r['rmse_ft']:.4f} pre={r['rmse_pre']:.4f} persist={r['rmse_persist']:.4f}")
    print(f"Dir ft={r['dir_ft']:.1%} pre={r['dir_pre']:.1%} persist={r['dir_persist']:.1%}")
    print(f"BT ft={r['bt_ft']:+.3%} pre={r['bt_pre']:+.3%} long={r['bt_long']:+.3%}")

    out_path = os.path.join(os.path.dirname(__file__), "..", "data", "IBM", "finetune_eval_resultados.csv")
    import pandas as pd
    pd.DataFrame([{**r, "ativo": "IBM"}]).to_csv(out_path, index=False)
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    main()
