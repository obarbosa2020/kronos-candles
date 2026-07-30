# Deploy — issoai.com/kronos (scaffolding, nada executado ainda)

Todo arquivo nesta pasta é **template/preparação**. Nada aqui foi rodado contra o VPS, nenhum
repositório público foi criado, nenhum DNS/nginx em produção foi alterado. Ver `PLANO.md`
(seção "Publicação — issoai.com/kronos") pro plano completo e o racional de cada decisão.

## O que existe aqui

| Arquivo | Para que serve |
|---|---|
| `deploy.ps1` | Script PowerShell que roda do lado do dono (não do VPS): copia a landing pro `VPS/landing/public/kronos/`, copia a config de nginx e o snippet de `authorized_keys`, roda certbot. Segue o contrato `Gerente/PADROES.md §9`/`§9.1` (SSH anti-stall: `-n`, timeout, `BatchMode=yes`). |
| `kronos_tunnel_keepalive.ps1` | Roda **nesta máquina local** (não no VPS): abre e mantém viva a conexão SSH reversa que expõe o painel (`127.0.0.1:8765`) num túnel bindado só em `127.0.0.1` no VPS. Reconecta sozinho se cair. |
| `nginx-kronos.conf` | Bloco de `location` pro nginx do VPS: `/kronos` (estático) + `/kronos/app` (proxy pro túnel, com Basic Auth). |
| `authorized_keys_snippet.txt` | Linha restrita (`no-pty,port-forwarding,permitlisten="<porta>"`) a adicionar no `authorized_keys` de um usuário dedicado no VPS — sem shell, só esse túnel. |
| `landing/index.html` | Landing estática e acessível (`issoai.com/kronos`), autocontida (dicionário PT/EN/ES embutido, troca client-side persistida em `localStorage`, mesmo padrão do `VPS/landing/lib/i18n.ts`), pronta pra cair em `VPS/landing/public/kronos/index.html` — mesmo padrão do Haven/onda/juice (subpágina estática solta, não faz parte do build Next.js). |

## Passos manuais que ainda faltam (nenhum foi feito)

1. **Criar usuário restrito no VPS** (`kronos-tunnel`, sem shell) e colar a chave pública de
   `authorized_keys_snippet.txt` — 1x, manual, exige acesso root ao VPS.
2. **Gerar senha do Basic Auth** (`htpasswd`) pro `/kronos/app` e colocar no `nginx-kronos.conf`.
3. **Rodar `deploy.ps1`** apontando pro IP/host reais do VPS (placeholders no arquivo).
4. **Rodar `kronos_tunnel_keepalive.ps1`** nesta máquina (ideal: registrar no Agendador de
   Tarefas do Windows pra iniciar no login) — só depois disso o túnel fica de pé.
5. **Certbot** pro domínio (HTTPS obrigatório antes de considerar "produção" — HTTP puro só em
   preview, nunca estado final, per `PADROES.md §9.3`).
6. **Criar o repositório público no GitHub** — revisar `.gitignore` uma última vez (já exclui
   `Kronos/`, `data/`, `.venv/`, logs, `custom_assets.json`) antes do primeiro push público.
7. **Registrar o serviço** em `VPS/Script.MD` + `VPS/README.md` + `Gerente/INFRA.md` (regra fixa
   do portfólio: registrar no mesmo lote do deploy, nunca depois).

Cada um desses passos mexe em sistema compartilhado (VPS, DNS, repo público) — fazer só com
autorização explícita antes de cada um, não em lote.
