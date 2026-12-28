import base64
import hashlib
import json
import os
import socket
import stat
import struct
import sys
import tempfile
import threading
import unittest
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

import card_installer
import panda_mqtt


def _encode_server_frame(opcode: int, payload: bytes, fin: bool = True) -> bytes:
    b0 = (0x80 if fin else 0x00) | (opcode & 0x0F)
    length = len(payload)
    if length < 126:
        hdr = bytes([b0, length])
    elif length <= 0xFFFF:
        hdr = bytes([b0, 126]) + struct.pack("!H", length)
    else:
        hdr = bytes([b0, 127]) + struct.pack("!Q", length)
    return hdr + payload


def _recv_exact(conn: socket.socket, n: int, buf: bytearray) -> bytes:
    while len(buf) < n:
        chunk = conn.recv(4096)
        if not chunk:
            raise EOFError("Client disconnected")
        buf.extend(chunk)
    out = bytes(buf[:n])
    del buf[:n]
    return out


def _recv_client_frame(conn: socket.socket, buf: bytearray) -> tuple[int, bytes]:
    b0, b1 = _recv_exact(conn, 2, buf)
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _recv_exact(conn, 2, buf))[0]
    elif length == 127:
        length = struct.unpack("!Q", _recv_exact(conn, 8, buf))[0]
    if not masked:
        raise AssertionError("RFC 6455 requires client-to-server frames to be masked")
    mask = _recv_exact(conn, 4, buf)
    payload = _recv_exact(conn, length, buf) if length else b""
    unmasked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    return opcode, unmasked


