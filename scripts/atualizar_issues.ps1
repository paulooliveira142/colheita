<#
.SYNOPSIS
  Atualiza as issues COL-001 a COL-032 que JA EXISTEM para ficarem iguais ao backlog
  (docs/backlog/issues-colheita.md): titulo, texto e campo Pontos do board.

.DESCRIPTION
  - Nao cria nem fecha issues: so edita as que encontra pelo codigo COL-XXX no titulo.
  - Issues fechadas continuam fechadas (so o texto muda).
  - pontos: 0 no backlog = campo Pontos fica vazio no board (ex.: COL-015, opcional).
  - Idempotente: issue que ja esta igual ao backlog e pulada. Pode rodar quantas vezes quiser.

.EXAMPLE
  # Ensaio (nao muda nada, so mostra o que faria)
  .\scripts\atualizar_issues.ps1 -Owner paulooliveira142 -Repo colheita -Projeto 1 -DryRun

  # Execucao real
  .\scripts\atualizar_issues.ps1 -Owner paulooliveira142 -Repo colheita -Projeto 1
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Owner,     # usuario dono do repo e do board
    [Parameter(Mandatory)] [string] $Repo,      # nome do repositorio, ex.: colheita
    [Parameter(Mandatory)] [int]    $Projeto,   # numero do board (URL .../projects/1)
    [string] $Arquivo = "docs/backlog/issues-colheita.md",
    [switch] $DryRun
)

$ErrorActionPreference = "Stop"
# Acentos corretos ao ler a saida do gh no Windows PowerShell 5.1
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$utf8SemBom = New-Object System.Text.UTF8Encoding($false)

# --- utilitarios ---------------------------------------------------------------

# Log estruturado em JSON (uma linha por evento)
function Write-Log([string]$Nivel, [string]$Msg, [hashtable]$Extra = @{}) {
    $evento = [ordered]@{ ts = (Get-Date).ToString("o"); nivel = $Nivel; msg = $Msg }
    foreach ($k in $Extra.Keys) { $evento[$k] = $Extra[$k] }
    Write-Host ($evento | ConvertTo-Json -Compress)
}

# Executa o gh e para o script se ele falhar
function Invoke-Gh([string[]]$Argumentos) {
    $saida = & gh @Argumentos
    if ($LASTEXITCODE -ne 0) { throw "gh falhou: gh $($Argumentos -join ' ')" }
    return $saida
}

# Normaliza texto para comparar (quebras de linha do Windows e espacos nas pontas)
function Normalize([string]$t) { return (($t -replace "`r`n", "`n").Trim()) }

# Le o Markdown e separa um bloco por card (cada bloco comeca com "# COL-XXX ")
function Read-Issues([string]$Caminho) {
    $texto = [IO.File]::ReadAllText((Resolve-Path $Caminho), [Text.Encoding]::UTF8) -replace "`r`n", "`n"
    $blocos = [regex]::Split($texto, '(?m)^(?=# COL-\d{3} )') | Where-Object { $_ -match '^# COL-\d{3} ' }
    foreach ($bloco in $blocos) {
        $linhas = $bloco.Trim() -split "`n"
        $titulo = $linhas[0].Substring(2).Trim()
        if ($linhas[1] -notmatch 'fase:\s*(\d+)\s*\|\s*pontos:\s*(\d+)') { throw "Metadados ausentes em: $titulo" }
        $pontos = [int]$Matches[2]
        $corpo = (($linhas[2..($linhas.Count - 1)]) -join "`n").Trim()
        $corpo = ($corpo -replace '(?s)\n---\s*$', '').Trim()   # remove o separador do fim
        [pscustomobject]@{ Codigo = $titulo.Split(' ')[0]; Titulo = $titulo; Pontos = $pontos; Corpo = $corpo }
    }
}

# --- 1. leitura do backlog -----------------------------------------------------

$cards = @(Read-Issues $Arquivo)
if ($cards.Count -ne 32) { throw "Esperava 32 cards em $Arquivo, encontrei $($cards.Count)." }
Write-Log "INFO" "backlog lido" @{ arquivo = $Arquivo; cards = $cards.Count }

# --- 2. issues existentes no GitHub --------------------------------------------

$json = Invoke-Gh @("issue", "list", "-R", "$Owner/$Repo", "--state", "all", "--limit", "200",
                    "--json", "number,title,body,state,url")
