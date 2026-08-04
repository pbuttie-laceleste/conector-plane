# Carga .env del repo y arranca plane-mcp-server en modo stdio para Claude Code / Claude Desktop.
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $projectRoot ".env"

if (-not (Test-Path $envFile)) {
    Write-Error "No se encontro .env en $projectRoot. Copia .env.example a .env y completa tus credenciales de Plane."
    exit 1
}

Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        [System.Environment]::SetEnvironmentVariable($key.Trim(), $value.Trim(), "Process")
    }
}

# uv necesita copiar en vez de hardlinkear: esta carpeta esta bajo OneDrive, que no soporta
# los hardlinks que uv usa por defecto para poblar su cache de paquetes.
$env:UV_LINK_MODE = "copy"

& uvx plane-mcp-server stdio
exit $LASTEXITCODE
