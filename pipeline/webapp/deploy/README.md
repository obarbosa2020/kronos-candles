# Deploy — issoai.com/kronos ✅ no ar (2026-07-30)

Ver `PLANO.md` (seção "Publicação — issoai.com/kronos") pro relato completo do que foi feito e
validado. Resumo: landing em `https://www.issoai.com/kronos/`, painel em
`https://www.issoai.com/kronos/app/` (Basic Auth), processamento 100% nesta máquina via túnel SSH
reverso. Repo público: `github.com/obarbosa2020/kronos-candles`.

## O que existe aqui

| Arquivo | Para que serve | Status |
|---|---|---|
| `deploy.ps1` | Driver PowerShell (SSH anti-stall: `-n`, `BatchMode=yes`, `ConnectTimeout`) pra copiar a landing + config de nginx pro VPS e recarregar. Dry-run por padrão (`-Apply` executa de verdade). | Aplicado manualmente passo a passo em 2026-07-30 (não via este script — script fica como referência/reuso futuro). |
| `kronos_tunnel_keepalive.ps1` | Abre e mantém viva a conexão SSH reversa (`127.0.0.1:8765` local -> `127.0.0.1:8825` no VPS). Reconecta sozinho se cair. | **Em produção**, via Tarefa Agendada `KronosTunnel` (gatilho: logon, `RestartCount=999`). |
| `nginx-kronos.conf` | Referência do bloco `location ^~ /kronos/app/` aplicado no vhost `issoai` (proxy + Basic Auth). | Aplicado direto no vhost ao vivo (`/etc/nginx/sites-enabled/issoai`), backup automático antes (`issoai.bak-kronos-<timestamp>`). |
| `authorized_keys_snippet.txt` | Referência da linha restrita instalada no `authorized_keys` do usuário `kronos-tunnel` no VPS. | Aplicado. |
| `landing/index.html` | Landing estática e acessível, PT/EN/ES (troca client-side, `localStorage`). | No ar; fonte também em `VPS/landing/public/kronos/index.html` (sobrevive a redeploy completo da landing). |
| `keys/` (gitignored) | Chave privada dedicada do túnel + senha do Basic Auth gerada. **Nunca commitar.** | — |

## Como reaplicar (se precisar refazer do zero)

1. Usuário restrito no VPS (`kronos-tunnel`, sem shell) — ver `authorized_keys_snippet.txt`.
2. `htpasswd -bc /etc/nginx/kronos-app.htpasswd kronos '<senha>'`.
3. Inserir o bloco de `nginx-kronos.conf` no vhost `issoai` (antes do `location /` catch-all
   estático), `nginx -t`, `systemctl reload nginx`.
4. Copiar `landing/index.html` pra `/var/www/issoai/kronos/index.html` **e** pra
   `VPS/landing/public/kronos/index.html` (fonte de verdade local).
5. Reiniciar as Tarefas Agendadas `KronosPanelServer` e `KronosTunnel` nesta máquina
   (`Start-ScheduledTask`) — porta local 8765, porta remota 8825.

## Rollback

`sudo cp /etc/nginx/sites-enabled/issoai.bak-kronos-<timestamp> /etc/nginx/sites-enabled/issoai`
+ `nginx -t` + `reload`. Parar as 2 Tarefas Agendadas locais derruba a exposição pública sem tocar
em nada no VPS.
