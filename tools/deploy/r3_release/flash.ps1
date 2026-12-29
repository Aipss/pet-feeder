[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('H05-B1-PWR-R3-500MS-ONCE')][string]$Profile,
    [Parameter(Mandatory=$true)][ValidateSet('COM17')][string]$Port,
    [switch]$VerifyOnly
)
$ErrorActionPreference = 'Stop'
if (-not $env:IDF_PATH) { throw 'Open ESP-IDF PowerShell first.' }
$Python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$Action = if ($VerifyOnly) { 'verify' } else { 'flash' }
& $Python -B (Join-Path $PSScriptRoot 'b1.py') $Action --port COM17
if ($LASTEXITCODE -ne 0) { throw "R3 $Action failed. Stop and review." }
