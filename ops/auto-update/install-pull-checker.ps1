param(
    [string]$TaskName = 'MSC Main Pull Safety Net',
    [int]$IntervalMinutes = 15,
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if ($IntervalMinutes -lt 5) {
    throw 'IntervalMinutes must be at least 5.'
}

$checker = Join-Path $PSScriptRoot 'check-main.ps1'
if (-not (Test-Path $checker -PathType Leaf)) {
    throw "Pull checker missing: $checker"
}

$escaped = $checker.Replace('"', '`"')
$argument = "-NoProfile -ExecutionPolicy Bypass -File `"$escaped`" -DeployIfBehind"

if ($ValidateOnly) {
    Write-Host "Scheduled-task installer preflight OK."
    Write-Host "Task: $TaskName"
    Write-Host "Interval: $IntervalMinutes minutes"
    Write-Host "Command: powershell.exe $argument"
    exit 0
}

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argument
$logonTrigger = New-ScheduledTaskTrigger -AtLogOn
$repeatTrigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(2) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew

$principal = New-ScheduledTaskPrincipal `
    -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger @($logonTrigger, $repeatTrigger) `
    -Settings $settings `
    -Principal $principal `
    -Description 'Checks the CI-approved MSC deployment ref and invokes the shared safe deploy/rollback engine when this PC is behind.' `
    -Force | Out-Null

Write-Host "Installed scheduled task: $TaskName"
Write-Host "MSC will check the CI-approved deployment ref at logon and every $IntervalMinutes minutes while the task schedule remains active."
