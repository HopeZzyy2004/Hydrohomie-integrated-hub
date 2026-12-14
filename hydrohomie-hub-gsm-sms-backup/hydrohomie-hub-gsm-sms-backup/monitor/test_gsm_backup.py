import io
import time
from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from . import gsm_backup
from .management.commands.serial_bridge import Command, parse_line, parse_reply
from .models import SMSLog
from .sms import GSM_BUSY, GSM_DONE, GSM_WAIT, send_sms

SMS_ON = dict(
    SMS_ENABLED=True,
    SMS_ASYNC=False,
    IPROG_API_TOKEN="token",
    IPROG_SMS_PROVIDER=None,
    GSM_BACKUP_ENABLED=True,
)
OK = {"status": 200, "message": "queued", "message_id": "iSms-1"}


def make(phone="+639170000001", body="Flood alert", sid=GSM_WAIT, minutes_old=0, error="Online SMS failed."):
    log = SMSLog.objects.create(phone_number=phone, body=body, status=SMSLog.Status.QUEUED,
                                provider_sid=sid, error_message=error)
    if minutes_old:
        SMSLog.objects.filter(pk=log.pk).update(created_at=timezone.now() - timedelta(minutes=minutes_old))
    log.refresh_from_db()
    return log


@override_settings(**SMS_ON)
class FallbackTests(TestCase):
    def test_a_network_failure_waits_for_the_gsm_backup(self):
        with patch("monitor.sms._post", side_effect=RuntimeError("no internet")):
            log = send_sms("+639170000001", "hello")
        self.assertEqual(log.status, SMSLog.Status.QUEUED)
        self.assertEqual(log.provider_sid, GSM_WAIT)
        self.assertIn("no internet", log.error_message)

    def test_an_api_refusal_also_waits_for_the_gsm_backup(self):
        with patch("monitor.sms._post", return_value={"status": 500, "message": "Invalid Token"}):
            log = send_sms("+639170000001", "hello")
        self.assertEqual(log.provider_sid, GSM_WAIT)
        self.assertIn("Invalid Token", log.error_message)

    def test_a_message_the_api_accepts_never_touches_the_backup(self):
        with patch("monitor.sms._post", return_value=dict(OK)):
            log = send_sms("+639170000001", "hello")
        self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.SENT, "iSms-1"))

    def test_a_bad_number_fails_without_the_backup(self):
        with patch("monitor.sms._post") as post:
            log = send_sms("+15551234567", "hello")
        post.assert_not_called()
        self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.FAILED, ""))

    @override_settings(GSM_BACKUP_ENABLED=False)
    def test_with_the_backup_off_a_failure_is_final(self):
        with patch("monitor.sms._post", side_effect=RuntimeError("no internet")):
            log = send_sms("+639170000001", "hello")
        self.assertEqual(log.status, SMSLog.Status.FAILED)

    @override_settings(SMS_ENABLED=False)
    def test_with_sms_switched_off_nothing_waits(self):
        log = send_sms("+639170000001", "hello")
        self.assertEqual(log.status, SMSLog.Status.FAILED)


class TextTests(TestCase):
    def test_text_is_plain_ascii_in_one_piece(self):
        text = gsm_backup.gsm_text("Alert \u2014 \u201cZone 1\u201d [high]\nNi\u00f1o {x} a|b")
        self.assertEqual(text, 'Alert - "Zone 1" high Nino x a b')

    def test_text_is_cut_at_160_characters(self):
        self.assertEqual(len(gsm_backup.gsm_text("a" * 400)), 160)

    def test_the_line_for_the_hub(self):
        log = make(phone="09170000001", body="Hello")
        self.assertEqual(gsm_backup.hub_line(log), f"SMS|{log.pk}|+639170000001|Hello\n".encode())

    def test_no_line_for_a_bad_number_or_empty_text(self):
        self.assertIsNone(gsm_backup.hub_line(make(phone="+15551234567")))
        self.assertIsNone(gsm_backup.hub_line(make(body="[]{}")))


