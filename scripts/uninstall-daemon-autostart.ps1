# Quita la Scheduled Task del daemon HTTP de Plane MCP.
$taskName = "PlaneMcpDaemon"
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "Tarea '$taskName' eliminada (si existia)."
