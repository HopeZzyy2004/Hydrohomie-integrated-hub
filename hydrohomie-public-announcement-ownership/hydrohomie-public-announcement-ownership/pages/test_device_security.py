import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.http import JsonResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pages import ratelimit
from pages.deviceauth import device_required
from pages.models import AuditLog, DeviceToken, EnrollmentCode, RateLimitBucket
from pages.security import client_ip


def post_json(client, name, payload, **extra):
    return client.post(reverse(name), data=json.dumps(payload),
                       content_type="application/json", **extra)


def auth(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


class DeviceTokenTests(TestCase):
    def test_token_is_stored_hashed(self):
        device, token = DeviceToken.issue("Hall laptop", ["sync"])
        secret = token.split("_", 2)[2]
        self.assertNotIn(secret, device.secret_hash)
        self.assertEqual(len(device.secret_hash), 64)

    def test_valid_token_reaches_ping(self):
        _, token = DeviceToken.issue("Hall laptop", ["sync"])
        response = self.client.get(reverse("device-ping"), **auth(token))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["device"], "Hall laptop")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_missing_wrong_malformed_tokens_are_rejected(self):
        device, token = DeviceToken.issue("Hall laptop", ["sync"])
        bad = [{}, auth("nonsense"), auth(f"hh_{device.prefix}_wrong"), auth("hh__"),
               {"HTTP_AUTHORIZATION": "Basic abc"}]
        for headers in bad:
            self.assertEqual(self.client.get(reverse("device-ping"), **headers).status_code, 401)

    def test_revoked_device_is_rejected(self):
        device, token = DeviceToken.issue("Lost laptop", ["sync"])
        device.revoke()
        self.assertEqual(self.client.get(reverse("device-ping"), **auth(token)).status_code, 401)

    def test_scope_is_enforced(self):
        _, token = DeviceToken.issue("Ingest only", ["ingest"])
        view = device_required("staff_admin")(lambda request: JsonResponse({"ok": True}))
        request = RequestFactory().get("/x", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(view(request).status_code, 403)

    def test_repeated_failures_lock_the_address_out(self):
        _, token = DeviceToken.issue("Hall laptop", ["sync"])
        for _ in range(20):
            self.client.get(reverse("device-ping"), **auth("hh_aaaaaaaa_bad"))
        self.assertEqual(self.client.get(reverse("device-ping"), **auth(token)).status_code, 429)

    @override_settings(DEVICE_RATE_LIMIT_PER_MINUTE=3)
    def test_per_device_rate_limit(self):
        _, token = DeviceToken.issue("Chatty", ["sync"])
        codes = [self.client.get(reverse("device-ping"), **auth(token)).status_code for _ in range(5)]
        self.assertEqual(codes, [200, 200, 200, 429, 429])


class EnrollmentTests(TestCase):
    def enroll(self, code, name="Hall laptop", **extra):
        return post_json(self.client, "device-enroll", {"code": code, "device_name": name}, **extra)

    def test_code_works_once_and_token_authenticates(self):
        row, code = EnrollmentCode.issue(note="test")
        self.assertNotIn(code.replace("-", ""), row.code_hash)
        first = self.enroll(code)
        self.assertEqual(first.status_code, 200)
        body = first.json()
        self.assertEqual(body["scopes"], ["ingest", "sync"])
        ping = self.client.get(reverse("device-ping"), **auth(body["token"]))
        self.assertEqual(ping.status_code, 200)
        self.assertEqual(self.enroll(code).status_code, 400)

    def test_code_is_forgiving_about_case_and_dashes(self):
        _, code = EnrollmentCode.issue()
        self.assertEqual(self.enroll(code.lower().replace("-", " ")).status_code, 200)

    def test_expired_code_is_rejected(self):
        row, code = EnrollmentCode.issue()
        EnrollmentCode.objects.filter(pk=row.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.enroll(code).status_code, 400)

    def test_staff_admin_scope_only_when_granted(self):
        _, code = EnrollmentCode.issue(grants_staff_admin=True)
        self.assertIn("staff_admin", self.enroll(code).json()["scopes"])

    def test_bad_input_is_rejected(self):
        _, code = EnrollmentCode.issue()
        self.assertEqual(self.enroll(code, name="").status_code, 400)
        self.assertEqual(self.enroll(code, name="x" * 81).status_code, 400)
        self.assertEqual(self.enroll(12345).status_code, 400)
        self.assertEqual(self.client.post(reverse("device-enroll"), data="not json",
                                          content_type="application/json").status_code, 400)
        self.assertEqual(self.client.get(reverse("device-enroll")).status_code, 405)

    def test_oversize_body_is_rejected(self):
        response = post_json(self.client, "device-enroll", {"code": "A" * 3000, "device_name": "x"})
        self.assertEqual(response.status_code, 413)

    def test_guessing_is_rate_limited(self):
        codes = [self.enroll("AAAA-BBBB-CCCC").status_code for _ in range(7)]
        self.assertEqual(codes[:5], [400] * 5)
        self.assertEqual(codes[5:], [429, 429])

    def test_enrollment_is_audited(self):
        self.enroll("AAAA-BBBB-CCCC")
        _, code = EnrollmentCode.issue()
        self.enroll(code)
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertTrue({"enroll.failed", "enroll.success"} <= actions)
        self.assertFalse(any(code.replace("-", "") in json.dumps(e.detail) for e in AuditLog.objects.all()))


class AdminThrottleTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_superuser("owner", "o@example.com", "a-long-strong-pass-123")

    def attempt(self, password):
        return self.client.post("/admin/login/", {"username": "owner", "password": password})

    def test_lockout_after_five_failures(self):
        statuses = [self.attempt("wrong").status_code for _ in range(5)]
        self.assertTrue(all(s == 200 for s in statuses))
        locked = self.attempt("a-long-strong-pass-123")
        self.assertEqual(locked.status_code, 429)
        self.assertIn("admin.login.blocked", AuditLog.objects.values_list("action", flat=True))

    def test_successful_login_is_not_counted(self):
        for _ in range(3):
            self.assertEqual(self.attempt("a-long-strong-pass-123").status_code, 302)
            self.client.logout()
        self.assertFalse(RateLimitBucket.objects.filter(key__startswith="adminlogin").exists())


class ClientIpTests(TestCase):
    def ip(self, **meta):
        return client_ip(RequestFactory().get("/", **meta))

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_uses_rightmost_forwarded_address_and_ignores_spoofed_left(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.0.0.1",
                                 HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9"), "203.0.113.9")

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_ignores_header_without_a_proxy(self):
        self.assertEqual(self.ip(REMOTE_ADDR="198.51.100.4", HTTP_X_FORWARDED_FOR="6.6.6.6"),
                         "198.51.100.4")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_garbage_gives_empty_string(self):
        self.assertEqual(self.ip(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="not-an-ip"), "")


class RateLimitTests(TestCase):
    def test_window_resets(self):
        start = timezone.now()
        self.assertTrue(ratelimit.hit("t", "a", 2, 60))
        self.assertTrue(ratelimit.hit("t", "a", 2, 60))
        self.assertFalse(ratelimit.hit("t", "a", 2, 60))
        with mock.patch("pages.ratelimit.timezone.now", return_value=start + timedelta(seconds=61)):
            self.assertTrue(ratelimit.hit("t", "a", 2, 60))

    def test_keys_are_independent(self):
        self.assertTrue(ratelimit.hit("t", "a", 1, 60))
        self.assertTrue(ratelimit.hit("t", "b", 1, 60))


class PruneTests(TestCase):
    def test_prune_removes_only_old_rows(self):
        old = timezone.now() - timedelta(days=400)
        keep = AuditLog.objects.create(actor="a", action="keep")
        gone = AuditLog.objects.create(actor="a", action="gone")
        AuditLog.objects.filter(pk=gone.pk).update(created_at=old)
        call_command("prune_security_data", stdout=mock.MagicMock())
        self.assertTrue(AuditLog.objects.filter(pk=keep.pk).exists())
        self.assertFalse(AuditLog.objects.filter(pk=gone.pk).exists())
