[CmdletBinding()]
param([switch]$VerifyOnly, [switch]$Flash)
$ErrorActionPreference = 'Stop'
if ($VerifyOnly -and $Flash) { throw 'Choose either -VerifyOnly or -Flash' }
$Action = if ($Flash) { 'flash' } else { 'verify' }
$Python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
& $Python -B (Join-Path $PSScriptRoot 'deploy.py') $Action
if ($LASTEXITCODE -ne 0) { throw "ACT02 $Action failed. Stop and preserve logs." }
