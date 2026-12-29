param([switch]$VerifyOnly,[switch]$Flash,[ValidatePattern('^COM[1-9][0-9]*$')][string]$Port='COM17')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Get-Content SHA256SUMS | ForEach-Object {
    $sha,$name=$_ -split '  ',2
    if ((Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash -ne $sha) { throw "Bad SHA256 $name" }
}
Write-Host 'DEMO-01-SENSE SHA256 OK'
if ($VerifyOnly -or !$Flash) {return}
if ((Read-Host "Disconnect battery B and MG996R. Close all serial apps. Type SENSE $Port") -cne "SENSE $Port") {throw 'Cancelled'}
python -m esptool --chip esp32s3 --port $Port --baud 460800 write_flash --flash_mode dio --flash_freq 80m --flash_size 16MB 0x0 bootloader.bin 0x9000 partition-table.bin 0x10000 petfeeder.bin
if ($LASTEXITCODE -ne 0) {throw 'Flash failed'}