class FakeHAWebSocketServer:
    """Minimal RFC 6455 test server simulating Home Assistant Supervisor's /core/websocket."""

    def __init__(
            self,
            expected_token: str = "test-supervisor-token",
            initial_resources: list[dict] | None = None,
            yaml_mode: bool = False,
            coalesce_auth_required: bool = True,
            send_ping_before_list: bool = False,
            fragment_list_response: bool = False,
            fail_first_n_accepts: int = 0,
    ) -> None:
        self.expected_token = expected_token
        self.resources: list[dict] = [dict(r) for r in (initial_resources or [])]
        self.yaml_mode = yaml_mode
        self.coalesce_auth_required = coalesce_auth_required
        self.send_ping_before_list = send_ping_before_list
        self.fragment_list_response = fragment_list_response
        self.fail_first_n_accepts = fail_first_n_accepts

        self.received_headers: list[dict[str, str]] = []
        self.received_commands: list[dict] = []
        self.received_pongs: list[bytes] = []
        self.accept_count = 0
        self._next_res_id = 100
        self._stop = threading.Event()
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(5)
        self._srv.settimeout(0.2)
        self.port = self._srv.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/core/websocket"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self._srv.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.accept_count += 1
            if self.accept_count <= self.fail_first_n_accepts:
                conn.close()
                continue
            try:
                self._handle_conn(conn)
            except (OSError, EOFError):
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def _handle_conn(self, conn: socket.socket) -> None:
        conn.settimeout(3.0)
        buf = bytearray()
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf.extend(chunk)
        sep = buf.index(b"\r\n\r\n")
        raw_hdr = bytes(buf[:sep]).decode("iso-8859-1")
        del buf[: sep + 4]

        lines = raw_hdr.split("\r\n")
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        self.received_headers.append(headers)

        sec_key = headers["sec-websocket-key"]
        accept = base64.b64encode(
            hashlib.sha1((sec_key + card_installer.WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        ).encode("ascii")

        auth_req_frame = _encode_server_frame(
            0x1, json.dumps({"type": "auth_required", "ha_version": "2026.3.0"}).encode("utf-8")
        )
        if self.coalesce_auth_required:
            conn.sendall(handshake + auth_req_frame)
        else:
            conn.sendall(handshake)
            conn.sendall(auth_req_frame)

        op, raw_auth = _recv_client_frame(conn, buf)
        if op != 0x1:
            return
        auth_msg = json.loads(raw_auth.decode("utf-8"))
        if auth_msg.get("type") != "auth" or auth_msg.get("access_token") != self.expected_token:
            conn.sendall(
                _encode_server_frame(
                    0x1, json.dumps({"type": "auth_invalid", "message": "Invalid access token"}).encode("utf-8")
                )
            )
            return
        conn.sendall(
            _encode_server_frame(0x1, json.dumps({"type": "auth_ok", "ha_version": "2026.3.0"}).encode("utf-8")))

        while not self._stop.is_set():
            op, payload = _recv_client_frame(conn, buf)
            if op == 0x8:
                conn.sendall(_encode_server_frame(0x8, b""))
                return
            if op == 0xA:
                self.received_pongs.append(payload)
                continue
            if op != 0x1:
                continue
            cmd = json.loads(payload.decode("utf-8"))
            self.received_commands.append(cmd)
            msg_id = cmd["id"]
            cmd_type = cmd["type"]

            if cmd_type == "lovelace/resources":
                if self.send_ping_before_list:
                    conn.sendall(_encode_server_frame(0x9, b"hb-ping"))
                    pong_op, pong_payload = _recv_client_frame(conn, buf)
                    if pong_op == 0xA:
                        self.received_pongs.append(pong_payload)
                resp = json.dumps({"id": msg_id, "type": "result", "success": True, "result": self.resources}).encode(
                    "utf-8")
                if self.fragment_list_response and len(resp) > 10:
                    mid = len(resp) // 2
                    conn.sendall(_encode_server_frame(0x1, resp[:mid], fin=False))
                    conn.sendall(_encode_server_frame(0x0, resp[mid:], fin=True))
                else:
                    conn.sendall(_encode_server_frame(0x1, resp))
            elif cmd_type == "lovelace/resources/create":
                if self.yaml_mode:
                    resp = {
                        "id": msg_id,
                        "type": "result",
                        "success": False,
                        "error": {"code": "unknown_command", "message": "Unknown command."},
                    }
                else:
                    self._next_res_id += 1
                    item = {"id": f"res_{self._next_res_id}", "type": cmd["res_type"], "url": cmd["url"]}
                    self.resources.append(item)
                    resp = {"id": msg_id, "type": "result", "success": True, "result": item}
                conn.sendall(_encode_server_frame(0x1, json.dumps(resp).encode("utf-8")))
            elif cmd_type == "lovelace/resources/update":
                if self.yaml_mode:
                    resp = {
                        "id": msg_id,
                        "type": "result",
                        "success": False,
                        "error": {"code": "unknown_command", "message": "Unknown command."},
                    }
                else:
                    found = None
                    for r in self.resources:
                        if str(r.get("id")) == str(cmd["resource_id"]):
                            r["type"] = cmd["res_type"]
                            r["url"] = cmd["url"]
                            found = r
                            break
                    if found is None:
                        resp = {
                            "id": msg_id,
                            "type": "result",
                            "success": False,
                            "error": {"code": "not_found", "message": "Resource not found"},
                        }
                    else:
                        resp = {"id": msg_id, "type": "result", "success": True, "result": found}
                conn.sendall(_encode_server_frame(0x1, json.dumps(resp).encode("utf-8")))
            elif cmd_type == "lovelace/resources/delete":
                self.resources = [r for r in self.resources if str(r.get("id")) != str(cmd["resource_id"])]
                resp = {"id": msg_id, "type": "result", "success": True, "result": None}
                conn.sendall(_encode_server_frame(0x1, json.dumps(resp).encode("utf-8")))
            else:
                resp = {
                    "id": msg_id,
                    "type": "result",
                    "success": False,
                    "error": {"code": "unknown_command", "message": "Unknown command."},
                }
                conn.sendall(_encode_server_frame(0x1, json.dumps(resp).encode("utf-8")))


class TestCardInstaller(unittest.TestCase):
    def test_install_card_file_fresh_idempotent_update_and_symlink_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            ha_cfg = os.path.join(tmp, "homeassistant")
            os.makedirs(ha_cfg)
            src = os.path.join(tmp, "kovarson-panda-card.js")
            with open(src, "wb") as f:
                f.write(b"console.log('panda v1');\n")

            # 1. Fresh install creates www/ and kovarson_panda/
            target, raw, updated, www_created = card_installer.install_card_file(src, ha_cfg)
            self.assertTrue(updated)
            self.assertTrue(www_created)
            self.assertEqual(raw, b"console.log('panda v1');\n")
            self.assertEqual(target, os.path.join(ha_cfg, "www", "kovarson_panda", "kovarson-panda-card.js"))
            self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o644)

            # 2. Identical content is idempotent (no rewrite)
            _, _, updated2, www_created2 = card_installer.install_card_file(src, ha_cfg)
            self.assertFalse(updated2)
            self.assertFalse(www_created2)

            # 3. Updated source content atomically replaces file
            with open(src, "wb") as f:
                f.write(b"console.log('panda v2');\n")
            _, raw3, updated3, www_created3 = card_installer.install_card_file(src, ha_cfg)
            self.assertTrue(updated3)
            self.assertFalse(www_created3)
            self.assertEqual(raw3, b"console.log('panda v2');\n")
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"console.log('panda v2');\n")

            # 4. Symlink at target file is rejected
            os.unlink(target)
            outside = os.path.join(tmp, "outside.js")
            with open(outside, "wb") as f:
                f.write(b"keep-me")
            os.symlink(outside, target)
            with self.assertRaises(ValueError):
                card_installer.install_card_file(src, ha_cfg)
            with open(outside, "rb") as f:
                self.assertEqual(f.read(), b"keep-me")

            # 5. Symlink escaping ha_config_dir at www/ is rejected
            ha_cfg_bad = os.path.join(tmp, "ha_bad")
            os.makedirs(ha_cfg_bad)
            outside_dir = os.path.join(tmp, "outside_dir")
            os.makedirs(outside_dir)
            os.symlink(outside_dir, os.path.join(ha_cfg_bad, "www"))
            with self.assertRaises(ValueError):
                card_installer.install_card_file(src, ha_cfg_bad)

    def test_register_resource_create_unchanged_and_update_with_ping_and_fragmentation(self):
        srv = FakeHAWebSocketServer(
            initial_resources=[{"id": "other_1", "type": "module", "url": "/hacsfiles/other/other.js"}],
            coalesce_auth_required=True,
            send_ping_before_list=True,
            fragment_list_response=True,
        )
        srv.start()
        try:
            url_v1 = "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-11111111"
            status, _ = card_installer.register_lovelace_resource(url_v1, "test-supervisor-token", ws_url=srv.url)
            self.assertEqual(status, "created")
            self.assertEqual(srv.received_headers[0].get("authorization"), "Bearer test-supervisor-token")
            self.assertEqual(srv.received_pongs, [b"hb-ping"])
            self.assertEqual(len(srv.resources), 2)
            self.assertEqual(srv.resources[1]["url"], url_v1)
            self.assertEqual(srv.resources[1]["type"], "module")

            # Second call with same URL -> unchanged, no create/update command
            cmd_count_before = len(srv.received_commands)
            status2, _ = card_installer.register_lovelace_resource(url_v1, "test-supervisor-token", ws_url=srv.url)
            self.assertEqual(status2, "unchanged")
            self.assertEqual(len(srv.received_commands), cmd_count_before + 1)
            self.assertEqual(srv.received_commands[-1]["type"], "lovelace/resources")

            # Third call with new version -> updated in place
            url_v2 = "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.1-22222222"
            status3, _ = card_installer.register_lovelace_resource(url_v2, "test-supervisor-token", ws_url=srv.url)
            self.assertEqual(status3, "updated")
            self.assertEqual(len(srv.resources), 2)
            self.assertEqual(srv.resources[1]["url"], url_v2)
        finally:
            srv.stop()

    def test_register_resource_migrates_legacy_and_deduplicates(self):
        # Single legacy manual resource -> migrated in place
        srv = FakeHAWebSocketServer(
            initial_resources=[
                {"id": "legacy_1", "type": "js", "url": "/local/kovarson-panda-card.js"},
            ],
            coalesce_auth_required=False,
        )
        srv.start()
        try:
            target = "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-abcd1234"
            status, _ = card_installer.register_lovelace_resource(target, "test-supervisor-token", ws_url=srv.url)
            self.assertEqual(status, "migrated")
            self.assertEqual(len(srv.resources), 1)
            self.assertEqual(srv.resources[0], {"id": "legacy_1", "type": "module", "url": target})
        finally:
            srv.stop()

        # Both managed and legacy present -> update managed, delete legacy duplicate
        srv_dup = FakeHAWebSocketServer(
            initial_resources=[
                {"id": "legacy_dup", "type": "module", "url": "/local/kovarson-panda-card.js"},
                {"id": "managed_1", "type": "module", "url": "/local/kovarson_panda/kovarson-panda-card.js?v=old"},
            ],
        )
        srv_dup.start()
        try:
            target = "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-ef567890"
            status, msg = card_installer.register_lovelace_resource(target, "test-supervisor-token", ws_url=srv_dup.url)
            self.assertEqual(status, "updated")
            self.assertIn("duplicitních", msg)
            self.assertEqual(len(srv_dup.resources), 1)
            self.assertEqual(srv_dup.resources[0], {"id": "managed_1", "type": "module", "url": target})
        finally:
            srv_dup.stop()

    def test_register_resource_yaml_mode_and_auth_failure(self):
        srv = FakeHAWebSocketServer(yaml_mode=True)
        srv.start()
        try:
            status, _ = card_installer.register_lovelace_resource(
                "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-00000000",
                "test-supervisor-token",
                ws_url=srv.url,
            )
            self.assertEqual(status, "yaml_mode")

            with self.assertRaises(card_installer.WebSocketAuthError):
                card_installer.register_lovelace_resource(
                    "/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-00000000",
                    "wrong-token",
                    ws_url=srv.url,
                )
        finally:
            srv.stop()

    def test_auto_install_end_to_end_retries_and_fallbacks(self):
        real_card = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "kovarson_panda", "kovarson-panda-card.js")
        )
        with tempfile.TemporaryDirectory() as tmp:
            ha_cfg = os.path.join(tmp, "homeassistant")
            os.makedirs(os.path.join(ha_cfg, "www"))

            # Server drops first connection, succeeds on retry 2
            srv = FakeHAWebSocketServer(fail_first_n_accepts=1)
            srv.start()
            try:
                res = card_installer.auto_install_lovelace_card(
                    addon_version="1.14.0",
                    supervisor_token="test-supervisor-token",
                    source_path=real_card,
                    ha_config_dir=ha_cfg,
                    ws_url=srv.url,
                    max_attempts=3,
                    retry_delay=0.05,
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["file_status"], "updated")
                self.assertEqual(res["resource_status"], "created")
                self.assertFalse(res["www_created"])
                self.assertEqual(srv.accept_count, 2)
                self.assertTrue(os.path.isfile(res["target_path"]))
                self.assertTrue(res["target_url"].startswith("/local/kovarson_panda/kovarson-panda-card.js?v=1.14.0-"))
                self.assertEqual(srv.resources[0]["url"], res["target_url"])
            finally:
                srv.stop()

            # Without supervisor token: file stays updated/unchanged, WS skipped cleanly
            res_no_tok = card_installer.auto_install_lovelace_card(
                addon_version="1.14.0",
                supervisor_token=None,
                source_path=real_card,
                ha_config_dir=ha_cfg,
            )
            self.assertTrue(res_no_tok["ok"])
            self.assertEqual(res_no_tok["file_status"], "unchanged")
            self.assertEqual(res_no_tok["resource_status"], "skipped")

        # Missing HA config dir (standalone Docker) -> skipped cleanly without exception
        res_missing = card_installer.auto_install_lovelace_card(
            addon_version="1.14.0",
            supervisor_token="test-supervisor-token",
            source_path=real_card,
            ha_config_dir="/nonexistent/ha_config_dir_for_test",
        )
        self.assertFalse(res_missing["ok"])
        self.assertEqual(res_missing["file_status"], "skipped")
        self.assertEqual(res_missing["resource_status"], "skipped")

    def test_load_config_auto_install_card_option(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({}, tf)
            default_path = tf.name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"auto_install_card": False}, tf)
            off_path = tf.name
        try:
            self.assertTrue(panda_mqtt.load_config(default_path)["auto_install_card"])
            self.assertFalse(panda_mqtt.load_config(off_path)["auto_install_card"])
        finally:
            os.unlink(default_path)
            os.unlink(off_path)

    def test_apparmor_profile_structure_and_parser_validation(self):
        import shutil
        import subprocess

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        aa_path = os.path.join(repo_root, "kovarson_panda", "apparmor.txt")
        cfg_path = os.path.join(repo_root, "kovarson_panda", "config.yaml")
        self.assertTrue(os.path.isfile(aa_path))

        with open(aa_path, "r", encoding="utf-8") as f:
            aa_text = f.read()
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg_text = f.read()

        self.assertIn('slug: "kovarson_panda"', cfg_text)
        self.assertIn("apparmor: true", cfg_text)
        self.assertIn("panel_admin: true", cfg_text)
        self.assertIn("#include <tunables/global>", aa_text)
        self.assertIn("profile kovarson_panda flags=(attach_disconnected,mediate_deleted)", aa_text)
        self.assertIn("#include <abstractions/base>", aa_text)
        self.assertIn("/homeassistant/www/kovarson_panda/** rwk,", aa_text)
        self.assertNotIn("/homeassistant/**", aa_text)
        self.assertIn("deny /ssl/*.key r,", aa_text)
        self.assertIn("deny /ssl/*privkey* r,", aa_text)
        self.assertIn("owner /tmp/** rwk,", aa_text)
        self.assertIn("/dev/ttyUSB* rwk,", aa_text)
        self.assertIn("/sys/devices/**/latency_timer rw,", aa_text)
        self.assertIn("deny network raw,", aa_text)

        parser = shutil.which("apparmor_parser")
        if parser:
            res = subprocess.run(
                [parser, "-Q", "-K", "-o", "/dev/null", aa_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
            names = subprocess.run(
                [parser, "-N", aa_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(names.returncode, 0, msg=names.stderr or names.stdout)
            self.assertEqual(names.stdout.strip().splitlines(), ["kovarson_panda"])

    def test_two_phase_card_install_and_websocket_hardening(self):
        real_card = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "kovarson_panda", "kovarson-panda-card.js")
        )
        with tempfile.TemporaryDirectory() as tmp:
            ha_cfg = os.path.join(tmp, "homeassistant")
            os.makedirs(os.path.join(ha_cfg, "www"))

            # Phase 1: file copy only (zero network)
            prep = card_installer.prepare_card_file("1.14.0", source_path=real_card, ha_config_dir=ha_cfg)
            self.assertTrue(prep["ok"])
            self.assertEqual(prep["file_status"], "updated")
            self.assertEqual(prep["resource_status"], "pending")

            # Phase 2: WS registration after privilege drop
            srv = FakeHAWebSocketServer()
            srv.start()
            try:
                reg = card_installer.register_prepared_card_resource(
                    prep, "test-supervisor-token", ws_url=srv.url
                )
                self.assertTrue(reg["ok"])
                self.assertEqual(reg["resource_status"], "created")
                self.assertEqual(len(srv.resources), 1)
            finally:
                srv.stop()

        # CRLF in WebSocket URL is rejected
        with self.assertRaises(ValueError):
            with card_installer._MinimalWebSocketClient("ws://127.0.0.1:80/foo\r\nInjected: 1"):
                pass

        # Malicious WS server sending endless Ping frames is rejected by MAX_WS_CONTROL_FRAMES
        srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv_sock.bind(("127.0.0.1", 0))
        srv_sock.listen(1)
        port = srv_sock.getsockname()[1]

        ping_done = threading.Event()

        def ping_flood_server():
            conn, _ = srv_sock.accept()
            try:
                conn.settimeout(2.0)
                buf = bytearray()
                while b"\r\n\r\n" not in buf:
                    buf.extend(conn.recv(4096))
                raw_hdr = bytes(buf[: buf.index(b"\r\n\r\n")]).decode("iso-8859-1")
                headers = {}
                for line in raw_hdr.split("\r\n")[1:]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.strip().lower()] = v.strip()
                accept = base64.b64encode(
                    hashlib.sha1((headers["sec-websocket-key"] + card_installer.WS_GUID).encode("ascii")).digest()
                ).decode("ascii")
                conn.sendall(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("ascii")
                )
                for _ in range(card_installer.MAX_WS_CONTROL_FRAMES + 5):
                    conn.sendall(_encode_server_frame(0x9, b"p"))
                ping_done.wait(timeout=2.0)
            except OSError:
                pass
            finally:
                conn.close()
                srv_sock.close()

        t = threading.Thread(target=ping_flood_server, daemon=True)
        t.start()
        try:
            with card_installer._MinimalWebSocketClient(f"ws://127.0.0.1:{port}/ws", timeout=2.0) as ws:
                with self.assertRaises(card_installer.WebSocketError):
                    ws.recv_text()
        finally:
            ping_done.set()
            t.join(timeout=2.0)

        # Malicious WS server returning HTTP 200 with "101" in reason phrase is rejected
        srv_sock2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv_sock2.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv_sock2.bind(("127.0.0.1", 0))
        srv_sock2.listen(1)
        port2 = srv_sock2.getsockname()[1]

        def fake_200_server():
            conn, _ = srv_sock2.accept()
            try:
                conn.recv(4096)
                conn.sendall(b"HTTP/1.1 200 Error 101 OK\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
            except OSError:
                pass
            finally:
                conn.close()
                srv_sock2.close()

        t2 = threading.Thread(target=fake_200_server, daemon=True)
        t2.start()
        try:
            with self.assertRaises(card_installer.WebSocketError):
                with card_installer._MinimalWebSocketClient(f"ws://127.0.0.1:{port2}/ws", timeout=2.0):
                    pass
        finally:
            t2.join(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
