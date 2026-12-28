"""Automatic installation and Home Assistant Lovelace resource registration for kovarson-panda-card.js."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import ssl
import stat
import struct
import tempfile
import threading
import time
from urllib.parse import urlparse

SUPERVISOR_CORE_WS_URL = "ws://supervisor/core/websocket"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CARD_FILENAME = "kovarson-panda-card.js"
CARD_SUBDIR = "kovarson_panda"
MANAGED_RESOURCE_PATH = f"/local/{CARD_SUBDIR}/{CARD_FILENAME}"
LEGACY_RESOURCE_PATH = f"/local/{CARD_FILENAME}"
DEFAULT_HA_CONFIG_DIRS = ("/homeassistant", "/config")

MAX_WS_HEADER_BYTES = 16384
MAX_WS_MESSAGE_BYTES = 1024 * 1024
MAX_WS_SKIP_MESSAGES = 32
MAX_WS_CONTROL_FRAMES = 32
MAX_WS_FRAGMENTS = 128
_WS_STATUS_101_RE = re.compile(r"^HTTP/1\.[01]\s+101(?:\s|$)")


class WebSocketError(Exception):
    """Protocol or API error raised by the minimal RFC 6455 WebSocket client."""


class WebSocketAuthError(WebSocketError):
    """Authentication failure against Home Assistant WebSocket API."""


class WebSocketCommandError(WebSocketError):
    """Home Assistant WebSocket command returned success=false."""

    def __init__(self, code: str, message: str) -> None:
        self.code = str(code or "")
        self.api_message = str(message or "")
        super().__init__(f"{self.code}: {self.api_message}" if self.code else self.api_message)


def _normalize_resource_path(url: str | None) -> str:
    """Strip query string, fragment, and trailing slash from a Lovelace resource URL."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    path = raw.split("#", 1)[0].split("?", 1)[0].strip()
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return path


def compute_card_version_tag(card_bytes: bytes, addon_version: str = "") -> str:
    """Build a deterministic cache-busting tag from add-on version and card content hash."""
    short_hash = hashlib.sha256(card_bytes).hexdigest()[:8]
    ver = str(addon_version or "").strip()
    return f"{ver}-{short_hash}" if ver else short_hash


def build_card_resource_url(card_bytes: bytes, addon_version: str = "") -> str:
    """Build the managed /local/... URL with a deterministic version query parameter."""
    tag = compute_card_version_tag(card_bytes, addon_version=addon_version)
    return f"{MANAGED_RESOURCE_PATH}?v={tag}"


def find_ha_config_dir(candidates: tuple[str, ...] = DEFAULT_HA_CONFIG_DIRS) -> str | None:
    """Locate the mounted Home Assistant configuration directory (/homeassistant or legacy /config)."""
    for cand in candidates:
        if not cand or not os.path.isdir(cand):
            continue
        if cand == "/config":
            # Avoid mistaking an unrelated /config directory (e.g. addon_config) for HA core config
            if not (
                    os.path.isfile(os.path.join(cand, "configuration.yaml"))
                    or os.path.isdir(os.path.join(cand, "www"))
            ):
                continue
        return cand
    return None


def _ensure_within_base(path: str, base_real: str, label: str) -> str:
    real = os.path.realpath(path)
    if real != base_real and not real.startswith(base_real + os.sep):
        raise ValueError(f"Cesta '{label}' ukazuje mimo složku konfigurace Home Assistantu.")
    return real


def _safe_chmod_nofollow(path: str, mode: int, *, expect_dir: bool) -> None:
    """Safely chmod a directory or regular file without following symlinks (prevents TOCTOU)."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    if expect_dir and hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if expect_dir and not stat.S_ISDIR(st.st_mode):
            raise ValueError(f"Cesta '{path}' není složka.")
        if not expect_dir and not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Cesta '{path}' není běžný soubor.")
        if hasattr(os, "fchmod"):
            os.fchmod(fd, mode)
    finally:
        os.close(fd)


def _read_regular_file_nofollow(path: str) -> bytes | None:
    """Read an existing regular file without following symlinks and ensure 0644 permissions."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        if os.path.islink(path):
            raise ValueError(f"Cílový soubor '{path}' nesmí být symbolický odkaz.") from exc
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Cesta '{path}' existuje, ale není běžný soubor.")
        if hasattr(os, "fchmod"):
            try:
                os.fchmod(fd, 0o644)
            except OSError:
                pass
        with os.fdopen(fd, "rb") as f:
            fd = -1
            return f.read()
    finally:
        if fd >= 0:
            os.close(fd)


