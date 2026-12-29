"""Optional W2 receiver. Install beside the frozen logs.py and switch.py."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import logs
import switch
from verify import verify, require, sha

ROOT = Path(__file__).resolve().parent


def binding(meta, receipt):
    require(meta['classification'] == 'PRIVATE' and receipt['action'] == 'install'
            and receipt['nvs_unchanged_before_reset'] is True, 'installation required')
    for key in ('git_commit', 'profile', 'firmware_version', 'app_file_sha256',
                'readback_length', 'flash_offset', 'partition_sha256', 'embedded_digest'):
        require(receipt[key] == meta[key], 'wrong readback: ' + key)
    require(receipt['readback_sha256'] == meta['app_file_sha256']
            and receipt['readback_length'] == meta['app_file_bytes'], 'wrong APP')
    return {k: receipt[k] for k in ('profile', 'git_commit', 'firmware_version',
            'app_file_sha256', 'readback_sha256', 'flash_offset', 'readback_length')}


def record(folder, chunks, evidence):
    folder.mkdir(mode=0o700)
    raw = folder/'monitor.log'
    digest = hashlib.sha256()
    counts = collections.Counter()
    length = 0
    complete = False
    with (folder/'source.json').open('x') as out:
        json.dump(evidence, out, indent=2)
    try:
        with raw.open('xb', buffering=0) as stream, (folder/'records.jsonl').open('x', encoding='ascii') as decoded:
            def tee():
                nonlocal length
                for block in chunks:
                    if not block:
                        continue
                    if stream.write(block) != len(block):
                        raise OSError('short capture write')
                    digest.update(block)
                    length += len(block)
                    yield block
            for row in logs.records(tee()):
                counts[row['type']] += 1
                print(json.dumps(row, allow_nan=False), file=decoded, flush=True)
            complete = True
    finally:
        with (folder/'capture.json').open('x') as out:
            json.dump(dict(complete=complete, bytes=length, raw_sha256=digest.hexdigest(),
                           parsed_counts=counts, boot_marker_seen=bool(counts['BOOT'])), out, indent=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--exclusive', action='store_true', required=True)
    parser.add_argument('--startup', action='store_true')
    parser.add_argument('--seconds', type=int, default=120)
    args = parser.parse_args()
    require(os.name == 'nt' and sys.stdin.isatty(), 'Windows exclusive capture only')
    require(1 <= args.seconds <= 3600 and (not args.startup or args.seconds >= 120), 'duration')
    meta, _ = verify(ROOT)
    require(not (ROOT/'before-rollback').exists(), 'rollback detected')
    raw_receipt = (ROOT/'before-install/readback.json').read_bytes()
    info = binding(meta, json.loads(raw_receipt))
    info.update(receipt_sha256=sha(raw_receipt), requested_seconds=args.seconds,
                source='installation readback, not a live flash query')
    if args.startup:
        switch.prepare()
        require(not (ROOT/'ACT06-R1-installed.json').exists(), 'existing receipt')
    require(input('Type W2 BOOT RELEASED for authorized exclusive receive > ') ==
            'W2 BOOT RELEASED', 'cancelled')
    folder = ROOT/('VIS05-' + time.strftime('%Y%m%d-%H%M%S'))
    record(folder, logs.capture(args.seconds), info)
    print('Saved local restricted evidence', folder.name)
    if args.startup:
        with (folder/'records.jsonl').open(encoding='ascii') as saved:
            switch.finish(map(json.loads, saved))


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, Exception) as exc:
        sys.exit('HOLD: ' + type(exc).__name__ + '. Retain any partial capture privately.')
