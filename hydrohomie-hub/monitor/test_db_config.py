from pathlib import Path

from django.test import SimpleTestCase

from hydrohomie.dbconfig import build_databases

PG = {"DB_ENGINE": "postgres", "DB_NAME": "n", "DB_USER": "u",
      "DB_PASSWORD": "p", "DB_HOST": "h"}


class DbConfigTests(SimpleTestCase):
    def test_default_is_sqlite_in_data_dir(self):
        db = build_databases({}, Path("/data"))["default"]
        self.assertIn("sqlite3", db["ENGINE"])
        self.assertEqual(db["NAME"], Path("/data") / "db.sqlite3")

    def test_postgres_requires_tls_by_default(self):
        db = build_databases(PG, Path("/data"))["default"]
        self.assertIn("postgresql", db["ENGINE"])
        self.assertEqual(db["OPTIONS"]["sslmode"], "require")

    def test_postgres_missing_value_fails_loudly(self):
        env = {k: v for k, v in PG.items() if k != "DB_PASSWORD"}
        with self.assertRaises(KeyError):
            build_databases(env, Path("/data"))

    def test_unknown_engine_is_rejected(self):
        with self.assertRaises(RuntimeError):
            build_databases({"DB_ENGINE": "mysql"}, Path("/data"))