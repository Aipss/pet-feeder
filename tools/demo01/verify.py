import hashlib,pathlib
base=pathlib.Path(__file__).resolve().parent
for row in (base/'SHA256SUMS').read_text().splitlines():
    sha,file=row.split('  ',1)
    if hashlib.sha256((base/file).read_bytes()).hexdigest()!=sha:
        raise SystemExit('Hash mismatch: '+file)
print('SHA256 OK')
