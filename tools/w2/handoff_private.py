"""Local handoff from the authenticated C worktree. No network or device IO."""
import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import prepare_w2_private as cfg

require = cfg.require


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def directory(p):
    require(p.is_absolute() and p.resolve(strict=True) == p and p.is_dir()
            and p.stat().st_uid == os.getuid() and not p.stat().st_mode & 0o022,
            'unsafe directory or symlink')


def root_check(root, branch):
    directory(root)
    require((root/'.git').is_file() and not (root/'.git').is_symlink()
            and git(root, 'rev-parse', '--show-toplevel') == str(root)
            and git(root, 'branch', '--show-current') == branch, 'wrong linked worktree')
    common = git(root, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    require(common == git(cfg.ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir'),
            'different repository')


def safe_path(root, rel, private):
    p = root/rel
    for parent in p.parents:
        directory(parent)
        if parent == root:
            break
    require(not p.is_symlink() and not git(root, 'ls-files', '--', rel)
            and git(root, 'check-ignore', '--', rel) == str(rel), 'tracked, linked or exposed')
    if p.exists():
        s = p.stat()
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_uid == os.getuid()
                and not s.st_mode & 0o022 and (not private or stat.S_IMODE(s.st_mode) == 0o600),
                'unsafe file permissions or link')
    return p


def identical(a, b, private):
    return a == b if private else a.replace(b'\r\n', b'\n') == b.replace(b'\r\n', b'\n')


def plan(source, target):
    root_check(source, 'task-c/sense-iot')
    root_check(target, 'task-00/integration')
    for name in ('tools/w2/prepare_w2_private.py', 'tools/onenet/configure_token.py'):
        p = source/name
        require(p.resolve() == p and p.read_bytes() == (cfg.ROOT/name).read_bytes(),
                'source validator mismatch')
    todo = []
    headers = []
    for model in (cfg.CA, cfg.WIFI, cfg.CLOUD):
        private = model != cfg.CA
        rel = model.relative_to(cfg.ROOT)
        src = safe_path(source, rel, private)
        dst = safe_path(target, rel, private)
        require(src.is_file(), 'missing source')
        data = src.read_bytes()
        if private:
            template = str(rel).replace('.private.', '.example.')
            for root in (source, target):
                f = root/template
                require(f.resolve() == f and f.read_text() == cfg.sample(model),
                        'template/product/device/host mismatch')
            headers.append(data.decode())
        if dst.exists():
            require(identical(data, dst.read_bytes(), private), 'different target, refusing overwrite')
        else:
            todo.append((rel, data, private))
    # Run the unmodified validator in the source linked worktree.
    subprocess.run([sys.executable, '-B', 'tools/w2/prepare_w2_private.py', '--check'],
                   cwd=source, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    expiry = cfg.validate(*headers)
    require(expiry > 1798693200, 'expiry before acceptance')
    print('PASS identity, CA, permissions, Git exclusions. Expiry UTC',
          time.strftime('%FT%TZ', time.gmtime(expiry)), 'remaining seconds', int(expiry-time.time()))
    return todo


def install(target, todo):
    require(Path.cwd() == target, 'apply only from target root')
    for rel, data, private in todo:
        dst = safe_path(target, rel, private)
        fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, type=Path)
    p.add_argument('--target', required=True, type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true')
    group.add_argument('--apply', action='store_true')
    a = p.parse_args()
    todo = plan(a.source, a.target)
    print('Missing target files:', len(todo))
    if a.apply:
        install(a.target, todo)
        require(not plan(a.source, a.target), 'incomplete handoff')
        print('PASS target files. Rebuild in a fresh private directory.')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt):
        sys.exit('HOLD: verify permissions, binding and source configuration locally')