class OutboxTests(TestCase):
    def test_the_oldest_waiting_message_goes_first(self):
        newer = make(minutes_old=1)
        older = make(minutes_old=5)
        make(sid=GSM_BUSY)
        self.assertEqual(gsm_backup.next_waiting().pk, older.pk)
        self.assertNotEqual(older.pk, newer.pk)

    def test_sent_finishes_the_row(self):
        log = make(sid=GSM_BUSY)
        self.assertEqual(gsm_backup.apply_reply({"sms": "sent", "id": log.pk}), "done")
        log.refresh_from_db()
        self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.SENT, GSM_DONE))
        self.assertIn("Online SMS failed.", log.error_message)

    def test_busy_and_no_network_are_tried_again_later(self):
        for reply in ({"sms": "busy", "id": 0}, {"sms": "failed", "id": 0, "err": "no_network"},
                      {"sms": "failed", "id": 0, "err": "gsm_not_ready"}):
            log = make(sid=GSM_BUSY)
            reply["id"] = log.pk
            self.assertEqual(gsm_backup.apply_reply(reply), "retry")
            log.refresh_from_db()
            self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.QUEUED, GSM_WAIT))

    def test_other_failures_are_final(self):
        log = make(sid=GSM_BUSY)
        self.assertEqual(gsm_backup.apply_reply({"sms": "failed", "id": log.pk, "err": "cms_331"}), "done")
        log.refresh_from_db()
        self.assertEqual(log.status, SMSLog.Status.FAILED)
        self.assertIn("cms_331", log.error_message)

    def test_unknown_is_final_and_never_resent(self):
        log = make(sid=GSM_BUSY)
        self.assertEqual(gsm_backup.apply_reply({"sms": "unknown", "id": log.pk}), "done")
        log.refresh_from_db()
        self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.FAILED, ""))
        self.assertIn("not resent", log.error_message)

    def test_answers_for_other_rows_are_ignored(self):
        waiting = make(sid=GSM_WAIT)
        self.assertIsNone(gsm_backup.apply_reply({"sms": "sent", "id": waiting.pk}))
        self.assertIsNone(gsm_backup.apply_reply({"sms": "sent", "id": 987654}))
        self.assertIsNone(gsm_backup.apply_reply({"sms": "sent", "id": "x"}))
        waiting.refresh_from_db()
        self.assertEqual(waiting.status, SMSLog.Status.QUEUED)

    def test_old_messages_expire(self):
        old = make(minutes_old=31)
        fresh = make(minutes_old=5)
        gsm_backup.expire_old()
        old.refresh_from_db()
        fresh.refresh_from_db()
        self.assertEqual(old.status, SMSLog.Status.FAILED)
        self.assertEqual((fresh.status, fresh.provider_sid), (SMSLog.Status.QUEUED, GSM_WAIT))

    def test_rows_left_with_the_hub_are_finished_after_a_restart(self):
        busy = make(sid=GSM_BUSY)
        waiting = make(sid=GSM_WAIT)
        gsm_backup.recover_after_restart()
        busy.refresh_from_db()
        waiting.refresh_from_db()
        self.assertEqual(busy.status, SMSLog.Status.FAILED)
        self.assertEqual(waiting.provider_sid, GSM_WAIT)