def install_card_file(source_path: str, ha_config_dir: str) -> tuple[str, bytes, bool, bool]:
    """Copy kovarson-panda-card.js into <ha_config_dir>/www/kovarson_panda/ atomically.

    Returns (target_path, card_bytes, file_updated, www_created).
    """
    if not os.path.isfile(source_path):
        raise FileNotFoundError(f"Zdrojový soubor karty neexistuje: {source_path}")
    if not os.path.isdir(ha_config_dir):
        raise FileNotFoundError(f"Složka konfigurace Home Assistantu neexistuje: {ha_config_dir}")

    with open(source_path, "rb") as f:
        card_bytes = f.read()
    if not card_bytes:
        raise ValueError("Zdrojový soubor karty je prázdný.")

    base_real = os.path.realpath(ha_config_dir)
    www_dir = os.path.join(ha_config_dir, "www")
    www_created = not os.path.exists(www_dir)

    if os.path.islink(www_dir):
        _ensure_within_base(www_dir, base_real, "www")
    elif os.path.exists(www_dir) and not os.path.isdir(www_dir):
        raise ValueError(f"Cesta '{www_dir}' existuje, ale není složka.")

    if www_created:
        os.makedirs(www_dir, mode=0o755, exist_ok=True)
        try:
            _safe_chmod_nofollow(www_dir, 0o755, expect_dir=True)
        except OSError:
            pass
    www_real = _ensure_within_base(www_dir, base_real, "www")

    target_dir = os.path.join(www_dir, CARD_SUBDIR)
    if os.path.islink(target_dir):
        raise ValueError(f"Cílová složka '{target_dir}' nesmí být symbolický odkaz.")
    if os.path.exists(target_dir) and not os.path.isdir(target_dir):
        raise ValueError(f"Cesta '{target_dir}' existuje, ale není složka.")
    os.makedirs(target_dir, mode=0o755, exist_ok=True)
    try:
        _safe_chmod_nofollow(target_dir, 0o755, expect_dir=True)
    except OSError:
        pass
    _ensure_within_base(target_dir, www_real, CARD_SUBDIR)

    target_path = os.path.join(target_dir, CARD_FILENAME)
    if os.path.islink(target_path):
        raise ValueError(f"Cílový soubor '{target_path}' nesmí být symbolický odkaz.")

    existing_bytes = _read_regular_file_nofollow(target_path)
    if existing_bytes == card_bytes:
        return target_path, card_bytes, False, www_created

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target_dir,
                prefix=f".{CARD_FILENAME}.",
                suffix=".tmp",
                delete=False,
        ) as tf:
            tmp_path = tf.name
            tf.write(card_bytes)
            tf.flush()
            if hasattr(os, "fchmod"):
                os.fchmod(tf.fileno(), 0o644)
            else:
                os.chmod(tmp_path, 0o644)
            os.fsync(tf.fileno())
        os.replace(tmp_path, target_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    return target_path, card_bytes, True, www_created


class _MinimalWebSocketClient:
    """Zero-dependency RFC 6455 WebSocket client for short-lived HA Supervisor API calls."""

    def __init__(
            self,
            url: str,
            headers: dict[str, str] | None = None,
            timeout: float = 10.0,
    ) -> None:
        self.url = url
        self.headers = dict(headers or {})
        self.timeout = float(timeout)
        self._sock: socket.socket | None = None
        self._rx_buf = bytearray()

    def __enter__(self) -> _MinimalWebSocketClient:
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def connect(self) -> None:
        if any(ord(ch) < 32 or ch.isspace() for ch in str(self.url or "")):
            raise ValueError("WebSocket URL obsahuje nepovolené bílé nebo řídicí znaky.")
        parsed = urlparse(self.url)
        scheme = parsed.scheme.lower()
        if scheme not in ("ws", "wss"):
            raise ValueError(f"Nepodporované schéma WebSocket URL: '{scheme}'")
        host = parsed.hostname
        if not host:
            raise ValueError(f"Chybí hostitel v WebSocket URL: '{self.url}'")
        default_port = 443 if scheme == "wss" else 80
        port = parsed.port or default_port
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        host_for_hdr = f"[{host}]" if ":" in host else host
        host_header = host_for_hdr if port == default_port else f"{host_for_hdr}:{port}"
        if any(ch in path or ch in host_header for ch in ("\r", "\n", " ", "\t")):
            raise ValueError("WebSocket URL obsahuje nepovolené řídicí znaky.")

        deadline = time.monotonic() + self.timeout
        raw_sock = socket.create_connection((host, port), timeout=self.timeout)
        raw_sock.settimeout(self.timeout)
        try:
            if scheme == "wss":
                ctx = ssl.create_default_context()
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                sock: socket.socket = ctx.wrap_socket(raw_sock, server_hostname=host)
            else:
                sock = raw_sock
            self._sock = sock
            self._rx_buf.clear()

            sec_key = base64.b64encode(os.urandom(16)).decode("ascii")
            expected_accept = base64.b64encode(
                hashlib.sha1((sec_key + WS_GUID).encode("ascii")).digest()
            ).decode("ascii")

            req_lines = [
                f"GET {path} HTTP/1.1",
                f"Host: {host_header}",
                "Upgrade: websocket",
                "Connection: Upgrade",
                f"Sec-WebSocket-Key: {sec_key}",
                "Sec-WebSocket-Version: 13",
            ]
            for hk, hv in self.headers.items():
                if "\r" in hk or "\n" in hk or "\r" in hv or "\n" in hv:
                    raise ValueError(f"Neplatná HTTP hlavička '{hk}'")
                req_lines.append(f"{hk}: {hv}")
            req_bytes = ("\r\n".join(req_lines) + "\r\n\r\n").encode("ascii")
            sock.sendall(req_bytes)

            # Read HTTP handshake response, keeping any trailing WebSocket frame bytes in _rx_buf
            while b"\r\n\r\n" not in self._rx_buf:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Vypršel časový limit pro WebSocket handshake.")
                sock.settimeout(remaining)
                chunk = sock.recv(4096)
                if not chunk:
                    raise WebSocketError("Spojení ukončeno během WebSocket handshake.")
                self._rx_buf.extend(chunk)
                if len(self._rx_buf) > MAX_WS_HEADER_BYTES and b"\r\n\r\n" not in self._rx_buf:
                    raise WebSocketError("HTTP hlavička WebSocket odpovědi je příliš dlouhá.")

            sep_idx = self._rx_buf.index(b"\r\n\r\n")
            header_raw = bytes(self._rx_buf[:sep_idx]).decode("iso-8859-1", errors="replace")
            del self._rx_buf[: sep_idx + 4]

            lines = header_raw.split("\r\n")
            if not lines or not _WS_STATUS_101_RE.match(lines[0]):
                status_line = lines[0] if lines else ""
                raise WebSocketError(f"WebSocket handshake odmítnut ({status_line}).")

            resp_headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    resp_headers[k.strip().lower()] = v.strip()

            if resp_headers.get("upgrade", "").lower() != "websocket":
                raise WebSocketError("Chybí nebo neplatná hlavička Upgrade v WebSocket handshake.")
            conn_tokens = {tok.strip().lower() for tok in resp_headers.get("connection", "").split(",")}
            if "upgrade" not in conn_tokens:
                raise WebSocketError("Chybí nebo neplatná hlavička Connection v WebSocket handshake.")
            if resp_headers.get("sec-websocket-accept") != expected_accept:
                raise WebSocketError("Neplatná hlavička Sec-WebSocket-Accept v WebSocket handshake.")
        except BaseException:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None
            else:
                try:
                    raw_sock.close()
                except OSError:
                    pass
            raise

    def _recv_exact(self, n: int, deadline: float | None = None) -> bytes:
        if self._sock is None:
            raise WebSocketError("WebSocket není připojen.")
        while len(self._rx_buf) < n:
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Vypršel celkový časový limit čtení WebSocket zprávy.")
                self._sock.settimeout(remaining)
            chunk = self._sock.recv(max(4096, n - len(self._rx_buf)))
            if not chunk:
                raise WebSocketError("WebSocket spojení bylo předčasně uzavřeno.")
            self._rx_buf.extend(chunk)
        data = bytes(self._rx_buf[:n])
        del self._rx_buf[:n]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self._sock is None:
            raise WebSocketError("WebSocket není připojen.")
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(0x80 | length)
        elif length <= 0xFFFF:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        mask = os.urandom(4)
        header.extend(mask)
        masked_payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked_payload)

    def send_json(self, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_frame(0x1, raw)

    def recv_text(self) -> str:
        message_chunks: list[bytes] = []
        message_opcode: int | None = None
        total_len = 0
        control_frames = 0
        data_frames = 0
        deadline = time.monotonic() + self.timeout

        while True:
            b0, b1 = self._recv_exact(2, deadline=deadline)
            if b0 & 0x70:
                raise WebSocketError("Neočekávané RSV bity v WebSocket rámci.")
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            if masked:
                raise WebSocketError("Server poslal nepovoleně maskovaný WebSocket rámec.")
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2, deadline=deadline))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8, deadline=deadline))[0]

            if opcode >= 0x8:
                if not fin or length > 125:
                    raise WebSocketError("Neplatný řídicí WebSocket rámec.")
                control_frames += 1
                if control_frames > MAX_WS_CONTROL_FRAMES:
                    raise WebSocketError("Překročen limit řídicích WebSocket rámců.")

            if length > MAX_WS_MESSAGE_BYTES or (total_len + length) > MAX_WS_MESSAGE_BYTES:
                raise WebSocketError("WebSocket zpráva překročila maximální povolenou velikost.")

            payload = self._recv_exact(length, deadline=deadline) if length else b""

            if opcode == 0x9:  # Ping
                self._send_frame(0xA, payload[:125])
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode == 0x8:  # Close
                try:
                    self._send_frame(0x8, b"")
                except OSError:
                    pass
                raise WebSocketError("Server uzavřel WebSocket spojení.")

            data_frames += 1
            if data_frames > MAX_WS_FRAGMENTS:
                raise WebSocketError("Překročen maximální počet fragmentů WebSocket zprávy.")

            if opcode in (0x1, 0x2):
                if message_opcode is not None:
                    raise WebSocketError("Neočekávaný začátek nové zprávy během fragmentace.")
                message_opcode = opcode
            elif opcode == 0x0:
                if message_opcode is None:
                    raise WebSocketError("Neočekávaný pokračovací WebSocket rámec.")
            else:
                raise WebSocketError(f"Nepodporovaný WebSocket opcode: 0x{opcode:x}")

            message_chunks.append(payload)
            total_len += length
            if fin:
                full = b"".join(message_chunks)
                if message_opcode != 0x1:
                    raise WebSocketError("Očekáván textový WebSocket rámec.")
                return full.decode("utf-8")

    def recv_json(self) -> dict:
        text = self.recv_text()
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise WebSocketError(f"Neplatný JSON z WebSocketu: {exc}") from exc
        if not isinstance(data, dict):
            raise WebSocketError("Neočekávaný formát WebSocket zprávy (není JSON objekt).")
        return data

    def close(self) -> None:
        if self._sock is None:
            return
        try:
            self._send_frame(0x8, b"")
        except (OSError, WebSocketError):
            pass
        try:
            self._sock.close()
        except OSError:
            pass
        self._sock = None


