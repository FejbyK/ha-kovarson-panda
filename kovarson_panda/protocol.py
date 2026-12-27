"""RS485 frame protocol helpers for Kovarson Panda (CRC-8, packet builders, StableFilter)."""

from collections import deque
from urllib.parse import urlparse

BUTTON_SPECS: dict[str, tuple[str, int]] = {
    "sipka_nahoru": ("mdi:arrow-up-bold", 0x04),
    "sipka_dolu":   ("mdi:arrow-down-bold", 0x06),
    "zpet":         ("mdi:home", 0x02),
    "enter":        ("mdi:keyboard-return", 0x05),
    "zmena_rezimu": ("mdi:tune", 0x01),
    "zap_vyp":      ("mdi:power", 0x03),
}


def crc8_panda(data: bytes) -> int:
    """Reflected CRC-8 used by Kovarson Panda (poly=0xD5, reflected=0xAB, init=0x00)."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xAB) if (crc & 1) else (crc >> 1)
    return crc & 0xFF


def build_panel_packet(panel_address: int, button_code: int) -> bytes:
    """Build a 7-byte virtual panel command packet for address 1..3."""
    if not (1 <= panel_address <= 3):
        raise ValueError(f"Neplatná adresa virtuálního panelu ({panel_address}): očekáván rozsah 1..3.")
    if not (0 <= button_code <= 0xFF):
        raise ValueError(f"Neplatný kód tlačítka ({button_code}): očekáván rozsah 0..255.")
    hdr = bytes([0x55, panel_address, button_code, 0x30, 0x54])
    return hdr + bytes([crc8_panda(hdr), 0x00])


def build_button_packets(panel_address: int = 2) -> tuple[bytes, dict[str, tuple[str, bytes]]]:
    """Return (idle_packet, buttons_map) for the given virtual display address (1..3)."""
    btn_idle = build_panel_packet(panel_address, 0x00)
    buttons = {
        key: (icon, build_panel_packet(panel_address, code))
        for key, (icon, code) in BUTTON_SPECS.items()
    }
    return btn_idle, buttons


def verify_incoming_frame_crc(frame: bytes) -> tuple[bool, int, int]:
    """Check CRC-8 byte (index 17) of a 19-byte incoming RS485 frame.

    Checks both frame[:17] (including 0xAA sync byte) and frame[1:17] (without sync byte).
    Returns (crc_ok, calc_full, calc_no_sync).
    """
    if len(frame) != 19:
        return False, 0, 0
    calc_full = crc8_panda(frame[:17])
    calc_no_sync = crc8_panda(frame[1:17])
    rx = frame[17]
    return (rx == calc_full or rx == calc_no_sync), calc_full, calc_no_sync


def classify_incoming_frame(frame: bytes, strict_crc: bool = False) -> tuple[bool, bool, bool, int, int]:
    """Classify a 19-byte incoming RS485 frame, accepting CRC-verified alternate frame[3] modes.

    Normal frames use frame[3] == 0x90 + line_id. When the boiler switches backlight/edit mode
    (e.g. time/parameter edit, manual mode, alarm), frame[3] may differ while CRC-8 over
    frame[:17] remains valid.

    Returns (accepted, is_alt_mode, crc_ok, calc_full, calc_no_sync).
    """
    if len(frame) != 19 or frame[0] != 0xAA or frame[18] != 0x00:
        return False, False, False, 0, 0
    line_id = frame[1]
    if not (0 <= line_id <= 5):
        return False, False, False, 0, 0
    crc_ok, calc_full, calc_no_sync = verify_incoming_frame_crc(frame)
    if frame[3] == (0x90 + line_id):
        accepted = (not strict_crc) or crc_ok
        return accepted, False, crc_ok, calc_full, calc_no_sync
    if frame[17] == calc_full:
        return True, True, True, calc_full, calc_no_sync
    return False, False, False, calc_full, calc_no_sync


def decode_lcd_payload(payload: bytes) -> str:
    """Decode a 12-byte LCD line payload from an RS485 frame to printable text."""
    return "".join("°" if x == 3 else (chr(x) if 32 <= x <= 126 else " ") for x in payload).strip()


class StableFilter:
    """Vyžaduje shodné čtení v N po sobě jdoucích rámcích proti rušení na sběrnici RS485."""

    def __init__(self, required_matches: int = 2):
        self.required_matches = required_matches
        self._last_candidate: dict = {}
        self._match_count: dict = {}

    def confirm(self, key: str, value) -> bool:
        if self._last_candidate.get(key) == value:
            self._match_count[key] = self._match_count.get(key, 0) + 1
        else:
            self._last_candidate[key] = value
            self._match_count[key] = 1
        return self._match_count[key] >= self.required_matches

    def reset(self) -> None:
        self._last_candidate.clear()
        self._match_count.clear()


def validate_serial_url(url: str) -> str:
    """Validate and normalize an optional TCP/RFC2217 serial URL (socket:// or rfc2217://)."""
    cleaned = str(url or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 256 or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError(f"Neplatná hodnota serial_url '{cleaned}': nesmí obsahovat mezery ani řídicí znaky.")

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ("socket", "rfc2217"):
        raise ValueError(
            f"Neplatné schéma serial_url '{cleaned}': povoleno je pouze socket://host:port nebo rfc2217://host:port."
        )
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("serial_url nesmí obsahovat přihlašovací údaje.")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError(f"Neplatná hodnota serial_url '{cleaned}': chybí hostname nebo IP adresa.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Neplatný port v serial_url '{cleaned}'.") from exc
    if port is None or not (1 <= port <= 65535):
        raise ValueError(f"Neplatný port v serial_url '{cleaned}': očekáván rozsah 1..65535.")
    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ValueError(f"Neplatná hodnota serial_url '{cleaned}': cesta, parametry ani fragment nejsou povoleny.")

    host_str = f"[{hostname}]" if ":" in hostname else hostname
    return f"{scheme}://{host_str}:{port}"


class Rs485Diagnostics:
    """Tracks rolling CRC-8 frame quality and reconnect statistics for RS485."""

    def __init__(self, window_size: int = 200) -> None:
        self._window: deque[bool] = deque(maxlen=max(1, int(window_size)))
        self.frames_total = 0
        self.frames_crc_ok = 0
        self.frames_crc_err = 0
        self.serial_reconnects = 0
        self.tx_packets_sent = 0
        self.tx_stale_skips = 0

    def record_frame(self, crc_ok: bool) -> None:
        ok = bool(crc_ok)
        self.frames_total += 1
        if ok:
            self.frames_crc_ok += 1
        else:
            self.frames_crc_err += 1
        self._window.append(ok)

    def record_reconnect(self) -> None:
        self.serial_reconnects += 1

    def record_tx(self) -> None:
        self.tx_packets_sent += 1

    def record_tx_stale_skip(self) -> None:
        self.tx_stale_skips += 1

    def quality_pct(self) -> float:
        if not self._window:
            return 0.0
        return round(100.0 * sum(1 for ok in self._window if ok) / len(self._window), 1)

    def to_attributes(self, strict_crc: bool, connection: str) -> dict:
        return {
            "quality_pct": self.quality_pct(),
            "window_size": len(self._window),
            "frames_total": self.frames_total,
            "frames_crc_ok": self.frames_crc_ok,
            "frames_crc_err": self.frames_crc_err,
            "serial_reconnects": self.serial_reconnects,
            "tx_packets_sent": self.tx_packets_sent,
            "tx_stale_skips": self.tx_stale_skips,
            "strict_crc": bool(strict_crc),
            "connection": str(connection),
        }
