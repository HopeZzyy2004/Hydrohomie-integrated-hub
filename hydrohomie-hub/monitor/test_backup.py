import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from django.test import SimpleTestCase

from .backup import backup_sqlite


class BackupTests(SimpleTestCase):
    def make_db(self, folder):
        path = Path(folder) / "db.sqlite3"
        con = sqlite3.connect(path)
        con.execute("create table t (v text)")
        con.execute("insert into t values ('kept')")
        con.commit()
        con.close()
        return path

    def test_backup_contains_the_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self.make_db(tmp)
            target = backup_sqlite(source, Path(tmp) / "backups")
            con = sqlite3.connect(target)
            try:
                self.assertEqual(con.execute("select v from t").fetchone()[0], "kept")
            finally:
                con.close()

    def test_old_backups_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self.make_db(tmp)
            start = datetime(2026, 1, 1)
            for i in range(5):
                backup_sqlite(source, Path(tmp) / "b", keep=3, now=start + timedelta(minutes=i))
            names = sorted(p.name for p in (Path(tmp) / "b").glob("*.sqlite3"))
            self.assertEqual(len(names), 3)
            self.assertIn("20260101-000400", names[-1])