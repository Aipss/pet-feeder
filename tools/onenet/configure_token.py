#!/usr/bin/env python3
"""Generate a device-scoped OneNET Token without printing the key or token."""

import argparse
import base64
import binascii
import getpass
import hmac
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import quote

PRODUCT = "di441sJSxa"
DEVICE = "PetFeeder-001"
CONFIG_DIR = Path(__file__).resolve().parents[2] / "firmware/petfeeder/components/onenet"


def device_token(device_key, product, device, expiry):
    version, method = "2018-10-31", "sha256"
    resource = f"products/{product}/devices/{device}"
    key = base64.b64decode(device_key, validate=True)
    if not key:
        raise ValueError("empty key")
    message = f"{expiry}\n{method}\n{resource}\n{version}".encode()
    signature = base64.b64encode(hmac.digest(key, message, method)).decode("ascii")
    return (
        f"version={version}&res={quote(resource, safe='')}&et={expiry}"
        f"&method={method}&sign={quote(signature, safe='')}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7, help="Token validity in days, default 7")
    args = parser.parse_args()
    if not 1 <= args.days <= 90:
        parser.error("--days must be between 1 and 90")

    private = CONFIG_DIR / "onenet_credentials.private.hpp"
    sample = CONFIG_DIR / "onenet_credentials.example.hpp"
    if private.is_symlink():
        parser.exit(1, "Refusing to replace a symlinked private header.\n")
    settings = (private if private.exists() else sample).read_text()
    for field, value in (("product", PRODUCT), ("device", DEVICE)):
        if not re.search(rf'(?m)^inline constexpr char onenet_{field}\[\] = "{re.escape(value)}";$', settings):
            parser.exit(1, "Private header does not identify the PetFeeder test device.\n")

    if not os.isatty(0):
        parser.exit(1, "Run this command from a local interactive terminal.\n")
    expiry = int(time.time()) + args.days * 86400
    try:
        token = device_token(getpass.getpass("OneNET device key (hidden): ").strip(), PRODUCT, DEVICE, expiry)
    except (ValueError, binascii.Error):
        parser.exit(1, "Invalid Base64 device key.\n")
    settings, count = re.subn(
        r'(?m)^(inline constexpr char onenet_token\[\] = )"[^"\n]*";$',
        lambda match: f'{match[1]}"{token}";',
        settings,
    )
    if count != 1:
        parser.exit(1, "Expected exactly one onenet_token assignment in the private header.\n")
    with tempfile.NamedTemporaryFile(mode="w", dir=CONFIG_DIR, delete=False) as handle:
        path = Path(handle.name)
        try:
            handle.write(settings)
            handle.flush()
            os.fsync(handle.fileno())
            path.replace(private)
        finally:
            path.unlink(missing_ok=True)
    print(f"Updated private OneNET configuration. Token expires at Unix UTC {expiry}.")


if __name__ == "__main__":
    main()