def _ws_call(ws: _MinimalWebSocketClient, msg_id: int, payload: dict) -> object:
    """Send a Home Assistant WebSocket command and return its result payload."""
    req = dict(payload)
    req["id"] = msg_id
    ws.send_json(req)
    for _ in range(MAX_WS_SKIP_MESSAGES):
        resp = ws.recv_json()
        if resp.get("id") != msg_id:
            continue
        if resp.get("type") != "result":
            raise WebSocketError(f"Neočekávaný typ odpovědi WebSocketu: {resp.get('type')}")
        if not resp.get("success"):
            err = resp.get("error") if isinstance(resp.get("error"), dict) else {}
            raise WebSocketCommandError(
                str(err.get("code") or ""),
                str(err.get("message") or "Neznámá chyba Home Assistant API"),
            )
        return resp.get("result")
    raise WebSocketError("Nedostal jsem odpověď pro odeslaný WebSocket příkaz.")


def register_lovelace_resource(
        target_url: str,
        supervisor_token: str,
        ws_url: str = SUPERVISOR_CORE_WS_URL,
        timeout: float = 10.0,
) -> tuple[str, str]:
    """Ensure target_url is registered as a Lovelace JS module resource in Home Assistant.

    Returns (status, message), where status is one of:
    'created', 'updated', 'migrated', 'unchanged', 'yaml_mode'.
    """
    if not supervisor_token:
        raise ValueError("Chybí SUPERVISOR_TOKEN pro registraci Lovelace zdroje.")

    headers = {"Authorization": f"Bearer {supervisor_token}"}
    with _MinimalWebSocketClient(ws_url, headers=headers, timeout=timeout) as ws:
        hello = ws.recv_json()
        hello_type = hello.get("type")
        if hello_type == "auth_required":
            ws.send_json({"type": "auth", "access_token": supervisor_token})
            auth_resp = ws.recv_json()
            if auth_resp.get("type") != "auth_ok":
                raise WebSocketAuthError(
                    f"WebSocket autentizace selhala: {auth_resp.get('message') or auth_resp.get('type')}"
                )
        elif hello_type != "auth_ok":
            raise WebSocketError(f"Neočekávaná úvodní zpráva WebSocketu: {hello_type}")

        next_id = 1
        resources = _ws_call(ws, next_id, {"type": "lovelace/resources"})
        next_id += 1
        if not isinstance(resources, list):
            raise WebSocketError("Neočekávaná odpověď lovelace/resources (není seznam).")

        managed_matches: list[dict] = []
        legacy_matches: list[dict] = []
        for item in resources:
            if not isinstance(item, dict):
                continue
            norm = _normalize_resource_path(item.get("url"))
            if norm == MANAGED_RESOURCE_PATH:
                managed_matches.append(item)
            elif norm == LEGACY_RESOURCE_PATH:
                legacy_matches.append(item)

        all_matches = managed_matches + legacy_matches
        if not all_matches:
            try:
                _ws_call(
                    ws,
                    next_id,
                    {
                        "type": "lovelace/resources/create",
                        "res_type": "module",
                        "url": target_url,
                    },
                )
            except WebSocketCommandError as exc:
                if exc.code in ("unknown_command", "not_supported"):
                    return (
                        "yaml_mode",
                        f"Home Assistant pravděpodobně používá YAML režim zdrojů ({exc.code}) – "
                        f"přidejte ručně {target_url} (type: module).",
                    )
                raise
            return "created", f"Zaregistrován Lovelace zdroj: {target_url}"

        primary = all_matches[0]
        duplicates = all_matches[1:]
        primary_id = primary.get("id")
        primary_url = str(primary.get("url") or "").strip()
        primary_type = str(primary.get("type") or "").strip().lower()
        was_legacy = _normalize_resource_path(primary_url) == LEGACY_RESOURCE_PATH

        status = "unchanged"
        if primary_url != target_url or primary_type != "module":
            if not primary_id:
                return (
                    "yaml_mode",
                    f"Existující zdroj '{primary_url}' nemá ID (pravděpodobně YAML režim) – "
                    f"upravte jej ručně na {target_url}.",
                )
            try:
                _ws_call(
                    ws,
                    next_id,
                    {
                        "type": "lovelace/resources/update",
                        "resource_id": str(primary_id),
                        "res_type": "module",
                        "url": target_url,
                    },
                )
                next_id += 1
            except WebSocketCommandError as exc:
                if exc.code in ("unknown_command", "not_supported"):
                    return (
                        "yaml_mode",
                        f"Home Assistant pravděpodobně používá YAML režim zdrojů ({exc.code}) – "
                        f"upravte zdroj ručně na {target_url}.",
                    )
                raise
            status = "migrated" if was_legacy else "updated"

        removed_dups = 0
        for dup in duplicates:
            dup_id = dup.get("id")
            if not dup_id or dup_id == primary_id:
                continue
            try:
                _ws_call(
                    ws,
                    next_id,
                    {
                        "type": "lovelace/resources/delete",
                        "resource_id": str(dup_id),
                    },
                )
                next_id += 1
                removed_dups += 1
            except (WebSocketError, OSError):
                pass

        dup_note = f" (odstraněno duplicitních zdrojů: {removed_dups})" if removed_dups else ""
        if status == "migrated":
            return status, f"Původní zdroj {primary_url} aktualizován na {target_url}{dup_note}"
        if status == "updated":
            return status, f"Aktualizován Lovelace zdroj na {target_url}{dup_note}"
        return status, f"Lovelace zdroj je již aktuální ({target_url}){dup_note}"


