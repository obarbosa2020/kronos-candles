<#
.SYNOPSIS
    Publica a landing estatica do Kronos em issoai.com/kronos e instala a config de nginx
    pro painel (issoai.com/kronos/app). Roda NESTA maquina (dono), nao no VPS.

.DESCRIPTION
    Segue o contrato Gerente/PADROES.md §9 (app so em 127.0.0.1, nginx = unico rosto publico,
    HTTPS via certbot, systemd nao-root) e §9.1 (SSH anti-stall: -n, timeout por chamada,
    BatchMode=yes, ConnectTimeout=30, progresso ao vivo).

    NAO executa nada sozinho na primeira vez que voce roda: sem -Apply, so mostra o que faria
    (dry-run). Isso e proposital -- publicar em issoai.com e mudanca em sistema compartilhado,
    nunca deve ser "sem querer".

.PARAMETER VpsHost
    Host/IP do VPS (ex.: "issoai-vps" se estiver no ~/.ssh/config, ou o IP direto).

.PARAMETER VpsUser
    Usuario SSH com permissao de deploy no VPS (nao o usuario restrito do tunel).

.PARAMETER Apply
    Sem essa flag, roda em modo dry-run (so imprime os comandos). Com -Apply, executa de verdade.

.EXAMPLE
    .\deploy.ps1 -VpsHost issoai-vps -VpsUser ubuntu
    Dry-run: mostra os comandos sem executar.

.EXAMPLE
    .\deploy.ps1 -VpsHost issoai-vps -VpsUser ubuntu -Apply
    Copia a landing, a config de nginx, recarrega o nginx.
#>
param(
    [Parameter(Mandatory = $true)][string]$VpsHost,
    [Parameter(Mandatory = $true)][string]$VpsUser,
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$landingSrc = Join-Path $here "landing\index.html"
$nginxConf = Join-Path $here "nginx-kronos.conf"

# Caminhos remotos - ajustar conforme a convencao real do VPS/landing (ver VPS/landing/CLAUDE.md)
$remoteLandingDir = "/var/www/issoai/landing/public/kronos"
$remoteNginxPath = "/etc/nginx/sites-available/kronos.conf"

function Invoke-Ssh {
    param([string]$Command, [int]$TimeoutSec = 30)
    $sshArgs = @(
        "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=$TimeoutSec",
        "$VpsUser@$VpsHost", $Command
    )
    Write-Host "  ssh $($sshArgs -join ' ')" -ForegroundColor DarkGray
    if ($Apply) {
        & ssh @sshArgs
        if ($LASTEXITCODE -ne 0) { throw "ssh falhou (exit $LASTEXITCODE): $Command" }
    }
}

function Invoke-Scp {
    param([string]$Local, [string]$Remote, [int]$TimeoutSec = 30)
    $scpArgs = @(
        "-o", "BatchMode=yes", "-o", "ConnectTimeout=$TimeoutSec",
        $Local, "$($VpsUser)@$($VpsHost):$Remote"
    )
    Write-Host "  scp $($scpArgs -join ' ')" -ForegroundColor DarkGray
    if ($Apply) {
        & scp @scpArgs
        if ($LASTEXITCODE -ne 0) { throw "scp falhou (exit $LASTEXITCODE): $Local -> $Remote" }
    }
}

Write-Host "=== Deploy Kronos -> issoai.com/kronos ===" -ForegroundColor Cyan
if (-not $Apply) { Write-Host "(dry-run - use -Apply pra executar de verdade)" -ForegroundColor Yellow }

Write-Host "[1/4] Criando diretorio remoto..."
Invoke-Ssh "sudo mkdir -p $remoteLandingDir"

Write-Host "[2/4] Copiando landing estatica..."
Invoke-Scp -Local $landingSrc -Remote "$remoteLandingDir/index.html"

Write-Host "[3/4] Copiando config de nginx (precisa de htpasswd configurado antes - ver README.md)..."
Invoke-Scp -Local $nginxConf -Remote "/tmp/kronos.conf"
Invoke-Ssh "sudo mv /tmp/kronos.conf $remoteNginxPath && sudo ln -sf $remoteNginxPath /etc/nginx/sites-enabled/kronos.conf"

Write-Host "[4/4] Testando e recarregando nginx..."
Invoke-Ssh "sudo nginx -t && sudo systemctl reload nginx"

Write-Host "Concluido. Lembrar de registrar em VPS/Script.MD + VPS/README.md + Gerente/INFRA.md." -ForegroundColor Green
