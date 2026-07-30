"""P7 — pipeline completo pra 1 ativo do backlog: coleta (Yahoo) -> baseline zero-shot ->
fine-tune Kronos-small -> avaliação honesta. Reusa load_predictor/eval_csv de baseline.py e
evaluate_finetuned.py (mesma metodologia usada no IBM). Salva tudo em data/<PASTA>/ (padrão de
subpasta por ticker).

Uso: python run_asset.py <TICKER_YAHOO> <PASTA> [--range 10y]
"""
import argparse
import os
import subprocess
import sys

import pandas as pd

from yahoo_data import fetch_yahoo_daily
from baseline import load_predictor as load_pretrained, eval_csv as baseline_eval_csv
from evaluate_finetuned import load_predictor as load_ft, eval_csv as ft_eval_csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KRONOS_FT_DIR = os.path.join(ROOT, "Kronos", "finetune_csv")

CONFIG_TEMPLATE = """# Fine-tune CPU do Kronos-small em {ticker}, candles diarios (Yahoo Finance, {range_}).
data:
  data_path: "../../data/{folder}/quotes.csv"
  lookback_window: 128
  predict_window: 2
  max_context: 512
  clip: 5.0
  train_ratio: 0.85
  val_ratio: 0.15
  test_ratio: 0.0

training:
  tokenizer_epochs: 2
  basemodel_epochs: 2
  batch_size: 16
  log_interval: 20
  num_workers: 0
  seed: 42
  tokenizer_learning_rate: 0.0002
  predictor_learning_rate: 0.00002
  adam_beta1: 0.9
  adam_beta2: 0.95
  adam_weight_decay: 0.1
  accumulation_steps: 1

model_paths:
  pretrained_tokenizer: "NeoQuasar/Kronos-Tokenizer-base"
  pretrained_predictor: "NeoQuasar/Kronos-small"
  exp_name: "{folder}"
  base_path: "./finetuned"
  base_save_path: ""
  finetuned_tokenizer: ""
  tokenizer_save_name: "tokenizer"
  basemodel_save_name: "basemodel"

experiment:
  name: "kronos_{folder_lower}"
  description: "Fine-tune Kronos-small em {ticker} (Yahoo Finance)"
  use_comet: false
  train_tokenizer: true
  train_basemodel: true
  skip_existing: false

device:
  use_cuda: false
"""

# mesmos limiares de baseline.py (LOOKBACK=256, PRED_LEN=12, N_BLOCKS=12) e do fine-tune (lookback=128, predict=16)
BASELINE_MIN_CANDLES = (256 + 12) + 12 * 12
FT_LOOKBACK, FT_PREDICT, FT_VAL_RATIO = 128, 2, 0.15


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("yahoo_ticker")
    ap.add_argument("folder")
    ap.add_argument("--range", default="10y")
    args = ap.parse_args()

    data_dir = os.path.join(ROOT, "data", args.folder)
    os.makedirs(data_dir, exist_ok=True)
    quotes_path = os.path.join(data_dir, "quotes.csv")

    print(f"[1/4] Coletando {args.yahoo_ticker} ({args.range})...", flush=True)
    df = fetch_yahoo_daily(args.yahoo_ticker, range_=args.range, interval="1d")
    df.to_csv(quotes_path, index=False)
    print(f"  {len(df)} candles salvos em {quotes_path}", flush=True)

    if len(df) < BASELINE_MIN_CANDLES:
        print(f"  AVISO: só {len(df)} candles (< {BASELINE_MIN_CANDLES} necessários pro baseline "
              f"walk-forward). Histórico curto demais — parando aqui, sem baseline/fine-tune.", flush=True)
        return

    print("[2/4] Baseline zero-shot...", flush=True)
    pretrained = load_pretrained()
    b = baseline_eval_csv(pretrained, quotes_path)
    pd.DataFrame([b]).to_csv(os.path.join(data_dir, "baseline_resultados.csv"), index=False)
    print(f"  MAE modelo={b['mae_model']:.4f} vs persist={b['mae_persist']:.4f} | dir={b['dir_model']:.1%}", flush=True)
    del pretrained

    val_tail = int(len(df) * FT_VAL_RATIO)
    if val_tail < FT_LOOKBACK + FT_PREDICT:
        print(f"  AVISO: cauda de validação ({val_tail} candles) curta demais pro fine-tune "
              f"(min {FT_LOOKBACK + FT_PREDICT}). Parando aqui — só baseline.", flush=True)
        return

    print("[3/4] Fine-tune (tokenizer + basemodel)...", flush=True)
    config_path = os.path.join(KRONOS_FT_DIR, "configs", f"config_{args.folder.lower()}.yaml")
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(CONFIG_TEMPLATE.format(ticker=args.yahoo_ticker, range_=args.range,
                                        folder=args.folder, folder_lower=args.folder.lower()))
    subprocess.run([sys.executable, "train_sequential.py", "--config", config_path],
                    cwd=KRONOS_FT_DIR, check=True)

    print("[4/4] Avaliação honesta...", flush=True)
    ft_base = os.path.join(KRONOS_FT_DIR, "finetuned", args.folder)
    predictor_ft = load_ft(os.path.join(ft_base, "tokenizer", "best_model"),
                            os.path.join(ft_base, "basemodel", "best_model"))
    predictor_pre = load_ft("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-small")
    r = ft_eval_csv(predictor_ft, predictor_pre, quotes_path)
    if r is None:
        print("  cauda de validação curta demais p/ 1 bloco de avaliação.", flush=True)
        return
    pd.DataFrame([{**r, "ativo": args.folder}]).to_csv(
        os.path.join(data_dir, "finetune_eval_resultados.csv"), index=False)
    print(f"  blocks={r['blocks']} MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f}", flush=True)
    print(f"  BT ft={r['bt_ft']:+.3%} pre={r['bt_pre']:+.3%} long={r['bt_long']:+.3%}", flush=True)
    signal = r['mae_ft'] < r['mae_persist']
    print(f"\nVEREDITO: {'bateu a persistencia (investigar mais)' if signal else 'sem sinal (persistencia venceu)'}",
          flush=True)


if __name__ == "__main__":
    main()