class ParseTests(SimpleTestCase):
    def test_replies_from_the_hub(self):
        self.assertEqual(parse_reply(b'{"sms":"sent","id":42}\n'), {"sms": "sent", "id": 42})
        self.assertEqual(parse_reply(b'{"sms":"failed","id":7,"err":"cms_331"}')["err"], "cms_331")
        for raw in (b'{"node":"Z1","cm":10,"float":0}', b'{"sms":"sent"}', b'{"sms":"sent","id":true}',
                    b'{"sms":5,"id":1}', b"# gsm ready", b"not json", b""):
            self.assertIsNone(parse_reply(raw), raw)

    def test_the_heartbeat_reports_the_gsm_level(self):
        beat = b'{"node":"HUB","cm":null,"float":0,"uptime":5,"gsm":2,"csq":18}\n'
        self.assertEqual(parse_line(beat)["gsm"], 2)
        self.assertIsNone(parse_line(b'{"node":"HUB","cm":null,"float":0,"uptime":5}\n')["gsm"])
        self.assertIsNone(parse_line(b'{"node":"HUB","cm":null,"float":0,"gsm":7}\n')["gsm"])
        self.assertIsNone(parse_line(b'{"node":"HUB","cm":null,"float":0,"gsm":true}\n')["gsm"])

    def test_reply_lines_are_not_readings(self):
        self.assertIsNone(parse_line(b'{"sms":"sent","id":42}\n'))


class FakeSerial:
    def __init__(self):
        self.sent = []

    def write(self, data):
        self.sent.append(data)

    def flush(self):
        pass


def bridge(level=2):
    command = Command(stdout=io.StringIO())
    command.reset_gsm_state()
    command.gsm_level = level
    return command


@override_settings(GSM_BACKUP_ENABLED=True)
class BridgeTests(TestCase):
    def test_one_message_goes_to_the_hub_at_a_time(self):
        first, second = make(minutes_old=2), make(minutes_old=1)
        ser, command = FakeSerial(), bridge()
        command.gsm_tick(ser, 100.0)
        self.assertEqual(ser.sent, [gsm_backup.hub_line(first)])
        first.refresh_from_db()
        self.assertEqual(first.provider_sid, GSM_BUSY)
        command.gsm_tick(ser, 105.0)
        self.assertEqual(len(ser.sent), 1)

        command.handle_gsm_reply({"sms": "sent", "id": first.pk})
        first.refresh_from_db()
        self.assertEqual(first.status, SMSLog.Status.SENT)
        self.assertIsNone(command.gsm_inflight)
        command.gsm_tick(ser, 110.0)
        self.assertEqual(ser.sent[-1], gsm_backup.hub_line(second))

    def test_nothing_is_sent_when_the_hub_has_no_network(self):
        make()
        for level in (0, 1):
            ser, command = FakeSerial(), bridge(level)
            command.gsm_tick(ser, 100.0)
            self.assertEqual(ser.sent, [])

    @override_settings(GSM_BACKUP_ENABLED=False)
    def test_nothing_is_sent_when_the_backup_is_off(self):
        make()
        ser = FakeSerial()
        bridge().gsm_tick(ser, 100.0)
        self.assertEqual(ser.sent, [])

    def test_no_answer_ends_as_unknown(self):
        log = make()
        ser, command = FakeSerial(), bridge()
        command.gsm_tick(ser, 100.0)
        command.gsm_tick(ser, 100.0 + gsm_backup.REPLY_TIMEOUT_SECONDS + 1)
        log.refresh_from_db()
        self.assertEqual(log.status, SMSLog.Status.FAILED)
        self.assertIsNone(command.gsm_inflight)
        self.assertEqual(len(ser.sent), 1)

    def test_a_busy_hub_means_wait_before_trying_again(self):
        log = make()
        ser, command = FakeSerial(), bridge()
        command.gsm_tick(ser, 100.0)
        command.handle_gsm_reply({"sms": "busy", "id": log.pk})
        log.refresh_from_db()
        self.assertEqual(log.provider_sid, GSM_WAIT)
        self.assertGreater(command.gsm_next_try, time.monotonic() + 20)

    def test_a_number_the_gsm_cannot_use_is_failed_not_sent(self):
        log = make(phone="+15551234567")
        ser, command = FakeSerial(), bridge()
        command.gsm_tick(ser, 100.0)
        log.refresh_from_db()
        self.assertEqual(log.status, SMSLog.Status.FAILED)
        self.assertEqual(ser.sent, [])
