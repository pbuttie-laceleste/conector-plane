<#
.SYNOPSIS
    Deja esta maquina lista para operar Plane desde Claude.

.DESCRIPTION
    Tres cosas, todas idempotentes (se puede volver a correr cuando cambien las reglas):
      1. Registra el MCP remoto 'plane' en Claude Code, con el PAT de esta persona.
      2. Inserta las reglas de Plane en el ~/.claude/CLAUDE.md global, entre marcadores.
      3. Copia el skill /cierre-jornada a ~/.claude/skills/.
    Al final verifica el handshake contra el servidor.

    El PAT NO se guarda en ningun archivo de este repo: va a la config de Claude Code.

.PARAMETER Pat
    Personal Access Token de Plane. Si no se pasa, se pide por consola (oculto).

.PARAMETER DisplayName
    Tu usuario de Plane (ilinzoain, pbuttie, jzuin, tcarrizo). Si no se pasa, se pide.

.PARAMETER SkipMcp
    No tocar la config del MCP; solo actualizar CLAUDE.md y el skill.

.EXAMPLE
    ./scripts/onboard.ps1
.EXAMPLE
    ./scripts/onboard.ps1 -DisplayName jzuin -SkipMcp
#>
param(
    [string]$Pat,
    [string]$DisplayName,
    [switch]$SkipMcp
)

$ErrorActionPreference = 'Stop'

$McpUrl        = 'https://mcp.plataformaceleste.com/http/api-key/mcp'
$WorkspaceSlug = 'proyectos'
$BeginMarker   = '<!-- BEGIN conector-plane: reglas de Plane (generado por scripts/onboard.ps1) -->'
$EndMarker     = '<!-- END conector-plane -->'

$RepoRoot   = Split-Path -Parent $PSScriptRoot
$SharedDir  = Join-Path $RepoRoot 'shared'
$ClaudeHome = Join-Path $HOME '.claude'
$ClaudeMd   = Join-Path $ClaudeHome 'CLAUDE.md'
$SkillDir   = Join-Path $ClaudeHome 'skills\cierre-jornada'

function Write-Step($n, $msg) { Write-Host "[$n/4] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)       { Write-Host "      OK  $msg" -ForegroundColor Green }
function Write-Warn2($msg)    { Write-Host "      !   $msg" -ForegroundColor Yellow }
# UTF-8 sin BOM en PowerShell 5.1 y en 7+ por igual
function Write-Utf8($path, $text) {
    [IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding($false)))
}
# Get-Content -Raw lee en ANSI en PowerShell 5.1 y rompe los acentos
function Read-Utf8($path) { [IO.File]::ReadAllText($path) }

# --- 0. Datos de la persona -------------------------------------------------
if (-not $DisplayName) {
    $DisplayName = Read-Host 'Tu usuario de Plane (ilinzoain / pbuttie / jzuin / tcarrizo)'
}
if (-not $DisplayName) { throw 'Hace falta el display_name de Plane.' }

if (-not $SkipMcp -and -not $Pat) {
    Write-Host 'Pega tu PAT de Plane (Profile Settings -> API Tokens). No se muestra al tipear.'
    $secure = Read-Host 'PAT' -AsSecureString
    $Pat = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}
if (-not $SkipMcp -and -not $Pat) { throw 'Hace falta el PAT.' }

# --- 1. MCP en Claude Code --------------------------------------------------
Write-Step 1 'Registrando el MCP remoto en Claude Code'
if ($SkipMcp) {
    Write-Warn2 'omitido (-SkipMcp)'
} elseif (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Warn2 'no encontre el CLI "claude". Instala Claude Code y volve a correr el script.'
} else {
    # remove primero: 'mcp add' falla si ya existe un server con ese nombre
    try { claude mcp remove --scope user plane 2>$null | Out-Null } catch {}
    claude mcp add --scope user --transport http plane $McpUrl `
        --header "Authorization: Bearer $Pat" `
        --header "x-workspace-slug: $WorkspaceSlug"
    if ($LASTEXITCODE -ne 0) { throw 'claude mcp add fallo.' }
    Write-Ok 'server "plane" registrado con --scope user (vale para todos tus repos)'
}

# --- 2. Reglas en el CLAUDE.md global --------------------------------------
Write-Step 2 'Insertando las reglas de Plane en el CLAUDE.md global'
if (-not (Test-Path $ClaudeHome)) { New-Item -ItemType Directory -Path $ClaudeHome | Out-Null }

$rules = Read-Utf8 (Join-Path $SharedDir 'CLAUDE.plane.md')
$rules = $rules.Replace('{{DISPLAY_NAME}}', $DisplayName)
$block = "$BeginMarker`n$rules`n$EndMarker"

if (Test-Path $ClaudeMd) {
    $current = Read-Utf8 $ClaudeMd
    $pattern = [regex]::Escape($BeginMarker) + '[\s\S]*?' + [regex]::Escape($EndMarker)
    if ($current -match $pattern) {
        $current = [regex]::Replace($current, $pattern, { param($m) $block })
        Write-Ok 'bloque existente reemplazado (el resto del archivo quedo intacto)'
    } else {
        $current = $current.TrimEnd() + "`n`n" + $block + "`n"
        Write-Ok 'bloque agregado al final del archivo'
    }
    Write-Utf8 $ClaudeMd $current
} else {
    Write-Utf8 $ClaudeMd ($block + "`n")
    Write-Ok 'CLAUDE.md creado'
}

# --- 3. Skill /cierre-jornada ----------------------------------------------
Write-Step 3 'Copiando el skill /cierre-jornada'
if (-not (Test-Path $SkillDir)) { New-Item -ItemType Directory -Path $SkillDir -Force | Out-Null }
Copy-Item (Join-Path $SharedDir 'skills\cierre-jornada\SKILL.md') $SkillDir -Force
Write-Ok $SkillDir

# --- 4. Verificacion --------------------------------------------------------
Write-Step 4 'Verificando el handshake contra el servidor MCP'
if ($SkipMcp) {
    Write-Warn2 'omitido (-SkipMcp)'
} else {
    $body = @{
        jsonrpc = '2.0'; id = 1; method = 'initialize'
        params  = @{
            protocolVersion = '2024-11-05'
            capabilities    = @{}
            clientInfo      = @{ name = 'onboard.ps1'; version = '1.0' }
        }
    } | ConvertTo-Json -Depth 6

    try {
        $resp = Invoke-WebRequest -Method Post -Uri $McpUrl -Body $body -ContentType 'application/json' -Headers @{
            'Authorization'    = "Bearer $Pat"
            'x-workspace-slug' = $WorkspaceSlug
            'Accept'           = 'application/json, text/event-stream'
        }
        if ($resp.Content -match 'Plane MCP Server') {
            Write-Ok 'el servidor respondio y el PAT es valido'
        } else {
            Write-Warn2 "respuesta inesperada: $($resp.StatusCode)"
        }
    } catch {
        Write-Warn2 "no pude verificar: $($_.Exception.Message)"
        Write-Warn2 'si dice 401, el PAT esta mal o fue revocado.'
    }
}

Write-Host ''
Write-Host 'Listo. Reinicia Claude Code y corre /mcp: tiene que decir "plane - Connected".' -ForegroundColor Green
Write-Host 'Prueba: "listame las tareas abiertas de Helpdesk".'
