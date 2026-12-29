param([Parameter(Mandatory=$true)][ValidatePattern('^COM[1-9][0-9]*$')][string]$Port)
$ErrorActionPreference = 'Stop'

function Close-CapturePort($Device) {
    if ($null -ne $Device) {
        try { $Device.Dispose() }
        catch { Write-Warning "Port cleanup failed. $($_.Exception.Message)" }
    }
}

$Buffer = [byte[]]::new(4096)
$LogPath = Join-Path $PWD 'h03a.log'
try {
    $File = [IO.File]::Open($LogPath, 'CreateNew', 'Write')
} catch {
    if (-not [IO.File]::Exists($LogPath)) { throw }
    $LogPath = Join-Path $PWD ("h03a-{0}-{1}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'), $PID)
    Write-Warning "h03a.log already exists. Keeping it and recording to $LogPath"
    $File = [IO.File]::Open($LogPath, 'CreateNew', 'Write')
}

$Serial = $null
$Started = $false
$Received = 0
$Timer = [Diagnostics.Stopwatch]::new()
$Attempts = 0
try {
    Write-Host "Recording to $LogPath"
    while ($Timer.Elapsed.TotalSeconds -lt 150) {
        if ($null -eq $Serial) {
            if (++$Attempts -gt 40) { throw "Retry limit reached. Check $Port and close other monitors." }
            try {
                $Serial = [System.IO.Ports.SerialPort]::new($Port,115200)
                $Serial.ReadTimeout = 250
                $Serial.Open()
            } catch {
                $Reason = $_.Exception.GetBaseException()
                Close-CapturePort $Serial
                $Serial = $null
                if (($Reason -isnot [IO.IOException]) -and ($Reason -isnot [UnauthorizedAccessException])) { throw }
                if ($Attempts % 10 -eq 1) { Write-Warning "Waiting for $Port. $($Reason.Message)" }
                Start-Sleep -Milliseconds 500
                continue
            }
            if (!$Started) {
                $Started = $true
                $Timer.Start()
                Write-Host 'Press EN once now. Recording for 150 seconds.'
            } else { Write-Host "Reconnected to $Port. No further reset needed." }
        }
        try {
            $N = $Serial.Read($Buffer,0,$Buffer.Length)
        } catch {
            $Reason = $_.Exception.GetBaseException()
            if ($Reason -is [TimeoutException]) { continue }
            if (($Reason -isnot [IO.IOException]) -and ($Reason -isnot [InvalidOperationException])) { throw }
            Write-Warning "$Port disconnected. Retrying the same port. $($Reason.Message)"
            Close-CapturePort $Serial
            $Serial = $null
            $File.Flush()
            Start-Sleep -Milliseconds 500
            continue
        }
        $File.Write($Buffer,0,$N)
        $Received += $N
    }
    if (!$Received) { throw "No bytes received. Check $Port after reset." }
    if ($null -eq $Serial) { Write-Warning 'Capture ended while disconnected. Log may be incomplete.' }
} finally {
    $File.Dispose()
    Close-CapturePort $Serial
    Write-Host "Saved $Received bytes to $LogPath"
}
