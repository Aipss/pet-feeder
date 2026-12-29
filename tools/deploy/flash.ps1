param(
    [Parameter(Mandatory=$true)][ValidateSet('A','B','C','D','E','F','H05-A','H05-B','H05-B1-PWR','H05-B1-PWR-R2','H05-B1-PWR-R2-DRY','H05-B1-PWR-R3-DRY')][string]$Profile,
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^COM[1-9][0-9]*$')]
    [string]$Port
)
$ErrorActionPreference = 'Stop'
if (-not $env:IDF_PATH) { throw 'Open ESP-IDF PowerShell first.' }
$Python = if ($env:IDF_PYTHON_ENV_PATH) {
    Join-Path $env:IDF_PYTHON_ENV_PATH 'Scripts\python.exe'
} else { (Get-Command python -ErrorAction Stop).Source }
$Version = & $Python -c 'import esptool; print(esptool.__version__)'
$VersionMatch = [regex]::Match([string]$Version, '^([45])\.')
if ($LASTEXITCODE -ne 0 -or -not $VersionMatch.Success) {
    throw "Unsupported esptool version: $Version"
}
$Modern = $VersionMatch.Groups[1].Value -eq '5'
Write-Host "esptool $Version"
foreach ($Line in Get-Content (Join-Path $PSScriptRoot 'SHA256SUMS')) {
    if ($Line -notmatch '^([0-9a-f]{64})  ([a-zA-Z0-9_.-]+)$') { throw 'Invalid checksum list' }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $PSScriptRoot $Matches[2])).Hash -ine $Matches[1]) { throw 'Checksum failed' }
}
$Manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') | ConvertFrom-Json
if ($Manifest.profile -cne "Deploy-SAFE-$Profile") { throw 'Wrong safety profile' }
if ($Manifest.chip -cne 'esp32s3') { throw 'Unexpected target.' }
$Expected = @{'0x0'='bootloader.bin'; '0x9000'='partition-table.bin'; '0x10000'='petfeeder.bin'}
$MaxBytes = @{'0x0'=0x9000; '0x9000'=0x1000; '0x10000'=0x7d0000}
$FlashImages = [System.Collections.Generic.List[string]]::new()
if ($Manifest.images.Count -ne $Expected.Count) { throw 'Unexpected image count.' }
foreach ($Image in $Manifest.images) {
    $Offset = [string]$Image.offset
    if (-not $Expected.ContainsKey($Offset) -or $Image.file -cne $Expected[$Offset]) {
        throw "Unexpected flash location: $Offset"
    }
    $Expected.Remove($Offset)
    $File = Join-Path $PSScriptRoot $Image.file
    $Length = (Get-Item -LiteralPath $File).Length
    if ($Length -ne $Image.bytes -or $Length -le 0 -or $Length -gt $MaxBytes[$Offset]) {
        throw "Image size mismatch: $($Image.file)"
    }
    if ((Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -ine $Image.sha256) {
        throw "SHA256 mismatch: $($Image.file)"
    }
    $FlashImages.Add($Offset)
    $FlashImages.Add($File)
}
if ($Manifest.mode -cne 'dio' -or $Manifest.freq -cne '80m' -or $Manifest.size -cne '16MB') {
    throw 'Unexpected flash settings.'
}
$FlashCommand = if ($Modern) {
    @('write-flash', '--flash-mode', $Manifest.mode, '--flash-freq', $Manifest.freq, '--flash-size', $Manifest.size)
} else {
    @('write_flash', '--flash_mode', $Manifest.mode, '--flash_freq', $Manifest.freq, '--flash_size', $Manifest.size)
}
& $Python -m esptool --chip esp32s3 --port $Port --baud 460800 @FlashCommand @FlashImages
if ($LASTEXITCODE -ne 0) { throw "Flashing failed, esptool exit $LASTEXITCODE" }
