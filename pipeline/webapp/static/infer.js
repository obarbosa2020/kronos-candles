const assetSelect = document.getElementById("infer-asset");
const runSelect = document.getElementById("infer-run");
const runHint = document.getElementById("infer-run-hint");
const cyclesInput = document.getElementById("infer-cycles");
const statusEl = document.getElementById("infer-status");
const btnRun = document.getElementById("btn-infer-run");
const tableBody = document.getElementById("infer-table-body");
const chartWrap = document.getElementById("infer-chart-wrap");

let ASSETS = [];

function fmtDate(epochSeconds) {
  return new Date(epochSeconds * 1000).toLocaleString("pt-BR");
}

function populateRuns(folder) {
  const asset = ASSETS.find((a) => a.folder === folder);
  runSelect.innerHTML = "";
  if (!asset || !asset.runs.length) {
    runHint.textContent = "Nenhum modelo treinado encontrado pra este ativo.";
    return;
  }
  asset.runs.forEach((r, i) => {
    const opt = document.createElement("option");
    opt.value = r.exp_name;
    opt.textContent = `${r.model_label} · predict_window=${r.predict_window} · lookback=${r.lookback_window} · treinado em ${fmtDate(r.trained_at)}`;
    if (i === 0) opt.selected = true;
    runSelect.appendChild(opt);
  });
  runHint.textContent = asset.runs.length > 1
    ? `${asset.runs.length} modelos disponíveis pra este ativo — o mais recente vem selecionado.`
    : "";
}

async function loadAssets() {
  const res = await fetch("api/infer/assets");
  const data = await res.json();
  ASSETS = data.assets;
  assetSelect.innerHTML = "";
  if (!ASSETS.length) {
    statusEl.textContent = "Nenhum ativo com modelo treinado ainda. Rode um lote no painel principal primeiro.";
    btnRun.disabled = true;
    return;
  }
  ASSETS.forEach((a) => {
    const opt = document.createElement("option");
    opt.value = a.folder;
    opt.textContent = a.folder;
    assetSelect.appendChild(opt);
  });
  populateRuns(ASSETS[0].folder);
}

assetSelect.addEventListener("change", () => populateRuns(assetSelect.value));

function renderCandles(candles, x0, xStep, y, bodyWidth, predicted) {
  return candles
    .map(({ open, high, low, close }, i) => {
      const cx = x0 + i * xStep;
      const up = close >= open;
      const color = up ? "#1a8f5a" : "#d63b3b";
      const bodyTop = y(Math.max(open, close));
      const bodyBottom = y(Math.min(open, close));
      const bodyHeight = Math.max(1, bodyBottom - bodyTop);
      const opacity = predicted ? 0.55 : 1;
      const dash = predicted ? ' stroke-dasharray="2,2"' : "";
      return `
        <line x1="${cx}" y1="${y(high)}" x2="${cx}" y2="${y(low)}" stroke="${color}" stroke-width="1" opacity="${opacity}"${dash}></line>
        <rect x="${cx - bodyWidth / 2}" y="${bodyTop}" width="${bodyWidth}" height="${bodyHeight}"
              fill="${color}" opacity="${opacity}" stroke="${color}"${dash}></rect>
      `;
    })
    .join("");
}

function renderChart(context, pred) {
  const candles = context.concat(pred);
  const highs = candles.map((c) => c.high);
  const lows = candles.map((c) => c.low);
  const min = Math.min(...lows);
  const max = Math.max(...highs);
  const span = max - min || 1;
  const w = 700, h = 200, padTop = 10, padBottom = 10;
  const n = candles.length;
  const xStep = (w - 20) / n;
  const x0 = 10 + xStep / 2;
  const y = (v) => h - padBottom - ((v - min) / span) * (h - padTop - padBottom);
  const bodyWidth = Math.max(2, xStep * 0.6);
  const sepX = x0 + (context.length - 0.5) * xStep;

  chartWrap.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Gráfico de candles: histórico e previsão">
      <line x1="${sepX}" y1="0" x2="${sepX}" y2="${h}" stroke="var(--border)" stroke-width="1" stroke-dasharray="4,3"></line>
      ${renderCandles(context, x0, xStep, y, bodyWidth, false)}
      ${renderCandles(pred, x0 + context.length * xStep, xStep, y, bodyWidth, true)}
    </svg>
    <div class="chart-legend">
      <span class="legend-context">histórico (candles sólidos)</span>
      <span class="legend-pred">previsão (candles translúcidos)</span>
    </div>
  `;
}

function renderTable(timestamps, open, high, low, close) {
  if (!timestamps.length) {
    tableBody.innerHTML = '<tr><td colspan="5" class="empty-row">Sem resultado.</td></tr>';
    return;
  }
  tableBody.innerHTML = timestamps
    .map((t, i) => `<tr>
      <td>${t}</td>
      <td>${open[i].toFixed(4)}</td>
      <td>${high[i].toFixed(4)}</td>
      <td>${low[i].toFixed(4)}</td>
      <td>${close[i].toFixed(4)}</td>
    </tr>`)
    .join("");
}

btnRun.addEventListener("click", async () => {
  const folder = assetSelect.value;
  const expName = runSelect.value;
  const cycles = Number(cyclesInput.value);
  if (!folder || !expName) {
    statusEl.textContent = "Escolha um ativo e um modelo treinado.";
    return;
  }
  statusEl.textContent = "Gerando previsão (pode levar alguns segundos a minutos, dependendo do modelo)...";
  btnRun.disabled = true;
  try {
    const res = await fetch("api/infer/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder, exp_name: expName, cycles }),
    });
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.error || "erro ao gerar previsão";
      return;
    }
    statusEl.textContent = `Previsão gerada: ${folder}, modelo ${data.model_label}, ${cycles} candle(s) à frente.`;
    const toCandles = (o, h, l, c) => o.map((_, i) => ({ open: o[i], high: h[i], low: l[i], close: c[i] }));
    renderChart(
      toCandles(data.context_open, data.context_high, data.context_low, data.context_close),
      toCandles(data.pred_open, data.pred_high, data.pred_low, data.pred_close)
    );
    renderTable(data.pred_timestamps, data.pred_open, data.pred_high, data.pred_low, data.pred_close);
  } catch (e) {
    statusEl.textContent = "Falha ao gerar previsão (ver console do servidor).";
  } finally {
    btnRun.disabled = false;
  }
});

loadAssets();
