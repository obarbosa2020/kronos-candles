"""Painel web local para controlar o pipeline Kronos: escolha de ativos, modelo
(mini/small/base/custom), predict_window/lookback/epochs, start/stop, progresso por
fase (coleta/baseline/tokenizer/basemodel/avaliacao) com ETA, e log ao vivo.

Sem dependencias novas (stdlib http.server) - ver ladder do projeto: nenhuma lib de
web estava instalada, e um servidor de controle local nao precisa de mais que isso.

Uso: python webapp/server.py  (abre http://127.0.0.1:8765 automaticamente)
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PIPELINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PIPELINE_DIR)
KRONOS_DIR = os.path.join(ROOT, "Kronos")
KRONOS_FT_DIR = os.path.join(KRONOS_DIR, "finetune_csv")
DATA_ROOT = os.path.join(ROOT, "data")
FUTUROS_DIR = os.path.join(KRONOS_FT_DIR, "data", "futuros")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CUSTOM_ASSETS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "custom_assets.json")

sys.path.insert(0, PIPELINE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yahoo_data import fetch_yahoo_daily, search_yahoo_symbols  # noqa: E402
from baseline import eval_csv as baseline_eval_csv  # noqa: E402
import evaluate_finetuned as ef  # noqa: E402
import kronos_update  # noqa: E402
import inference  # noqa: E402

MODELS = {
    "mini": {"label": "Mini (4,1M) - rapido", "predictor": "NeoQuasar/Kronos-mini",
              "tokenizer": "NeoQuasar/Kronos-Tokenizer-2k"},
    "small": {"label": "Small (24,7M) - padrao do projeto", "predictor": "NeoQuasar/Kronos-small",
               "tokenizer": "NeoQuasar/Kronos-Tokenizer-base"},
    "base": {"label": "Base (102,3M) - mais lento", "predictor": "NeoQuasar/Kronos-base",
              "tokenizer": "NeoQuasar/Kronos-Tokenizer-base"},
}

# ticker Yahoo de cada ativo ja trabalhado (usado se o usuario marcar "recoletar")
BASE_ASSET_TICKERS = {
    "IBM": "IBM", "GOLD": "GC=F", "VIX": "^VIX", "SPCX": "SPCX", "PETR4": "PETR4.SA",
    "EWZ": "EWZ", "PBR": "PBR", "BITCOIN": "BTC-USD", "SP500": "^GSPC", "DOWJONES": "^DJI",
    "NASDAQ": "^IXIC", "AAPL": "AAPL", "NVDA": "NVDA", "INTC": "INTC", "TSLA": "TSLA",
    "AMBEV": "ABEV3.SA", "CEMIG": "CMIG4.SA", "EMBRAER": "EMBJ3.SA", "PRIO": "PRIO3.SA",
}
FUTUROS_KEY = "FUTUROS_B3"


def _load_custom_assets():
    if os.path.exists(CUSTOM_ASSETS_PATH):
        with open(CUSTOM_ASSETS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_custom_assets():
    with open(CUSTOM_ASSETS_PATH, "w", encoding="utf-8") as f:
        json.dump(CUSTOM_ASSETS, f, indent=2, ensure_ascii=False)


CUSTOM_ASSETS = _load_custom_assets()          # ativos adicionados pelo painel (persistem entre reinicios)
ASSET_TICKERS = {**BASE_ASSET_TICKERS, **CUSTOM_ASSETS}


def _sanitize_folder(name):
    return re.sub(r"[^A-Za-z0-9_]", "", (name or "").strip().upper())

CONFIG_SINGLE = """# gerado pelo painel web
data:
  data_path: "{data_path}"
  lookback_window: {lookback}
  predict_window: {predict_window}
  max_context: 512
  clip: 5.0
  train_ratio: 0.85
  val_ratio: 0.15
  test_ratio: 0.0

training:
  tokenizer_epochs: {epochs}
  basemodel_epochs: {epochs}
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
  pretrained_tokenizer: "{tokenizer}"
  pretrained_predictor: "{predictor}"
  exp_name: "{exp_name}"
  base_path: "./finetuned"
  base_save_path: ""
  finetuned_tokenizer: ""
  tokenizer_save_name: "tokenizer"
  basemodel_save_name: "basemodel"

