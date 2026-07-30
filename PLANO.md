# Plano — LLM de Candles (Kronos em CPU)

**Versão canônica.** Revisões substituem este arquivo.

## Objetivo

Fine-tune do Kronos-small (tokenizador BSQ + Transformer decoder-only, [Kronos](https://github.com/shiyu-coder/Kronos)) em CPU, sobre candles OHLCV de diversos ativos, para avaliar se produz sinal preditivo exploitável. Estratégia: fine-tune do pré-treinado, nunca pré-treino do zero (inviável em CPU).

## Padrão do projeto — organização por ticker (permanente)

Todo ativo processado usa subpasta nomeada pelo ticker:

```
data/<TICKER>/{quotes.csv, baseline_resultados.csv, finetune_eval_resultados.csv}
Kronos/finetune_csv/configs/config_<ticker_lower>.yaml   (data_path: ../../data/<TICKER>/quotes.csv, exp_name: <TICKER>)
Kronos/finetune_csv/finetuned/<TICKER>/{tokenizer,basemodel}/best_model
```

Pipeline único para qualquer ativo novo: `pipeline/run_asset.py <ticker_yahoo> <PASTA>` (coleta via Yahoo Finance → baseline zero-shot → fine-tune → avaliação honesta, 1 chamada). Confirmar ticker ao vivo na Yahoo antes de usar (já houve mudança: Embraer é `EMBJ3.SA`, não `EMBR3.SA`). Usar `range_="10y"` na coleta — `range="max"` retorna dado grosseiro mesmo pedindo `interval=1d`.

## Regra de decisão (aplicada em todo experimento)

Se o MAE fine-tunado não bater "repete último candle" fora da amostra → sem sinal, documentar e parar. Não torturar hiperparâmetros. Backtest positivo isolado não é evidência de sinal (pode ser deriva de preço no período, não skill do modelo).

## Conclusão consolidada — projeto encerrado, sem sinal em nenhum ativo

Testados: 11 futuros B3 (multi-instrumento) + 18 ativos individuais (IBM, Gold, VIX, PETR4, EWZ, PBR, Bitcoin, S&P500, Dow Jones, Nasdaq, Apple, Nvidia, Intel, Tesla, Ambev, Cemig, Embraer, PRIO), em duas configurações de horizonte (`predict_window=16` e depois `=2`). **Em nenhum caso o fine-tuned bateu a persistência em MAE.** Encurtar o horizonte não destrava sinal — só torna a persistência ainda mais difícil de bater (ex.: DI1Q26 acertou 100% da direção em 57 blocos e ainda perdeu em MAE, porque o passo real é pequeno demais). Conclusão: Kronos-small fine-tunado em CPU, nessa config (lookback=128, 2 épocas, ~2500 candles), não produz edge preditivo lucrativo em nenhuma classe de ativo testada. Retomar só com mudança real de abordagem (mais dados, outro modelo, position sizing), não com re-tuning.

**Teste piloto Kronos-base (102,3M, vs 24,7M do Kronos-small) em WINQ26** (mini-índice Bovespa,
`pipeline/run_winq26_base_test.py`, log `pipeline/run_WINQ26_kronosbase.log`): fine-tune levou só
50,5 min em CPU (viável). Resultado: blocks=61, MAE ft=218,42 vs pré=197,51 vs persist=**149,59** —
**mesmo veredito, sem sinal.** Confirma que o tamanho do modelo não era o gargalo; não justifica
escalar Kronos-base pros demais ativos.

## Painel web de controle

`pipeline/webapp/server.py` (stdlib `http.server`, sem dependências novas) — abre em
`http://127.0.0.1:8765`. Roda `python pipeline/webapp/server.py` (abre o navegador sozinho).
Controla: seleção de ativos (lista + toggle "recoletar"), modelo Kronos (mini/small/base),
predict_window/lookback/épocas, start/stop, barra de progresso por fase (coleta → baseline →
tokenizer → basemodel → avaliação) com ETA, progresso do lote completo com ETA, log ao vivo e
tabela de resultados (MAE ft/pré/persist + veredito). **Não iniciar um lote pelo painel enquanto
outro batch já estiver rodando em background** (ex.: o lote atual de Kronos-base/predict_window=1)
— competem pela mesma CPU/RAM.

Também tem tela de **adicionar ativo**: busca por nome/ticker na API de search do Yahoo Finance
(`/api/search`), escolha do resultado, sugestão automática de nome de pasta (editável), e coleta
sob demanda de 10 anos de histórico (`/api/add_asset`) — só recoleta se ainda não tiver dado
salvo, a menos que marque "recoletar". Mapeamento ticker→pasta de ativos adicionados assim persiste
em `pipeline/webapp/custom_assets.json` (mesclado com a lista fixa a cada início do servidor).

Mais 3 telas/recursos (2026-07-30):
- **Ajuda** (botão "❓ Ajuda" no topo): modal (`<dialog>` nativo) explicando pra que serve, como
  usar e a consequência de cada controle do painel.
- **Atualizar Kronos** (card dedicado): `git fetch`/`git pull --ff-only` no repo `Kronos/` (upstream
  `shiyu-coder/Kronos` no GitHub) via `pipeline/webapp/kronos_update.py` (testado, TDD). Recusa
  atualizar se houver arquivos rastreados modificados sem commit (protege as edições feitas em
  `finetune_base_model.py`/`finetune_tokenizer.py` pro multi-instrumento) — nunca descarta
  mudança local sozinho, só reporta e pede resolução manual.
- **Inferência** (`/infer`, botão "🔮 Inferência" no topo): projeta candles futuros de verdade
  (fora da amostra, além do fim dos dados coletados) usando um modelo já treinado.
  `pipeline/webapp/inference.py` (testado, TDD) descobre automaticamente, lendo os configs YAML
  gerados, todos os runs treinados por ativo (`Kronos/finetune_csv/finetuned/`); quando há mais de
  1 (ex.: IBM já tem Small/pw2 e Base/pw1), a tela deixa escolher, com o mais recente pré-selecionado.
  Datas futuras são estimadas pelo delta mediano da cadência real dos dados (aproximação, não segue
  calendário de feriados/pregão). **Sempre mostra aviso fixo**: projeto acadêmico, sem sinal
  preditivo confiável encontrado em nenhum ativo testado, não é recomendação de investimento.
  Gráfico mostra candles OHLC de verdade (verde/vermelho, histórico sólido + previsão translúcida
  separada por linha tracejada), não um gráfico de linha.

## Publicação — issoai.com/kronos (plano, nada executado ainda)

**Pedido em 2026-07-30.** Pergunta respondida: **sim, dá pra publicar landing + painel em
issoai.com mantendo todo processamento (fine-tune, inferência) rodando só nesta máquina local** —
o padrão já usado por outros projetos do portfólio (`dedoduro`, `prumo-tunel`) é exatamente esse:
**túnel SSH reverso** desta máquina até o VPS (sem abrir porta de entrada aqui, funciona atrás de
NAT/roteador doméstico), nginx no VPS como único rosto público com HTTPS (certbot) e Basic Auth na
rota do painel (o painel dispara treinos e lê arquivos locais — não pode ficar aberto sem senha).
Vantagem adicional: Tailscale/ngrok/Cloudflare Tunnel foram descartados deliberadamente neste
portfólio (ver `VPS/vps.md`), então o túnel SSH reverso reaproveita infra já existente, sem
dependência nova.

**Arquitetura:**
```
issoai.com/kronos        -> landing estática (PT/EN/ES), dropada em VPS/landing/public/kronos/
issoai.com/kronos/app    -> nginx (Basic Auth) --túnel SSH reverso--> painel local :8765
                             (processamento continua 100% nesta máquina)
```

**Já preparado nesta sessão** (`pipeline/webapp/deploy/`, ver `README.md` da pasta — nada disso foi
executado contra o VPS/GitHub ainda):
- `deploy.ps1` — driver PowerShell (SSH anti-stall: `-n`, `BatchMode=yes`, `ConnectTimeout`, dry-run
  por padrão) que copia a landing + config de nginx pro VPS e recarrega.
- `kronos_tunnel_keepalive.ps1` — mantém o túnel reverso vivo, reconecta sozinho.
- `nginx-kronos.conf` — `location /kronos` (estático) + `/kronos/app` (proxy + Basic Auth).
- `authorized_keys_snippet.txt` — chave restrita (`restrict,port-forwarding,permitlisten=`), sem
  shell, só o encaminhamento.
- `landing/index.html` — landing acessível e trilíngue (PT/EN/ES, troca client-side persistida em
  `localStorage`, mesmo padrão do `VPS/landing/lib/i18n.ts`), com o mesmo aviso de "não é
  recomendação de investimento" e link pro painel + pro repo GitHub (placeholder até o repo existir).
  Skip-link, `aria-pressed` no seletor de idioma, testado visualmente (PT e EN) via Playwright.
- `.gitignore` da raiz já cobre `Kronos/` (clone upstream), `data/`, `.venv/`, logs e
  `custom_assets.json` — repo já bem próximo de "pronto pra ser público", falta revisão final.
- Ponteiros atualizados em `Gerente/PORTFOLIO.md` e `Gerente/STATUS.md` (status real do
  experimento + este plano referenciado).

**Passos manuais que faltam** (mudam sistema compartilhado — só com autorização explícita antes de
cada um, não em lote):
1. Criar usuário restrito `kronos-tunnel` no VPS (sem shell) + colar a chave pública gerada aqui.
2. Gerar senha do Basic Auth (`htpasswd`) pra `/kronos/app`.
3. Rodar `deploy.ps1 -Apply` com o host/usuário reais do VPS.
4. Rodar `kronos_tunnel_keepalive.ps1` nesta máquina (idealmente via Agendador de Tarefas, iniciar
   no login) — só depois disso o túnel fica de pé.
5. Certbot pro domínio (HTTPS obrigatório antes de "produção" — HTTP puro só em preview).
6. Criar o repositório público no GitHub (revisão final do `.gitignore` antes do 1º push).
7. Registrar o serviço em `VPS/Script.MD` + `VPS/README.md` + `Gerente/INFRA.md` **no mesmo lote**
   do deploy real (regra fixa do portfólio — não pular, não fazer depois).
8. Se virar "produto" formal: manual em 3 níveis (Usuário/Operação/Técnico, `Gerente/PADROES.md
   §14`) — ainda não feito, não bloqueia a publicação inicial.

**Acessibilidade:** já em conformidade com `Gerente/PADROES.md §12` no que foi testado (rótulos em
todo controle, `aria-live` nos status, `<dialog>` nativo com foco/Escape, skip-link e navegação por
teclado na landing) — antes de ir ao ar de verdade, validar a navegação completa só por teclado +
leitor de tela (NVDA/Narrator) em toda a superfície (painel + `/infer` + landing).

## Riscos e limites

- CPU: fine-tune viável; pré-treino do zero não.
- Mercado ruidoso: resultado esperado é o modelo aprender a distribuição dos candles, não um edge.
- Split sempre cronológico — nunca embaralhar.
- Não é recomendação de investimento; é experimento de ML.

## Pendências

| Código | Descrição | Status | Próximo passo |
|---|---|---|---|
| P9 | Retomar SpaceX (SPCX) quando tiver mais histórico de pregão | aguarda evento externo | `data/SPCX/quotes.csv` tem só 31 candles (até 27/07/2026). Rodar `python pipeline/run_asset.py SPCX SPCX` quando acumular ~7+ meses de pregão (baseline precisa 412 candles, fine-tune 144 na cauda de validação). |

Nenhuma outra pendência de execução aberta. Padrão de subpasta por ticker (acima) continua valendo para qualquer ativo futuro.
