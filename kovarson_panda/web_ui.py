"""Self-contained Home Assistant Ingress Web UI for Kovarson Panda (photorealistic panel & diagnostics API)."""

import base64
import hashlib
import json
import os
import re
import socket
import threading
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import urlparse

from boiler_logic import SERVICE_WRITABLE_PARAMETERS, WRITABLE_PARAMETERS

MAX_BODY_BYTES = 512
DEFAULT_INGRESS_PORT = 8099
HTTP_REQUEST_TIMEOUT = 10.0
MAX_CONCURRENT_CONNECTIONS = 32
MAX_SSE_CLIENTS = 8
HA_INGRESS_ALLOWED_IPS = frozenset({"172.30.32.2", "127.0.0.1", "::1"})
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _normalize_client_ip(addr: str) -> str:
    ip = str(addr or "").strip()
    if ip.lower().startswith("::ffff:"):
        return ip[7:]
    return ip


def _is_loopback_host_header(host_header: str) -> bool:
    raw = str(host_header or "").strip()
    if not raw or any(ch.isspace() or ord(ch) < 32 for ch in raw):
        return False
    try:
        parsed = urlparse(f"http://{raw}")
        _ = parsed.port
    except ValueError:
        return False
    if parsed.username is not None or parsed.password is not None or parsed.path or parsed.query or parsed.fragment:
        return False
    return (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


class WebUIState:
    """Thread-safe shared state and ring-buffer diagnostics log for the Ingress Web UI."""

    def __init__(
            self,
            tr: dict | None = None,
            config_info: dict | None = None,
            max_diag_entries: int = 150,
    ) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self.seq = 0
        self.shutting_down = False
        self.lcd_lines: list[str] = ["", "", "", ""]
        self.is_main_screen = False
        self.edit_mode = False
        self.rs485_online = False
        self.mqtt_online = False
        self.status_byte: int | None = None
        self.values: dict = {}
        self.operation: dict = {"state": "idle", "label": "", "detail": "", "last_result": ""}
        self.rs485_stats: dict = {
            "quality_pct": 0.0,
            "window_size": 0,
            "frames_total": 0,
            "frames_crc_ok": 0,
            "frames_crc_err": 0,
            "serial_reconnects": 0,
            "tx_packets_sent": 0,
            "tx_stale_skips": 0,
            "strict_crc": True,
            "connection": "",
        }
        self.config_info: dict = dict(config_info or {})
        self.tr: dict = dict(tr or {})
        self.diag_log: deque[dict] = deque(maxlen=max_diag_entries)

    def update(self, **kwargs) -> None:
        with self._cond:
            for key, value in kwargs.items():
                if key == "lcd_lines":
                    lines = list(value) if value is not None else ["", "", "", ""]
                    self.lcd_lines = (lines + ["", "", "", ""])[:4]
                elif hasattr(self, key) and key not in ("seq", "shutting_down", "diag_log"):
                    setattr(self, key, value)
            self.seq += 1
            self._cond.notify_all()

    def set_value(self, key: str, value) -> None:
        with self._cond:
            self.values[key] = value
            self.seq += 1
            self._cond.notify_all()

    def append_diag(self, kind: str, message: str, extra: dict | None = None) -> None:
        entry: dict = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kind": str(kind),
            "message": str(message),
        }
        if extra:
            entry.update(extra)
        with self._cond:
            self.diag_log.append(entry)
            self.seq += 1
            self._cond.notify_all()

    def set_operation_update(self, op_info: dict, diag_message: str | None = None) -> None:
        """Atomically update operation info and optionally append an [OP] diag line in one wakeup."""
        with self._cond:
            self.operation = dict(op_info)
            if diag_message:
                self.diag_log.append({
                    "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "kind": "OP",
                    "message": str(diag_message),
                })
            self.seq += 1
            self._cond.notify_all()

    def _snapshot_locked(self) -> dict:
        param_specs = {
            k: {
                "min": s.min_val,
                "max": s.max_val,
                "step": s.step,
                "unit": s.unit or "",
                "allow_off": s.allow_off,
            }
            for k, s in WRITABLE_PARAMETERS.items()
        }
        service_param_specs = {
            k: {
                "min": s.min_val,
                "max": s.max_val,
                "step": s.step,
                "unit": s.unit or "",
                "allow_off": s.allow_off,
                "is_bool": s.is_bool,
            }
            for k, s in SERVICE_WRITABLE_PARAMETERS.items()
        }
        return {
            "seq": self.seq,
            "lcd_lines": list(self.lcd_lines),
            "is_main_screen": self.is_main_screen,
            "edit_mode": self.edit_mode,
            "rs485_online": self.rs485_online,
            "mqtt_online": self.mqtt_online,
            "status_byte": self.status_byte,
            "values": dict(self.values),
            "operation": dict(self.operation),
            "rs485_stats": dict(self.rs485_stats),
            "config": dict(self.config_info),
            "param_specs": param_specs,
            "service_param_specs": service_param_specs,
            "labels": {
                "sensors": dict(self.tr.get("sensors", {})),
                "binary_sensors": dict(self.tr.get("binary_sensors", {})),
                "buttons": dict(self.tr.get("buttons", {})),
                "mode_names": dict(self.tr.get("mode_names", {})),
                "off_label": self.tr.get("off_label", "VYP"),
            },
            "diag_log": list(self.diag_log),
        }

    def get_snapshot(self) -> dict:
        with self._lock:
            return self._snapshot_locked()

    def get_diagnostics_export(self) -> dict:
        with self._lock:
            return {
                "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "config": dict(self.config_info),
                "rs485_online": self.rs485_online,
                "mqtt_online": self.mqtt_online,
                "status_byte": f"0x{self.status_byte:02x}" if isinstance(self.status_byte, int) else None,
                "is_main_screen": self.is_main_screen,
                "edit_mode": self.edit_mode,
                "lcd_lines": list(self.lcd_lines),
                "rs485_stats": dict(self.rs485_stats),
                "operation": dict(self.operation),
                "values": dict(self.values),
                "diag_log": list(self.diag_log),
            }

    def wait_for_update(self, last_seq: int, timeout: float = 15.0) -> tuple[int, dict | None]:
        with self._cond:
            if self.shutting_down:
                return self.seq, None
            if self.seq == last_seq:
                self._cond.wait(timeout=timeout)
            if self.shutting_down:
                return self.seq, None
            if self.seq == last_seq:
                return self.seq, None
            return self.seq, self._snapshot_locked()

    def notify_shutdown(self) -> None:
        with self._cond:
            self.shutting_down = True
            self._cond.notify_all()


