const assetList = document.getElementById("asset-list");
const modelSelect = document.getElementById("model-select");
const btnStart = document.getElementById("btn-start");
const btnStop = document.getElementById("btn-stop");
const configError = document.getElementById("config-error");

// --- Ajuda (modal) ---
const helpDialog = document.getElementById("help-dialog");
document.getElementById("btn-help").addEventListener("click", () => helpDialog.showModal());
document.getElementById("btn-help-close").addEventListener("click", () => helpDialog.close());
document.querySelectorAll(".help-toc-link").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById(btn.dataset.target).scrollIntoView({ block: "start", behavior: "smooth" });
  });
});

// --- Atualizar Kronos ---
const updateStatus = document.getElementById("update-status");
const updateCommits = document.getElementById("update-commits");
const btnApplyUpdate = document.getElementById("btn-apply-update");

document.getElementById("btn-check-update").addEventListener("click", async () => {
  updateStatus.textContent = "Verificando (git fetch)...";
  updateCommits.innerHTML = "";
  btnApplyUpdate.disabled = true;
  try {
    const res = await fetch("api/kronos_update/status");
    const data = await res.json();
    if (!res.ok) {
      updateStatus.textContent = data.error || "erro ao verificar";
      return;
    }
    if (data.dirty_tracked.length) {
      updateStatus.textContent = `Há arquivos modificados sem commit em Kronos/ (${data.dirty_tracked.join(", ")}) — resolva manualmente antes de atualizar.`;
      return;
    }
    if (data.behind === 0) {
      updateStatus.textContent = `Kronos já está atualizado (branch ${data.branch}).`;
      return;
    }
    updateStatus.textContent = `${data.behind} commit(s) novo(s) no branch ${data.branch}:`;
    updateCommits.innerHTML = data.pending_commits.map((c) => `<li>${c}</li>`).join("");
    btnApplyUpdate.disabled = false;
  } catch (e) {
    updateStatus.textContent = "Falha ao verificar (rede/GitHub indisponível).";
  }
});

