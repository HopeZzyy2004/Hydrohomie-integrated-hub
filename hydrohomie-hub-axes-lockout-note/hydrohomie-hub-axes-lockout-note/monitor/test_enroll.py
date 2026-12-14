import io
import json
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from dotenv import dotenv_values

from .enroll import EnrollError, default_device_name, request_token

TOKEN = "hh_abcd1234_the-secret-part"
GOOD = {"ok": True, "token": TOKEN, "device_id": "abcd1234", "scopes": ["ingest", "sync"]}
URL = "https://example.org/api/device/v1/enroll/"


def fake_response(payload):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
    return response


class RequestTokenTests(SimpleTestCase):
    def test_the_code_and_name_are_sent_as_json(self):
        with patch("monitor.enroll.urllib.request.urlopen", return_value=fake_response(GOOD)) as urlopen:
            body = request_token(URL, "ABCD-EFGH-JKMN", "Laptop 2")
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(json.loads(request.data), {"code": "ABCD-EFGH-JKMN", "device_name": "Laptop 2"})
        self.assertEqual(body["token"], TOKEN)

    def test_a_refused_code_is_explained_without_repeating_it(self):
        error = urllib.error.HTTPError(URL, 400, "Bad Request", {}, io.BytesIO(b"{}"))
        with patch("monitor.enroll.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(EnrollError) as caught:
                request_token(URL, "ABCD-EFGH-JKMN", "Laptop 2")
        self.assertIn("wrong, already used or expired", str(caught.exception))
        self.assertNotIn("ABCD", str(caught.exception))

    def test_network_problems_and_odd_answers_are_reported(self):
        with patch("monitor.enroll.urllib.request.urlopen", side_effect=urllib.error.URLError("no route")):
            with self.assertRaises(EnrollError):
                request_token(URL, "x", "Laptop 2")
        for payload in ({"ok": True}, {"ok": False, "token": TOKEN}, {"ok": True, "token": "plain"}, ["x"]):
            with patch("monitor.enroll.urllib.request.urlopen", return_value=fake_response(payload)):
                with self.assertRaises(EnrollError, msg=payload):
                    request_token(URL, "x", "Laptop 2")

    def test_the_default_name_is_printable_and_short(self):
        name = default_device_name()
        self.assertTrue(0 < len(name) <= 80)
        self.assertTrue(name.isprintable())


class EnrollCommandTests(SimpleTestCase):
    def run_command(self, folder, **overrides):
        settings_for_test = dict(DATA_DIR=Path(folder), PUBLIC_SITE_URL="https://example.org")
        settings_for_test.update(overrides)
        out = io.StringIO()
        with override_settings(**settings_for_test):
            with patch("monitor.enroll.urllib.request.urlopen", return_value=fake_response(GOOD)):
                call_command("enroll_public", "--code", "ABCD-EFGH-JKMN", "--name", "Laptop 2", stdout=out)
        return out.getvalue()

    def test_the_token_is_saved_and_never_printed(self):
        with tempfile.TemporaryDirectory() as folder:
            printed = self.run_command(folder)
            self.assertEqual(dotenv_values(Path(folder) / ".env")["PUBLIC_SITE_TOKEN"], TOKEN)
        self.assertNotIn(TOKEN, printed)
        self.assertIn("Laptop 2", printed)

    def test_other_settings_in_the_file_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".env").write_text('SMS_ENABLED="True"\nPUBLIC_SITE_TOKEN="old"\n')
            self.run_command(folder)
            values = dotenv_values(Path(folder) / ".env")
        self.assertEqual(values["SMS_ENABLED"], "True")
        self.assertEqual(values["PUBLIC_SITE_TOKEN"], TOKEN)

    def test_it_refuses_without_a_valid_public_address(self):
        for url in ("", "http://example.org"):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(CommandError, msg=url):
                    self.run_command(folder, PUBLIC_SITE_URL=url)
                self.assertFalse((Path(folder) / ".env").exists())