_INDEX_HTML = r"""<!DOCTYPE html>
<html lang="cs">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kovarson Panda</title>
<style>
* { box-sizing: border-box; }
:root {
  color-scheme: dark;
  --page-bg-color: #0d0f13;
  --page-bg-image: radial-gradient(ellipse at 50% 42%, #1d2026 0%, #0d0f13 62%, #07080a 100%);
  --stage-shadow: drop-shadow(0 32px 58px rgba(0, 0, 0, 0.85));
  --peek-color: rgba(255, 255, 255, 0.45);
}
@media (prefers-color-scheme: light) {
  :root:not(.theme-dark) {
    color-scheme: light;
    --page-bg-color: #f5f6f8;
    --page-bg-image: radial-gradient(ellipse at 50% 42%, rgba(255, 255, 255, 0.55) 0%, rgba(255, 255, 255, 0) 65%, rgba(15, 23, 42, 0.05) 100%);
    --stage-shadow: drop-shadow(0 22px 38px rgba(15, 23, 42, 0.28));
    --peek-color: rgba(15, 23, 42, 0.52);
  }
}
:root.theme-light {
  color-scheme: light;
  --page-bg-color: var(--ha-bg, #f5f6f8);
  --page-bg-image: radial-gradient(ellipse at 50% 42%, rgba(255, 255, 255, 0.55) 0%, rgba(255, 255, 255, 0) 65%, rgba(15, 23, 42, 0.05) 100%);
  --stage-shadow: drop-shadow(0 22px 38px rgba(15, 23, 42, 0.28));
  --peek-color: rgba(15, 23, 42, 0.52);
}
:root.theme-dark {
  color-scheme: dark;
  --page-bg-color: #0d0f13;
  --page-bg-image: radial-gradient(ellipse at 50% 42%, #1d2026 0%, #0d0f13 62%, #07080a 100%);
  --stage-shadow: drop-shadow(0 32px 58px rgba(0, 0, 0, 0.85));
  --peek-color: rgba(255, 255, 255, 0.45);
}
html, body {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  background-color: var(--page-bg-color);
  transition: background-color 0.2s ease;
}
body {
  background-image: var(--page-bg-image);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  user-select: none;
}
.stage {
  width: min(96vw, 1080px);
  max-height: 94vh;
  display: flex;
  align-items: center;
  justify-content: center;
  filter: var(--stage-shadow);
  transition: filter 0.2s ease;
}
svg#panda-unit {
  width: 100%;
  height: auto;
  max-height: 92vh;
  display: block;
}
.lcd-wrap {
  width: 100%;
  height: 100%;
  border-radius: 5px;
  padding: 10px 12px;
  background:
    linear-gradient(155deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0.03) 34%, rgba(0,0,0,0.12) 100%),
    repeating-linear-gradient(0deg, rgba(0,0,0,0.045) 0px, rgba(0,0,0,0.045) 1px, transparent 1px, transparent 3px),
    repeating-linear-gradient(90deg, rgba(0,0,0,0.03) 0px, rgba(0,0,0,0.03) 1px, transparent 1px, transparent 3px),
    radial-gradient(ellipse at 50% 50%, #9bd8ff 0%, #6cc0f7 68%, #4da3e0 100%);
  box-shadow: inset 0 4px 12px rgba(0,0,0,0.48), inset 0 -2px 6px rgba(0,0,0,0.24);
  color: #091c2e;
  font-family: "JetBrains Mono", "DejaVu Sans Mono", "Courier New", monospace;
  font-weight: 700;
  font-size: 16.5px;
  line-height: 1.38;
  letter-spacing: 0.4px;
  white-space: pre;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  justify-content: center;
  text-shadow: 0.6px 0.8px 0 rgba(9, 28, 46, 0.22);
  transition: background 0.25s ease, color 0.25s ease;
}
.lcd-wrap.offline {
  background:
    linear-gradient(155deg, rgba(255,255,255,0.08) 0%, rgba(0,0,0,0.18) 100%),
    radial-gradient(ellipse at 50% 50%, #465461 0%, #333e49 75%, #252e36 100%);
  color: rgba(15, 25, 35, 0.35);
}
.lcd-wrap.edit {
  background:
    linear-gradient(155deg, rgba(255,255,255,0.20) 0%, rgba(255,255,255,0.02) 34%, rgba(0,0,0,0.14) 100%),
    repeating-linear-gradient(0deg, rgba(0,0,0,0.04) 0px, rgba(0,0,0,0.04) 1px, transparent 1px, transparent 3px),
    repeating-linear-gradient(90deg, rgba(0,0,0,0.03) 0px, rgba(0,0,0,0.03) 1px, transparent 1px, transparent 3px),
    radial-gradient(ellipse at 50% 50%, #52cc78 0%, #37ad5d 68%, #268745 100%);
  color: #0b2412;
}
.lcd-wrap.alarm {
  background:
    linear-gradient(155deg, rgba(255,255,255,0.18) 0%, rgba(255,255,255,0.02) 34%, rgba(0,0,0,0.16) 100%),
    repeating-linear-gradient(0deg, rgba(0,0,0,0.045) 0px, rgba(0,0,0,0.045) 1px, transparent 1px, transparent 3px),
    radial-gradient(ellipse at 50% 50%, #ec6a5c 0%, #cf4336 70%, #a52d22 100%);
  color: #290705;
}
.lcd-line {
  height: 1.38em;
  overflow: hidden;
  text-overflow: clip;
}
.hw-btn {
  cursor: pointer;
  transform-box: fill-box;
  transform-origin: center;
  transition: transform 0.06s ease, filter 0.12s ease;
}
.hw-btn:hover { filter: brightness(1.06); }
.hw-btn:active { transform: translateY(1.4px) scale(0.975); filter: brightness(0.93); }
.hw-btn.locked { cursor: not-allowed; }
.seg-off { fill: rgba(58, 22, 22, 0.22); }
.seg-on {
  fill: #ff2b1f;
  filter: url(#seg-glow);
}
.led-dome { transition: fill 0.15s ease, filter 0.15s ease; }
.led-dome.on { filter: url(#led-glow); }
.toast {
  position: fixed;
  bottom: 18px;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(24, 16, 16, 0.92);
  border: 1px solid rgba(220, 60, 50, 0.55);
  color: #ffe3e3;
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 13px;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.2s ease;
}
.toast.show { opacity: 1; }
.diag-peek {
  position: fixed;
  right: 10px;
  bottom: 8px;
  font-size: 11px;
  color: var(--peek-color);
  text-decoration: none;
  opacity: 0;
  transition: opacity 0.2s ease, color 0.2s ease;
}
.diag-peek:hover { opacity: 0.9; }
</style>
</head>
<body>
<div class="stage">
<svg id="panda-unit" viewBox="0 0 820 470" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Kovarson Panda">
  <defs>
    <filter id="chassis-grain" x="0%" y="0%" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.95" numOctaves="2" stitchTiles="stitch" result="noise"/>
      <feColorMatrix type="saturate" values="0" in="noise" result="gray"/>
      <feComponentTransfer in="gray" result="alpha">
        <feFuncA type="linear" slope="0.08"/>
      </feComponentTransfer>
      <feBlend in="SourceGraphic" in2="alpha" mode="overlay"/>
    </filter>
    <linearGradient id="metal-top" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#4e5054"/>
      <stop offset="35%" stop-color="#3a3c40"/>
      <stop offset="100%" stop-color="#27292c"/>
    </linearGradient>
    <linearGradient id="metal-front" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#333538"/>
      <stop offset="15%" stop-color="#26282b"/>
      <stop offset="85%" stop-color="#1d1f22"/>
      <stop offset="100%" stop-color="#141517"/>
    </linearGradient>
    <linearGradient id="bezel-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#767a80"/>
      <stop offset="14%" stop-color="#5d6166"/>
      <stop offset="52%" stop-color="#4e5156"/>
      <stop offset="88%" stop-color="#3e4145"/>
      <stop offset="100%" stop-color="#2f3235"/>
    </linearGradient>
    <linearGradient id="bezel-inner" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#2d3033"/>
      <stop offset="100%" stop-color="#595d62"/>
    </linearGradient>
    <linearGradient id="face-white" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#f2f0e9"/>
      <stop offset="60%" stop-color="#e7e4dc"/>
      <stop offset="100%" stop-color="#dad6cc"/>
    </linearGradient>
    <linearGradient id="face-red" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ef5033"/>
      <stop offset="55%" stop-color="#e13c22"/>
      <stop offset="100%" stop-color="#c62c17"/>
    </linearGradient>
    <linearGradient id="btn-face" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#f7f5f0"/>
      <stop offset="65%" stop-color="#e4e0d8"/>
      <stop offset="100%" stop-color="#ccc7be"/>
    </linearGradient>
    <radialGradient id="screw-grad" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#ffffff"/>
      <stop offset="45%" stop-color="#c8ccd0"/>
      <stop offset="100%" stop-color="#6c7075"/>
    </radialGradient>
    <radialGradient id="cap-grad" cx="35%" cy="30%" r="75%">
      <stop offset="0%" stop-color="#3c3f44"/>
      <stop offset="70%" stop-color="#212326"/>
      <stop offset="100%" stop-color="#141618"/>
    </radialGradient>
    <radialGradient id="led-off-grad" cx="35%" cy="32%" r="70%">
      <stop offset="0%" stop-color="#6d5250"/>
      <stop offset="60%" stop-color="#45302f"/>
      <stop offset="100%" stop-color="#281a1a"/>
    </radialGradient>
    <radialGradient id="led-on-red" cx="38%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#fff0e0"/>
      <stop offset="32%" stop-color="#ff5a36"/>
      <stop offset="72%" stop-color="#e61f12"/>
      <stop offset="100%" stop-color="#9e0e08"/>
    </radialGradient>
    <radialGradient id="led-off-blue" cx="35%" cy="32%" r="70%">
      <stop offset="0%" stop-color="#5a6875"/>
      <stop offset="60%" stop-color="#333f4c"/>
      <stop offset="100%" stop-color="#1b232b"/>
    </radialGradient>
    <radialGradient id="led-on-blue" cx="38%" cy="35%" r="65%">
      <stop offset="0%" stop-color="#f0fbff"/>
      <stop offset="32%" stop-color="#4dc3ff"/>
      <stop offset="72%" stop-color="#0b78ff"/>
      <stop offset="100%" stop-color="#063fa8"/>
    </radialGradient>
    <filter id="led-glow" x="-120%" y="-120%" width="340%" height="340%">
      <feGaussianBlur stdDeviation="3.4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <filter id="seg-glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="1.9" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <filter id="btn-shadow" x="-30%" y="-30%" width="160%" height="170%">
      <feDropShadow dx="0" dy="2.2" stdDeviation="2" flood-color="#000" flood-opacity="0.45"/>
    </filter>
    <clipPath id="face-clip">
      <rect x="132" y="102" width="556" height="270" rx="22" ry="22"/>
    </clipPath>
    <linearGradient id="glass-sheen" x1="0" y1="0" x2="0.4" y2="1">
      <stop offset="0%" stop-color="rgba(255,255,255,0.12)"/>
      <stop offset="35%" stop-color="rgba(255,255,255,0.02)"/>
      <stop offset="100%" stop-color="rgba(0,0,0,0.05)"/>
    </linearGradient>
  </defs>

  <!-- Metal Controller Enclosure -->
  <path d="M58 64 L762 64 L782 110 L782 414 L38 414 L38 110 Z" fill="url(#metal-top)" stroke="#1b1c1f" stroke-width="1.5"/>
  <rect x="38" y="96" width="744" height="328" rx="10" fill="url(#metal-front)" filter="url(#chassis-grain)" stroke="#18191c" stroke-width="1.5"/>
  <!-- Bottom feet lip -->
  <path d="M46 424 L774 424 L768 438 L52 438 Z" fill="#17181b"/>
  <!-- Enclosure screws -->
  <g>
    <circle cx="84" cy="75" r="5" fill="url(#screw-grad)" stroke="#222" stroke-width="0.6"/>
    <circle cx="736" cy="75" r="5" fill="url(#screw-grad)" stroke="#222" stroke-width="0.6"/>
    <circle cx="62" cy="401" r="6.2" fill="url(#screw-grad)" stroke="#1f2023" stroke-width="0.8"/>
    <path d="M58.5 401 L65.5 401 M62 397.5 L62 404.5" stroke="#45484d" stroke-width="1.2"/>
    <circle cx="758" cy="401" r="6.2" fill="url(#screw-grad)" stroke="#1f2023" stroke-width="0.8"/>
    <path d="M754.5 401 L761.5 401 M758 397.5 L758 404.5" stroke="#45484d" stroke-width="1.2"/>
  </g>

  <!-- Grey Rubberized Outer Bezel -->
  <path d="M126 84 L694 84 C748 84 780 156 780 237 C780 318 748 390 694 390 L126 390 C72 390 40 318 40 237 C40 156 72 84 126 84 Z"
        fill="url(#bezel-grad)" stroke="#242629" stroke-width="2"/>
  <path d="M132 98 L688 98 C706 98 712 108 712 122 L712 352 C712 366 706 376 688 376 L132 376 C114 376 108 366 108 352 L108 122 C108 108 114 98 132 98 Z"
        fill="url(#bezel-inner)" opacity="0.65"/>

  <!-- 4 Matte Round Screw Caps -->
  <circle cx="77" cy="147" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
  <circle cx="77" cy="327" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
  <circle cx="743" cy="147" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>
  <circle cx="743" cy="327" r="14" fill="url(#cap-grad)" stroke="#2a2d31" stroke-width="1.5"/>

  <!-- Inner Membrane Faceplate -->
  <g clip-path="url(#face-clip)">
    <!-- Off-white polycarbonate base -->
    <rect x="132" y="102" width="556" height="270" fill="url(#face-white)"/>

    <!-- Sweeping Kovarson red-orange left section -->
    <path d="M132 102 L408 102 C376 178 376 296 402 372 L132 372 Z" fill="url(#face-red)"/>

    <!-- Top-left white Kovarson brand arch -->
    <path d="M132 102 L370 102 C345 142 290 158 228 152 C178 147 148 155 132 178 Z" fill="url(#face-white)"/>

    <!-- KOVARSON Flame Logo + Wordmark -->
    <g transform="translate(152, 110)">
      <path d="M13 3 C18 9 18 17 12 24 C10 26 7 25 6 22 C4 16 7 10 13 3 Z" fill="#e13c22"/>
      <path d="M12 10 C15 15 14 20 10 24 C8 21 9 16 12 10 Z" fill="#f7f5f0"/>
      <path d="M18 11 C21 15 20 22 15 27 C13 24 14 19 18 11 Z" fill="#c62c17"/>
      <text x="27" y="24" font-family="'Segoe UI', Arial, sans-serif" font-size="22" font-weight="800" fill="#dd3921" letter-spacing="0.4">KOVARSON</text>
    </g>

    <!-- Recessed decorative flame outline bottom-center of red zone -->
    <path d="M352 308 C362 320 364 337 355 352 C350 347 352 337 348 331 C344 339 343 349 348 359 C334 351 331 332 341 317 C338 327 340 331 344 326 C346 319 349 313 352 308 Z"
          fill="none" stroke="#a62011" stroke-width="2" opacity="0.65"/>

    <!-- CE mark -->
    <text x="150" y="362" font-family="Arial, sans-serif" font-size="14" font-weight="700" fill="#f7ece8" opacity="0.88">CE</text>

    <!-- Status Indicator Stripes & Icons -->
    <!-- Row 1: Feeder (podavac) -->
    <g transform="translate(390, 128)">
      <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
      <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
      <g stroke="#2c2f33" stroke-linecap="round" fill="none">
        <line x1="-10" y1="-4.2" x2="10" y2="-4.2" stroke-width="1.35"/>
        <line x1="-10" y1="4.2" x2="10" y2="4.2" stroke-width="1.35"/>
        <line x1="-10" y1="0" x2="10" y2="0" stroke-width="0.9"/>
        <path d="M-8.5 3.6 L-5.2 -3.6 M-4.6 3.6 L-1.3 -3.6 M-0.7 3.6 L2.6 -3.6 M3.2 3.6 L6.5 -3.6 M7.1 3.6 L9.6 -2.0" stroke-width="1.55"/>
      </g>
      <circle id="led-podavac" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
    </g>

    <!-- Row 2: Fan (ventilator) -->
    <g transform="translate(390, 178)">
      <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
      <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
      <g fill="#2c2f33">
        <path d="M-0.8 -1.8 C-1.8 -6.6 1.8 -11.0 6.2 -9.4 C8.8 -8.4 8.6 -4.6 5.2 -2.6 C3.4 -1.5 1.2 -1.2 -0.8 -1.8 Z"/>
        <path d="M1.8 -0.8 C6.6 -1.8 11.0 1.8 9.4 6.2 C8.4 8.8 4.6 8.6 2.6 5.2 C1.5 3.4 1.2 1.2 1.8 -0.8 Z"/>
        <path d="M0.8 1.8 C1.8 6.6 -1.8 11.0 -6.2 9.4 C-8.8 8.4 -8.6 4.6 -5.2 2.6 C-3.4 1.5 -1.2 1.2 0.8 1.8 Z"/>
        <path d="M-1.8 0.8 C-6.6 1.8 -11.0 -1.8 -9.4 -6.2 C-8.4 -8.8 -4.6 -8.6 -2.6 -5.2 C-1.5 -3.4 -1.2 -1.2 -1.8 0.8 Z"/>
        <circle cx="0" cy="0" r="2.4"/>
      </g>
      <circle cx="0" cy="0" r="0.9" fill="#f1efe8"/>
      <circle id="led-ventilator" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
    </g>

    <!-- Row 3: Pumps bar (CH / Floor / DHW / Circ) -->
    <g transform="translate(390, 229)">
      <rect x="6" y="-6.2" width="176" height="12.4" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
      <!-- Main inline pump icon -->
      <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
      <g stroke="#2c2f33" fill="none" stroke-linecap="round">
        <path d="M-11.5 -3.2 H-6.5 M-11.5 3.2 H-6.5 M-10.8 -4.8 V4.8" stroke-width="1.2"/>
        <path d="M6.5 -3.2 H11.5 M6.5 3.2 H11.5 M10.8 -4.8 V4.8" stroke-width="1.2"/>
        <circle cx="0" cy="0" r="6.8" fill="#f1efe8" stroke-width="1.35"/>
      </g>
      <g fill="#2c2f33">
        <path d="M-0.4 -1.1 C-0.9 -3.9 1.0 -5.6 3.2 -4.7 C4.4 -4.2 4.2 -2.2 2.4 -1.2 Z"/>
        <path d="M1.1 -0.4 C3.9 -0.9 5.6 1.0 4.7 3.2 C4.2 4.4 2.2 4.2 1.2 2.4 Z"/>
        <path d="M0.4 1.1 C0.9 3.9 -1.0 5.6 -3.2 4.7 C-4.4 4.2 -4.2 2.2 -2.4 1.2 Z"/>
        <path d="M-1.1 0.4 C-3.9 0.9 -5.6 -1.0 -4.7 -3.2 C-4.2 -4.4 -2.2 -4.2 -1.2 -2.4 Z"/>
        <circle cx="0" cy="0" r="1.4"/>
      </g>

      <!-- 1. CH Radiator Pump (cerpadlo) -->
      <g transform="translate(52, 0)">
        <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
        <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
        <path d="M-9.5 -4.2 H7.2 M-7.2 4.2 H9.5" stroke="#2c2f33" stroke-width="1.25" stroke-linecap="round"/>
        <g fill="#f1efe8" stroke="#2c2f33" stroke-width="1">
          <rect x="-7.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
          <rect x="-4.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
          <rect x="-1.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
          <rect x="2.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
          <rect x="5.0" y="-5.75" width="1.9" height="11.5" rx="0.9"/>
        </g>
        <circle id="led-cerpadlo" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
      </g>
      <!-- 2. Underfloor Pump (cerpadlo_podlahovky) -->
      <g transform="translate(94, 0)">
        <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
        <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
        <path d="M-9.5 -2.5 L9.5 -2.5" stroke="#2c2f33" stroke-width="1.8" stroke-linecap="round"/>
        <path d="M-7.2 7.2 C-8.2 4.8 -5.4 3.4 -6.4 -0.2 M-3.6 7.2 C-4.6 4.8 -1.8 3.4 -2.8 -0.2 M0.0 7.2 C-1.0 4.8 1.8 3.4 0.8 -0.2 M3.6 7.2 C2.6 4.8 5.4 3.4 4.4 -0.2 M7.2 7.2 C6.2 4.8 9.0 3.4 8.0 -0.2"
              fill="none" stroke="#2c2f33" stroke-width="1.15" stroke-linecap="round"/>
        <circle id="led-cerpadlo_podlahovky" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
      </g>
      <!-- 3. DHW Faucet Pump (cerpadlo_tuv) -->
      <g transform="translate(136, 0)">
        <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
        <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
        <g fill="none" stroke="#2c2f33" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round">
          <path d="M9.5 -2.6 H-2.8 C-5.4 -2.6 -7.0 -1.0 -7.0 1.4 V2.2 H-4.0 V1.2 C-4.0 0.6 -3.5 0.4 -2.6 0.4 H9.5"/>
          <line x1="1.5" y1="-2.6" x2="1.5" y2="-6.5" stroke-width="1.4"/>
          <line x1="-2.2" y1="-6.5" x2="5.2" y2="-6.5" stroke-width="1.6"/>
        </g>
        <path d="M-5.5 3.0 C-3.6 5.6 -3.8 8.3 -5.5 8.3 C-7.2 8.3 -7.4 5.6 -5.5 3.0 Z" fill="#2c2f33"/>
        <circle id="led-cerpadlo_tuv" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
      </g>
      <!-- 4. Secondary Circulation Pump (cerpadlo_cirkulace) -->
      <g transform="translate(178, 0)">
        <path d="M-4.4 -3.3 L9.1 -21.3 A5.5 5.5 0 0 1 17.9 -14.7 L4.4 3.3 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
        <circle cx="0" cy="0" r="13.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.3"/>
        <g transform="rotate(0)">
          <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
          <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
        </g>
        <g transform="rotate(120)">
          <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
          <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
        </g>
        <g transform="rotate(240)">
          <path d="M0 -6.2 A6.2 6.2 0 0 1 5.37 3.1" fill="none" stroke="#2c2f33" stroke-width="1.55" stroke-linecap="round"/>
          <polygon points="5.9,4.1 2.7,3.6 6.2,1.2" fill="#2c2f33"/>
        </g>
        <circle id="led-cerpadlo_cirkulace" class="led-dome" cx="13.5" cy="-18" r="5.0" fill="url(#led-off-blue)" stroke="#221716" stroke-width="1"/>
      </g>
    </g>

    <!-- Row 4: Room Thermostat (pokojovy_termostat) -->
    <g transform="translate(390, 280)">
      <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
      <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
      <path d="M-2.2 2.5 V-6.3 A2.2 2.2 0 0 1 2.2 -6.3 V2.5 A3.7 3.7 0 1 1 -2.2 2.5 Z" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.25"/>
      <path d="M2.2 -6.2 H4.2 M2.2 -3.7 H4.2 M2.2 -1.2 H4.2" stroke="#2c2f33" stroke-width="1.05" stroke-linecap="round"/>
      <rect x="-0.9" y="-2.5" width="1.8" height="7.0" fill="#2c2f33"/>
      <circle cx="0" cy="5.2" r="2.2" fill="#2c2f33"/>
      <circle id="led-pokojovy_termostat" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-grad)" stroke="#221716" stroke-width="1"/>
    </g>

    <!-- Row 5: Alarm (alarm / alarm_dioda) -->
    <g transform="translate(390, 328)">
      <path d="M6 -6.2 H62 A6.2 6.2 0 0 1 62 6.2 H6 Z" fill="#df4226" stroke="#2c2f33" stroke-width="1.15"/>
      <circle cx="0" cy="0" r="14.5" fill="#f1efe8" stroke="#2c2f33" stroke-width="1.4"/>
      <circle cx="0" cy="0" r="9.8" fill="none" stroke="#2c2f33" stroke-width="1.3"/>
      <path d="M-1.5 -6.2 L1.5 -6.2 L1.0 1.4 L-1.0 1.4 Z" fill="#2c2f33"/>
      <circle cx="0" cy="4.6" r="1.6" fill="#2c2f33"/>
      <circle id="led-alarm" class="led-dome" cx="62" cy="0" r="5.7" fill="url(#led-off-grad)" stroke="#221716" stroke-width="1"/>
    </g>

    <!-- PANDA wordmark bottom center-right -->
    <text x="415" y="362" font-family="'Segoe UI', Arial, sans-serif" font-size="22" font-weight="800" fill="#2a2d31" letter-spacing="0.8">PANDA</text>
    <text x="498" y="352" font-family="'Segoe UI', Arial, sans-serif" font-size="8.2" font-weight="600" fill="#46494e">Řídící jednotka</text>
    <text x="498" y="362" font-family="'Segoe UI', Arial, sans-serif" font-size="8.2" font-weight="600" fill="#46494e">Control Unit</text>

    <!-- Recessed 3-digit 7-segment LED temperature window -->
    <g transform="translate(480, 137)">
      <rect x="0" y="0" width="98" height="46" rx="5" fill="#1b1414" stroke="#5b5c5f" stroke-width="2.2"/>
      <rect x="3" y="3" width="92" height="40" rx="3" fill="#241616"/>
      <g id="seg-display" transform="translate(9.5, 7.8)"></g>
      <rect x="3" y="3" width="92" height="40" rx="3" fill="url(#glass-sheen)" pointer-events="none"/>
      <text x="103" y="19" font-family="'Segoe UI', Arial, sans-serif" font-size="18" font-weight="800" fill="#2c2f33">°C</text>
    </g>

    <!-- Recessed 4-line STN LCD Display -->
    <rect x="167" y="160" width="194" height="122" rx="7" fill="#3a332b" stroke="#222" stroke-width="2"/>
    <foreignObject x="171" y="164" width="186" height="114">
      <div xmlns="http://www.w3.org/1999/xhtml" id="lcd-screen" class="lcd-wrap offline">
        <div class="lcd-line" id="lcd-0"></div>
        <div class="lcd-line" id="lcd-1"></div>
        <div class="lcd-line" id="lcd-2"></div>
        <div class="lcd-line" id="lcd-3"></div>
      </div>
    </foreignObject>

    <!-- 6 Interactive Physical Membrane Buttons + Manual-Control Function Badges -->
    <!-- Manual badge: Feeder (next to Power button) -->
    <g transform="translate(186, 333)" pointer-events="none">
      <circle cx="0" cy="0" r="11.5" fill="rgba(225,60,34,0.35)" stroke="#5b120a" stroke-width="1.2"/>
      <g stroke="#5b120a" stroke-linecap="round" fill="none">
        <line x1="-7" y1="-2.8" x2="7" y2="-2.8" stroke-width="1.0"/>
        <line x1="-7" y1="2.8" x2="7" y2="2.8" stroke-width="1.0"/>
        <line x1="-7" y1="0" x2="7" y2="0" stroke-width="0.7"/>
        <path d="M-5.8 2.4 L-3.4 -2.4 M-2.8 2.4 L-0.4 -2.4 M0.2 2.4 L2.6 -2.4 M3.2 2.4 L5.6 -2.4" stroke-width="1.15"/>
      </g>
    </g>

    <!-- 1. Power button (zap_vyp) -->
    <g class="hw-btn" data-btn="zap_vyp" filter="url(#btn-shadow)">
      <title>Zap / Vyp</title>
      <circle cx="212" cy="316" r="24" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <circle cx="212" cy="316" r="20.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
      <path d="M204 309.5 A10.5 10.5 0 1 0 220 309.5" fill="none" stroke="#202225" stroke-width="2.7" stroke-linecap="round"/>
      <line x1="212" y1="303.5" x2="212" y2="315" stroke="#202225" stroke-width="2.7" stroke-linecap="round"/>
    </g>

    <!-- Manual badge: CH Pump / Radiator (next to Mode/Gears button) -->
    <g transform="translate(267, 355)" pointer-events="none">
      <circle cx="0" cy="0" r="11.5" fill="rgba(225,60,34,0.35)" stroke="#5b120a" stroke-width="1.2"/>
      <path d="M-6.8 -3.0 H5.2 M-5.2 3.0 H6.8" stroke="#5b120a" stroke-width="0.95" stroke-linecap="round"/>
      <g fill="none" stroke="#5b120a" stroke-width="0.95">
        <rect x="-5.0" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
        <rect x="-2.4" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
        <rect x="0.2" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
        <rect x="2.8" y="-4.1" width="1.5" height="8.2" rx="0.6"/>
      </g>
    </g>

    <!-- 2. Mode / Gears button (zmena_rezimu) -->
    <g class="hw-btn" data-btn="zmena_rezimu" filter="url(#btn-shadow)">
      <title>Změna režimu</title>
      <circle cx="294" cy="340" r="24" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <circle cx="294" cy="340" r="20.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
      <!-- Larger solid gear (lower-left) -->
      <g transform="translate(287, 345)">
        <g stroke="#202225" stroke-width="3.0" stroke-linecap="butt">
          <line x1="0" y1="-9.8" x2="0" y2="9.8"/>
          <line x1="-9.8" y1="0" x2="9.8" y2="0"/>
          <line x1="-6.9" y1="-6.9" x2="6.9" y2="6.9"/>
          <line x1="-6.9" y1="6.9" x2="6.9" y2="-6.9"/>
          <line x1="-3.75" y1="-9.05" x2="3.75" y2="9.05"/>
          <line x1="-9.05" y1="-3.75" x2="9.05" y2="3.75"/>
          <line x1="-9.05" y1="3.75" x2="9.05" y2="-3.75"/>
          <line x1="-3.75" y1="9.05" x2="3.75" y2="-9.05"/>
        </g>
        <circle cx="0" cy="0" r="7.4" fill="#202225"/>
        <circle cx="0" cy="0" r="3.4" fill="#e7e4dc"/>
      </g>
      <!-- Smaller solid gear (upper-right) -->
      <g transform="translate(301, 334)">
        <g stroke="#202225" stroke-width="2.5" stroke-linecap="butt">
          <line x1="0" y1="-7.8" x2="0" y2="7.8"/>
          <line x1="-7.8" y1="0" x2="7.8" y2="0"/>
          <line x1="-5.5" y1="-5.5" x2="5.5" y2="5.5"/>
          <line x1="-5.5" y1="5.5" x2="5.5" y2="-5.5"/>
          <line x1="-3.0" y1="-7.2" x2="3.0" y2="7.2"/>
          <line x1="-7.2" y1="-3.0" x2="7.2" y2="3.0"/>
        </g>
        <circle cx="0" cy="0" r="5.8" fill="#202225"/>
        <circle cx="0" cy="0" r="2.6" fill="#e7e4dc"/>
      </g>
    </g>

    <!-- 3. Up Arrow (sipka_nahoru) -->
    <g class="hw-btn" data-btn="sipka_nahoru" filter="url(#btn-shadow)">
      <title>Šipka nahoru</title>
      <path d="M636 112 C639 107 645 107 648 112 L671 151 C674 156 670 161 664 161 L620 161 C614 161 610 156 613 151 Z"
            fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <path d="M642 126 L657 151 L627 151 Z" fill="#e13c22" stroke="#9e1e10" stroke-width="1"/>
    </g>

    <!-- Manual badge: Fan (next to BACK button) -->
    <g transform="translate(613, 179)" pointer-events="none">
      <circle cx="0" cy="0" r="11.5" fill="#e7e4dc" stroke="#2c2f33" stroke-width="1.2"/>
      <g fill="#2c2f33">
        <path d="M-0.6 -1.4 C-1.4 -5.1 1.4 -8.4 4.8 -7.2 C6.8 -6.4 6.6 -3.5 4.0 -2.0 C2.6 -1.2 0.9 -0.9 -0.6 -1.4 Z"/>
        <path d="M1.4 -0.6 C5.1 -1.4 8.4 1.4 7.2 4.8 C6.4 6.8 3.5 6.6 2.0 4.0 C1.2 2.6 0.9 0.9 1.4 -0.6 Z"/>
        <path d="M0.6 1.4 C1.4 5.1 -1.4 8.4 -4.8 7.2 C-6.8 6.4 -6.6 3.5 -4.0 2.0 C-2.6 1.2 -0.9 0.9 0.6 1.4 Z"/>
        <path d="M-1.4 0.6 C-5.1 1.4 -8.4 -1.4 -7.2 -4.8 C-6.4 -6.8 -3.5 -6.6 -2.0 -4.0 C-1.2 -2.6 -0.9 -0.9 -1.4 0.6 Z"/>
        <circle cx="0" cy="0" r="1.8"/>
      </g>
      <circle cx="0" cy="0" r="0.7" fill="#e7e4dc"/>
    </g>

    <!-- 4. BACK button (zpet) -->
    <g class="hw-btn" data-btn="zpet" filter="url(#btn-shadow)">
      <title>Zpět (Domů)</title>
      <circle cx="642" cy="202" r="26" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <circle cx="642" cy="202" r="22.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
      <text x="642" y="198" text-anchor="middle" font-family="'Segoe UI', Arial, sans-serif" font-size="11.5" font-weight="800" fill="#202225">BACK</text>
      <line x1="655" y1="208" x2="636" y2="208" stroke="#202225" stroke-width="3.6" stroke-linecap="butt"/>
      <polygon points="628,208 638,202.5 638,213.5" fill="#202225"/>
    </g>

    <!-- 5. OK button (enter) -->
    <g class="hw-btn" data-btn="enter" filter="url(#btn-shadow)">
      <title>OK (ENTER)</title>
      <circle cx="642" cy="268" r="26" fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <circle cx="642" cy="268" r="22.5" fill="none" stroke="#7d8084" stroke-width="0.9"/>
      <text x="642" y="275.5" text-anchor="middle" font-family="'Segoe UI', Arial, sans-serif" font-size="21" font-weight="800" fill="#202225">OK</text>
    </g>

    <!-- 6. Down Arrow (sipka_dolu) -->
    <g class="hw-btn" data-btn="sipka_dolu" filter="url(#btn-shadow)">
      <title>Šipka dolů</title>
      <path d="M620 307 L664 307 C670 307 674 312 671 317 L648 356 C645 361 639 361 636 356 L613 317 C610 312 614 307 620 307 Z"
            fill="url(#btn-face)" stroke="#2f3235" stroke-width="2"/>
      <path d="M642 342 L627 317 L657 317 Z" fill="#e13c22" stroke="#9e1e10" stroke-width="1"/>
    </g>

    <!-- Subtle top-to-bottom membrane sheen -->
    <rect x="132" y="102" width="556" height="270" fill="url(#glass-sheen)" pointer-events="none"/>
  </g>
</svg>
</div>
<div id="toast" class="toast"></div>
<a class="diag-peek" style="right:48px" href="./api/card.js" download="kovarson-panda-card.js">CARD</a>
<a class="diag-peek" href="./api/diagnostics" download="kovarson-panda-diagnostics.json">JSON</a>

<script>
(function() {
  const SEG_MAP = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc",
    "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg",
    "-": "g", " ": ""
  };
  const SEG_POLYS = {
    a: "4,0 18,0 15.2,3 6.8,3",
    b: "18.5,0.8 20.8,3 19.6,13.4 17.2,14.6 15.5,12.8 16.5,3.6",
    c: "17.2,15.9 19.1,17.2 17.9,27.8 15.3,29.8 14,27 14.7,17.7",
    d: "4,27.5 13.2,27.5 14.2,30.5 2,30.5",
    e: "2.4,16.2 4.7,17.7 3.6,27.1 1,28.8 0.3,27.3 1.6,17.2",
    f: "3.6,1 6.2,3.6 5.1,12.8 2.5,14.5 1,13.1 2.2,3",
    g: "3.6,13.8 15.5,13.8 16.8,15.25 15.1,16.7 3.3,16.7 2,15.25"
  };

  function buildSevenSeg() {
    const NS = "http://www.w3.org/2000/svg";
    const root = document.getElementById("seg-display");
    for (let i = 0; i < 3; i++) {
      const g = document.createElementNS(NS, "g");
      g.setAttribute("transform", `translate(${i * 29}, 0)`);
      g.id = `digit-${i}`;
      for (const [seg, pts] of Object.entries(SEG_POLYS)) {
        const p = document.createElementNS(NS, "polygon");
        p.setAttribute("points", pts);
        p.setAttribute("class", "seg-off");
        p.dataset.seg = seg;
        g.appendChild(p);
      }
      if (i < 2) {
        const dp = document.createElementNS(NS, "circle");
        dp.setAttribute("cx", "22.4");
        dp.setAttribute("cy", "28.8");
        dp.setAttribute("r", "1.9");
        dp.setAttribute("class", "seg-off");
        dp.id = `dp-${i}`;
        g.appendChild(dp);
      }
      root.appendChild(g);
    }
  }

  function renderSevenSeg(tempVal, online) {
    let chars = ["-", "-", "-"];
    let dpIndex = -1;
    if (online && tempVal !== undefined && tempVal !== null && tempVal !== "") {
      const num = Number(tempVal);
      if (Number.isFinite(num)) {
        const clamped = Math.max(-9.9, Math.min(999, num));
        if (clamped >= 100 || clamped <= -10) {
          chars = String(Math.round(clamped)).padStart(3, " ").slice(-3).split("");
        } else {
          const s = clamped.toFixed(1);
          const parts = s.split(".");
          const intPart = parts[0].padStart(2, " ").slice(-2);
          chars = [intPart[0], intPart[1], parts[1][0]];
          dpIndex = 1;
        }
      }
    }
    for (let i = 0; i < 3; i++) {
      const active = SEG_MAP[chars[i]] || "";
      const g = document.getElementById(`digit-${i}`);
      g.querySelectorAll("polygon").forEach(p => {
        p.setAttribute("class", active.includes(p.dataset.seg) ? "seg-on" : "seg-off");
      });
    }
    for (let i = 0; i < 2; i++) {
      const dp = document.getElementById(`dp-${i}`);
      if (dp) dp.setAttribute("class", i === dpIndex ? "seg-on" : "seg-off");
    }
  }

  const LED_IDS = [
    "podavac",
    "ventilator",
    "cerpadlo",
    "cerpadlo_podlahovky",
    "cerpadlo_tuv",
    "cerpadlo_cirkulace",
    "pokojovy_termostat",
    "alarm"
  ];
  const RED_LEDS = new Set(["pokojovy_termostat", "alarm"]);

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = "toast show";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = "toast"; }, 3000);
  }

  function render(state) {
    const vals = state.values || {};
    const cfg = state.config || {};
    const online = !!state.rs485_online;
    const isAlarm = vals.alarm === "ON" || vals.alarm_dioda === "ON";

    // LCD Display
    const lcd = document.getElementById("lcd-screen");
    let cls = "lcd-wrap";
    if (!online) cls += " offline";
    else if (isAlarm) cls += " alarm";
    else if (state.edit_mode) cls += " edit";
    lcd.className = cls;

    const lines = state.lcd_lines || ["", "", "", ""];
    for (let i = 0; i < 4; i++) {
      document.getElementById(`lcd-${i}`).textContent = lines[i] || "";
    }

    // 7-segment boiler temperature
    renderSevenSeg(vals.teplota_kotle, online);

    // 8 Status LEDs
    for (const key of LED_IDS) {
      const el = document.getElementById(`led-${key}`);
      if (!el) continue;
      const isOn = online && (key === "alarm" ? isAlarm : vals[key] === "ON");
      const isRed = RED_LEDS.has(key);
      el.setAttribute(
        "fill",
        isOn
          ? (isRed ? "url(#led-on-red)" : "url(#led-on-blue)")
          : (isRed ? "url(#led-off-grad)" : "url(#led-off-blue)")
      );
      el.setAttribute("class", isOn ? "led-dome on" : "led-dome");
    }

    // Tactile button cursor hint
    const allowRaw = !!cfg.allow_raw_buttons;
    document.querySelectorAll(".hw-btn").forEach(btn => {
      btn.classList.toggle("locked", !allowRaw);
    });
  }

  async function sendButton(btnName) {
    try {
      const resp = await fetch("./api/command", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Requested-With": "fetch",
        },
        body: JSON.stringify({ action: btnName, value: "PRESS" }),
      });
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({ message: resp.statusText }));
        showToast(data.message || "Tlačítko není povoleno.");
      }
    } catch (e) {
      showToast("Chyba spojení s doplňkem.");
    }
  }

  function parseRgb(color) {
    if (!color || typeof color !== "string") return null;
    const raw = color.trim();
    if (!raw) return null;
    let m = raw.match(/^#([0-9a-f]{3})$/i);
    if (m) {
      const h = m[1];
      return [
        parseInt(h[0] + h[0], 16),
        parseInt(h[1] + h[1], 16),
        parseInt(h[2] + h[2], 16)
      ];
    }
    m = raw.match(/^#([0-9a-f]{6})$/i);
    if (m) {
      const h = m[1];
      return [
        parseInt(h.slice(0, 2), 16),
        parseInt(h.slice(2, 4), 16),
        parseInt(h.slice(4, 6), 16)
      ];
    }
    m = raw.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+%?))?\s*\)$/i)
      || raw.match(/^rgba?\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)(?:\s*\/\s*([\d.]+%?))?\s*\)$/i);
    if (!m) return null;
    if (m[4] !== undefined) {
      const alpha = m[4].endsWith("%") ? parseFloat(m[4]) / 100 : parseFloat(m[4]);
      if (!Number.isFinite(alpha) || alpha <= 0.05) return null;
    }
    const clamp = (v) => Math.max(0, Math.min(255, Math.round(parseFloat(v))));
    const rgb = [clamp(m[1]), clamp(m[2]), clamp(m[3])];
    return rgb.every(Number.isFinite) ? rgb : null;
  }

  function isColorDark(rgb) {
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) < 128;
  }

  function findHaContext() {
    let fallback = null;
    try {
      let win = window;
      for (let i = 0; i < 4; i++) {
        if (!win.parent || win.parent === win) break;
        const parentWin = win.parent;
        const parentDoc = parentWin.document;
        if (!parentDoc) break;
        const haEl = parentDoc.querySelector("home-assistant");
        if (haEl) return { win: parentWin, doc: parentDoc, haEl };
        if (!fallback) fallback = { win: parentWin, doc: parentDoc, haEl: null };
        win = parentWin;
      }
    } catch (_) {}
    return fallback;
  }

  function detectHaTheme(ctx) {
    if (!ctx) return null;
    try {
      const themes = ctx.haEl && ctx.haEl.hass && ctx.haEl.hass.themes;
      const darkMode = themes && typeof themes.darkMode === "boolean" ? themes.darkMode : null;
      const rootStyle = ctx.win.getComputedStyle(ctx.doc.documentElement);
      const candidates = [
        rootStyle.getPropertyValue("--primary-background-color"),
        ctx.haEl ? ctx.win.getComputedStyle(ctx.haEl).getPropertyValue("--primary-background-color") : "",
        rootStyle.backgroundColor,
        ctx.doc.body ? ctx.win.getComputedStyle(ctx.doc.body).backgroundColor : ""
      ];
      let bgRgb = null;
      for (const candidate of candidates) {
        const parsed = parseRgb(candidate);
        if (parsed) {
          bgRgb = parsed;
          break;
        }
      }
      const isDark = darkMode !== null ? darkMode : (bgRgb ? isColorDark(bgRgb) : null);
      if (isDark === null) return null;
      return {
        isDark,
        bgCss: bgRgb ? `rgb(${bgRgb[0]}, ${bgRgb[1]}, ${bgRgb[2]})` : null,
        bgDark: bgRgb ? isColorDark(bgRgb) : null
      };
    } catch (_) {
      return null;
    }
  }

  let haCtx = null;
  let lastThemeKey = "";

  function syncHaTheme() {
    if (!haCtx || !haCtx.haEl) {
      haCtx = findHaContext();
    }
    const info = detectHaTheme(haCtx);
    const root = document.documentElement;
    if (!info) {
      if (lastThemeKey === "auto") return;
      lastThemeKey = "auto";
      root.classList.remove("theme-light", "theme-dark");
      root.style.removeProperty("--ha-bg");
      return;
    }
    const lightBg = !info.isDark && info.bgCss && info.bgDark === false ? info.bgCss : "";
    const key = `${info.isDark ? "dark" : "light"}|${lightBg}`;
    if (key === lastThemeKey) return;
    lastThemeKey = key;
    root.classList.toggle("theme-light", !info.isDark);
    root.classList.toggle("theme-dark", info.isDark);
    if (lightBg) {
      root.style.setProperty("--ha-bg", lightBg);
    } else {
      root.style.removeProperty("--ha-bg");
    }
  }

  function setupThemeSync() {
    syncHaTheme();
    if (window.matchMedia) {
      const mq = window.matchMedia("(prefers-color-scheme: light)");
      const onMqChange = () => syncHaTheme();
      if (mq.addEventListener) mq.addEventListener("change", onMqChange);
      else if (mq.addListener) mq.addListener(onMqChange);
    }
    let observer = null;
    if (haCtx && window.MutationObserver) {
      try {
        observer = new MutationObserver(() => syncHaTheme());
        observer.observe(haCtx.doc.documentElement, { attributes: true, attributeFilter: ["style", "class"] });
        if (haCtx.haEl) {
          observer.observe(haCtx.haEl, { attributes: true, attributeFilter: ["style", "class"] });
        }
      } catch (_) {
        observer = null;
      }
    }
    document.addEventListener("visibilitychange", () => syncHaTheme());
    window.addEventListener("focus", () => syncHaTheme());
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "hidden") syncHaTheme();
    }, 1500);
    window.addEventListener("pagehide", () => {
      if (observer) {
        observer.disconnect();
        observer = null;
      }
      window.clearInterval(timer);
    });
  }

  setupThemeSync();
  buildSevenSeg();
  document.querySelectorAll(".hw-btn").forEach(btn => {
    btn.addEventListener("click", () => sendButton(btn.dataset.btn));
  });

  fetch("./api/state").then(r => r.json()).then(render).catch(() => {});
  if (window.EventSource) {
    const es = new EventSource("./api/events");
    es.onmessage = (ev) => {
      try { render(JSON.parse(ev.data)); } catch (_) {}
    };
  }
})();
</script>
</body>
</html>
"""


