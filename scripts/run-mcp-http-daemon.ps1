# Daemon HTTP local: un unico proceso persistente en este PC al que se conectan
# TODAS las instancias de Claude (Code y Desktop, cualquier proyecto), en vez de
# que cada sesion lance su propio proceso stdio.
#
# No requiere PLANE_API_KEY/PLANE_WORKSPACE_SLUG server-side: cada cliente los
# manda por header en cada conexion (Authorization: Bearer <PAT>, x-workspace-slug).
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $projectRoot "variables.env"

if (-not (Test-Path $envFile)) {
    Write-Error "No se encontro variables.env en $projectRoot. Copia variables.env.example a variables.env."
    exit 1
}

Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $key, $value = $line.Split("=", 2)
        [System.Environment]::SetEnvironmentVariable($key.Trim(), $value.Trim(), "Process")
    }
}

# uv necesita copiar en vez de hardlinkear: esta carpeta esta bajo OneDrive, que no
# soporta los hardlinks que uv usa por defecto para poblar su cache de paquetes.
$env:UV_LINK_MODE = "copy"

# Escucha en 0.0.0.0:8211 (todas las interfaces, hardcodeado por el server).
# Si no queres exponerlo a tu red local, bloquea el puerto 8211 entrante en el
# Firewall de Windows y usalo solo desde localhost.
& uvx plane-mcp-server http
exit $LASTEXITCODE