$issues = @{}
foreach ($i in ($json | ConvertFrom-Json)) {
    if ($i.title -match '^(COL-\d{3})\b') { $issues[$Matches[1]] = $i }
}
Write-Log "INFO" "issues encontradas no GitHub" @{ quantidade = $issues.Count }

# --- 3. comparacao: o que vai mudar --------------------------------------------

$plano = foreach ($c in $cards) {
    $i = $issues[$c.Codigo]
    [pscustomobject]@{
        Codigo      = $c.Codigo
        Issue       = if ($i) { "#$($i.number)" } else { "(nao achou)" }
        Estado      = if ($i) { $i.state } else { "" }
        MudaTitulo  = [bool]($i -and ($i.title -cne $c.Titulo))
        MudaTexto   = [bool]($i -and ((Normalize $i.body) -cne (Normalize $c.Corpo)))
        PontosNovo  = if ($c.Pontos -gt 0) { $c.Pontos } else { "(vazio)" }
        TituloNovo  = $c.Titulo
    }
}
$plano | Format-Table Codigo, Issue, Estado, MudaTitulo, MudaTexto, PontosNovo, TituloNovo -AutoSize | Out-Host

$faltando = @($plano | Where-Object { $_.Issue -eq "(nao achou)" })
if ($faltando.Count -gt 0) {
    Write-Log "WARN" "cards sem issue no GitHub (nao serao criados por este script)" @{ codigos = ($faltando.Codigo -join ",") }
}

if ($DryRun) {
    $n = @($plano | Where-Object { $_.MudaTitulo -or $_.MudaTexto }).Count
    Write-Log "INFO" "dry run: nada foi alterado" @{ issues_que_mudariam = $n; pontos_atualizados_em_todas = $true }
    return
}

# --- 4. ids do board (projeto e campo Pontos) -----------------------------------

$idProjeto = ((Invoke-Gh @("project", "view", "$Projeto", "--owner", $Owner, "--format", "json")) | ConvertFrom-Json).id
$campos = ((Invoke-Gh @("project", "field-list", "$Projeto", "--owner", $Owner, "--format", "json", "--limit", "100")) | ConvertFrom-Json).fields
$campoPontos = $campos | Where-Object { $_.name -eq "Pontos" }
if (-not $campoPontos) { throw "Campo 'Pontos' nao encontrado no board $Projeto." }

# --- 5. atualizacao ------------------------------------------------------------

$tmp = Join-Path $env:TEMP "colheita-issue-body.md"
$editadas = 0; $iguais = 0
foreach ($c in $cards) {
    $i = $issues[$c.Codigo]
    if (-not $i) { continue }
    $p = $plano | Where-Object { $_.Codigo -eq $c.Codigo }

    # titulo e texto: so edita se algo mudou
    if ($p.MudaTitulo -or $p.MudaTexto) {
        [IO.File]::WriteAllText($tmp, $c.Corpo, $utf8SemBom)
        Invoke-Gh @("issue", "edit", "$($i.number)", "-R", "$Owner/$Repo", "--title", $c.Titulo, "--body-file", $tmp) | Out-Null
        $editadas++
        Write-Log "INFO" "issue atualizada" @{ codigo = $c.Codigo; issue = $i.number; titulo = $p.MudaTitulo; texto = $p.MudaTexto }
        Start-Sleep -Seconds 2   # evita o limite de requisicoes do GitHub
    } else {
        $iguais++
    }

    # campo Pontos: item-add devolve o item que ja existe no board (nao duplica)
    $item = (Invoke-Gh @("project", "item-add", "$Projeto", "--owner", $Owner, "--url", $i.url, "--format", "json")) | ConvertFrom-Json
    if ($c.Pontos -gt 0) {
        Invoke-Gh @("project", "item-edit", "--id", $item.id, "--project-id", $idProjeto,
                    "--field-id", $campoPontos.id, "--number", "$($c.Pontos)") | Out-Null
    } else {
        Invoke-Gh @("project", "item-edit", "--id", $item.id, "--project-id", $idProjeto,
                    "--field-id", $campoPontos.id, "--clear") | Out-Null
    }
}

Remove-Item $tmp -ErrorAction SilentlyContinue
Write-Log "INFO" "concluido" @{ editadas = $editadas; ja_iguais = $iguais; sem_issue = $faltando.Count }
