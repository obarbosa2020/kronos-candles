<#
.SYNOPSIS
    Mantem um tunel SSH reverso desta maquina local ate o VPS, expondo o painel Kronos
    (127.0.0.1:8765 aqui) como 127.0.0.1:<RemotePort> no VPS -- sem abrir nenhuma porta de
    entrada nesta maquina. Reconecta sozinho se a conexao cair.

.DESCRIPTION
    Padrao "dedoduro" do portfolio (ver Gerente/Script-arquivo-2026-H1.md): o dispositivo local
    abre a conexao PRA FORA (nao precisa de porta aberta aqui, funciona atras de NAT/roteador
    domestico). No lado do VPS, o usuario SSH usado aqui deve estar restrito via
    authorized_keys_snippet.txt (sem shell, so esse encaminhamento).

.PARAMETER VpsHost
    Host/IP do VPS.

.PARAMETER TunnelUser
    Usuario SSH restrito no VPS (ex.: "kronos-tunnel"), NAO o usuario de deploy.

.PARAMETER RemotePort
    Porta em 127.0.0.1 no VPS onde o painel fica acessivel pro nginx local do VPS.

.PARAMETER LocalPort
    Porta local onde o painel Kronos esta rodando (padrao 8765).

.PARAMETER KeyPath
    Chave privada dedicada do usuario restrito (gerada em deploy/keys/kronos_tunnel_key).

.EXAMPLE
    .\kronos_tunnel_keepalive.ps1 -VpsHost 132.145.134.236 -TunnelUser kronos-tunnel -RemotePort 8825 -KeyPath .\keys\kronos_tunnel_key
    Abre o tunel e fica rodando, reconectando a cada queda.
#>
param(
    [Parameter(Mandatory = $true)][string]$VpsHost,
    [Parameter(Mandatory = $true)][string]$TunnelUser,
    [Parameter(Mandatory = $true)][int]$RemotePort,
    [Parameter(Mandatory = $true)][string]$KeyPath,
    [int]$LocalPort = 8765,
    [int]$RetryDelaySec = 15
)

Write-Host "=== Tunel reverso Kronos: 127.0.0.1:$RemotePort (VPS) -> 127.0.0.1:$LocalPort (aqui) ===" -ForegroundColor Cyan
Write-Host "Ctrl+C pra parar. Reconecta automaticamente em caso de queda."

while ($true) {
    Write-Host "$(Get-Date -Format 'HH:mm:ss') conectando..." -ForegroundColor DarkGray
    & ssh -N `
        -i $KeyPath `
        -o "ExitOnForwardFailure=yes" `
        -o "ServerAliveInterval=30" `
        -o "ServerAliveCountMax=3" `
        -o "BatchMode=yes" `
        -R "127.0.0.1:${RemotePort}:127.0.0.1:${LocalPort}" `
        "$TunnelUser@$VpsHost"
    Write-Host "$(Get-Date -Format 'HH:mm:ss') tunel caiu (exit $LASTEXITCODE) - reconectando em ${RetryDelaySec}s..." -ForegroundColor Yellow
    Start-Sleep -Seconds $RetryDelaySec
}