btnApplyUpdate.addEventListener("click", async () => {
  updateStatus.textContent = "Atualizando (git pull)...";
  btnApplyUpdate.disabled = true;
  try {
    const res = await fetch("api/kronos_update/apply", { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      updateStatus.textContent = data.error || "erro ao atualizar";
      return;
    }
    updateStatus.textContent = data.message;
    updateCommits.innerHTML = (data.pulled || []).map((c) => `<li>${c}</li>`).join("");
  } catch (e) {
    updateStatus.textContent = "Falha ao atualizar (rede/GitHub indisponível).";
  }
});

const PHASE_LABELS = {
  coleta: "Coleta de cotações",
  baseline: "Baseline zero-shot",
  tokenizer: "Fine-tune do tokenizer",
  basemodel: "Fine-tune do basemodel",
  avaliacao: "Avaliação honesta",
  concluido: "Concluído",
};
const STATUS_LABELS = {
  idle: "ocioso",
  running: "em execução",
  done: "concluído",
  error: "erro",
  stopped: "parado",
};

function fmtEta(seconds) {
  if (seconds === null || seconds === undefined) return "—";
  seconds = Math.max(0, Math.round(seconds));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (h > 0) return `${h}h ${m}min`;
  if (m > 0) return `${m}min ${s}s`;
  return `${s}s`;
}

async function loadAssets() {
  const res = await fetch("api/assets");
  const data = await res.json();

  assetList.innerHTML = "";
  data.assets.forEach((a) => {
    const id = `asset-${a.folder}`;
    const row = document.createElement("div");
    row.className = "asset-row";
    row.innerHTML = `
      <input type="checkbox" id="${id}" value="${a.folder}">
      <label for="${id}">${a.folder} <span class="tag">${a.ticker}</span></label>
      ${a.collected ? '<span class="tag">coletado</span>' : ""}
    `;
    assetList.appendChild(row);
  });

  modelSelect.innerHTML = "";
  Object.entries(data.models).forEach(([key, label]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = label;
    if (key === "small") opt.selected = true;
    modelSelect.appendChild(opt);
  });
}

function selectedAssets() {
  return Array.from(assetList.querySelectorAll("input[type=checkbox]:checked")).map((c) => c.value);
}

// --- Adicionar ativo: busca de ticker + coleta sob demanda ---
const searchStatus = document.getElementById("search-status");
const searchResults = document.getElementById("search-results");
const addAssetForm = document.getElementById("add-asset-form");
const addAssetStatus = document.getElementById("add-asset-status");
let selectedSymbol = null;

function suggestFolder(symbol) {
  return symbol.split(/[.=^]/)[0].replace(/[^A-Za-z0-9]/g, "").toUpperCase();
}

document.getElementById("btn-search").addEventListener("click", async () => {
  const q = document.getElementById("search-query").value.trim();
  searchResults.innerHTML = "";
  addAssetStatus.textContent = "";
  if (!q) {
    searchStatus.textContent = "Digite um nome ou ticker para buscar.";
    return;
  }
  searchStatus.textContent = "Buscando...";
  try {
    const res = await fetch(`api/search?q=${encodeURIComponent(q)}`);
    const data = await res.json();
    if (!res.ok) {
      searchStatus.textContent = data.error || "erro na busca";
      return;
    }
    if (!data.results.length) {
      searchStatus.textContent = "Nenhum resultado encontrado.";
      return;
    }
    searchStatus.textContent = `${data.results.length} resultado(s):`;
    data.results.forEach((r) => {
      const li = document.createElement("li");
      li.innerHTML = `
        <span class="result-info">
          <span class="symbol">${r.symbol}</span>
          <span class="meta">${r.name} · ${r.exchange} · ${r.type}</span>
        </span>
        <button type="button" class="btn-secondary btn-select-result">Selecionar</button>
      `;
      li.querySelector("button").addEventListener("click", () => {
        selectedSymbol = r.symbol;
        document.getElementById("selected-symbol").textContent = `${r.symbol} — ${r.name}`;
        document.getElementById("new-folder").value = suggestFolder(r.symbol);
        addAssetForm.hidden = false;
        addAssetStatus.textContent = "";
      });
      searchResults.appendChild(li);
    });
  } catch (e) {
    searchStatus.textContent = "Falha na busca (rede/Yahoo indisponível).";
  }
});

document.getElementById("btn-collect").addEventListener("click", async () => {
  const folder = document.getElementById("new-folder").value.trim();
  if (!selectedSymbol || !folder) {
    addAssetStatus.textContent = "Selecione um resultado e informe a pasta.";
    return;
  }
  addAssetStatus.textContent = "Coletando histórico (10 anos, Yahoo Finance)...";
  const res = await fetch("api/add_asset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ticker: selectedSymbol,
      folder,
      force: document.getElementById("force-recollect").checked,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    addAssetStatus.textContent = data.error || "erro ao coletar";
    return;
  }
  addAssetStatus.textContent = data.collected_now
    ? `${data.candles} candles coletados e salvos em data/${data.folder}/quotes.csv.`
    : `Já existia: ${data.candles} candles em data/${data.folder}/quotes.csv (marque "recoletar" para atualizar).`;
  await loadAssets();
  const checkbox = document.getElementById(`asset-${data.folder}`);
  if (checkbox) checkbox.checked = true;
});

document.getElementById("btn-select-all").addEventListener("click", () => {
  assetList.querySelectorAll("input[type=checkbox]").forEach((c) => (c.checked = true));
});
document.getElementById("btn-select-none").addEventListener("click", () => {
  assetList.querySelectorAll("input[type=checkbox]").forEach((c) => (c.checked = false));
});

btnStart.addEventListener("click", async () => {
  configError.textContent = "";
  const assets = selectedAssets();
  if (assets.length === 0) {
    configError.textContent = "Selecione pelo menos 1 ativo.";
    return;
  }
  const body = {
    assets,
    model: modelSelect.value,
    predict_window: Number(document.getElementById("predict-window").value),
    lookback: Number(document.getElementById("lookback").value),
    epochs: Number(document.getElementById("epochs").value),
    refetch: document.getElementById("refetch").checked,
  };
  const res = await fetch("api/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    configError.textContent = data.error || "erro ao iniciar";
  }
});

btnStop.addEventListener("click", async () => {
  await fetch("api/stop", { method: "POST" });
});

function renderResults(results) {
  const body = document.getElementById("results-body");
  if (!results.length) {
    body.innerHTML = '<tr><td colspan="6" class="empty-row">Nenhum resultado ainda.</td></tr>';
    return;
  }
  body.innerHTML = results
    .map((r) => {
      const chipClass = r.veredito === "bateu a persistencia" ? "sinal" : "semsinal";
      const chipText = r.veredito === "bateu a persistencia" ? "bateu a persistência" : "sem sinal";
      return `<tr>
        <td>${r.ativo}</td>
        <td>${r.blocks}</td>
        <td>${r.mae_ft.toFixed(4)}</td>
        <td>${r.mae_pre.toFixed(4)}</td>
        <td>${r.mae_persist.toFixed(4)}</td>
        <td><span class="verdict-chip ${chipClass}">${chipText}</span></td>
      </tr>`;
    })
    .join("");
}

const logPanel = document.getElementById("log-panel");

async function poll() {
  try {
    const res = await fetch("api/state");
    const s = await res.json();

    const badge = document.getElementById("status-badge");
    badge.textContent = STATUS_LABELS[s.status] || s.status;
    badge.className = `badge ${s.status}`;

    document.getElementById("current-asset-label").textContent = s.current_asset
      ? `processando: ${s.current_asset}`
      : "nenhum ativo em execução";

    document.getElementById("phase-label").textContent = PHASE_LABELS[s.phase] || "—";
    document.getElementById("phase-eta").textContent = `ETA: ${fmtEta(s.phase_eta_seconds)}`;
    document.getElementById("phase-bar").style.width = `${s.phase_progress || 0}%`;
    document.getElementById("phase-bar-wrap").setAttribute("aria-valuenow", s.phase_progress || 0);

    document.getElementById("queue-position").textContent = s.queue.length
      ? `${Math.min(s.current_index + 1, s.queue.length)}/${s.queue.length}`
      : "0/0";
    document.getElementById("batch-eta").textContent = `ETA total: ${fmtEta(s.batch_eta_seconds)}`;
    document.getElementById("batch-bar").style.width = `${s.batch_progress || 0}%`;
    document.getElementById("batch-bar-wrap").setAttribute("aria-valuenow", s.batch_progress || 0);

    logPanel.textContent = s.log_tail.join("\n");
    logPanel.scrollTop = logPanel.scrollHeight;

    renderResults(s.results);

    const running = s.status === "running";
    btnStart.disabled = running;
    btnStop.disabled = !running;
  } catch (e) {
    // servidor pode estar reiniciando; tenta de novo no proximo ciclo
  }
}

loadAssets();
poll();
setInterval(poll, 1000);
