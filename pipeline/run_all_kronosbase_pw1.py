"""Kronos-base (102,3M) em todos os ativos ja trabalhados, predict_window=1 (nada muito
exigente). Reusa os CSVs ja coletados em data/<TICKER>/quotes.csv (nao refaz fetch no Yahoo)
e os 13 CSVs de futuros B3 ja existentes. Roda tudo em sequencia, 1 processo so, sem
paralelismo (CPU/RAM compartilhados). SPCX fica de fora (historico curto demais).

Nao sobrescreve os resultados historicos do Kronos-small: grava em arquivos novos
  data/<TICKER>/finetune_eval_kronosbase_pw1.csv
  data/kronosbase_pw1_consolidado.csv   (tabela final, todos os ativos)
"""
import os
import subprocess
import sys

import pandas as pd

from baseline import eval_csv as baseline_eval_csv
import evaluate_finetuned as ef

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KRONOS_FT_DIR = os.path.join(ROOT, "Kronos", "finetune_csv")
DATA_ROOT = os.path.join(ROOT, "data")
FUTUROS_DIR = os.path.join(KRONOS_FT_DIR, "data", "futuros")

ASSETS = [
    "IBM", "GOLD", "VIX", "PETR4", "EWZ", "PBR", "BITCOIN", "SP500", "DOWJONES",
    "NASDAQ", "AAPL", "NVDA", "INTC", "TSLA", "AMBEV", "CEMIG", "EMBRAER", "PRIO",
]

CONFIG_TEMPLATE = """# Kronos-base, predict_window=1, {folder}.
data:
  data_path: "../../data/{folder}/quotes.csv"
  lookback_window: 128
  predict_window: 1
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
  exp_name: "{folder}_base_pw1"
  base_path: "./finetuned"
  base_save_path: ""
  finetuned_tokenizer: ""
  tokenizer_save_name: "tokenizer"
  basemodel_save_name: "basemodel"

experiment:
  name: "kronos_{folder_lower}_base_pw1"
  description: "Kronos-base, predict_window=1, {folder}"
  use_comet: false
  train_tokenizer: true
  train_basemodel: true
  skip_existing: false

device:
  use_cuda: false
"""

FUTUROS_CONFIG = """# Kronos-base, predict_window=1, futuros B3 multi-instrumento.
data:
  data_path: "./data/futuros"
  lookback_window: 128
  predict_window: 1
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
  exp_name: "coletor_futuros_5min_base_pw1"
  base_path: "./finetuned"
  base_save_path: ""
  finetuned_tokenizer: ""
  tokenizer_save_name: "tokenizer"
  basemodel_save_name: "basemodel"

experiment:
  name: "kronos_futuros_base_pw1"
  description: "Kronos-base, predict_window=1, futuros B3 multi-instrumento"
  use_comet: false
  train_tokenizer: true
  train_basemodel: true
  skip_existing: false

device:
  use_cuda: false
"""


def run_config(config_text, config_name):
    config_path = os.path.join(KRONOS_FT_DIR, "configs", config_name)
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(config_text)
    subprocess.run([sys.executable, "train_sequential.py", "--config", config_path],
                    cwd=KRONOS_FT_DIR, check=True)


def main():
    ef.PRED_LEN = 1  # patch do global usado por eval_csv/walkforward_starts (LOOKBACK ja e 128)

    print("Carregando Kronos-base pre-treinado (zero-shot, reusado em todos os ativos)...", flush=True)
    predictor_pre = ef.load_predictor("NeoQuasar/Kronos-Tokenizer-base", "NeoQuasar/Kronos-base")

    rows = []
    for folder in ASSETS:
        quotes_path = os.path.join(DATA_ROOT, folder, "quotes.csv")
        if not os.path.exists(quotes_path):
            print(f"[{folder}] pulado: {quotes_path} nao existe.", flush=True)
            continue

        print(f"\n=== {folder} ===", flush=True)
        b = baseline_eval_csv(predictor_pre, quotes_path)
        print(f"  baseline zero-shot: MAE modelo={b['mae_model']:.4f} vs persist={b['mae_persist']:.4f}", flush=True)

        run_config(CONFIG_TEMPLATE.format(folder=folder, folder_lower=folder.lower()),
                    f"config_{folder.lower()}_base_pw1.yaml")

        ft_base = os.path.join(KRONOS_FT_DIR, "finetuned", f"{folder}_base_pw1")
        predictor_ft = ef.load_predictor(os.path.join(ft_base, "tokenizer", "best_model"),
                                          os.path.join(ft_base, "basemodel", "best_model"))
        r = ef.eval_csv(predictor_ft, predictor_pre, quotes_path)
        del predictor_ft
        if r is None:
            print(f"  {folder}: cauda de validacao curta demais.", flush=True)
            continue
        r["ativo"] = folder
        rows.append(r)
        pd.DataFrame([r]).to_csv(os.path.join(DATA_ROOT, folder, "finetune_eval_kronosbase_pw1.csv"), index=False)
        signal = r["mae_ft"] < r["mae_persist"]
        print(f"  blocks={r['blocks']} MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f} "
              f"-> {'BATEU a persistencia' if signal else 'sem sinal'}", flush=True)

    print("\n=== FUTUROS B3 (multi-instrumento) ===", flush=True)
    run_config(FUTUROS_CONFIG, "config_coletor_futuros_5min_base_pw1.yaml")
    ft_base = os.path.join(KRONOS_FT_DIR, "finetuned", "coletor_futuros_5min_base_pw1")
    predictor_ft = ef.load_predictor(os.path.join(ft_base, "tokenizer", "best_model"),
                                      os.path.join(ft_base, "basemodel", "best_model"))
    for f in sorted(os.listdir(FUTUROS_DIR)):
        if not f.endswith("_5min.csv"):
            continue
        tk = f.replace("_5min.csv", "")
        r = ef.eval_csv(predictor_ft, predictor_pre, os.path.join(FUTUROS_DIR, f))
        if r is None:
            print(f"  {tk}: pulado (cauda curta demais).", flush=True)
            continue
        r["ativo"] = tk
        rows.append(r)
        signal = r["mae_ft"] < r["mae_persist"]
        print(f"  {tk}: blocks={r['blocks']} MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} "
              f"persist={r['mae_persist']:.4f} -> {'BATEU a persistencia' if signal else 'sem sinal'}", flush=True)

    out = pd.DataFrame(rows)
    out_path = os.path.join(DATA_ROOT, "kronosbase_pw1_consolidado.csv")
    out.to_csv(out_path, index=False)
    n_signal = int((out["mae_ft"] < out["mae_persist"]).sum()) if len(out) else 0
    print(f"\n=== RESUMO FINAL (Kronos-base, predict_window=1, {len(rows)} ativos) ===", flush=True)
    print(out[["ativo", "blocks", "mae_ft", "mae_pre", "mae_persist"]].to_string(index=False), flush=True)
    print(f"\n{n_signal} de {len(out)} ativos bateram a persistencia em MAE.", flush=True)
    print(f"Salvo em {out_path}", flush=True)


if __name__ == "__main__":
    main()