def prepare_card_file(
        addon_version: str,
        source_path: str | None = None,
        ha_config_dir: str | None = None,
) -> dict:
    """Copy kovarson-panda-card.js to HA /www without performing any network calls.

    Intended to run during the brief root startup phase before dropping privileges.
    """
    src = source_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), CARD_FILENAME)
    cfg_dir = ha_config_dir if ha_config_dir is not None else find_ha_config_dir()
    if not cfg_dir or not os.path.isdir(cfg_dir):
        print(
            "[CARD] Složka konfigurace Home Assistantu (/homeassistant) není připojena – "
            "automatickou instalaci Lovelace karty přeskakuji."
        )
        return {"ok": False, "file_status": "skipped", "resource_status": "skipped"}

    try:
        target_path, card_bytes, file_updated, www_created = install_card_file(src, cfg_dir)
    except (OSError, ValueError) as exc:
        print(f"[CARD] Varování: nelze zkopírovat kartu do {cfg_dir}/www ({exc}).")
        return {"ok": False, "file_status": "error", "resource_status": "skipped", "error": str(exc)}

    target_url = build_card_resource_url(card_bytes, addon_version=addon_version)
    if file_updated:
        print(f"[CARD] Karta uložena do {target_path} ({len(card_bytes)} B).")
    else:
        print(f"[CARD] Soubor karty {target_path} je již aktuální.")

    if www_created:
        print(
            "[CARD] Složka www byla právě vytvořena – aby Home Assistant zpřístupnil /local, "
            "jednou restartujte Home Assistant Core."
        )

    return {
        "ok": True,
        "file_status": "updated" if file_updated else "unchanged",
        "resource_status": "pending",
        "target_path": target_path,
        "target_url": target_url,
        "www_created": www_created,
    }


