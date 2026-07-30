"""Teste piloto: Kronos-base (102,3M) em vez de Kronos-small (24,7M), 1 ativo só
(WINQ26 - mini-indice Bovespa futuro, ja coletado em Kronos/finetune_csv/data/futuros/).
Mesma metodologia da Fase 4 (baseline zero-shot -> fine-tune -> avaliacao honesta vs
persistencia), so trocando o modelo pre-treinado. Nao segue o padrao de subpasta por
ticker (e um teste pontual, nao um ativo novo do backlog).
"""
import os
import subprocess
import sys

import pandas as pd

from baseline import eval_csv as baseline_eval_csv
from evaluate_finetuned import load_predictor as load_ft, eval_csv as ft_eval_csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KRONOS_FT_DIR = os.path.join(ROOT, "Kronos", "finetune_csv")
DATA_CSV = os.path.join(KRONOS_FT_DIR, "data", "futuros", "WINQ26_5min.csv")
OUT_DIR = os.path.join(ROOT, "data")
EXP_NAME = "WINQ26_base_test"

CONFIG = f"""# Teste piloto Kronos-base em WINQ26 (mini-indice Bovespa).
data:
  data_path: "./data/futuros/WINQ26_5min.csv"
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
  pretrained_predictor: "NeoQuasar/Kronos-base"
  exp_name: "{EXP_NAME}"
  base_path: "./finetuned"
  base_save_path: ""
  finetuned_tokenizer: ""
  tokenizer_save_name: "tokenizer"
  basemodel_save_name: "basemodel"

experiment:
  name: "kronos_winq26_base_test"
  description: "Teste piloto Kronos-base (102.3M) em WINQ26"
  use_comet: false
  train_tokenizer: true
  train_basemodel: true
  skip_existing: false

device:
  use_cuda: false
"""


def main():
    print("[1/3] Baseline zero-shot (Kronos-base, sem fine-tune)...", flush=True)
    predictor_pre = load_ft("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-base")
    b = baseline_eval_csv(predictor_pre, DATA_CSV)
    pd.DataFrame([b]).to_csv(os.path.join(OUT_DIR, "winq26_kronosbase_baseline.csv"), index=False)
    print(f"  MAE modelo={b['mae_model']:.4f} vs persist={b['mae_persist']:.4f} | dir={b['dir_model']:.1%}", flush=True)
    del predictor_pre

    print("[2/3] Fine-tune Kronos-base (tokenizer + basemodel)...", flush=True)
    config_path = os.path.join(KRONOS_FT_DIR, "configs", "config_winq26_base.yaml")
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(CONFIG)
    subprocess.run([sys.executable, "train_sequential.py", "--config", config_path],
                    cwd=KRONOS_FT_DIR, check=True)

    print("[3/3] Avaliacao honesta (fine-tuned vs pre-treinado vs persistencia)...", flush=True)
    ft_base = os.path.join(KRONOS_FT_DIR, "finetuned", EXP_NAME)
    predictor_ft = load_ft(os.path.join(ft_base, "tokenizer", "best_model"),
                            os.path.join(ft_base, "basemodel", "best_model"))
    predictor_pre = load_ft("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-base")
    r = ft_eval_csv(predictor_ft, predictor_pre, DATA_CSV)
    if r is None:
        print("  cauda de validacao curta demais p/ 1 bloco de avaliacao.", flush=True)
        return
    pd.DataFrame([{**r, "ativo": "WINQ26_kronosbase"}]).to_csv(
        os.path.join(OUT_DIR, "winq26_kronosbase_eval.csv"), index=False)
    print(f"  blocks={r['blocks']} MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f}", flush=True)
    print(f"  BT ft={r['bt_ft']:+.3%} pre={r['bt_pre']:+.3%} long={r['bt_long']:+.3%}", flush=True)
    signal = r['mae_ft'] < r['mae_persist']
    print(f"\nVEREDITO: {'bateu a persistencia (investigar mais)' if signal else 'sem sinal (persistencia venceu)'}",
          flush=True)


if __name__ == "__main__":
    main()
