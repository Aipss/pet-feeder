"""Local plan storage only. No cloud, timer or dispatch adapter."""
from contextlib import closing
from pathlib import Path
import sqlite3

from .store import Store, now

MODE = 'STAGING'
APP_ID = 0x43303753  # C07S


def reject_staging(path):
    path = Path(path)
    if path.exists():
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute('PRAGMA application_id').fetchone()[0] == APP_ID:
                raise ValueError('Staging database cannot be opened in live mode')


class StagingPlans(Store):
    def __init__(self, path, clock=now):
        path = Path(path)
        if (str(path) == ':memory:' or path.is_symlink() or
                path.resolve() == (Path.home()/'.petfeeder-c07.sqlite').resolve()):
            raise ValueError('Use a dedicated staging database')
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            marker = db.execute('PRAGMA application_id').fetchone()[0]
            tables = db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            if not marker and not tables:
                db.execute(f'PRAGMA application_id={APP_ID}')
                # Legacy R1 also checks snapshot.binding before it starts workers.
                # This non-device binding can never equal its SHA256 hex digest.
                db.execute("CREATE VIEW snapshot AS SELECT 'STAGING_ONLY' AS binding")
            elif marker != APP_ID or db.execute('SELECT binding FROM snapshot').fetchone() != ('STAGING_ONLY',):
                raise ValueError('Existing database is not C07 staging')
        super().__init__(path, clock=clock)

    def snapshot(self):
        return dict(label='NOT_SYNCED', checked_at=None, next_utc=None, rev=None)

    def tick(self):
        # Even an accidental scheduler tick must never create an audit job.
        return None

    def feed(self, *args, **kwargs):
        raise ValueError('Dispatch disabled in staging')