def register_prepared_card_resource(
        prep_result: dict,
        supervisor_token: str | None,
        ws_url: str = SUPERVISOR_CORE_WS_URL,
        timeout: float = 10.0,
        max_attempts: int = 3,
        retry_delay: float = 2.0,
        stop_event: threading.Event | None = None,
) -> dict:
    """Register an already-copied Lovelace card via HA WebSocket API (runs unprivileged)."""
    if not prep_result.get("ok") or not prep_result.get("target_url"):
        return dict(prep_result)

    result = dict(prep_result)
    target_url = str(result["target_url"])
    if not supervisor_token:
        print(
            f"[CARD] Bez SUPERVISOR_TOKEN nelze zaregistrovat Lovelace zdroj automaticky – "
            f"přidejte ručně {target_url} (JavaScript modul)."
        )
        result["resource_status"] = "skipped"
        return result

    attempts = max(1, int(max_attempts))
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            res_status, res_msg = register_lovelace_resource(
                target_url=target_url,
                supervisor_token=supervisor_token,
                ws_url=ws_url,
                timeout=timeout,
            )
            print(f"[CARD] {res_msg}")
            result["ok"] = True
            result["resource_status"] = res_status
            return result
        except (WebSocketAuthError, WebSocketCommandError, ValueError) as exc:
            last_exc = exc
            break
        except (OSError, TimeoutError, WebSocketError) as exc:
            last_exc = exc
            if attempt < attempts:
                if stop_event is not None:
                    if stop_event.wait(retry_delay):
                        break
                elif retry_delay > 0:
                    time.sleep(retry_delay)

    print(
        f"[CARD] Varování: automatická registrace Lovelace zdroje se nezdařila ({last_exc}). "
        f"Soubor je připraven na {target_url} – v případě potřeby jej přidejte v Nastavení → Ovládací panely → Zdroje."
    )
    result["ok"] = False
    result["resource_status"] = "error"
    result["error"] = str(last_exc) if last_exc else ""
    return result


def auto_install_lovelace_card(
        addon_version: str,
        supervisor_token: str | None,
        source_path: str | None = None,
        ha_config_dir: str | None = None,
        ws_url: str = SUPERVISOR_CORE_WS_URL,
        timeout: float = 10.0,
        max_attempts: int = 3,
        retry_delay: float = 2.0,
        stop_event: threading.Event | None = None,
) -> dict:
    """Copy kovarson-panda-card.js to HA /www and register it as a Lovelace resource.

    Best-effort: logs clear diagnostics and never raises so add-on startup is never blocked.
    """
    prep = prepare_card_file(
        addon_version=addon_version,
        source_path=source_path,
        ha_config_dir=ha_config_dir,
    )
    return register_prepared_card_resource(
        prep,
        supervisor_token=supervisor_token,
        ws_url=ws_url,
        timeout=timeout,
        max_attempts=max_attempts,
        retry_delay=retry_delay,
        stop_event=stop_event,
    )
