$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$choices = @("$env:IDF_PYTHON_ENV_PATH\Scripts\python.exe","python","py")
$choices += @(Get-ChildItem "$env:USERPROFILE\.espressif\python_env\idf5.5*\Scripts\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
$best = $null
foreach ($p in $choices) {
  if (!(Get-Command $p -ErrorAction SilentlyContinue)) {continue}
  & $p -c "import sys,importlib.util;sys.exit(2 if sys.version_info<(3,9) else 0 if importlib.util.find_spec('serial') else 1)"
  if ($LASTEXITCODE -eq 0) {$best=$p;break}
  if ($LASTEXITCODE -eq 1) {$best=$p}
}
if (!$best) { throw 'Python 3.9+ required' }
& $best -B verify.py
if ($LASTEXITCODE -ne 0) { throw 'Verification failed' }
& $best -B app.py
exit $LASTEXITCODE
