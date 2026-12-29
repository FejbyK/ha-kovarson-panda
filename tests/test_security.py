import io
import os
import queue
import ssl
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

try:
    import serial  # noqa: F401
except ModuleNotFoundError:
    sys.modules["serial"] = MagicMock()

try:
    import paho.mqtt.client  # noqa: F401
except ModuleNotFoundError:
    mock_paho = MagicMock()
    mock_mqtt = MagicMock()
    mock_client = MagicMock()
    mock_paho.mqtt = mock_mqtt
    mock_mqtt.client = mock_client
    sys.modules.setdefault("paho", mock_paho)
    sys.modules.setdefault("paho.mqtt", mock_mqtt)
    sys.modules.setdefault("paho.mqtt.client", mock_client)

import i18n
import panda_mqtt
from protocol import build_button_packets, crc8_panda


class TestSecurityHardening(unittest.TestCase):
    def test_sanitize_for_log_strips_newlines_control_chars_and_ansi(self):
        raw = "bad\r\n[SYS] forged\x1b[31mRED\x1b[0m\x00tail"
        cleaned = panda_mqtt.sanitize_for_log(raw)
        self.assertNotIn("\r", cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertNotIn("\x1b", cleaned)
        self.assertNotIn("\x00", cleaned)
        self.assertIn("bad", cleaned)
        self.assertIn("RED", cleaned)

        long_cleaned = panda_mqtt.sanitize_for_log("a" * 200, max_len=32)
        self.assertEqual(len(long_cleaned), 35)
        self.assertTrue(long_cleaned.endswith("..."))

    def test_command_dispatcher_sanitizes_log_injection(self):
        q = queue.Queue(maxsize=8)
        dispatch = panda_mqtt.build_command_dispatcher({"base_topic": "kovarson_panda"}, q)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code, msg = dispatch("evil\n[SYS] Fake", "PRESS", source="web")
        self.assertEqual(code, 400)
        self.assertNotIn("\n", msg)
        self.assertNotIn("\r", msg)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            code2, msg2 = dispatch("preset_mode", "foo\r\n\x1b[31mbar", source="mqtt")
        self.assertEqual(code2, 400)
        self.assertNotIn("\n", msg2)
        self.assertNotIn("\x1b", msg2)

    def test_ha_birth_debounce_prevents_discovery_amplification(self):
        now = [100.0]
        birth_calls = []
        cmd_q = queue.Queue(maxsize=8)
        handler = panda_mqtt.build_command_handler(
            {"base_topic": "kovarson_panda"},
            cmd_q,
            clock=lambda: now[0],
            on_ha_birth=lambda c: birth_calls.append(now[0]),
        )
        msg = SimpleNamespace(topic="homeassistant/status", payload=b"online", retain=False)
        handler(None, None, msg)
        now[0] = 101.0
        handler(None, None, msg)
        now[0] = 104.5
        handler(None, None, msg)
        self.assertEqual(len(birth_calls), 1)

        now[0] = 106.0
        handler(None, None, msg)
        self.assertEqual(len(birth_calls), 2)

    def test_priority_stop_commands_bypass_full_queue(self):
        # Dedicated priority queue mode
        cmd_q = queue.Queue(maxsize=2)
        prio_q = queue.Queue(maxsize=4)
        dispatch = panda_mqtt.build_command_dispatcher(
            {
                "base_topic": "kovarson_panda",
                "allow_parameter_write": True,
                "allow_manual_control": True,
            },
            cmd_q,
            priority_queue=prio_q,
        )
        self.assertEqual(dispatch("set_doba_podavani", "10")[0], 200)
        self.assertEqual(dispatch("set_doba_podavani", "11")[0], 200)
        # Regular queue is now full
        self.assertEqual(dispatch("set_doba_podavani", "12")[0], 429)

        # Emergency stop commands still succeed and land in priority_queue
        self.assertEqual(dispatch("climate_mode", "off")[0], 200)
        self.assertEqual(dispatch("manual_mode", "OFF")[0], 200)
        self.assertEqual(dispatch("manual_feeder", "OFF")[0], 200)
        self.assertEqual(
            [prio_q.get_nowait() for _ in range(3)],
            [
                ("climate_mode", "off"),
                ("manual_mode", False),
                ("manual_toggle", ("feeder", False)),
            ],
        )

        # Fallback mode without priority_queue displaces non-stop items instead of dropping STOP
        cmd_q2 = queue.Queue(maxsize=2)
        dispatch2 = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_parameter_write": True},
            cmd_q2,
        )
        self.assertEqual(dispatch2("set_doba_podavani", "10")[0], 200)
        self.assertEqual(dispatch2("set_doba_podavani", "11")[0], 200)
        self.assertEqual(dispatch2("climate_mode", "off")[0], 200)
        self.assertEqual(cmd_q2.get_nowait(), ("climate_mode", "off"))

    def test_validate_serial_port_and_ca_cert_path(self):
        self.assertEqual(panda_mqtt.validate_serial_port("/dev/ttyUSB0"), "/dev/ttyUSB0")
        for bad_port in ("/etc/passwd", "/dev/", "/dev/null", "/dev/zero", "/dev/urandom"):
            with self.subTest(port=bad_port):
                with self.assertRaises(ValueError):
                    panda_mqtt.validate_serial_port(bad_port)

        with tempfile.TemporaryDirectory() as tmp:
            ca_file = os.path.join(tmp, "ca.pem")
            key_file = os.path.join(tmp, "privkey.pem")
            key_file2 = os.path.join(tmp, "broker.key")
            for p in (ca_file, key_file, key_file2):
                with open(p, "w", encoding="utf-8") as f:
                    f.write("dummy")

            # Outside default allowed dirs -> rejected
            with self.assertRaises(ValueError):
                panda_mqtt.validate_ca_cert_path(ca_file)

            # Inside allowed dir -> accepted for CA cert, rejected for private keys
            self.assertEqual(
                panda_mqtt.validate_ca_cert_path(ca_file, allowed_dirs=(tmp,)),
                os.path.realpath(ca_file),
            )
            with self.assertRaises(ValueError):
                panda_mqtt.validate_ca_cert_path(key_file, allowed_dirs=(tmp,))
            with self.assertRaises(ValueError):
                panda_mqtt.validate_ca_cert_path(key_file2, allowed_dirs=(tmp,))

    def test_drop_privileges_fails_closed_when_user_missing(self):
        with patch.object(panda_mqtt.os, "geteuid", return_value=0), patch.object(
                panda_mqtt.pwd, "getpwnam", side_effect=KeyError("appuser")
        ):
            with self.assertRaises(RuntimeError):
                panda_mqtt.drop_privileges("appuser")

            # Explicit allow_missing_user=True opts out
            panda_mqtt.drop_privileges("appuser", allow_missing_user=True)

    def test_supervisor_urlopen_blocks_redirects(self):
        class RedirectHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:9/leak")
                self.end_headers()

        srv = HTTPServer(("127.0.0.1", 0), RedirectHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{srv.server_address[1]}/core/api/config",
                headers={"Authorization": "Bearer secret-token"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                i18n.supervisor_urlopen(req, timeout=2.0)
            self.assertEqual(ctx.exception.code, 302)
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2.0)

    def test_build_tls_context_accepts_preloaded_ca_data(self):
        cfg = {
            "mqtt_host": "broker.example",
            "mqtt_port": 8883,
            "mqtt_tls": True,
            "mqtt_tls_insecure": False,
            "mqtt_ca_cert": "",
        }
        # Invalid PEM cadata must raise SSLError (proves cadata path is exercised)
        with self.assertRaises(ssl.SSLError):
            panda_mqtt.build_tls_context(cfg, ca_cert_data="NOT A VALID PEM")

    def test_safe_exit_manual_mode_on_shutdown_sends_enter_then_idle(self):
        btn_idle, buttons = build_button_packets(2)
        enter_pkt = buttons["enter"][1]

        def make_frame(line_id: int) -> bytes:
            body = bytes([0xAA, line_id, 0x01, 0x90 + line_id, 0x00]) + b"Rucni ovlad."
            return body + bytes([crc8_panda(body), 0x00])

        stream = make_frame(0) + make_frame(2) + make_frame(2) + make_frame(2)

        class FakeSerial:
            def __init__(self, data: bytes):
                self._data = data
                self._pos = 0
                self.is_open = True
                self.written = []

            def read(self, n: int = 1) -> bytes:
                if self._pos >= len(self._data):
                    return b""
                out = self._data[self._pos: self._pos + n]
                self._pos += len(out)
                return out

            def write(self, pkt: bytes) -> int:
                self.written.append(pkt)
                return len(pkt)

            def flush(self) -> None:
                pass

        fake = FakeSerial(stream)
        ok = panda_mqtt.safe_exit_manual_mode_on_shutdown(fake, enter_pkt, btn_idle, tx_line_id=2, timeout=1.0)
        self.assertTrue(ok)
        self.assertEqual(fake.written, [enter_pkt, btn_idle, btn_idle])
        self.assertNotIn(buttons["zpet"][1], fake.written)

    def test_power_button_uses_short_non_dropping_settle_cooldown(self):
        self.assertEqual(panda_mqtt.POWER_COOLDOWN_SECONDS, 1.0)
        self.assertEqual(
            panda_mqtt.single_release_cooldown_seconds("zap_vyp", in_manual_mode=False),
            panda_mqtt.POWER_COOLDOWN_SECONDS,
        )
        self.assertEqual(
            panda_mqtt.single_release_cooldown_seconds("zap_vyp", in_manual_mode=True),
            panda_mqtt.SINGLE_RELEASE_COOLDOWN_SECONDS,
        )
        self.assertEqual(
            panda_mqtt.single_release_cooldown_seconds("sipka_dolu", in_manual_mode=False),
            panda_mqtt.SINGLE_RELEASE_COOLDOWN_SECONDS,
        )
        self.assertEqual(
            panda_mqtt.single_release_cooldown_seconds(None, in_manual_mode=False),
            panda_mqtt.SINGLE_RELEASE_COOLDOWN_SECONDS,
        )

        cmd_q = queue.Queue(maxsize=4)
        dispatch = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_raw_buttons": True},
            cmd_q,
        )
        self.assertEqual(dispatch("zap_vyp", "PRESS")[0], 200)
        self.assertEqual(dispatch("zap_vyp", "PRESS")[0], 200)
        self.assertEqual(cmd_q.get_nowait(), ("zap_vyp", None))
        self.assertEqual(cmd_q.get_nowait(), ("zap_vyp", None))


if __name__ == "__main__":
    unittest.main()
