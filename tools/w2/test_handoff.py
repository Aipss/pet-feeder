"""No real credentials or external worktrees used."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import handoff_private as h


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.rel = Path('test.private.hpp')
        self.dst = self.root/self.rel
        mock = patch.object(h, 'git', side_effect=lambda root, cmd, *a: '' if cmd == 'ls-files' else str(self.rel))
        mock.start()
        self.addCleanup(mock.stop)

    def test_exclusive(self):
        with patch.object(Path, 'cwd', return_value=self.root):
            h.install(self.root, [(self.rel, b'fixture', True)])
            self.assertEqual(self.dst.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                h.install(self.root, [(self.rel, b'different', True)])
            self.assertEqual(self.dst.read_bytes(), b'fixture')

    def test_unsafe_modes_and_links(self):
        self.dst.touch(mode=0o644)
        with self.assertRaises(SystemExit):
            h.safe_path(self.root, self.rel, True)
        self.dst.chmod(0o600)
        os.link(self.dst, self.root/'alias')
        with self.assertRaises(SystemExit):
            h.safe_path(self.root, self.rel, True)
        self.dst.unlink()
        self.dst.symlink_to(self.root/'alias')
        with self.assertRaises(SystemExit):
            h.safe_path(self.root, self.rel, True)

    def test_git_checks(self):
        for result in ('tracked', ''):
            with patch.object(h, 'git', return_value=result), self.assertRaises(SystemExit):
                h.safe_path(self.root, self.rel, True)

    def test_must_apply_from_target(self):
        with self.assertRaises(SystemExit):
            h.install(self.root, [])

    def test_compare(self):
        self.assertTrue(h.identical(b'a\r\n', b'a\n', False))
        self.assertFalse(h.identical(b'a\r\n', b'a\n', True))
