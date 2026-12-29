"""Check once, optionally serve LIVE with the same process credentials."""
import argparse
import sys
from .cloud import prompt, query, CloudError
from .data import live, now


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prompt', action='store_true', help='Use hidden terminal input')
    parser.add_argument('--serve', action='store_true', help='Serve on loopback after a successful check')
    args = parser.parse_args(argv)
    if args.prompt:
        prompt()
    try:
        sample = live(query(), now())
    except CloudError as e:
        sys.exit('LIVE unavailable: '+str(e))
    except Exception:
        sys.exit('LIVE unavailable: FORMAT')
    print('LIVE OK', sample['timestamp'], 'stale=', sample['stale'],
          'recognized=', len(sample['reported_at']))
    for name, stamp in sorted(sample['reported_at'].items()):
        print(name, stamp, 'stale=', sample['field_stale'][name])
    if args.serve:
        from .server import main as serve
        serve(['--mode', 'LIVE', '--host', '127.0.0.1', '--port', '8767', '--db', ':memory:'])


if __name__ == '__main__':
    main()