experiment:
  name: "webapp_{exp_name}"
  description: "Painel web - {exp_name}"
  use_comet: false
  train_tokenizer: true
  train_basemodel: true
  skip_existing: false

device:
  use_cuda: false
"""

STEP_RE = re.compile(r"\[Epoch (\d+)/(\d+), Step (\d+)/(\d+)\]")

LOCK = threading.Lock()
STOP_EVENT = threading.Event()
STATE = {
    "status": "idle",           # idle | running | stopped | error | done
    "model_key": "small",
    "predict_window": 2,
    "lookback": 128,
    "epochs": 2,
    "queue": [],
    "current_index": -1,
    "current_asset": None,
    "phase": None,               # coleta | baseline | tokenizer | basemodel | avaliacao
    "phase_progress": 0.0,        # 0-100
    "phase_eta_seconds": None,
    "batch_progress": 0.0,        # 0-100
    "batch_eta_seconds": None,
    "log_tail": [],
    "results": [],
    "error_message": None,
    "started_at": None,
}


def _set(**kw):
    with LOCK:
        STATE.update(kw)


def _push_log(line):
    with LOCK:
        tail = STATE["log_tail"]
        tail.append(line)
        STATE["log_tail"] = tail[-200:]


def _phase_weight(phase):
    return {"coleta": 0.03, "baseline": 0.05, "tokenizer": 0.20, "basemodel": 0.62, "avaliacao": 0.10}.get(phase, 0)


def _run_training(config_path, log_path, phase_asset_start):
    """Roda train_sequential.py e atualiza fase/progresso lendo o log incrementalmente."""
    with open(log_path, "w", encoding="utf-8") as logf:
        proc = subprocess.Popen([sys.executable, "train_sequential.py", "--config", config_path],
                                 cwd=KRONOS_FT_DIR, stdout=logf, stderr=subprocess.STDOUT)
        pos = 0
        current_phase = "tokenizer"
        phase_start_time = time.time()
        _set(phase="tokenizer", phase_progress=0.0, phase_eta_seconds=None)
        while proc.poll() is None:
            if STOP_EVENT.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
            time.sleep(1.5)
            try:
                with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                    f.seek(pos)
                    new = f.read()
                    pos = f.tell()
            except OSError:
                continue
            if not new:
                continue
            for line in new.splitlines():
                if "Starting Basemodel Fine-tuning Phase" in line and current_phase != "basemodel":
                    current_phase = "basemodel"
                    phase_start_time = time.time()
                    _set(phase="basemodel", phase_progress=0.0, phase_eta_seconds=None)
                m = STEP_RE.search(line)
                if m:
                    epoch, epochs_total, step, steps_total = (int(x) for x in m.groups())
                    frac = ((epoch - 1) * steps_total + step) / max(1, epochs_total * steps_total)
                    frac = min(max(frac, 0.0), 1.0)
                    elapsed = time.time() - phase_start_time
                    eta = (elapsed / frac - elapsed) if frac > 0 else None
                    batch_frac = phase_asset_start + _phase_weight(current_phase) * frac
                    _set(phase_progress=round(frac * 100, 1),
                         phase_eta_seconds=round(eta) if eta else None,
                         batch_progress=round(batch_frac * 100, 1))
                    _push_log(line.strip())
        proc.wait()
        return proc.returncode


def _run_batch(queue, model_key, predict_window, lookback, epochs, refetch):
    STOP_EVENT.clear()
    model = MODELS[model_key]
    total = len(queue)
    _set(status="running", queue=queue, current_index=-1, results=[], error_message=None,
         started_at=time.time(), batch_progress=0.0, batch_eta_seconds=None)

    print_log = lambda s: (_push_log(s))  # noqa: E731
    asset_durations = []

    try:
        print_log("Carregando modelo pre-treinado (zero-shot, reusado em todos os ativos)...")
        predictor_pre = ef.load_predictor(model["tokenizer"], model["predictor"])
        ef.LOOKBACK = lookback
        ef.PRED_LEN = predict_window

        for idx, folder in enumerate(queue):
            if STOP_EVENT.is_set():
                _set(status="stopped")
                return
            asset_start = time.time()
            batch_base = idx / total
            _set(current_index=idx, current_asset=folder, phase="coleta", phase_progress=0.0,
                 batch_progress=round(batch_base * 100, 1))

            is_futuros = folder == FUTUROS_KEY
            if is_futuros:
                data_path_cfg = "./data/futuros"
                quotes_for_baseline = None
            else:
                data_dir = os.path.join(DATA_ROOT, folder)
                os.makedirs(data_dir, exist_ok=True)
                quotes_path = os.path.join(data_dir, "quotes.csv")
                if refetch or not os.path.exists(quotes_path):
                    ticker = ASSET_TICKERS.get(folder, folder)
                    print_log(f"[{folder}] coletando {ticker} (Yahoo, 10y)...")
                    df = fetch_yahoo_daily(ticker, range_="10y", interval="1d")
                    df.to_csv(quotes_path, index=False)
                data_path_cfg = f"../../data/{folder}/quotes.csv"
                quotes_for_baseline = quotes_path

            _set(phase="baseline", phase_progress=0.0,
                 batch_progress=round((batch_base + _phase_weight("coleta")) * 100, 1))
            if not is_futuros:
                b = baseline_eval_csv(predictor_pre, quotes_for_baseline)
                print_log(f"[{folder}] baseline zero-shot: MAE={b['mae_model']:.4f} vs persist={b['mae_persist']:.4f}")

            exp_name = f"webapp_{folder.lower()}"
            config_path = os.path.join(KRONOS_FT_DIR, "configs", f"config_{exp_name}.yaml")
            with open(config_path, "w", encoding="utf-8") as f:
                f.write(CONFIG_SINGLE.format(data_path=data_path_cfg, lookback=lookback,
                                              predict_window=predict_window, epochs=epochs,
                                              tokenizer=model["tokenizer"], predictor=model["predictor"],
                                              exp_name=exp_name))

            log_path = os.path.join(PIPELINE_DIR, "webapp", f"log_{exp_name}.log")
            phase_asset_start = batch_base + _phase_weight("coleta") + _phase_weight("baseline")
            print_log(f"[{folder}] fine-tune ({model['label']}, predict_window={predict_window})...")
            rc = _run_training(config_path, log_path, phase_asset_start)
            if STOP_EVENT.is_set():
                _set(status="stopped")
                return
            if rc != 0:
                raise RuntimeError(f"treino falhou pra {folder} (codigo {rc}) - ver {log_path}")

            _set(phase="avaliacao", phase_progress=0.0,
                 batch_progress=round((batch_base + _phase_weight("coleta") + _phase_weight("baseline")
                                        + _phase_weight("tokenizer") + _phase_weight("basemodel")) * 100, 1))
            ft_base = os.path.join(KRONOS_FT_DIR, "finetuned", exp_name)
            predictor_ft = ef.load_predictor(os.path.join(ft_base, "tokenizer", "best_model"),
                                              os.path.join(ft_base, "basemodel", "best_model"))

            if is_futuros:
                for fn in sorted(os.listdir(FUTUROS_DIR)):
                    if not fn.endswith("_5min.csv"):
                        continue
                    tk = fn.replace("_5min.csv", "")
                    r = ef.eval_csv(predictor_ft, predictor_pre, os.path.join(FUTUROS_DIR, fn))
                    if r is None:
                        continue
                    r["ativo"] = tk
                    r["veredito"] = "bateu a persistencia" if r["mae_ft"] < r["mae_persist"] else "sem sinal"
                    with LOCK:
                        STATE["results"].append(r)
                    print_log(f"[{tk}] MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f} -> {r['veredito']}")
            else:
                r = ef.eval_csv(predictor_ft, predictor_pre, quotes_for_baseline)
                if r is not None:
                    r["ativo"] = folder
                    r["veredito"] = "bateu a persistencia" if r["mae_ft"] < r["mae_persist"] else "sem sinal"
                    with LOCK:
                        STATE["results"].append(r)
                    print_log(f"[{folder}] MAE ft={r['mae_ft']:.4f} pre={r['mae_pre']:.4f} persist={r['mae_persist']:.4f} -> {r['veredito']}")
                else:
                    print_log(f"[{folder}] cauda de validacao curta demais p/ avaliacao.")
            del predictor_ft

            asset_durations.append(time.time() - asset_start)
            avg = sum(asset_durations) / len(asset_durations)
            remaining = total - (idx + 1)
            _set(batch_eta_seconds=round(avg * remaining) if remaining > 0 else 0,
                 batch_progress=round(((idx + 1) / total) * 100, 1))

        _set(status="done", phase="concluido", phase_progress=100.0, batch_progress=100.0,
             batch_eta_seconds=0)
        print_log("Batch concluido.")
    except Exception as exc:  # noqa: BLE001 - reportar qualquer falha no painel, nao so silenciar
        _set(status="error", error_message=str(exc))
        print_log(f"ERRO: {exc}")


def api_state():
    with LOCK:
        return dict(STATE)


def api_assets():
    presets = [{"folder": k, "ticker": v, "collected": os.path.exists(os.path.join(DATA_ROOT, k, "quotes.csv"))}
               for k, v in ASSET_TICKERS.items()]
    presets.append({"folder": FUTUROS_KEY, "ticker": "11 futuros B3 (multi-instrumento)",
                    "collected": os.path.isdir(FUTUROS_DIR)})
    return {"assets": presets, "models": {k: v["label"] for k, v in MODELS.items()}}


def api_start(body):
    with LOCK:
        if STATE["status"] == "running":
            return {"error": "ja tem um batch rodando"}, 409
    assets = body.get("assets") or []
    if not assets:
        return {"error": "selecione pelo menos 1 ativo"}, 400
    model_key = body.get("model", "small")
    if model_key not in MODELS:
        return {"error": f"modelo invalido: {model_key}"}, 400
    predict_window = int(body.get("predict_window", 2))
    lookback = int(body.get("lookback", 128))
    epochs = int(body.get("epochs", 2))
    refetch = bool(body.get("refetch", False))
    _set(model_key=model_key, predict_window=predict_window, lookback=lookback, epochs=epochs)
    t = threading.Thread(target=_run_batch, args=(assets, model_key, predict_window, lookback, epochs, refetch),
                          daemon=True)
    t.start()
    return {"ok": True}, 200


def api_stop():
    STOP_EVENT.set()
    return {"ok": True}, 200


def api_kronos_update_status():
    with LOCK:
        if STATE["status"] == "running":
            return {"error": "espere o lote atual terminar antes de verificar atualizacoes"}, 409
    status = kronos_update.check_status(KRONOS_DIR)
    if "error" in status:
        return status, 502
    return status, 200


MAX_INFER_CYCLES = 500


def api_infer_assets():
    by_asset = inference.discover_runs(os.path.join(KRONOS_FT_DIR, "configs"),
                                        os.path.join(KRONOS_FT_DIR, "finetuned"))
    out = []
    for folder, runs in sorted(by_asset.items()):
        out.append({"folder": folder, "runs": [
            {"exp_name": r["exp_name"], "model_label": r["model_label"],
             "predict_window": r["predict_window"], "lookback_window": r["lookback_window"],
             "trained_at": r["trained_at"]} for r in runs
        ]})
    return {"assets": out}, 200


def api_infer_run(body):
    folder = body.get("folder")
    exp_name = body.get("exp_name")
    try:
        cycles = int(body.get("cycles", 0))
    except (TypeError, ValueError):
        return {"error": "ciclos invalidos"}, 400
    if not folder or not exp_name:
        return {"error": "folder e exp_name sao obrigatorios"}, 400
    if not (1 <= cycles <= MAX_INFER_CYCLES):
        return {"error": f"ciclos deve estar entre 1 e {MAX_INFER_CYCLES}"}, 400

    quotes_path = os.path.join(DATA_ROOT, folder, "quotes.csv")
    if not os.path.exists(quotes_path):
        return {"error": f"sem dados coletados para {folder}"}, 404

    by_asset = inference.discover_runs(os.path.join(KRONOS_FT_DIR, "configs"),
                                        os.path.join(KRONOS_FT_DIR, "finetuned"))
    run = next((r for r in by_asset.get(folder, []) if r["exp_name"] == exp_name), None)
    if run is None:
        return {"error": f"run '{exp_name}' nao encontrada (ou o modelo nao existe mais) para {folder}"}, 404

    try:
        result = inference.run_inference(run, quotes_path, cycles)
    except Exception as exc:  # noqa: BLE001 - reportar qualquer falha de inferencia ao painel
        return {"error": f"inferencia falhou: {exc}"}, 500
    result["folder"] = folder
    result["exp_name"] = exp_name
    result["model_label"] = run["model_label"]
    return result, 200


def api_kronos_update_apply():
    with LOCK:
        if STATE["status"] == "running":
            return {"error": "espere o lote atual terminar antes de atualizar o Kronos"}, 409
    result = kronos_update.apply_update(KRONOS_DIR)
    if "error" in result:
        return result, 409
    return result, 200


def api_search(query):
    if not query:
        return {"error": "parametro q obrigatorio"}, 400
    try:
        return {"results": search_yahoo_symbols(query)}, 200
    except Exception as exc:  # noqa: BLE001 - erro de rede/formato, reportar ao painel
        return {"error": f"busca falhou: {exc}"}, 502


def api_add_asset(body):
    ticker = (body.get("ticker") or "").strip()
    folder = _sanitize_folder(body.get("folder"))
    force = bool(body.get("force", False))
    if not ticker or not folder:
        return {"error": "ticker e pasta sao obrigatorios"}, 400
    if folder == FUTUROS_KEY:
        return {"error": f"nome de pasta reservado: {FUTUROS_KEY}"}, 400

    data_dir = os.path.join(DATA_ROOT, folder)
    os.makedirs(data_dir, exist_ok=True)
    quotes_path = os.path.join(data_dir, "quotes.csv")
    already_had = os.path.exists(quotes_path)

    if already_had and not force:
        with open(quotes_path, "r", encoding="utf-8") as f:
            count = sum(1 for _ in f) - 1
        collected_now = False
    else:
        try:
            df = fetch_yahoo_daily(ticker, range_="10y", interval="1d")
        except Exception as exc:  # noqa: BLE001 - reportar falha de coleta ao painel
            return {"error": f"falha ao coletar {ticker}: {exc}"}, 502
        df.to_csv(quotes_path, index=False)
        count = len(df)
        collected_now = True

    with LOCK:
        ASSET_TICKERS[folder] = ticker
        CUSTOM_ASSETS[folder] = ticker
        _save_custom_assets()
    return {"ok": True, "folder": folder, "ticker": ticker, "candles": count,
            "collected_now": collected_now}, 200


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - assinatura da classe base
        pass  # silencia log de acesso no console (nao atrapalha o log da pipeline)

    def _json(self, payload, code=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, content_type):
        try:
            with open(path, "rb") as f:
                body = f.read()
        except OSError:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)
        if path == "/" or path == "/index.html":
            self._file(os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")
        elif path == "/infer" or path == "/infer.html":
            self._file(os.path.join(STATIC_DIR, "infer.html"), "text/html; charset=utf-8")
        elif path == "/app.js":
            self._file(os.path.join(STATIC_DIR, "app.js"), "application/javascript; charset=utf-8")
        elif path == "/infer.js":
            self._file(os.path.join(STATIC_DIR, "infer.js"), "application/javascript; charset=utf-8")
        elif path == "/style.css":
            self._file(os.path.join(STATIC_DIR, "style.css"), "text/css; charset=utf-8")
        elif path == "/api/state":
            self._json(api_state())
        elif path == "/api/assets":
            self._json(api_assets())
        elif path == "/api/search":
            payload, code = api_search((qs.get("q") or [""])[0])
            self._json(payload, code)
        elif path == "/api/kronos_update/status":
            payload, code = api_kronos_update_status()
            self._json(payload, code)
        elif path == "/api/infer/assets":
            payload, code = api_infer_assets()
            self._json(payload, code)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {}
        if self.path == "/api/start":
            payload, code = api_start(body)
            self._json(payload, code)
        elif self.path == "/api/stop":
            payload, code = api_stop()
            self._json(payload, code)
        elif self.path == "/api/add_asset":
            payload, code = api_add_asset(body)
            self._json(payload, code)
        elif self.path == "/api/kronos_update/apply":
            payload, code = api_kronos_update_apply()
            self._json(payload, code)
        elif self.path == "/api/infer/run":
            payload, code = api_infer_run(body)
            self._json(payload, code)
        else:
            self.send_response(404)
            self.end_headers()


def main():
    port = 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"Painel Kronos rodando em {url}")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
