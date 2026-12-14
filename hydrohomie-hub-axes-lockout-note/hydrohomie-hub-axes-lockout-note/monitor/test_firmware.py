from django.test import SimpleTestCase

from monitor.firmware import NODE_ID_RE, PORT_RE, node_header, secret_header


class FirmwareHelperTests(SimpleTestCase):
    def test_secret_header(self):
        self.assertEqual(secret_header("a" * 32), '#define SHARED_SECRET "' + "a" * 32 + '"\n')

    def test_bad_secrets_are_rejected(self):
        for bad in ["", "abc", 'a"' * 16, "a" * 31 + "\n" + "b" * 32]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                secret_header(bad)

    def test_node_header(self):
        self.assertEqual(node_header("Z1"), '#define NODE_ID "Z1"\n')

    def test_bad_node_ids_are_rejected(self):
        for bad in ["", "Z 1", 'Z1"', "x" * 21, "Z1\n#define A 1"]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                node_header(bad)

    def test_port_pattern(self):
        self.assertTrue(PORT_RE.fullmatch("COM5"))
        for bad in ["COM5 & calc", "../x", "COM5\n", "/dev/ttyUSB0"]:
            self.assertFalse(PORT_RE.fullmatch(bad), bad)
        self.assertTrue(NODE_ID_RE.fullmatch("node-1_A"))