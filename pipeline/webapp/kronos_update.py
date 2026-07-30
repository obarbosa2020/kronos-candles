"""Verificar/instalar atualizacoes do repositorio Kronos (upstream GitHub) via git.

Nunca sobrescreve modificacoes locais sem commit: se `finetune_csv/finetune_base_model.py`
ou `finetune_csv/finetune_tokenizer.py` (editados neste projeto pro multi-instrumento, ver
PLANO.md Fase 3) ou qualquer outro arquivo rastreado estiver sujo, a atualizacao e recusada
e o chamador deve resolver manualmente (git stash/commit) antes de tentar de novo.
"""
import subprocess


def parse_dirty_tracked(porcelain_output):
    """Extrai os arquivos RASTREADOS (exclui '??' = nao rastreado) de `git status --porcelain`."""
    out = []
    for line in porcelain_output.splitlines():
        if not line or line.startswith("??"):
            continue
        out.append(line[3:])
    return out


def parse_ahead_behind(counts_output):
    """Extrai (ahead, behind) de `git rev-list --left-right --count HEAD...origin/<branch>`."""
    parts = counts_output.split()
    if len(parts) != 2:
        return (0, 0)
    try:
        return (int(parts[0]), int(parts[1]))
    except ValueError:
        return (0, 0)


def _git(args, cwd):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)


def check_status(kronos_dir):
    fetch = _git(["fetch", "origin"], kronos_dir)
    if fetch.returncode != 0:
        return {"error": f"git fetch falhou: {fetch.stderr.strip()}"}

    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], kronos_dir).stdout.strip()
    dirty_tracked = parse_dirty_tracked(_git(["status", "--porcelain"], kronos_dir).stdout)
    ahead, behind = parse_ahead_behind(
        _git(["rev-list", "--left-right", "--count", f"HEAD...origin/{branch}"], kronos_dir).stdout)
    pending_commits = [l for l in _git(["log", "--oneline", f"HEAD..origin/{branch}"], kronos_dir)
                        .stdout.strip().splitlines() if l]

    return {
        "branch": branch, "ahead": ahead, "behind": behind,
        "dirty_tracked": dirty_tracked, "pending_commits": pending_commits,
    }


def apply_update(kronos_dir):
    status = check_status(kronos_dir)
    if "error" in status:
        return status
    if status["dirty_tracked"]:
        files = ", ".join(status["dirty_tracked"])
        return {"error": f"ha arquivos modificados sem commit em Kronos/ ({files}) - "
                          f"resolva manualmente (git stash ou git commit) antes de atualizar."}
    if status["behind"] == 0:
        return {"ok": True, "message": "Kronos ja esta atualizado.", "pulled": []}

    pull = _git(["pull", "--ff-only", "origin", status["branch"]], kronos_dir)
    if pull.returncode != 0:
        return {"error": f"git pull falhou: {pull.stderr.strip()}"}
    return {"ok": True, "message": pull.stdout.strip(), "pulled": status["pending_commits"]}
