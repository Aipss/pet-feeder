#!/bin/bash
# Host mbedTLS from the installed IDF source, disposable key and mock app.
set -eu
b=/tmp/act04-mbed
src="$IDF_PATH/components/mbedtls/mbedtls"
cmake -S "$src" -B "$b" -DENABLE_TESTING=OFF -DENABLE_PROGRAMS=OFF
cmake --build "$b" --target mbedcrypto --parallel 12
python -B - <<'PY' >"$b/check.cpp"
from tools.act04.reviewer import ec,hashes,ser,Path
k=ec.generate_private_key(ec.SECP256R1())
pub=k.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
msg=b"ACT04"+(77).to_bytes(4,"little")+bytes(64)
raw=bytes(32)+k.sign(msg,ec.ECDSA(hashes.SHA256()))
print("""
#include <cstdint>
#include <cstring>
#include <cassert>
#include "mbedtls/pk.h"
#include "mbedtls/sha256.h"
struct App {unsigned char app_elf_sha256[32];} app{};
App* esp_app_get_description(){return &app;}
""")
print("constexpr unsigned char public_der[]={"+",".join(map(str,pub))+"};")
s=Path("tools/act04/interlock.hpp").read_text()
print(s[s.index("static bool verify_signature"):s.index("#else")])
print(s[s.index("static bool permit"):])
print('int main(){char buffer[]="'+raw.hex()+'";')
print('''assert(permit(buffer,77)); assert(!permit(buffer,78));
    app.app_elf_sha256[0]=1;assert(!permit(buffer,77));app.app_elf_sha256[0]=0;
    buffer[0]='1';assert(!permit(buffer,77)); buffer[0]='0';
    buffer[64]='0';assert(!permit(buffer,77));assert(!permit("bad",77));}''')
PY
g++ -std=c++20 -I"$src/include" "$b/check.cpp" "$b/library/libmbedcrypto.a" "$b"/3rdparty/*/lib*.a -o "$b/check"
timeout 5 "$b/check"
echo 'PASS host mbedTLS disposable signature, wrong boot, app, evidence, signature, partial'
