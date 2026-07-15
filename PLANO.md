# Plano — LLM de Candles (Kronos em CPU)

**Versão canônica.** Revisões substituem este arquivo.

## Objetivo

Treinar um modelo de linguagem sobre dados de bolsa: candles OHLCV são convertidos em tokens discretos por um tokenizador especializado e um Transformer decoder-only é treinado autoregressivamente sobre essas sequências. Tudo em CPU, PC comum.

## Decisão de base: não criar do zero

Projeto adotado: **[Kronos](https://github.com/shiyu-coder/Kronos)** (MIT, AAAI 2026, paper [arXiv:2508.02739](https://arxiv.org/abs/2508.02739)) — já clonado em `./Kronos/`.

É exatamente a ideia proposta:
- **Tokenizador** (BSQ hierárquico) quantiza candles OHLCV contínuos em tokens discretos.
- **Transformer decoder-only** pré-treinado autoregressivamente em 12B+ candles de 45 bolsas.
- Modelos pré-treinados prontos no Hugging Face (`NeoQuasar/Kronos-mini` 4.1M, `Kronos-small` 24.7M, `Kronos-base` 102M).
- Pipeline pronto de fine-tuning em CSV próprio (`Kronos/finetune_csv/`), com chave `device.use_cuda: false` para CPU.

Estratégia: **fine-tuning dos modelos pré-treinados, não pré-treino do zero.** Pré-treinar do zero em CPU é inviável em tempo útil e desnecessário — o pré-treino já foi pago pelos autores. Fine-tune do Kronos-small em CPU com dataset de alguns anos de candles é viável (horas a poucos dias por experimento).

## Fases

### Fase 0 — Ambiente ✅ parcial
- [x] Clonar repositório (`./Kronos/`)
- [ ] Python 3.10+ com venv: `python -m venv .venv`
- [ ] `pip install -r Kronos/requirements.txt` (torch CPU já é o default do pip no Windows)
- [ ] `pip install yfinance` (fonte de dados)
- Critério de saída: `python -c "import torch; print(torch.__version__)"` funciona.

### Fase 1 — Baseline zero-treino (validar o pipeline antes de treinar)
- [ ] Baixar OHLCV de 2–4 ativos (ex.: PETR4.SA, VALE3.SA, BOVA11.SA via yfinance; ou BTC/USDT via Binance para candles intraday abundantes).
- [ ] Rodar `Kronos/examples/prediction_example.py` adaptado com `device="cpu"` e `Kronos-small` pré-treinado, sem nenhum treino.
- [ ] Registrar métricas baseline: MAE do close previsto e taxa de acerto direcional vs. dois baselines burros (random walk e "repete último candle").
- Critério de saída: previsão roda em CPU e temos números de referência. **Se o pré-treinado já for útil, talvez fine-tune nem seja necessário (avaliar antes de seguir).**

### Fase 2 — Dados de treino
- [ ] Formato exigido (CSV): `timestamps, open, high, low, close, volume, amount` (amount pode ser 0).
- [ ] Um CSV por ativo em `Kronos/finetune_csv/data/`. Priorizar frequência com volume de dados: candles de 5min/15min dão ordens de magnitude mais amostras que diário.
- [ ] Split temporal (nunca aleatório): train/val no config yaml (`train_ratio`/`val_ratio`), e reservar o período mais recente fora do CSV para teste walk-forward.
- Critério de saída: CSVs validados (sem gaps grosseiros, sem NaN, ordenados por timestamp).

### Fase 3 — Fine-tuning (CPU)
- [ ] Copiar `Kronos/finetune_csv/configs/config_ali09988_candle-5min.yaml` para um config por experimento. Ajustes para CPU:
  - `device.use_cuda: false`
  - `batch_size: 8–16` (RAM), `accumulation_steps` para compensar
  - `num_workers: 2–4`
  - partir de `Kronos-Tokenizer-base` + `Kronos-small` (24.7M; `Kronos-base` 102M só se o small decepcionar e houver paciência)
  - `lookback_window: 512`, `predict_window` conforme horizonte desejado
  - reduzir épocas na primeira rodada (`tokenizer_epochs: 5`, `basemodel_epochs: 5`) para medir custo/época antes de comprometer dias
- [ ] Rodar: `python Kronos/finetune_csv/train_sequential.py --config <config>` (treina tokenizer → preditor em sequência; sem torchrun, processo único).
- Critério de saída: val loss menor que a do modelo pré-treinado sem fine-tune no mesmo conjunto.

### Fase 4 — Avaliação honesta
- [ ] Walk-forward no período de teste reservado (nunca visto no treino).
- [ ] Métricas: MAE/RMSE do close, acerto direcional, e comparação obrigatória contra os dois baselines burros da Fase 1.
- [ ] Backtest simples com custos de transação realistas (corretagem + slippage). Sem custos, qualquer sinal fraco parece lucrativo.
- Critério de saída: relatório com números. **Regra de decisão: se não bater o baseline "repete último candle" fora da amostra, o modelo não tem sinal — documentar e parar ou mudar abordagem, não torturar hiperparâmetros.**

### Fase 5 — Iteração (somente se a Fase 4 mostrar sinal)
- Mais ativos / mais história / outra frequência de candle.
- `Kronos-base` (102M) se CPU aguentar.
- Estratégia de trading de fato (position sizing, stop) — fora do escopo atual.

## Riscos e limites (registrados de antemão)

- **CPU**: fine-tune viável; pré-treino do zero não. Se um dia quiser do zero, só com `Kronos-mini` (4.1M) e dataset pequeno.
- **Mercado é ruidoso**: o resultado mais provável é o modelo aprender a distribuição dos candles (bom para simulação/cenários) sem edge preditivo lucrativo. O paper mostra ganho em RankIC, não dinheiro fácil.
- **Overfitting temporal**: qualquer validação com embaralhamento aleatório invalida tudo — split sempre cronológico.
- **Isto não é recomendação de investimento**; é um experimento de ML.

## Pendências

| Código | Descrição | Status | Próximo passo |
|--------|-----------|--------|---------------|
| P1 | Criar venv e instalar dependências | executável agora | `python -m venv .venv && .venv\Scripts\pip install -r Kronos\requirements.txt yfinance` |
| P2 | Escolher ativos e frequência dos candles | aguardando decisão do usuário | Definir: ações B3 (diário/15min limitado no yfinance) vs. cripto (5min ilimitado via Binance) |
| P3 | Rodar baseline zero-treino (Fase 1) | bloqueada por P1/P2 | Adaptar `examples/prediction_example.py` para CPU |
