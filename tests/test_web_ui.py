import json
import os
import queue
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import MagicMock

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
from web_ui import WebUIServer, WebUIState


class TestWebUI(unittest.TestCase):
    def test_state_updates_diag_ring_buffer_and_shutdown(self):
        state = WebUIState(tr=i18n.TRANSLATIONS["cs"], config_info={"version": "1.12.0"}, max_diag_entries=3)
        state.update(lcd_lines=["21:55 NOR", "Tzad=60°C"], is_main_screen=True, edit_mode=True, rs485_online=True)
        state.set_value("teplota_kotle", 61.5)
        for idx in range(5):
            state.append_diag("LCD", f"line-{idx}")

        snap = state.get_snapshot()
        self.assertEqual(snap["lcd_lines"], ["21:55 NOR", "Tzad=60°C", "", ""])
        self.assertTrue(snap["is_main_screen"])
        self.assertTrue(snap["edit_mode"])
        self.assertTrue(snap["rs485_online"])
        self.assertEqual(snap["values"]["teplota_kotle"], 61.5)
        self.assertEqual(len(snap["diag_log"]), 3)
        self.assertEqual([e["message"] for e in snap["diag_log"]], ["line-2", "line-3", "line-4"])

        export = state.get_diagnostics_export()
        self.assertNotIn("mqtt_pass", export["config"])
        self.assertEqual(export["values"]["teplota_kotle"], 61.5)

        seq_before = state.get_snapshot()["seq"]
        state.set_operation_update(
            {"state": "button_press", "label": "Stisk tlačítka", "detail": "sipka_nahoru", "last_result": ""},
            diag_message="Stisk tlačítka – sipka_nahoru",
        )
        after_op = state.get_snapshot()
        self.assertEqual(after_op["seq"], seq_before + 1)
        self.assertEqual(after_op["operation"]["detail"], "sipka_nahoru")
        self.assertEqual(after_op["diag_log"][-1]["kind"], "OP")

        state.notify_shutdown()
        _, next_snap = state.wait_for_update(after_op["seq"], timeout=0.2)
        self.assertIsNone(next_snap)

    def _start_server(self, cfg_overrides=None, allowed_ips=None, **server_kwargs):
        cfg = {
            "base_topic": "kovarson_panda",
            "allow_raw_buttons": False,
            "allow_parameter_write": False,
            "enable_water_heater": False,
        }
        if cfg_overrides:
            cfg.update(cfg_overrides)
        cmd_q = queue.Queue(maxsize=8)
        dispatcher = panda_mqtt.build_command_dispatcher(cfg, cmd_q, lang="cs")
        state = WebUIState(
            tr=i18n.TRANSLATIONS["cs"],
            config_info={
                "version": "1.12.0",
                "allow_raw_buttons": cfg["allow_raw_buttons"],
                "allow_parameter_write": cfg["allow_parameter_write"],
                "connection": "/dev/ttyUSB0",
            },
        )
        server = WebUIServer(
            state=state,
            dispatch_command=lambda action, val: dispatcher(action, val, source="web"),
            bind_host="127.0.0.1",
            port=0,
            allowed_ips=allowed_ips,
            **server_kwargs,
        )
        server.start()
        return server, state, cmd_q

    def _request(self, server, path, method="GET", body=None, content_type="application/json", extra_headers=None):
        url = f"http://127.0.0.1:{server.server_port}{path}"
        headers = {}
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            if content_type is not None:
                headers["Content-Type"] = content_type
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), err.read()

    def test_routes_commands_and_permissions(self):
        server, state, cmd_q = self._start_server()
        try:
            code, _, body = self._request(server, "/")
            self.assertEqual(code, 200)
            html = body.decode("utf-8")
            self.assertIn("./api/state", html)
            self.assertIn("./api/events", html)
            self.assertIn("./api/command", html)
            self.assertIn("./api/diagnostics", html)
            self.assertIn('id="panda-unit"', html)
            self.assertIn('id="seg-display"', html)
            self.assertIn("led-on-blue", html)
            self.assertIn("led-off-blue", html)
            self.assertIn("Řídící jednotka", html)
            self.assertIn("prefers-color-scheme: light", html)
            self.assertIn("theme-light", html)
            self.assertIn("theme-dark", html)
            self.assertIn("--primary-background-color", html)
            self.assertIn("syncHaTheme", html)

            code, headers, body = self._request(server, "/api/state")
            self.assertEqual(code, 200)
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
            snap = json.loads(body.decode("utf-8"))
            self.assertEqual(snap["config"]["version"], "1.12.0")

            code, headers, body = self._request(server, "/api/diagnostics")
            self.assertEqual(code, 200)
            self.assertIn("attachment", headers.get("Content-Disposition", ""))
            diag = json.loads(body.decode("utf-8"))
            self.assertNotIn("mqtt_pass", diag["config"])

            code, headers, body = self._request(server, "/api/card.js")
            self.assertEqual(code, 200)
            self.assertIn("application/javascript", headers.get("Content-Type", ""))
            self.assertIn("kovarson-panda-card.js", headers.get("Content-Disposition", ""))
            card_js = body.decode("utf-8")
            self.assertIn("kovarson-panda-card", card_js)
            self.assertIn("led-on-blue", card_js)
            self.assertIn("Řídící jednotka", card_js)

            # Safe macro allowed
            code, _, body = self._request(
                server,
                "/api/command",
                method="POST",
                body=json.dumps({"action": "nacist_teploty", "value": "PRESS"}),
            )
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(body.decode("utf-8"))["ok"])
            self.assertEqual(cmd_q.get_nowait(), ("nacist_teploty", None))

            # Raw button blocked when allow_raw_buttons=False
            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=json.dumps({"action": "enter", "value": "PRESS"}),
            )
            self.assertEqual(code, 403)

            # Param write blocked when allow_parameter_write=False
            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=json.dumps({"action": "set_doba_podavani", "value": 10}),
            )
            self.assertEqual(code, 403)

            # Bad JSON -> 400
            code, _, _ = self._request(server, "/api/command", method="POST", body="{bad")
            self.assertEqual(code, 400)

            # Oversized body -> 413
            code, _, _ = self._request(server, "/api/command", method="POST", body="a" * 600)
            self.assertEqual(code, 413)
        finally:
            server.stop()

    def test_raw_buttons_and_param_write_allowed_when_enabled(self):
        server, _, cmd_q = self._start_server({"allow_raw_buttons": True, "allow_parameter_write": True})
        try:
            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=json.dumps({"action": "enter", "value": "PRESS"}),
            )
            self.assertEqual(code, 200)
            self.assertEqual(cmd_q.get_nowait(), ("enter", None))

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=json.dumps({"action": "set_doba_podavani", "value": "OFF"}),
            )
            self.assertEqual(code, 200)
            self.assertEqual(cmd_q.get_nowait(), ("set_param", ("doba_podavani", 0)))
        finally:
            server.stop()

    def test_ip_allowlist(self):
        server_deny, _, _ = self._start_server(allowed_ips={"172.30.32.2"})
        try:
            code, _, _ = self._request(server_deny, "/api/state")
            self.assertEqual(code, 403)
        finally:
            server_deny.stop()

        server_allow, _, _ = self._start_server(allowed_ips={"127.0.0.1"})
        try:
            code, _, _ = self._request(server_allow, "/api/state")
            self.assertEqual(code, 200)
        finally:
            server_allow.stop()

    def test_sse_stream_delivers_initial_and_live_update(self):
        server, state, _ = self._start_server()
        received = []
        err_box = []

        def reader():
            try:
                url = f"http://127.0.0.1:{server.server_port}/api/events"
                with urllib.request.urlopen(url, timeout=3) as resp:
                    for _ in range(10):
                        line = resp.readline()
                        if not line:
                            break
                        text = line.decode("utf-8").strip()
                        if text.startswith("data: "):
                            received.append(json.loads(text[6:]))
                            if len(received) >= 2:
                                break
            except Exception as exc:
                err_box.append(exc)

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        try:
            deadline = time.monotonic() + 2.0
            while len(received) < 1 and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertGreaterEqual(len(received), 1)
            state.set_value("teplota_kotle", 55.5)
            t.join(timeout=2.0)
            self.assertEqual(err_box, [])
            self.assertGreaterEqual(len(received), 2)
            self.assertEqual(received[1]["values"]["teplota_kotle"], 55.5)
        finally:
            server.stop()
            t.join(timeout=1.0)

    def test_security_headers_csrf_host_and_limits(self):
        import socket

        server, _, cmd_q = self._start_server(max_sse_clients=1, request_timeout=0.35)
        try:
            # 1. Security headers on HTML page
            code, headers, _ = self._request(server, "/")
            self.assertEqual(code, 200)
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
            self.assertEqual(headers.get("X-Frame-Options"), "SAMEORIGIN")
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            self.assertEqual(headers.get("Connection"), "close")
            csp = headers.get("Content-Security-Policy", "")
            self.assertIn("script-src 'sha256-", csp)
            self.assertNotIn("script-src 'unsafe-inline'", csp)
            self.assertIn("frame-ancestors 'self'", csp)

            # 2. CSRF protections on POST /api/command
            payload = json.dumps({"action": "nacist_teploty", "value": "PRESS"})
            code, _, _ = self._request(server, "/api/command", method="POST", body=payload, content_type="text/plain")
            self.assertEqual(code, 415)

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                content_type="application/x-www-form-urlencoded",
            )
            self.assertEqual(code, 415)

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                extra_headers={"Sec-Fetch-Site": "cross-site"},
            )
            self.assertEqual(code, 403)

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                extra_headers={"Sec-Fetch-Site": "same-site"},
            )
            self.assertEqual(code, 403)

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                extra_headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(code, 403)

            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                extra_headers={"Transfer-Encoding": "chunked"},
            )
            self.assertEqual(code, 411)

            # Matching Origin & Sec-Fetch-Site: same-origin succeeds
            code, _, _ = self._request(
                server,
                "/api/command",
                method="POST",
                body=payload,
                extra_headers={
                    "Origin": f"http://127.0.0.1:{server.server_port}",
                    "Sec-Fetch-Site": "same-origin",
                },
            )
            self.assertEqual(code, 200)
            self.assertEqual(cmd_q.get_nowait(), ("nacist_teploty", None))

            # 3. DNS rebinding defense in standalone loopback mode
            with socket.create_connection(("127.0.0.1", server.server_port), timeout=2.0) as s:
                s.sendall(b"GET /api/state HTTP/1.1\r\nHost: evil.example:8099\r\nConnection: close\r\n\r\n")
                resp_raw = s.recv(4096)
            self.assertIn(b"403", resp_raw.splitlines()[0])

            # 4. Stalled POST body times out promptly instead of hanging forever
            t0 = time.monotonic()
            with socket.create_connection(("127.0.0.1", server.server_port), timeout=2.0) as s:
                s.settimeout(2.0)
                s.sendall(
                    (
                        f"POST /api/command HTTP/1.1\r\n"
                        f"Host: 127.0.0.1:{server.server_port}\r\n"
                        f"Content-Type: application/json\r\n"
                        f"Content-Length: 50\r\n\r\n"
                        f"{{\"action\":"
                    ).encode("ascii")
                )
                # Server should close/timeout after ~0.35s
                data = s.recv(4096)
                self.assertEqual(data, b"")
            self.assertLess(time.monotonic() - t0, 1.8)

            # 5. SSE client limit (max_sse_clients=1) returns 503 on second stream
            sse_ready = threading.Event()
            sse_stop = threading.Event()

            def hold_sse():
                with socket.create_connection(("127.0.0.1", server.server_port), timeout=2.0) as s:
                    s.settimeout(2.0)
                    s.sendall(
                        f"GET /api/events HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\n\r\n".encode("ascii")
                    )
                    chunk = s.recv(4096)
                    if b"200 OK" in chunk:
                        sse_ready.set()
                    sse_stop.wait(timeout=3.0)

            t_sse = threading.Thread(target=hold_sse, daemon=True)
            t_sse.start()
            try:
                self.assertTrue(sse_ready.wait(timeout=2.0))
                code, _, _ = self._request(server, "/api/events")
                self.assertEqual(code, 503)
            finally:
                sse_stop.set()
                t_sse.join(timeout=2.0)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
