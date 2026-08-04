# Registra una Scheduled Task de Windows (usuario actual, sin admin) que arranca
# el daemon HTTP de Plane MCP al iniciar sesion. Correr una sola vez.
$ErrorActionPreference = "Stop"
$scriptPath = Join-Path (Split-Path -Parent $PSScriptRoot) "scripts\run-mcp-http-daemon.ps1"
$taskName = "PlaneMcpDaemon"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Corre plane-mcp-server en modo HTTP en localhost:8211 para que cualquier instancia de Claude en este PC se conecte." `
    -Force | Out-Null

Write-Host "Tarea '$taskName' registrada. Se va a iniciar automaticamente en cada logon."
Write-Host "Para desinstalarla: scripts\uninstall-daemon-autostart.ps1"