def _build_index_csp(html: str) -> str:
    m = re.search(r"<script>(.*?)</script>", html, re.DOTALL)
    if not m:
        raise RuntimeError("Missing inline script in _INDEX_HTML")
    digest = base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode("ascii")
    return (
        f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'self'"
    )


_INDEX_CSP = _build_index_csp(_INDEX_HTML)
_API_CSP = "default-src 'none'; frame-ancestors 'none'"


class WebUIServer:
    """HTTP + SSE server serving the Home Assistant Ingress panel."""

    def __init__(
            self,
            state: WebUIState,
            dispatch_command: Callable[[str, object], tuple[int, str]],
            bind_host: str = "0.0.0.0",
            port: int = DEFAULT_INGRESS_PORT,
            allowed_ips: set[str] | frozenset[str] | None = None,
            max_connections: int = MAX_CONCURRENT_CONNECTIONS,
            max_sse_clients: int = MAX_SSE_CLIENTS,
            request_timeout: float = HTTP_REQUEST_TIMEOUT,
    ) -> None:
        self.state = state
        self.dispatch_command = dispatch_command
        self.bind_host = bind_host
        self.port = int(port)
        self.allowed_ips = frozenset(
            _normalize_client_ip(ip) for ip in allowed_ips) if allowed_ips is not None else None
        self.max_connections = max(1, int(max_connections))
        self.max_sse_clients = max(1, int(max_sse_clients))
        self.request_timeout = float(request_timeout)
        self._sse_sem = threading.BoundedSemaphore(self.max_sse_clients)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def server_port(self) -> int:
        if self._httpd is None:
            return self.port
        return int(self._httpd.server_address[1])

    def _build_handler(self):
        state = self.state
        dispatch = self.dispatch_command
        allowed_ips = self.allowed_ips
        enforce_loopback_host = allowed_ips is None and _normalize_client_ip(self.bind_host).lower() in _LOOPBACK_HOSTS
        sse_sem = self._sse_sem
        req_timeout = self.request_timeout

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = req_timeout

            def log_message(self, format, *args):  # noqa: A002
                return

            def _check_access(self) -> bool:
                if allowed_ips is not None:
                    client_ip = _normalize_client_ip(self.client_address[0] if self.client_address else "")
                    if client_ip not in allowed_ips:
                        self._send_json(403, {"ok": False, "message": "Forbidden"})
                        return False
                elif enforce_loopback_host:
                    if not _is_loopback_host_header(self.headers.get("Host") or ""):
                        self._send_json(403, {"ok": False, "message": "Forbidden host"})
                        return False
                return True

            def _check_post_security(self) -> bool:
                content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    self._send_json(415, {"ok": False, "message": "Content-Type must be application/json"})
                    return False

                sec_fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
                if sec_fetch_site and sec_fetch_site not in ("same-origin", "none"):
                    self._send_json(403, {"ok": False, "message": "Cross-site request forbidden"})
                    return False

                origin = (self.headers.get("Origin") or "").strip()
                if origin:
                    parsed_origin = urlparse(origin)
                    host_hdr = (self.headers.get("Host") or "").strip().lower()
                    if (
                            parsed_origin.scheme.lower() not in ("http", "https")
                            or not parsed_origin.netloc
                            or not host_hdr
                            or parsed_origin.netloc.lower() != host_hdr
                    ):
                        self._send_json(403, {"ok": False, "message": "Origin mismatch"})
                        return False

                if self.headers.get("Transfer-Encoding"):
                    self._send_json(411, {"ok": False, "message": "Transfer-Encoding not supported"})
                    return False
                return True

            def _normalized_path(self) -> str:
                raw = self.path.split("?", 1)[0]
                if raw != "/" and raw.endswith("/"):
                    return raw.rstrip("/")
                return raw or "/"

            def _send_common_headers(self, no_store: bool = False, csp: str | None = None) -> None:
                self.close_connection = True
                self.send_header("Connection", "close")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Frame-Options", "SAMEORIGIN")
                if csp:
                    self.send_header("Content-Security-Policy", csp)
                if no_store:
                    self.send_header("Cache-Control", "no-store")

            def _send_json(self, code: int, payload: dict, extra_headers: dict[str, str] | None = None) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._send_common_headers(no_store=True, csp=_API_CSP)
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                if not self._check_access():
                    return
                path = self._normalized_path()
                if path == "/":
                    body = _INDEX_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self._send_common_headers(no_store=True, csp=_INDEX_CSP)
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/api/state":
                    self._send_json(200, state.get_snapshot())
                elif path == "/api/diagnostics":
                    self._send_json(
                        200,
                        state.get_diagnostics_export(),
                        extra_headers={
                            "Content-Disposition": 'attachment; filename="kovarson-panda-diagnostics.json"'
                        },
                    )
                elif path == "/api/card.js":
                    card_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kovarson-panda-card.js")
                    try:
                        with open(card_path, "rb") as f:
                            body = f.read()
                    except OSError:
                        self._send_json(404, {"ok": False, "message": "Card file not found"})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header(
                        "Content-Disposition",
                        'attachment; filename="kovarson-panda-card.js"',
                    )
                    self._send_common_headers(no_store=False, csp=_API_CSP)
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/api/events":
                    self._handle_sse()
                else:
                    self._send_json(404, {"ok": False, "message": "Not found"})

            def _handle_sse(self) -> None:
                if not sse_sem.acquire(blocking=False):
                    self._send_json(503, {"ok": False, "message": "Too many event stream clients"})
                    return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("X-Accel-Buffering", "no")
                    self._send_common_headers(no_store=True, csp=_API_CSP)
                    self.end_headers()
                    snap = state.get_snapshot()
                    last_seq = snap["seq"]
                    self.wfile.write(f"data: {json.dumps(snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    while not state.shutting_down:
                        new_seq, next_snap = state.wait_for_update(last_seq, timeout=15.0)
                        if state.shutting_down:
                            break
                        if next_snap is None:
                            self.wfile.write(b": keepalive\n\n")
                        else:
                            last_seq = new_seq
                            self.wfile.write(f"data: {json.dumps(next_snap, ensure_ascii=False)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout, OSError):
                    return
                finally:
                    sse_sem.release()

            def do_POST(self) -> None:  # noqa: N802
                self.close_connection = True
                if not self._check_access():
                    return
                path = self._normalized_path()
                if path != "/api/command":
                    self._send_json(404, {"ok": False, "message": "Not found"})
                    return
                if not self._check_post_security():
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    self._send_json(400, {"ok": False, "message": "Invalid Content-Length"})
                    return
                if length < 0:
                    self._send_json(400, {"ok": False, "message": "Invalid Content-Length"})
                    return
                if length > MAX_BODY_BYTES:
                    self._send_json(413, {"ok": False, "message": "Request body too large"})
                    return
                try:
                    raw = self.rfile.read(length)
                except (TimeoutError, socket.timeout, OSError):
                    self.close_connection = True
                    return
                if len(raw) != length:
                    self._send_json(400, {"ok": False, "message": "Incomplete request body"})
                    return
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    self._send_json(400, {"ok": False, "message": "Invalid JSON"})
                    return
                if not isinstance(data, dict) or not isinstance(data.get("action"), str):
                    self._send_json(400, {"ok": False, "message": "Missing string 'action'"})
                    return
                action = data["action"].strip()
                value = data.get("value", "")
                status_code, message = dispatch(action, value)
                self._send_json(status_code, {"ok": status_code < 400, "message": message})

        return Handler

    def start(self) -> None:
        if self._httpd is not None:
            return

        max_conns = self.max_connections
        busy_body = b'{"ok": false, "message": "Too many connections"}'
        busy_resp = (
                b"HTTP/1.1 503 Service Unavailable\r\n"
                b"Content-Type: application/json; charset=utf-8\r\n"
                + f"Content-Length: {len(busy_body)}\r\n".encode("ascii")
                + b"Connection: close\r\n\r\n"
                + busy_body
        )

        class _ReusableHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

            def __init__(self, server_address, RequestHandlerClass):
                self._conn_sem = threading.BoundedSemaphore(max_conns)
                super().__init__(server_address, RequestHandlerClass)

            def process_request(self, request, client_address):
                if not self._conn_sem.acquire(blocking=False):
                    try:
                        request.settimeout(1.0)
                        request.sendall(busy_resp)
                    except OSError:
                        pass
                    finally:
                        self.shutdown_request(request)
                    return
                try:
                    super().process_request(request, client_address)
                except BaseException:
                    self._conn_sem.release()
                    raise

            def process_request_thread(self, request, client_address):
                try:
                    super().process_request_thread(request, client_address)
                finally:
                    self._conn_sem.release()

        self._httpd = _ReusableHTTPServer((self.bind_host, self.port), self._build_handler())
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.5},
            daemon=True,
            name="kovarson-web-ui",
        )
        self._thread.start()

    def stop(self) -> None:
        self.state.notify_shutdown()
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
            except OSError:
                pass
            try:
                self._httpd.server_close()
            except OSError:
                pass
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
