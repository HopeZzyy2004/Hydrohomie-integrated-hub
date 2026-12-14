from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import Alert, AlertThreshold, Resident, SensorNode, SMSLog
from .services import save_reading

SMS_ON = dict(
    SMS_ENABLED=True,
    SMS_ASYNC=False,
    IPROG_API_TOKEN="token",
    IPROG_SMS_PROVIDER=None,
    GSM_BACKUP_ENABLED=False,
)

OK = {"status": 200, "message": "queued", "message_id": "iSms-test1"}


def api(reply=None):
    """Patch the one function that talks to IPROG SMS."""
    return patch("monitor.sms._post", return_value=reply or dict(OK))


@override_settings(**SMS_ON)
class AlertSmsTests(TestCase):
    def setUp(self):
        self.z1 = SensorNode.objects.create(node_id="Z1", name="Zone 1", location="Purok 1")
        self.z2 = SensorNode.objects.create(node_id="Z2", name="Zone 2")
        AlertThreshold.objects.create(node=self.z1, alert_distance_cm=30, cooldown_minutes=30)
        self.r1 = Resident.objects.create(
            full_name="A", phone_number="+639170000001", node=self.z1
        )
        self.r2 = Resident.objects.create(
            full_name="B", phone_number="+639170000002", node=self.z2
        )
        self.r3 = Resident.objects.create(
            full_name="C", phone_number="+639170000003", node=self.z1, receives_sms=False
        )
        self.r4 = Resident.objects.create(full_name="D", phone_number="+639170000004")

    def run_alert(self, mock):
        with patch("monitor.sms._post", mock):
            save_reading(self.z1, 20.0, True)

    def test_sends_to_right_residents_only(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
        sent = sorted(c.args[0]["phone_number"] for c in post.call_args_list)
        self.assertEqual(sent, ["639170000001", "639170000004"])

    def test_every_message_is_logged(self):
        with api():
            save_reading(self.z1, 20.0, True)
        logs = SMSLog.objects.all()
        self.assertEqual(logs.count(), 2)
        for log in logs:
            self.assertEqual(log.status, "SENT")
            self.assertEqual(log.provider_sid, "iSms-test1")
            self.assertEqual(log.direction, "OUT")
            self.assertIsNotNone(log.alert)

    def test_message_has_no_url_or_phone_number(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
        body = post.call_args.args[0]["message"]
        self.assertIn("Purok 1", body)
        self.assertNotIn("http", body)
        self.assertNotIn("+", body)

    def test_token_is_sent_in_the_body_with_no_provider_by_default(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
        payload = post.call_args.args[0]
        self.assertEqual(payload["api_token"], "token")
        self.assertNotIn("sms_provider", payload)

    def test_provider_is_sent_when_set(self):
        with override_settings(IPROG_SMS_PROVIDER=1), api() as post:
            save_reading(self.z1, 20.0, True)
        self.assertEqual(post.call_args.args[0]["sms_provider"], 1)

    def test_no_second_sms_while_alert_stays_active(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
            save_reading(self.z1, 18.0, True)
        self.assertEqual(post.call_count, 2)

    def test_cooldown_blocks_repeat_blast(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
            save_reading(self.z1, 80.0, False)  # resolves
            save_reading(self.z1, 20.0, True)   # new alert inside cooldown
        self.assertEqual(Alert.objects.count(), 2)
        self.assertEqual(post.call_count, 2)

    def test_zero_cooldown_allows_repeat_blast(self):
        AlertThreshold.objects.update(cooldown_minutes=0)
        with api() as post:
            save_reading(self.z1, 20.0, True)
            save_reading(self.z1, 80.0, False)
            save_reading(self.z1, 20.0, True)
        self.assertEqual(post.call_count, 4)

    def test_network_error_is_logged_and_does_not_break_readings(self):
        with patch("monitor.sms._post", side_effect=Exception("IPROG down")):
            save_reading(self.z1, 20.0, True)
        self.assertEqual(Alert.objects.filter(status="ACTIVE").count(), 1)
        self.assertEqual(SMSLog.objects.filter(status="FAILED").count(), 2)
        self.assertIn("IPROG down", SMSLog.objects.first().error_message)

    def test_failed_sms_does_not_start_cooldown(self):
        AlertThreshold.objects.update(cooldown_minutes=30)
        with patch("monitor.sms._post", side_effect=Exception("IPROG down")):
            save_reading(self.z1, 20.0, True)
            save_reading(self.z1, 80.0, False)
        with api() as good:
            save_reading(self.z1, 20.0, True)
        self.assertEqual(good.call_count, 2)

    def test_api_refusal_is_marked_failed_with_the_reason(self):
        with api({"status": 500, "message": "Invalid Token"}):
            save_reading(self.z1, 20.0, True)
        self.assertEqual(SMSLog.objects.filter(status="FAILED").count(), 2)
        self.assertIn("Invalid Token", SMSLog.objects.first().error_message)

    def test_token_is_never_written_to_the_log(self):
        with patch("monitor.sms._post", side_effect=Exception("boom")):
            save_reading(self.z1, 20.0, True)
        for log in SMSLog.objects.all():
            self.assertNotIn("token", log.error_message)


class PhoneFormatTests(TestCase):
    def test_plus_and_leading_zero_formats_are_converted(self):
        from .sms import normalize_phone

        self.assertEqual(normalize_phone("+639171234567"), "639171234567")
        self.assertEqual(normalize_phone("09171234567"), "639171234567")
        self.assertEqual(normalize_phone("639171234567"), "639171234567")

    def test_non_philippine_number_is_rejected(self):
        from .sms import normalize_phone

        with self.assertRaises(ValueError):
            normalize_phone("+15551234567")

    @override_settings(**SMS_ON)
    def test_bad_number_is_logged_and_never_sent(self):
        from .sms import send_sms

        with patch("monitor.sms._post") as post:
            log = send_sms("+15551234567", "hello")
        post.assert_not_called()
        self.assertEqual(log.status, "FAILED")


class SmsOffTests(TestCase):
    @override_settings(**{**SMS_ON, "SMS_ENABLED": False})
    def test_disabled_logs_failure_and_never_calls_iprog(self):
        node = SensorNode.objects.create(node_id="Z1", name="Zone 1")
        AlertThreshold.objects.create(node=node, alert_distance_cm=30)
        Resident.objects.create(full_name="A", phone_number="+639170000001", node=node)
        with patch("monitor.sms._post") as post:
            save_reading(node, 20.0, True)
        post.assert_not_called()
        log = SMSLog.objects.get()
        self.assertEqual(log.status, "FAILED")
        self.assertIn("SMS_ENABLED", log.error_message)

    @override_settings(**{**SMS_ON, "IPROG_API_TOKEN": ""})
    def test_missing_key_logs_failure(self):
        from .sms import send_sms

        log = send_sms("+639170000001", "hello")
        self.assertEqual(log.status, "FAILED")
        self.assertIn("IPROG_API_TOKEN", log.error_message)
