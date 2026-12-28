import json
import math
import os
import queue
import re
import signal
import ssl
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

try:
    import pwd
except ImportError:  # pragma: no cover - non-POSIX environments
    pwd = None

import paho.mqtt.client as mqtt
import serial

from alarms import (
    STATUS_BIT_ALARM,
    STATUS_BIT_CH_PUMP,
    STATUS_BIT_CIRC_PUMP,
    STATUS_BIT_DHW_PUMP,
    STATUS_BIT_FAN,
    STATUS_BIT_FEEDER,
    STATUS_BIT_FLOOR_PUMP,
    STATUS_BIT_THERMOSTAT,
    detect_alarm,
    format_status_byte_diff,
)
from boiler_logic import (
    DAY_KEYS_ORDER,
    SERVICE_WRITABLE_PARAMETERS,
    WRITABLE_PARAMETERS,
    compute_clock_drift_minutes,
    detect_dhw_priority,
    extract_numeric_param_value,
    format_lcd_preview,
    get_writable_param_spec,
    is_boiler_heating_state,
    is_boiler_off_state,
    is_manual_control_page,
    is_temp_off_select_param,
    parse_manual_fan_speed,
    parse_menu_values,
    resolve_climate_target_write,
    resolve_preset_mode_code,
)
from i18n import (
    TRANSLATIONS,
    _fetch_ha_core_config,
    resolve_language,
    resolve_timezone,
    supervisor_urlopen,
)
from protocol import (
    Rs485Diagnostics,
    StableFilter,
    build_button_packets,
    classify_incoming_frame,
    decode_lcd_payload,
    validate_serial_url,
    verify_incoming_frame_crc,
)
from state_machine import (
    ManualControlController,
    ParameterWriteController,
    PresetModeController,
    ServiceMenuReadController,
    TimeSyncController,
)
from card_installer import (
    prepare_card_file,
    register_prepared_card_resource,
)
from web_ui import DEFAULT_INGRESS_PORT, HA_INGRESS_ALLOWED_IPS, WebUIServer, WebUIState

# === KONSTANTY ===
ADDON_VERSION = "1.14.0"
OPTIONS_PATH = "/data/options.json"
SUPERVISOR_MQTT_SERVICE_URL = "http://supervisor/services/mqtt"
MAX_API_RESPONSE_BYTES = 65536
DISCOVERY_PREFIX = "homeassistant"
HA_STATUS_TOPIC = f"{DISCOVERY_PREFIX}/status"

CMD_QUEUE_MAXSIZE = 16
PRIORITY_QUEUE_MAXSIZE = 8
MAX_CMD_PAYLOAD_BYTES = 64
POWER_COOLDOWN_SECONDS = 5.0
PRESS_COUNT = 1
RELEASE_COUNT = 2
SINGLE_RELEASE_COOLDOWN_SECONDS = 0.25
MAX_TX_STALE_SKIPS = 3
MACRO_DEBOUNCE_SECONDS = 2.0
HA_BIRTH_DEBOUNCE_SECONDS = 5.0
USER_ACTIVITY_QUIET_SECONDS = 60.0
RS485_OFFLINE_TIMEOUT = 60.0
AUTO_TIME_SYNC_CONFIRM_SECONDS = 65.0
AUTO_TIME_SYNC_SUCCESS_COOLDOWN = 6 * 3600.0
AUTO_TIME_SYNC_RETRY_COOLDOWN = 3600.0
MANUAL_FEEDER_MAX_SECONDS = 300.0
MANUAL_MODE_IDLE_TIMEOUT_SECONDS = 900.0
MANUAL_MQTT_DISCONNECT_GRACE_SECONDS = 30.0

BASE_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*$")
LOCAL_MQTT_HOSTS = frozenset({"core-mosquitto", "localhost", "127.0.0.1", "::1"})
ALLOWED_CA_CERT_DIRS = ("/ssl", "/etc/ssl", "/usr/share/ca-certificates")
_FORBIDDEN_SERIAL_DEVICES = frozenset({
    "/dev/null",
    "/dev/zero",
    "/dev/random",
    "/dev/urandom",
    "/dev/full",
    "/dev/kmsg",
    "/dev/mem",
    "/dev/kmem",
    "/dev/port",
})
_PRIVATE_KEY_NAME_RE = re.compile(r"(?:^privkey|privkey\.pem$|\.key$|[-_]key\.pem$|^key\.pem$)", re.IGNORECASE)
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")

# Fyzikální meze hodnot pro ochranu proti zarušeným RS485 rámcům
TEMP_MIN, TEMP_MAX = -20.0, 150.0
TARGET_TEMP_MIN, TARGET_TEMP_MAX = 0, 120
FAN_PCT_MIN, FAN_PCT_MAX = 0, 100
CORRECTION_MIN, CORRECTION_MAX = -30, 30
DURATION_MIN, DURATION_MAX = 0, 36000
MULTIPLIER_MIN, MULTIPLIER_MAX = 0, 100

# Výchozí pakety pro 3. virtuální displej (adresa 02) – zachováno pro kompatibilitu
BTN_IDLE, BUTTONS = build_button_packets(2)

DEVICE_INFO = {
    "identifiers": ["kovarson_panda_01"],
    "name": "Kovarson Panda",
    "manufacturer": "Kovarson",
    "model": "Panda RS485",
}

# Formát: key: (device_class, unit, state_class, entity_category)
SENSORS = {
    "teplota_kotle": ("temperature", "°C", "measurement", None),
    "zadana_teplota": ("temperature", "°C", "measurement", None),
    "stav_kotle": (None, None, None, None),
    "rezim": (None, None, None, None),
    "teplota_tuv": ("temperature", "°C", "measurement", None),
    "teplota_podavace": ("temperature", "°C", "measurement", None),
    "teplota_cirkulace": ("temperature", "°C", "measurement", None),
    "teplota_podlahovky": ("temperature", "°C", "measurement", None),
    # Parametry kotle z uživatelského menu (načítají se tlačítkem "Načíst parametry kotle")
    "teplota_vypnuti_regulatoru": ("temperature", "°C", "measurement", None),
    "otacky_ventilatoru": (None, "%", "measurement", None),
    "otacky_ventilatoru_dozor": (None, "%", "measurement", None),
    "doba_prestavky_ventilatoru": ("duration", "min", "measurement", None),
    "doba_profouknuti_ventilatoru": ("duration", "s", "measurement", None),
    "nasobek_podavani": (None, None, "measurement", None),
    "doba_mezi_podavanim": ("duration", "s", "measurement", None),
    "doba_podavani": ("duration", "s", "measurement", None),
    "teplota_vypnuti_cerpadla_tuv": (None, None, None, None),
    "teplota_zapnuti_cerpadla_ut": ("temperature", "°C", "measurement", None),
    "ekonomicka_korekce": (None, "°C", "measurement", None),
    "nocni_korekce": (None, "°C", "measurement", None),
    "pozadovana_teplota_kotle_ut": ("temperature", "°C", "measurement", None),
    # Diagnostika (v HA se zobrazí v sekci Diagnostika)
    "rezim_kod": (None, None, None, "diagnostic"),
    "cas_kotle": (None, None, None, "diagnostic"),
    "den_v_tydnu": (None, None, None, "diagnostic"),
    "verze_fw": (None, None, None, "diagnostic"),
    "status_bajt": (None, None, None, "diagnostic"),
    "alarm_typ": (None, None, None, None),
    "porucha_cidla_detail": (None, None, None, "diagnostic"),
    "lcd_displej": (None, None, None, None),
    "odchylka_casu_kotle": ("duration", "min", "measurement", "diagnostic"),
    "stav_operace": (None, None, None, "diagnostic"),
    "rs485_kvalita": (None, "%", "measurement", "diagnostic"),
    # Parametry ze servisního menu (načítají se ručním tlačítkem "Načíst servisní parametry")
    "servis_jazyk": (None, None, None, "diagnostic"),
    "teplota_zapnuti_cerpadla_tuv": ("temperature", "°C", "measurement", "diagnostic"),
    "teplota_zapnuti_cerpadla_podlahovky": ("temperature", "°C", "measurement", "diagnostic"),
    "teplota_zapnuti_cerpadla_cirkulace": ("temperature", "°C", "measurement", "diagnostic"),
    "teplota_vypnuti_cerpadla_podlahovky": ("temperature", "°C", "measurement", "diagnostic"),
    "teplota_vypnuti_cerpadla_cirkulace": ("temperature", "°C", "measurement", "diagnostic"),
    "doba_uhasinani": ("duration", "h", "measurement", "diagnostic"),
    "doba_topeni": ("duration", "h", "measurement", "diagnostic"),
    "doba_presypavani_paliva": ("duration", "min", "measurement", "diagnostic"),
    "teplota_podavace_alarm": ("temperature", "°C", "measurement", "diagnostic"),
    "cas_vypnuti_cerpadla": ("duration", "min", "measurement", "diagnostic"),
    "cas_nedostatku_paliva": ("duration", "min", "measurement", "diagnostic"),
    "maximalni_vykon_ventilatoru": (None, None, "measurement", "diagnostic"),
    "minimalni_vykon_ventilatoru": (None, None, "measurement", "diagnostic"),
    "hystereze": (None, "°C", "measurement", "diagnostic"),
    "maximalni_teplota": ("temperature", "°C", "measurement", "diagnostic"),
    "minimalni_teplota": ("temperature", "°C", "measurement", "diagnostic"),
}

# Formát: key: (device_class, entity_category, icon)
BINARY_SENSORS = {
    "kotel_zapnuty": ("power", None, None),
    "cerpadlo": ("running", None, None),
    "ventilator": ("running", None, None),
    "podavac": ("running", None, None),
    "cerpadlo_tuv": ("running", None, "mdi:water-pump"),
    "cerpadlo_podlahovky": ("running", None, "mdi:heating-coil"),
    "cerpadlo_cirkulace": ("running", None, "mdi:pump"),
    "pokojovy_termostat": (None, None, "mdi:thermostat"),
    "alarm": ("problem", None, "mdi:alert"),
    "alarm_dioda": ("problem", "diagnostic", "mdi:alarm-light"),
    "porucha_cidla": ("problem", "diagnostic", "mdi:thermometer-alert"),
    "priorita_tuv": (None, None, "mdi:water-boiler"),
    "priorita_tuv_nastaveni": (None, "diagnostic", "mdi:water-boiler-auto"),
}

# Staré / nepoužívané entity, které se při startu automaticky smažou z HA
OBSOLETE_DISCOVERY_TOPICS = [
    f"{DISCOVERY_PREFIX}/sensor/kovarson_panda/teplota_radiatory/config",
    f"{DISCOVERY_PREFIX}/button/kovarson_panda/skenovat_stranky/config",
]


def _in_range(value: float | int, low: float | int, high: float | int) -> bool:
    return low <= value <= high


def sanitize_for_log(value, max_len: int = 120) -> str:
    """Odstraní ANSI sekvence a řídicí znaky (vč. CR/LF) proti Log Injection (CWE-117)."""
    text = str("" if value is None else value)
    text = _ANSI_ESCAPE_RE.sub("", text)
    text = _CTRL_CHARS_RE.sub(" ", text).strip()
    if len(text) > max_len:
        return text[:max_len] + "..."
    return text


def is_priority_stop_item(item) -> bool:
    """Vrací True pro bezpečnostní vypínací příkazy, které nesmí čekat za běžnou frontou."""
    if not isinstance(item, tuple) or len(item) != 2:
        return False
    action, arg = item
    if action == "climate_mode" and arg == "off":
        return True
    if action == "manual_mode" and arg is False:
        return True
    if action == "manual_toggle" and isinstance(arg, tuple) and len(arg) == 2:
        dev, want_on = arg
        if dev in ("feeder", "fan") and want_on is False:
            return True
    return False


def safe_exit_manual_mode_on_shutdown(
        ser,
        enter_packet: bytes,
        idle_packet: bytes,
        tx_line_id: int,
        timeout: float = 1.5,
) -> bool:
    """Při ukončení doplňku v ručním režimu odešle v TX okně OK (ENTER) + idle (nikdy BACK)."""
    if ser is None or not getattr(ser, "is_open", False):
        return False
    deadline = time.monotonic() + max(0.2, float(timeout))
    rx_buf = bytearray()
    enter_sent = False
    idle_sent = 0
    try:
        while time.monotonic() < deadline and idle_sent < RELEASE_COUNT:
            chunk = ser.read(1)
            if not chunk:
                continue
            rx_buf.extend(chunk)
            if len(rx_buf) >= 19 and rx_buf[-19] == 0xAA and rx_buf[-1] == 0x00:
                frame = bytes(rx_buf[-19:])
                rx_buf.clear()
                line_id = frame[1]
                if line_id == tx_line_id:
                    accepted, _, _, _, _ = classify_incoming_frame(frame, strict_crc=False)
                    if accepted:
                        if not enter_sent:
                            ser.write(enter_packet)
                            ser.flush()
                            enter_sent = True
                        else:
                            ser.write(idle_packet)
                            ser.flush()
                            idle_sent += 1
            elif len(rx_buf) > 64:
                del rx_buf[:-19]
        if enter_sent and idle_sent == 0:
            ser.write(idle_packet)
            ser.flush()
    except (serial.SerialException, OSError):
        return enter_sent
    return enter_sent


def validate_base_topic(topic: str) -> str:
    cleaned = str(topic or "").strip().strip("/")
    if not cleaned or len(cleaned) > 128 or not BASE_TOPIC_RE.fullmatch(cleaned):
        raise ValueError(
            f"Neplatný base_topic '{topic}': povoleny jsou pouze znaky A-Z, a-z, 0-9, '_', '-' a '/' (bez wildcardů +/#)."
        )
    return cleaned


def validate_serial_port(port: str) -> str:
    cleaned = str(port or "").strip()
    if not cleaned or "\x00" in cleaned:
        raise ValueError("Neplatná hodnota serial_port.")
    real_port = os.path.realpath(cleaned)
    if not real_port.startswith("/dev/") or real_port == "/dev/":
        raise ValueError(f"Neplatná cesta serial_port '{cleaned}': zařízení musí být pod /dev/.")
    if real_port in _FORBIDDEN_SERIAL_DEVICES:
        raise ValueError(f"Zakázané zařízení serial_port '{cleaned}'.")
    if os.path.exists(real_port):
        st = os.stat(real_port)
        if not stat.S_ISCHR(st.st_mode):
            raise ValueError(f"Cesta serial_port '{cleaned}' není znakové sériové zařízení.")
    return cleaned


def validate_ca_cert_path(path: str, allowed_dirs: tuple[str, ...] = ALLOWED_CA_CERT_DIRS) -> str:
    cleaned = str(path or "").strip()
    if not cleaned:
        return ""
    if "\x00" in cleaned or not os.path.isabs(cleaned) or ".." in re.split(r"[/\\]", cleaned):
        raise ValueError(f"Neplatná cesta mqtt_ca_cert '{cleaned}': musí jít o absolutní cestu bez '..'.")
    real_path = os.path.realpath(cleaned)
    if allowed_dirs:
        in_allowed = False
        for d in allowed_dirs:
            d_real = os.path.realpath(d)
            if real_path.startswith(d_real + os.sep):
                in_allowed = True
                break
        if not in_allowed:
            allowed_str = ", ".join(allowed_dirs)
            raise ValueError(
                f"Cesta mqtt_ca_cert '{cleaned}' musí ležet v povolené složce ({allowed_str})."
            )
    if _PRIVATE_KEY_NAME_RE.search(os.path.basename(real_path)):
        raise ValueError(f"Soubor '{cleaned}' vypadá jako privátní klíč, nikoliv veřejný CA certifikát.")
    if not os.path.isfile(real_path):
        raise ValueError(f"Soubor CA certifikátu neexistuje: '{cleaned}'.")
    return real_path


def validate_tuv_sensor_name(name: str) -> str:
    cleaned = str(name or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 64 or any(ord(ch) < 32 for ch in cleaned):
        raise ValueError("Neplatný název tuv_sensor_name (max 64 znaků bez řídicích znaků).")
    return cleaned


def configure_serial_low_latency(
        serial_port: str,
        ser=None,
        sysfs_paths: tuple[str, ...] | None = None,
) -> str | None:
    """Nastaví nízkou latenci USB-serial převodníku (FTDI latency_timer 16 ms -> 1 ms)."""
    real_port = os.path.realpath(serial_port)
    dev_name = os.path.basename(real_port)
    candidates = (
        sysfs_paths
        if sysfs_paths is not None
        else (
            f"/sys/bus/usb-serial/devices/{dev_name}/latency_timer",
            f"/sys/class/tty/{dev_name}/device/latency_timer",
        )
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cur = f.read().strip()
                if cur == "1":
                    return f"sysfs:{dev_name}=1ms"
                with open(path, "w", encoding="utf-8") as f:
                    f.write("1\n")
                return f"sysfs:{dev_name} ({cur}ms->1ms)"
            except OSError:
                continue

    if ser is not None:
        try:
            ser.set_low_latency_mode(True)
            return f"ioctl:{dev_name}=low_latency"
        except (AttributeError, OSError, ValueError, NotImplementedError, serial.SerialException):
            pass

    if sysfs_paths is None and os.path.exists(real_port):
        tmp_ser = None
        try:
            tmp_ser = serial.Serial(real_port, timeout=0.2)
            tmp_ser.set_low_latency_mode(True)
            return f"ioctl:{dev_name}=low_latency"
        except (AttributeError, OSError, ValueError, NotImplementedError, serial.SerialException):
            return None
        finally:
            if tmp_ser is not None:
                try:
                    tmp_ser.close()
                except OSError:
                    pass
    return None


def open_serial_connection(cfg: dict):
    """Otevře buď síťový převodník (serial_url), nebo lokální sériový port (serial_port)."""
    if cfg.get("serial_url"):
        return serial.serial_for_url(cfg["serial_url"], baudrate=cfg["baud_rate"], timeout=0.2)
    ser = serial.Serial(cfg["serial_port"], cfg["baud_rate"], timeout=0.2)
    try:
        ser.set_low_latency_mode(True)
    except (AttributeError, OSError, ValueError, NotImplementedError):
        pass
    return ser


def load_config(options_path: str = OPTIONS_PATH) -> dict:
    """Načte a přísně zvaliduje konfiguraci z options.json (i pro standalone Docker bez HA schématu)."""
    opts = {}
    if os.path.exists(options_path):
        with open(options_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if loaded is not None:
                if not isinstance(loaded, dict):
                    raise ValueError("Soubor options.json musí obsahovat JSON objekt.")
                opts = loaded

    serial_url = validate_serial_url(opts.get("serial_url") or "")
    if serial_url:
        serial_port = str(opts.get("serial_port") or "/dev/ttyUSB0").strip()
    else:
        serial_port = validate_serial_port(opts.get("serial_port") or "/dev/ttyUSB0")

    baud_rate = int(opts.get("baud_rate", 57600))
    if not (1200 <= baud_rate <= 115200):
        raise ValueError(f"Neplatná hodnota baud_rate ({baud_rate}): očekáván rozsah 1200..115200.")

    mqtt_host = str(opts.get("mqtt_host") or "core-mosquitto").strip()
    if not mqtt_host or any(ch.isspace() or ord(ch) < 32 for ch in mqtt_host):
        raise ValueError(f"Neplatná hodnota mqtt_host: '{mqtt_host}'.")

    mqtt_port = int(opts.get("mqtt_port", 1883))
    if not (1 <= mqtt_port <= 65535):
        raise ValueError(f"Neplatná hodnota mqtt_port ({mqtt_port}): očekáván rozsah 1..65535.")

    mqtt_user = str(opts.get("mqtt_user") or "")
    mqtt_pass = str(opts.get("mqtt_pass") or "")
    mqtt_tls = bool(opts.get("mqtt_tls", False))
    mqtt_tls_insecure = bool(opts.get("mqtt_tls_insecure", False))
    mqtt_ca_cert = validate_ca_cert_path(opts.get("mqtt_ca_cert") or "")

    base_topic = validate_base_topic(opts.get("base_topic") or "kovarson_panda")

    auto_refresh_minutes = int(opts.get("auto_refresh_minutes", 5))
    if auto_refresh_minutes < 0:
        raise ValueError("Hodnota auto_refresh_minutes nesmí být záporná.")

    auto_read_params_on_start = bool(opts.get("auto_read_params_on_start", True))

    auto_time_sync_threshold_minutes = int(opts.get("auto_time_sync_threshold_minutes", 2))
    if not (0 <= auto_time_sync_threshold_minutes <= 60):
        raise ValueError(
            f"Neplatná hodnota auto_time_sync_threshold_minutes ({auto_time_sync_threshold_minutes}): "
            "očekáván rozsah 0..60."
        )

    panel_address = int(opts.get("panel_address", 2))
    if not (1 <= panel_address <= 3):
        raise ValueError(f"Neplatná hodnota panel_address ({panel_address}): očekáván rozsah 1..3.")

    strict_crc = bool(opts.get("strict_crc", True))
    allow_raw_buttons = bool(opts.get("allow_raw_buttons", False))
    allow_parameter_write = bool(opts.get("allow_parameter_write", False))
    allow_service_write = bool(opts.get("allow_service_write", False))
    allow_manual_control = bool(opts.get("allow_manual_control", False))
    enable_water_heater = bool(opts.get("enable_water_heater", False))
    tuv_sensor_name = validate_tuv_sensor_name(opts.get("tuv_sensor_name") or "")
    enable_web_ui = bool(opts.get("enable_web_ui", True))
    auto_install_card = bool(opts.get("auto_install_card", True))
    language = str(opts.get("language") or "auto").strip().lower()
    debug = bool(opts.get("debug", False))

    return {
        "serial_port": serial_port,
        "serial_url": serial_url,
        "baud_rate": baud_rate,
        "mqtt_host": mqtt_host,
        "mqtt_port": mqtt_port,
        "mqtt_user": mqtt_user,
        "mqtt_pass": mqtt_pass,
        "mqtt_tls": mqtt_tls,
        "mqtt_tls_insecure": mqtt_tls_insecure,
        "mqtt_ca_cert": mqtt_ca_cert,
        "base_topic": base_topic,
        "auto_refresh_minutes": auto_refresh_minutes,
        "auto_read_params_on_start": auto_read_params_on_start,
        "auto_time_sync_threshold_minutes": auto_time_sync_threshold_minutes,
        "panel_address": panel_address,
        "strict_crc": strict_crc,
        "allow_raw_buttons": allow_raw_buttons,
        "allow_parameter_write": allow_parameter_write,
        "allow_service_write": allow_service_write,
        "allow_manual_control": allow_manual_control,
        "enable_water_heater": enable_water_heater,
        "tuv_sensor_name": tuv_sensor_name,
        "enable_web_ui": enable_web_ui,
        "auto_install_card": auto_install_card,
        "language": language,
        "debug": debug,
    }


def resolve_supervisor_mqtt(cfg: dict, supervisor_token: str | None) -> bool:
    """Pokud uživatel nezadal vlastní MQTT údaje pro core-mosquitto, načte je z HA Supervisor služby."""
    if not supervisor_token:
        return False
    if cfg["mqtt_host"] != "core-mosquitto" or cfg["mqtt_user"] or cfg["mqtt_pass"]:
        return False

    req = urllib.request.Request(
        SUPERVISOR_MQTT_SERVICE_URL,
        headers={
            "Authorization": f"Bearer {supervisor_token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with supervisor_urlopen(req, timeout=5) as resp:
            raw = resp.read(MAX_API_RESPONSE_BYTES)
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or payload.get("result") != "ok":
            return False
        data = payload.get("data")
        if not isinstance(data, dict):
            return False

        host = str(data.get("host") or "").strip()
        if host and not any(ch.isspace() or ord(ch) < 32 for ch in host):
            cfg["mqtt_host"] = host
        if data.get("port") is not None:
            port = int(data["port"])
            if 1 <= port <= 65535:
                cfg["mqtt_port"] = port
        if data.get("username"):
            cfg["mqtt_user"] = str(data["username"])
        if data.get("password"):
            cfg["mqtt_pass"] = str(data["password"])
        if data.get("ssl"):
            cfg["mqtt_tls"] = True
        print(
            f"[MQTT] Načtena konfigurace MQTT ze služby Home Assistant Supervisor ({cfg['mqtt_host']}:{cfg['mqtt_port']}).")
        return True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def build_tls_context(cfg: dict, ca_cert_data: str | None = None) -> ssl.SSLContext | None:
    """Vytvoří bezpečný TLS kontext pro MQTT (vyžaduje ověření certifikátu, pokud není výslovně vypnuto)."""
    use_tls = cfg["mqtt_tls"] or (cfg["mqtt_port"] == 8883)
    if not use_tls:
        if cfg["mqtt_host"].lower() not in LOCAL_MQTT_HOSTS:
            print(
                f"[SEC][VAROVÁNÍ] Připojení k nevýchozímu MQTT brokeru '{cfg['mqtt_host']}:{cfg['mqtt_port']}' "
                "bez TLS šifrování! Doporučujeme zapnout mqtt_tls."
            )
        return None

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2

    if cfg["mqtt_tls_insecure"]:
        print(
            "[SEC][VAROVÁNÍ] Ověřování TLS certifikátů a hostname je vypnuto (mqtt_tls_insecure=true). "
            "Spojení je zranitelné vůči MITM útoku!"
        )
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    else:
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        if ca_cert_data is not None:
            ctx.load_verify_locations(cadata=ca_cert_data)
        elif cfg["mqtt_ca_cert"]:
            ctx.load_verify_locations(cafile=cfg["mqtt_ca_cert"])
        else:
            ctx.load_default_certs()
    return ctx


def inspect_serial_permissions(serial_port: str) -> tuple[set[int], bool]:
    """Zjistí GID sériového zařízení a zda vyžaduje otevření před snížením root oprávnění."""
    extra_gids: set[int] = set()
    needs_early_open = False
    try:
        st = os.stat(os.path.realpath(serial_port))
        if st.st_gid > 0 and (st.st_mode & stat.S_IRGRP) and (st.st_mode & stat.S_IWGRP):
            extra_gids.add(st.st_gid)
        elif st.st_uid == 0 and (st.st_mode & (stat.S_IROTH | stat.S_IWOTH)) != (stat.S_IROTH | stat.S_IWOTH):
            needs_early_open = True
    except OSError:
        pass
    return extra_gids, needs_early_open


def drop_privileges(
        target_user: str = "appuser",
        extra_gids: set[int] | None = None,
        allow_missing_user: bool = False,
) -> None:
    """Trvale sníží oprávnění procesu z root na neprivilegovaného uživatele (fail-closed)."""
    if pwd is None or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return

    try:
        pw = pwd.getpwnam(target_user)
    except KeyError as exc:
        if allow_missing_user:
            print(f"[SEC][VAROVÁNÍ] Uživatel '{target_user}' v systému neexistuje, oprávnění nelze snížit.")
            return
        raise RuntimeError(
            f"Uživatel '{target_user}' v systému neexistuje – odmítám pokračovat pod oprávněními root."
        ) from exc

    groups = {pw.pw_gid}
    if extra_gids:
        groups.update(g for g in extra_gids if g > 0)
    os.setgroups(sorted(groups))
    os.setgid(pw.pw_gid)
    os.setuid(pw.pw_uid)
    os.umask(0o077)

    if os.geteuid() == 0:
        raise RuntimeError("Nepodařilo se snížit root oprávnění.")
    print(f"[SEC] Oprávnění snížena na uživatele {target_user} (uid={os.getuid()}, gid={os.getgid()}).")


def get_translations(lang: str) -> dict:
    return TRANSLATIONS.get(lang, TRANSLATIONS["cs"])


def publish_discovery(client, cfg: dict, lang: str, availability_topic: str) -> None:
    tr = get_translations(lang)
    base_topic = cfg["base_topic"]
    allow_raw_buttons = cfg["allow_raw_buttons"]

    avail_fields = {
        "availability_topic": availability_topic,
        "payload_available": "online",
        "payload_not_available": "offline",
    }

    # Odstranění starých/neplatných entit z HA
    for topic in OBSOLETE_DISCOVERY_TOPICS:
        client.publish(topic, "", retain=True)

    for key, (dev_class, unit, state_class, entity_category) in SENSORS.items():
        sensor_name = (
            (cfg.get("tuv_sensor_name") or tr["sensors"][key])
            if key == "teplota_tuv"
            else tr["sensors"][key]
        )
        cfg_payload = {
            "name": sensor_name,
            "unique_id": f"kovarson_panda_{key}",
            "state_topic": f"{base_topic}/{key}",
            "device": DEVICE_INFO,
            **avail_fields,
        }
        if dev_class:
            cfg_payload["device_class"] = dev_class
        if unit:
            cfg_payload["unit_of_measurement"] = unit
        if state_class:
            cfg_payload["state_class"] = state_class
        if entity_category:
            cfg_payload["entity_category"] = entity_category
        if key == "alarm_typ":
            cfg_payload["icon"] = "mdi:alert-circle-outline"
            cfg_payload["json_attributes_topic"] = f"{base_topic}/alarm_attributes"
        elif key == "porucha_cidla_detail":
            cfg_payload["icon"] = "mdi:thermometer-alert"
        elif key == "lcd_displej":
            cfg_payload["icon"] = "mdi:monitor"
            cfg_payload["json_attributes_topic"] = f"{base_topic}/lcd_displej_attributes"
        elif key == "odchylka_casu_kotle":
            cfg_payload["icon"] = "mdi:clock-alert-outline"
        elif key == "stav_operace":
            cfg_payload["icon"] = "mdi:state-machine"
            cfg_payload["json_attributes_topic"] = f"{base_topic}/stav_operace_attributes"
        elif key == "rs485_kvalita":
            cfg_payload["icon"] = "mdi:signal-variant"
            cfg_payload["json_attributes_topic"] = f"{base_topic}/rs485_kvalita_attributes"
        elif key == "servis_jazyk":
            cfg_payload["icon"] = "mdi:translate"
        elif key == "teplota_podavace_alarm":
            cfg_payload["icon"] = "mdi:fire-alert"
        elif key == "maximalni_teplota":
            cfg_payload["icon"] = "mdi:thermometer-high"
        client.publish(f"{DISCOVERY_PREFIX}/sensor/kovarson_panda/{key}/config", json.dumps(cfg_payload), retain=True)

    for key, (dev_class, entity_category, icon) in BINARY_SENSORS.items():
        cfg_payload = {
            "name": tr["binary_sensors"][key],
            "unique_id": f"kovarson_panda_{key}",
            "state_topic": f"{base_topic}/{key}",
            "payload_on": "ON",
            "payload_off": "OFF",
            "device": DEVICE_INFO,
            **avail_fields,
        }
        if dev_class:
            cfg_payload["device_class"] = dev_class
        if entity_category:
            cfg_payload["entity_category"] = entity_category
        if icon:
            cfg_payload["icon"] = icon
        client.publish(
            f"{DISCOVERY_PREFIX}/binary_sensor/kovarson_panda/{key}/config",
            json.dumps(cfg_payload),
            retain=True,
        )

    for key, (icon, _) in BUTTONS.items():
        topic = f"{DISCOVERY_PREFIX}/button/kovarson_panda/{key}/config"
        if allow_raw_buttons:
            cfg_payload = {
                "name": tr["buttons"][key],
                "unique_id": f"kovarson_panda_btn_{key}",
                "command_topic": f"{base_topic}/cmd/{key}",
                "payload_press": "PRESS",
                "icon": icon,
                "device": DEVICE_INFO,
                **avail_fields,
            }
            client.publish(topic, json.dumps(cfg_payload), retain=True)
        else:
            # Pokud jsou surová tlačítka zakázána, odebereme je z HA Auto-Discovery
            client.publish(topic, "", retain=True)

    macro_cfg = {
        "name": tr["buttons"]["nacist_teploty"],
        "unique_id": "kovarson_panda_nacist_teploty",
        "command_topic": f"{base_topic}/cmd/nacist_teploty",
        "payload_press": "PRESS",
        "icon": "mdi:thermometer-lines",
        "device": DEVICE_INFO,
        **avail_fields,
    }
    client.publish(f"{DISCOVERY_PREFIX}/button/kovarson_panda/nacist_teploty/config", json.dumps(macro_cfg),
                   retain=True)

    params_cfg = {
        "name": tr["buttons"]["nacist_parametry"],
        "unique_id": "kovarson_panda_nacist_parametry",
        "command_topic": f"{base_topic}/cmd/nacist_parametry",
        "payload_press": "PRESS",
        "icon": "mdi:tune-variant",
        "device": DEVICE_INFO,
        **avail_fields,
    }
    client.publish(f"{DISCOVERY_PREFIX}/button/kovarson_panda/nacist_parametry/config", json.dumps(params_cfg),
                   retain=True)

    sync_time_cfg = {
        "name": tr["buttons"]["synchronizovat_cas"],
        "unique_id": "kovarson_panda_synchronizovat_cas",
        "command_topic": f"{base_topic}/cmd/synchronizovat_cas",
        "payload_press": "PRESS",
        "icon": "mdi:clock-sync",
        "device": DEVICE_INFO,
        **avail_fields,
    }
    client.publish(f"{DISCOVERY_PREFIX}/button/kovarson_panda/synchronizovat_cas/config", json.dumps(sync_time_cfg),
                   retain=True)

    service_params_cfg = {
        "name": tr["buttons"]["nacist_servisni_parametry"],
        "unique_id": "kovarson_panda_nacist_servisni_parametry",
        "command_topic": f"{base_topic}/cmd/nacist_servisni_parametry",
        "payload_press": "PRESS",
        "icon": "mdi:wrench-cog",
        "device": DEVICE_INFO,
        **avail_fields,
    }
    client.publish(
        f"{DISCOVERY_PREFIX}/button/kovarson_panda/nacist_servisni_parametry/config",
        json.dumps(service_params_cfg),
        retain=True,
    )

    # Entita typu Climate (Termostat) – úprava cílové teploty jen při allow_parameter_write=true
    def _publish_temp_select(key: str, spec, enabled: bool) -> None:
        # Odebrat případnou starou number entitu při upgradu na select
        client.publish(f"{DISCOVERY_PREFIX}/number/kovarson_panda/{key}/config", "", retain=True)
        sel_topic = f"{DISCOVERY_PREFIX}/select/kovarson_panda/{key}/config"
        if enabled:
            options = [tr["off_label"]] + [f"{v} °C" for v in range(spec.min_val, spec.max_val + 1, spec.step)]
            sel_cfg = {
                "name": tr["sensors"][key],
                "unique_id": f"kovarson_panda_sel_{key}",
                "state_topic": f"{base_topic}/{key}_select",
                "command_topic": f"{base_topic}/cmd/set_{key}",
                "options": options,
                "icon": spec.icon,
                "entity_category": "config",
                "device": DEVICE_INFO,
                **avail_fields,
            }
            client.publish(sel_topic, json.dumps(sel_cfg), retain=True)
        else:
            client.publish(sel_topic, "", retain=True)

    allow_param_write = bool(cfg.get("allow_parameter_write", False))
    for key, spec in WRITABLE_PARAMETERS.items():
        if is_temp_off_select_param(spec):
            _publish_temp_select(key, spec, allow_param_write)
            continue
        num_topic = f"{DISCOVERY_PREFIX}/number/kovarson_panda/{key}/config"
        if allow_param_write:
            num_min = 0 if spec.allow_off else spec.min_val
            num_cfg = {
                "name": tr["sensors"][key],
                "unique_id": f"kovarson_panda_num_{key}",
                "state_topic": f"{base_topic}/{key}",
                "command_topic": f"{base_topic}/cmd/set_{key}",
                "min": num_min,
                "max": spec.max_val,
                "step": spec.step,
                "mode": "box",
                "icon": spec.icon,
                "entity_category": "config",
                "device": DEVICE_INFO,
                **avail_fields,
            }
            if spec.unit:
                num_cfg["unit_of_measurement"] = spec.unit
            if spec.device_class:
                num_cfg["device_class"] = spec.device_class
            client.publish(num_topic, json.dumps(num_cfg), retain=True)
        else:
            client.publish(num_topic, "", retain=True)

    # Servisní menu – zápis povolen výhradně přes samostatnou volbu allow_service_write
    # (bezpečnostní limity teplota_podavace_alarm, maximalni_teplota a servis_jazyk zde nikdy nejsou)
    allow_service_write = bool(cfg.get("allow_service_write", False))
    for key, spec in SERVICE_WRITABLE_PARAMETERS.items():
        if spec.is_bool:
            sw_topic = f"{DISCOVERY_PREFIX}/switch/kovarson_panda/{key}/config"
            if allow_service_write:
                sw_cfg = {
                    "name": tr["binary_sensors"][key],
                    "unique_id": f"kovarson_panda_sw_{key}",
                    "state_topic": f"{base_topic}/{key}",
                    "command_topic": f"{base_topic}/cmd/set_{key}",
                    "payload_on": "ON",
                    "payload_off": "OFF",
                    "state_on": "ON",
                    "state_off": "OFF",
                    "icon": spec.icon,
                    "entity_category": "config",
                    "device": DEVICE_INFO,
                    **avail_fields,
                }
                client.publish(sw_topic, json.dumps(sw_cfg), retain=True)
            else:
                client.publish(sw_topic, "", retain=True)
        elif is_temp_off_select_param(spec):
            _publish_temp_select(key, spec, allow_service_write)
        else:
            num_topic = f"{DISCOVERY_PREFIX}/number/kovarson_panda/{key}/config"
            if allow_service_write:
                num_min = 0 if spec.allow_off else spec.min_val
                num_cfg = {
                    "name": tr["sensors"][key],
                    "unique_id": f"kovarson_panda_num_{key}",
                    "state_topic": f"{base_topic}/{key}",
                    "command_topic": f"{base_topic}/cmd/set_{key}",
                    "min": num_min,
                    "max": spec.max_val,
                    "step": spec.step,
                    "mode": "box",
                    "icon": spec.icon,
                    "entity_category": "config",
                    "device": DEVICE_INFO,
                    **avail_fields,
                }
                if spec.unit:
                    num_cfg["unit_of_measurement"] = spec.unit
                if spec.device_class:
                    num_cfg["device_class"] = spec.device_class
                client.publish(num_topic, json.dumps(num_cfg), retain=True)
            else:
                client.publish(num_topic, "", retain=True)

    enable_water_heater = bool(cfg.get("enable_water_heater", False))
    wh_topic = f"{DISCOVERY_PREFIX}/water_heater/kovarson_panda/tuv/config"
    if enable_water_heater:
        wh_cfg = {
            "name": tr["water_heater_name"],
            "unique_id": "kovarson_panda_water_heater",
            "device": DEVICE_INFO,
            "temperature_unit": "C",
            "current_temperature_topic": f"{base_topic}/teplota_tuv",
            "temperature_state_topic": f"{base_topic}/teplota_vypnuti_cerpadla_tuv_num",
            "modes": ["off", "eco"],
            "mode_state_topic": f"{base_topic}/water_heater_mode",
            **avail_fields,
        }
        if allow_param_write:
            wh_cfg["temperature_command_topic"] = f"{base_topic}/cmd/water_heater_temperature"
            wh_cfg["mode_command_topic"] = f"{base_topic}/cmd/water_heater_mode"
            wh_cfg["min_temp"] = 30
            wh_cfg["max_temp"] = 80
            wh_cfg["temp_step"] = 1
        client.publish(wh_topic, json.dumps(wh_cfg), retain=True)
    else:
        client.publish(wh_topic, "", retain=True)

    climate_cfg = {
        "name": tr["climate_name"],
        "unique_id": "kovarson_panda_climate",
        "device": DEVICE_INFO,
        "temperature_unit": "C",
        "current_temperature_topic": f"{base_topic}/teplota_kotle",
        "modes": ["off", "heat"],
        "mode_state_topic": f"{base_topic}/climate_mode",
        "mode_command_topic": f"{base_topic}/cmd/climate_mode",
        "action_topic": f"{base_topic}/climate_action",
        "preset_modes": list(tr["mode_names"].values()),
        "preset_mode_state_topic": f"{base_topic}/rezim",
        "preset_mode_command_topic": f"{base_topic}/cmd/preset_mode",
        **avail_fields,
    }
    if allow_param_write:
        climate_cfg["temperature_state_topic"] = f"{base_topic}/zadana_teplota"
        climate_cfg["temperature_command_topic"] = f"{base_topic}/cmd/target_temperature"
        climate_cfg["min_temp"] = 35
        climate_cfg["max_temp"] = 90
        climate_cfg["temp_step"] = 1
    client.publish(f"{DISCOVERY_PREFIX}/climate/kovarson_panda/kotel/config", json.dumps(climate_cfg), retain=True)

    # Ruční ovládání (kap. 5.3) – opt-in volba allow_manual_control (výchozí false)
    allow_manual_control = bool(cfg.get("allow_manual_control", False))
    manual_mode_topic = f"{DISCOVERY_PREFIX}/switch/kovarson_panda/rucni_ovladani/config"
    if allow_manual_control:
        manual_mode_cfg = {
            "name": tr["manual_controls"]["rucni_ovladani"],
            "unique_id": "kovarson_panda_sw_rucni_ovladani",
            "state_topic": f"{base_topic}/rucni_ovladani",
            "command_topic": f"{base_topic}/cmd/manual_mode",
            "payload_on": "ON",
            "payload_off": "OFF",
            "state_on": "ON",
            "state_off": "OFF",
            "icon": "mdi:hand-back-right",
            "device": DEVICE_INFO,
            **avail_fields,
        }
        client.publish(manual_mode_topic, json.dumps(manual_mode_cfg), retain=True)
    else:
        client.publish(manual_mode_topic, "", retain=True)

    manual_sub_switches = (
        ("rucni_podavac", "manual_feeder", "mdi:cog-transfer"),
        ("rucni_ventilator", "manual_fan", "mdi:fan"),
        ("rucni_cerpadlo", "manual_pump", "mdi:pump"),
    )
    for sw_key, cmd_name, sw_icon in manual_sub_switches:
        sw_topic = f"{DISCOVERY_PREFIX}/switch/kovarson_panda/{sw_key}/config"
        if allow_manual_control:
            sw_cfg = {
                "name": tr["manual_controls"][sw_key],
                "unique_id": f"kovarson_panda_sw_{sw_key}",
                "state_topic": f"{base_topic}/{sw_key}",
                "command_topic": f"{base_topic}/cmd/{cmd_name}",
                "payload_on": "ON",
                "payload_off": "OFF",
                "state_on": "ON",
                "state_off": "OFF",
                "icon": sw_icon,
                "device": DEVICE_INFO,
                "availability": [
                    {
                        "topic": availability_topic,
                        "payload_available": "online",
                        "payload_not_available": "offline",
                    },
                    {
                        "topic": f"{base_topic}/rucni_ovladani",
                        "payload_available": "ON",
                        "payload_not_available": "OFF",
                    },
                ],
                "availability_mode": "all",
            }
            client.publish(sw_topic, json.dumps(sw_cfg), retain=True)
        else:
            client.publish(sw_topic, "", retain=True)

    fan_spd_topic = f"{DISCOVERY_PREFIX}/number/kovarson_panda/rucni_otacky_ventilatoru/config"
    if allow_manual_control:
        fan_spd_cfg = {
            "name": tr["manual_controls"]["rucni_otacky_ventilatoru"],
            "unique_id": "kovarson_panda_num_rucni_otacky_ventilatoru",
            "state_topic": f"{base_topic}/rucni_otacky_ventilatoru",
            "command_topic": f"{base_topic}/cmd/manual_fan_speed",
            "min": 10,
            "max": 100,
            "step": 1,
            "mode": "box",
            "unit_of_measurement": "%",
            "icon": "mdi:fan-speed-2",
            "device": DEVICE_INFO,
            "availability": [
                {
                    "topic": availability_topic,
                    "payload_available": "online",
                    "payload_not_available": "offline",
                },
                {
                    "topic": f"{base_topic}/rucni_ventilator",
                    "payload_available": "ON",
                    "payload_not_available": "OFF",
                },
            ],
            "availability_mode": "all",
        }
        client.publish(fan_spd_topic, json.dumps(fan_spd_cfg), retain=True)
    else:
        client.publish(fan_spd_topic, "", retain=True)

    raw_info = "povolena" if allow_raw_buttons else "zakázána"
    write_info = "povolen" if allow_param_write else "zakázán"
    svc_write_info = "povolen" if allow_service_write else "zakázán"
    manual_info = "povoleno" if allow_manual_control else "zakázáno"
    wh_info = "zapnuta" if enable_water_heater else "vypnuta"
    print(
        f"[MQTT] Auto-Discovery konfigurace (jazyk: {lang}, surová tlačítka: {raw_info}, "
        f"zápis parametrů: {write_info}, zápis servisních parametrů: {svc_write_info}, "
        f"ruční ovládání: {manual_info}, bojler water_heater: {wh_info}) odeslána."
    )


_CMD_OFF_TOKENS = frozenset({"OFF", "VYP", "WYL", "WYŁ", "AUS", "KI", "ВЫКЛ", "ВИМК", "ARRÊT", "ARRET", "NONE"})


def build_command_dispatcher(
        cfg: dict,
        cmd_queue: queue.Queue,
        clock=time.monotonic,
        lang: str = "cs",
        on_rejected_param=None,
        time_sync_active: threading.Event | None = None,
        priority_queue: queue.Queue | None = None,
):
    """Vytvoří sdílený validátor a dispečer příkazů pro MQTT i Ingress Web UI."""
    allow_raw_buttons = bool(cfg.get("allow_raw_buttons", False))
    allow_param_write = bool(cfg.get("allow_parameter_write", False))
    allow_service_write = bool(cfg.get("allow_service_write", False))
    allow_manual_control = bool(cfg.get("allow_manual_control", False))
    enable_water_heater = bool(cfg.get("enable_water_heater", False))
    tr = get_translations(lang)
    last_macro_time: dict[str, float] = {}
    debounce_lock = threading.Lock()

    def _reject_param(param_key: str) -> None:
        if on_rejected_param is not None:
            on_rejected_param(param_key)

    def _enqueue_priority_stop(item) -> None:
        target_q = priority_queue if priority_queue is not None else cmd_queue
        try:
            target_q.put_nowait(item)
            return
        except queue.Full:
            pass
        # Zajistíme, že nouzový STOP příkaz nebude nikdy zahozen ani při plné frontě
        if priority_queue is not None:
            try:
                priority_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                priority_queue.put_nowait(item)
            except queue.Full:
                pass
        else:
            preserved = []
            while True:
                try:
                    existing = cmd_queue.get_nowait()
                except queue.Empty:
                    break
                if is_priority_stop_item(existing):
                    preserved.append(existing)
            for p_item in preserved[-(max(1, cmd_queue.maxsize - 1)):]:
                try:
                    cmd_queue.put_nowait(p_item)
                except queue.Full:
                    break
            try:
                cmd_queue.put_nowait(item)
            except queue.Full:
                pass

    def dispatch(action: str, raw_value, source: str = "mqtt") -> tuple[int, str]:
        tag = "[MQTT]" if source == "mqtt" else "[WEB]"
        safe_action = sanitize_for_log(action, max_len=64)
        raw_str = str("" if raw_value is None else raw_value).strip()
        safe_raw = sanitize_for_log(raw_str, max_len=64)
        payload = raw_str.lower()

        item = None
        if action == "climate_mode":
            if payload in ("heat", "off"):
                item = ("climate_mode", payload)
            else:
                return 400, "Neplatný režim kotle (očekáváno heat nebo off)."
        elif action == "preset_mode":
            target_code = resolve_preset_mode_code(raw_str, tr)
            if target_code is None:
                return 400, f"Neplatný pracovní režim '{safe_raw}'."
            item = ("preset_mode", target_code)
        elif action == "target_temperature":
            if not allow_param_write:
                msg = "Příkaz 'target_temperature' zamítnut (allow_parameter_write=false)."
                print(f"{tag}[SEC] {msg}")
                _reject_param("pozadovana_teplota_kotle_ut")
                return 403, msg
            try:
                fval = float(raw_str)
            except ValueError:
                _reject_param("pozadovana_teplota_kotle_ut")
                return 400, "Neplatná teplota."
            if not math.isfinite(fval):
                _reject_param("pozadovana_teplota_kotle_ut")
                return 400, "Neplatná teplota."
            val = int(round(fval))
            if not (35 <= val <= 90):
                _reject_param("pozadovana_teplota_kotle_ut")
                return 400, "Cílová teplota kotle musí být 35..90 °C."
            item = ("climate_target_temp", val)
        elif action == "water_heater_temperature":
            if not enable_water_heater:
                return 403, "Entita water_heater není povolena (enable_water_heater=false)."
            if not allow_param_write:
                msg = "Příkaz 'water_heater_temperature' zamítnut (allow_parameter_write=false)."
                print(f"{tag}[SEC] {msg}")
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 403, msg
            try:
                fval = float(raw_str)
            except ValueError:
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 400, "Neplatná teplota TUV."
            if not math.isfinite(fval):
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 400, "Neplatná teplota TUV."
            val = int(round(fval))
            if not (30 <= val <= 80):
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 400, "Teplota TUV musí být 30..80 °C."
            item = ("set_param", ("teplota_vypnuti_cerpadla_tuv", val))
        elif action == "water_heater_mode":
            if not enable_water_heater:
                return 403, "Entita water_heater není povolena (enable_water_heater=false)."
            if not allow_param_write:
                msg = "Příkaz 'water_heater_mode' zamítnut (allow_parameter_write=false)."
                print(f"{tag}[SEC] {msg}")
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 403, msg
            if payload == "off":
                item = ("set_param", ("teplota_vypnuti_cerpadla_tuv", 0))
            elif payload == "eco":
                item = ("water_heater_on", None)
            else:
                _reject_param("teplota_vypnuti_cerpadla_tuv")
                return 400, "Neplatný režim bojleru (očekáváno off nebo eco)."
        elif action.startswith("set_"):
            param_key = action[4:]
            safe_param = sanitize_for_log(param_key, max_len=64)
            spec = WRITABLE_PARAMETERS.get(param_key)
            if spec is not None:
                if not allow_param_write:
                    msg = f"Příkaz '{safe_action}' zamítnut (allow_parameter_write=false)."
                    print(f"{tag}[SEC] {msg}")
                    _reject_param(param_key)
                    return 403, msg
            else:
                spec = SERVICE_WRITABLE_PARAMETERS.get(param_key)
                if spec is None:
                    return 400, f"Neznámý nebo jen pro čtení parametr '{safe_param}'."
                if not allow_service_write:
                    msg = f"Příkaz '{safe_action}' zamítnut (allow_service_write=false)."
                    print(f"{tag}[SEC] {msg}")
                    _reject_param(param_key)
                    return 403, msg
            if spec.is_bool:
                up = raw_str.upper()
                if up in ("ON", "1", "TRUE", "ANO", "YES"):
                    item = ("set_param", (param_key, 1))
                elif up in ("OFF", "0", "FALSE", "NE", "NO"):
                    item = ("set_param", (param_key, 0))
                else:
                    _reject_param(param_key)
                    return 400, f"Neplatná boolean hodnota pro '{param_key}'."
            elif spec.allow_off and (raw_str.upper() in _CMD_OFF_TOKENS or raw_str.upper() == tr["off_label"].upper()):
                item = ("set_param", (param_key, 0))
            else:
                num_str = raw_str
                if spec.unit == "°C":
                    m_deg = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*°\s*[Cc]", raw_str)
                    if m_deg:
                        num_str = m_deg.group(1)
                try:
                    fval = float(num_str)
                except ValueError:
                    _reject_param(param_key)
                    return 400, f"Neplatná hodnota pro '{param_key}'."
                if not math.isfinite(fval):
                    _reject_param(param_key)
                    return 400, f"Neplatná hodnota pro '{param_key}'."
                val = int(round(fval))
                if spec.allow_off and val == 0:
                    item = ("set_param", (param_key, 0))
                elif spec.min_val <= val <= spec.max_val:
                    item = ("set_param", (param_key, val))
                else:
                    _reject_param(param_key)
                    return 400, f"Hodnota {val} pro '{param_key}' je mimo rozsah {spec.min_val}..{spec.max_val}."
        elif action in ("nacist_teploty", "nacist_parametry", "nacist_servisni_parametry", "synchronizovat_cas"):
            if payload != "press":
                return 400, "Neplatný payload (očekáváno PRESS)."
            if action == "synchronizovat_cas" and time_sync_active is not None and time_sync_active.is_set():
                print(f"{tag} Synchronizace času již probíhá, duplicitní požadavek ignorován.")
                return 200, "Synchronizace času již probíhá."
            with debounce_lock:
                now_m = clock()
                if (now_m - last_macro_time.get(action, -MACRO_DEBOUNCE_SECONDS)) < MACRO_DEBOUNCE_SECONDS:
                    return 429, f"Akce '{safe_action}' je dočasně zablokována (debounce)."
                last_macro_time[action] = now_m
            item = (action, None)
        elif action in ("manual_mode", "manual_feeder", "manual_fan", "manual_pump"):
            target_key_map = {
                "manual_mode": "rucni_ovladani",
                "manual_feeder": "rucni_podavac",
                "manual_fan": "rucni_ventilator",
                "manual_pump": "rucni_cerpadlo",
            }
            tkey = target_key_map[action]
            if not allow_manual_control:
                msg = f"Příkaz '{safe_action}' zamítnut (allow_manual_control=false)."
                print(f"{tag}[SEC] {msg}")
                _reject_param(tkey)
                return 403, msg
            up = raw_str.upper()
            if up in ("ON", "1", "TRUE", "ANO", "YES"):
                want_on = True
            elif up in ("OFF", "0", "FALSE", "NE", "NO"):
                want_on = False
            else:
                _reject_param(tkey)
                return 400, f"Neplatná hodnota pro '{safe_action}' (očekáváno ON nebo OFF)."
            if action == "manual_mode":
                item = ("manual_mode", want_on)
            else:
                dev_map = {
                    "manual_feeder": "feeder",
                    "manual_fan": "fan",
                    "manual_pump": "pump",
                }
                item = ("manual_toggle", (dev_map[action], want_on))
        elif action == "manual_fan_speed":
            if not allow_manual_control:
                msg = "Příkaz 'manual_fan_speed' zamítnut (allow_manual_control=false)."
                print(f"{tag}[SEC] {msg}")
                _reject_param("rucni_otacky_ventilatoru")
                return 403, msg
            spd_str = raw_str[:-1].strip() if raw_str.endswith("%") else raw_str
            try:
                fval = float(spd_str)
            except ValueError:
                _reject_param("rucni_otacky_ventilatoru")
                return 400, "Neplatné otáčky ventilátoru."
            if not math.isfinite(fval):
                _reject_param("rucni_otacky_ventilatoru")
                return 400, "Neplatné otáčky ventilátoru."
            val = int(round(fval))
            if not (10 <= val <= 100):
                _reject_param("rucni_otacky_ventilatoru")
                return 400, f"Otáčky ventilátoru {val} % jsou mimo rozsah 10..100 %."
            item = ("manual_fan_speed", val)
        elif action in BUTTONS:
            if not allow_raw_buttons:
                msg = f"Příkaz '{safe_action}' zamítnut (allow_raw_buttons=false)."
                print(f"{tag}[SEC] {msg}")
                return 403, msg
            if payload != "press":
                return 400, "Neplatný payload (očekáváno PRESS)."
            item = (action, None)
        else:
            return 400, f"Neznámá akce '{safe_action}'."

        try:
            if is_priority_stop_item(item):
                _enqueue_priority_stop(item)
            else:
                cmd_queue.put_nowait(item)
            if action == "climate_mode":
                msg = f"Požadavek Climate režim: {payload}"
            elif action == "preset_mode":
                msg = f"Požadavek Climate preset_mode: {item[1]}"
            elif item[0] == "set_param":
                spec_log = get_writable_param_spec(item[1][0])
                if spec_log is not None and spec_log.is_bool:
                    label = "ANO" if item[1][1] else "NE"
                elif spec_log is not None and spec_log.allow_off and item[1][1] == 0:
                    label = "VYP"
                else:
                    label = item[1][1]
                msg = f"Požadavek zápisu parametru: {item[1][0]} = {label}"
            elif item[0] == "climate_target_temp":
                msg = f"Požadavek cílové teploty climate: {item[1]} °C"
            elif item[0] == "water_heater_on":
                msg = "Požadavek zapnutí bojleru TUV (eco)"
            else:
                msg = f"Příkaz do fronty: {safe_action}"
            print(f"{tag} {msg}")
            return 200, msg
        except queue.Full:
            msg = f"Fronta příkazů je plná (max {cmd_queue.maxsize}), příkaz '{safe_action}' zahozen."
            print(f"{tag}[SEC] {msg}")
            return 429, msg

    return dispatch


def build_command_handler(
        cfg: dict,
        cmd_queue: queue.Queue,
        clock=time.monotonic,
        lang: str = "cs",
        on_ha_birth=None,
        on_rejected_param=None,
        dispatcher=None,
        time_sync_active: threading.Event | None = None,
        priority_queue: queue.Queue | None = None,
):
    """Vytvoří bezpečný MQTT on_message callback s validací retain, payloadu, oprávnění a limitů fronty."""
    prefix = f"{cfg['base_topic']}/cmd/"
    dispatch = dispatcher or build_command_dispatcher(
        cfg,
        cmd_queue,
        clock=clock,
        lang=lang,
        on_rejected_param=on_rejected_param,
        time_sync_active=time_sync_active,
        priority_queue=priority_queue,
    )
    birth_lock = threading.Lock()
    last_birth_at = -HA_BIRTH_DEBOUNCE_SECONDS

    def on_message(c, userdata, msg):
        nonlocal last_birth_at
        if msg.topic == HA_STATUS_TOPIC:
            if getattr(msg, "retain", False):
                return
            if len(msg.payload) > MAX_CMD_PAYLOAD_BYTES:
                return
            status_payload = msg.payload.decode("utf-8", errors="ignore").strip().lower()
            if status_payload == "online" and on_ha_birth is not None:
                with birth_lock:
                    now_b = clock()
                    if (now_b - last_birth_at) < HA_BIRTH_DEBOUNCE_SECONDS:
                        print("[MQTT][SEC] Ignoruji příliš častou birth zprávu Home Assistantu (debounce).")
                        return
                    last_birth_at = now_b
                print("[MQTT] Home Assistant online (birth message), obnovuji Auto-Discovery a stavy...")
                on_ha_birth(c)
            return
        safe_topic = sanitize_for_log(msg.topic, max_len=128)
        if getattr(msg, "retain", False):
            print(f"[MQTT][SEC] Ignoruji retainovaný příkaz na topicu {safe_topic}.")
            return
        if not msg.topic.startswith(prefix):
            return
        if len(msg.payload) > MAX_CMD_PAYLOAD_BYTES:
            print(f"[MQTT][SEC] Ignoruji nadměrný payload ({len(msg.payload)} B) na topicu {safe_topic}.")
            return

        action = msg.topic[len(prefix):]
        raw_payload = msg.payload.decode("utf-8", errors="ignore").strip()
        dispatch(action, raw_payload, source="mqtt")

    return on_message


def create_mqtt_client(
        cfg: dict,
        lang: str,
        cmd_queue: queue.Queue,
        tls_ctx: ssl.SSLContext | None,
        availability_topic: str,
        mqtt_connected: threading.Event,
        need_availability_sync: threading.Event,
        stop_event: threading.Event,
        need_state_resync: threading.Event | None = None,
        on_rejected_param=None,
        dispatcher=None,
):
    base_topic = cfg["base_topic"]

    def on_ha_birth(c):
        publish_discovery(c, cfg, lang, availability_topic)
        need_availability_sync.set()
        if need_state_resync is not None:
            need_state_resync.set()

    on_message = build_command_handler(
        cfg,
        cmd_queue,
        lang=lang,
        on_ha_birth=on_ha_birth,
        on_rejected_param=on_rejected_param,
        dispatcher=dispatcher,
    )

    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        def on_connect(c, userdata, flags, reason_code, properties):
            if reason_code == 0:
                print(f"[MQTT] Úspěšně připojeno k {cfg['mqtt_host']}:{cfg['mqtt_port']}")
                c.subscribe(f"{base_topic}/cmd/+", qos=1)
                c.subscribe(HA_STATUS_TOPIC, qos=1)
                publish_discovery(c, cfg, lang, availability_topic)
                mqtt_connected.set()
                need_availability_sync.set()
            else:
                print(f"[MQTT] CHYBA PŘIPOJENÍ! Kód: {reason_code}")

        def on_disconnect(c, userdata, disconnect_flags, reason_code, properties):
            mqtt_connected.clear()
            if reason_code != 0 and not stop_event.is_set():
                print(f"[MQTT] Spojení přerušeno (kód: {reason_code}), čekám na automatické znovupřipojení...")
    else:
        client = mqtt.Client()

        def on_connect(c, userdata, flags, rc):
            if rc == 0:
                print(f"[MQTT] Úspěšně připojeno k {cfg['mqtt_host']}:{cfg['mqtt_port']}")
                c.subscribe(f"{base_topic}/cmd/+", qos=1)
                c.subscribe(HA_STATUS_TOPIC, qos=1)
                publish_discovery(c, cfg, lang, availability_topic)
                mqtt_connected.set()
                need_availability_sync.set()
            else:
                print(f"[MQTT] CHYBA PŘIPOJENÍ! Kód: {rc}")

        def on_disconnect(c, userdata, rc):
            mqtt_connected.clear()
            if rc != 0 and not stop_event.is_set():
                print(f"[MQTT] Spojení přerušeno (kód: {rc}), čekám na automatické znovupřipojení...")

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.will_set(availability_topic, "offline", qos=1, retain=True)
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    if cfg["mqtt_user"]:
        client.username_pw_set(cfg["mqtt_user"], cfg["mqtt_pass"])
    else:
        print("[SEC][VAROVÁNÍ] Připojuji se k MQTT brokeru bez autentizace (mqtt_user je prázdné).")

    if tls_ctx is not None:
        client.tls_set_context(tls_ctx)

    retry_delay = 2.0
    while not stop_event.is_set():
        try:
            client.connect(cfg["mqtt_host"], cfg["mqtt_port"], 60)
            client.loop_start()
            return client
        except (OSError, ssl.SSLError, ValueError) as exc:
            print(
                f"[MQTT] Nelze se připojit k {cfg['mqtt_host']}:{cfg['mqtt_port']} ({exc}), další pokus za {int(retry_delay)} s...")
            if stop_event.wait(retry_delay):
                break
            retry_delay = min(retry_delay * 2.0, 30.0)

    return None


def main() -> int:
    # Bezpečné zachycení SIGTERM / SIGINT (Python běží v kontejneru jako PID 1)
    stop_event = threading.Event()

    def _handle_signal(signum, _frame):
        sig_name = signal.Signals(signum).name
        print(f"\n[SYS] Přijat signál {sig_name}, ukončuji doplněk...")
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    # 1. Načtení a validace konfigurace + lokální root operace (bez jediného síťového spojení!)
    try:
        cfg = load_config(OPTIONS_PATH)
    except (OSError, ValueError) as exc:
        print(f"[CONFIG] Kritická chyba konfigurace: {exc}", file=sys.stderr)
        return 1

    # Odebrání SUPERVISOR_TOKEN z prostředí ihned při startu (v paměti jen do dokončení startovní inicializace)
    supervisor_token = os.environ.pop("SUPERVISOR_TOKEN", None)
    running_under_supervisor = bool(supervisor_token)

    # Přednačtení volitelného CA certifikátu z /ssl před drop_privileges
    ca_cert_data: str | None = None
    if cfg["mqtt_ca_cert"]:
        try:
            with open(cfg["mqtt_ca_cert"], "r", encoding="utf-8") as f:
                ca_cert_data = f.read()
        except OSError as exc:
            print(f"[SEC] Kritická chyba čtení CA certifikátu '{cfg['mqtt_ca_cert']}': {exc}", file=sys.stderr)
            return 1

    # Případné zkopírování Lovelace karty do /homeassistant/www/kovarson_panda/ (jen lokální zápis, bez WS)
    card_prep: dict | None = None
    if cfg.get("auto_install_card", True):
        card_prep = prepare_card_file(addon_version=ADDON_VERSION)

    # Zjištění GID sériového portu (jen pro lokální /dev/...) a trvalé snížení oprávnění na appuser
    extra_gids: set[int] = set()
    needs_early_open = False
    ser = None
    if not cfg.get("serial_url"):
        extra_gids, needs_early_open = inspect_serial_permissions(cfg["serial_port"])
        if needs_early_open:
            try:
                ser = open_serial_connection(cfg)
            except (serial.SerialException, OSError) as exc:
                print(f"[RS485] Varování: nelze předem otevřít {cfg['serial_port']} ({exc}).")
        ll_info = configure_serial_low_latency(cfg["serial_port"], ser=ser)
        if ll_info:
            print(f"[RS485] Aktivován nízký USB latency_timer ({ll_info}).")
        else:
            print("[RS485] Nízký USB latency_timer není podporován nebo nebyl dostupný (používám výchozí nastavení).")
    else:
        print(
            f"[SEC][VAROVÁNÍ] Používáte síťový RS485 převodník ({cfg['serial_url']}) přes nešifrovaný a neautentizovaný TCP! "
            "Provozujte jej výhradně v důvěryhodné / izolované síti (VLAN)."
        )

    try:
        drop_privileges("appuser", extra_gids=extra_gids)
    except (OSError, RuntimeError) as exc:
        print(f"[SEC] Kritická chyba při snižování oprávnění: {exc}", file=sys.stderr)
        if ser is not None and ser.is_open:
            ser.close()
        return 1

    # 2. Síťová inicializace vůči HA Supervisoru – běží již pod neprivilegovaným uživatelem appuser
    try:
        ha_core_cfg = None
        if supervisor_token:
            try:
                ha_core_cfg = _fetch_ha_core_config(supervisor_token)
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                print(f"[SYS] Nelze načíst konfiguraci z Home Assistant API ({exc}).")
        lang, lang_source = resolve_language(
            cfg["language"], supervisor_token=supervisor_token, ha_config=ha_core_cfg
        )
        local_tz, tz_source = resolve_timezone(
            supervisor_token=supervisor_token, ha_config=ha_core_cfg
        )
        resolve_supervisor_mqtt(cfg, supervisor_token)
        if card_prep is not None:
            register_prepared_card_resource(
                card_prep,
                supervisor_token=supervisor_token,
                stop_event=stop_event,
            )
    finally:
        supervisor_token = None

    tr = get_translations(lang)
    print(f"[LANG] Aktivní jazyk entit: {lang} (zdroj: {lang_source})")
    print(f"[TIME] Aktivní časové pásmo: {tz_source}")

    # 3. Příprava TLS kontextu (využije přednačtený CA certifikát nebo systémové CA)
    try:
        tls_ctx = build_tls_context(cfg, ca_cert_data=ca_cert_data)
    except (OSError, ssl.SSLError) as exc:
        print(f"[SEC] Kritická chyba inicializace TLS: {exc}", file=sys.stderr)
        if ser is not None and ser.is_open:
            ser.close()
        return 1

    base_topic = cfg["base_topic"]
    availability_topic = f"{base_topic}/availability"
    debug = cfg["debug"]
    auto_refresh_minutes = cfg["auto_refresh_minutes"]
    conn_label = cfg["serial_url"] if cfg.get("serial_url") else cfg["serial_port"]

    cmd_queue: queue.Queue = queue.Queue(maxsize=CMD_QUEUE_MAXSIZE)
    priority_queue: queue.Queue = queue.Queue(maxsize=PRIORITY_QUEUE_MAXSIZE)
    mqtt_connected = threading.Event()
    need_availability_sync = threading.Event()
    need_state_resync = threading.Event()
    rejected_params_lock = threading.Lock()
    rejected_params: set[str] = set()

    def on_rejected_param(param_key: str) -> None:
        with rejected_params_lock:
            rejected_params.add(param_key)

    time_sync_active = threading.Event()
    cmd_dispatcher = build_command_dispatcher(
        cfg,
        cmd_queue,
        lang=lang,
        on_rejected_param=on_rejected_param,
        time_sync_active=time_sync_active,
        priority_queue=priority_queue,
    )

    web_state = WebUIState(
        tr=tr,
        config_info={
            "version": ADDON_VERSION,
            "allow_raw_buttons": cfg["allow_raw_buttons"],
            "allow_parameter_write": cfg["allow_parameter_write"],
            "allow_service_write": cfg["allow_service_write"],
            "allow_manual_control": cfg["allow_manual_control"],
            "enable_water_heater": cfg["enable_water_heater"],
            "auto_install_card": cfg["auto_install_card"],
            "panel_address": cfg["panel_address"],
            "strict_crc": cfg["strict_crc"],
            "lang": lang,
            "tuv_label": cfg["tuv_sensor_name"] or tr["sensors"]["teplota_tuv"],
            "connection": conn_label,
        },
    )
    web_server: WebUIServer | None = None
    if cfg.get("enable_web_ui", True):
        bind_host = "0.0.0.0" if running_under_supervisor else "127.0.0.1"
        allowed_ips = HA_INGRESS_ALLOWED_IPS if running_under_supervisor else None
        try:
            web_server = WebUIServer(
                state=web_state,
                dispatch_command=lambda action, val: cmd_dispatcher(action, val, source="web"),
                bind_host=bind_host,
                port=DEFAULT_INGRESS_PORT,
                allowed_ips=allowed_ips,
            )
            web_server.start()
            print(f"[WEB] Ingress Web UI běží na http://{bind_host}:{web_server.server_port}/")
            if not running_under_supervisor:
                print(
                    "[WEB][SEC] Standalone režim bez HA Ingress: Web UI naslouchá pouze na 127.0.0.1 "
                    "(pokud ho nepotřebujete, nastavte enable_web_ui: false)."
                )
        except OSError as exc:
            web_server = None
            print(f"[WEB] Varování: nelze spustit Ingress Web UI ({exc}), pokračuji bez webového rozhraní.")

    client = create_mqtt_client(
        cfg=cfg,
        lang=lang,
        cmd_queue=cmd_queue,
        tls_ctx=tls_ctx,
        availability_topic=availability_topic,
        mqtt_connected=mqtt_connected,
        need_availability_sync=need_availability_sync,
        stop_event=stop_event,
        need_state_resync=need_state_resync,
        on_rejected_param=on_rejected_param,
        dispatcher=cmd_dispatcher,
    )
    if client is None:
        if web_server is not None:
            web_server.stop()
        if ser is not None and ser.is_open:
            ser.close()
        return 0

    btn_idle, active_buttons = build_button_packets(cfg["panel_address"])
    tx_line_id = cfg["panel_address"]
    strict_crc = cfg["strict_crc"]
    strict_crc_consecutive_drops = 0
    strict_crc_warned = False
    rs485_diag = Rs485Diagnostics(window_size=200)

    buf = bytearray()
    last_published: dict = {}
    stable_filter = StableFilter(required_matches=2)
    is_main_screen = False
    current_mode_code: str | None = None
    rs485_online = False
    availability_published: str | None = None
    last_valid_frame_at = 0.0
    debug_logged_lines: set[int] = set()
    debug_crc_logged: set[int] = set()
    last_debug_status_byte: int | None = None
    last_debug_snapshot = None
    last_web_snapshot = None
    last_web_status_byte: int | None = None
    page_raw_payloads: dict[int, bytes] = {}
    button_pressed = False
    hw_alarm_active = False
    lcd_alarm_res = None
    last_numeric_tuv_target = 50
    last_op_state = ""
    last_op_result = ""
    last_web_stats_update = 0.0
    last_mqtt_stats_publish = 0.0
    last_stats_sig: tuple | None = None
    last_web_mqtt_online: bool | None = None
    seen_alt_headers: set[tuple[int, int]] = set()
    last_raw_dump_at = 0.0
    tx_stale_skip_streak = 0
    next_housekeeping_at = 0.0
    last_time_sync_check_at = 0.0
    last_user_activity_at = 0.0
    last_web_edit_mode = False
    single_done_msg = ""

    preset_ctrl = PresetModeController()
    param_write_ctrl = ParameterWriteController()
    service_read_ctrl = ServiceMenuReadController()
    time_sync_ctrl = TimeSyncController()
    manual_ctrl = ManualControlController()
    in_manual_mode = False
    manual_mode_entered_at: float | None = None
    manual_last_activity_at: float | None = None
    manual_feeder_started_at: float | None = None
    mqtt_disconnected_since: float | None = None
    confirmed_status_byte = 0
    last_manual_fan_pct: int | None = None
    time_sync_mode_tag = "manual"
    time_sync_wait_announced = False
    last_time_sync_done_at: float | None = None
    suppress_lcd_preview = False
    auto_params_pending = bool(cfg["auto_read_params_on_start"])
    auto_params_at = time.monotonic() + 35.0
    auto_time_sync_threshold = int(cfg["auto_time_sync_threshold_minutes"])
    drift_exceeded_since: float | None = None
    next_auto_time_sync_allowed = 0.0
    last_drift_check_at = 0.0
    nav_state = "IDLE"
    wait_until = 0.0
    press_count = 0
    release_count = 0
    return_retries = 0
    active_btn = None
    seen_temps: dict = {}
    pending_climate_mode = None
    power_cooldown_until = 0.0

    # Stav pro makro načítání parametrů menu (šipkou dolů)
    params_step = 0
    params_same_count = 0
    params_last_snapshot = None
    params_step_sent_at = 0.0
    PARAMS_MAX_STEPS = 30

    # Aktuální 4 řádky displeje + ověření stability (2 shodné snímky po sobě proti promíchání řádků)
    page_lines: dict[int, str] = {}
    prev_snapshot = None
    stable_snapshot = None
    stable_edit_mode = False

    refresh_interval = auto_refresh_minutes * 60 if auto_refresh_minutes > 0 else 0
    # První automatické načtení proběhne 15 s po startu, další každých auto_refresh_minutes minut
    next_auto_refresh = (time.monotonic() + 15.0) if refresh_interval > 0 else 0.0
    serial_retry_delay = 2.0

    def set_availability(online: bool, force: bool = False) -> None:
        nonlocal availability_published
        state = "online" if online else "offline"
        web_state.update(rs485_online=online, mqtt_online=mqtt_connected.is_set())
        if mqtt_connected.is_set() and (force or availability_published != state):
            client.publish(availability_topic, state, qos=1, retain=True)
            availability_published = state
            print(f"[MQTT] availability = {state}")

    def send(key: str, value, quiet: bool = False) -> None:
        if value is not None and last_published.get(key) != value:
            client.publish(f"{base_topic}/{key}", str(value), retain=True)
            last_published[key] = value
            if not key.endswith("_attributes"):
                web_state.set_value(key, value)
            if not quiet:
                print(f"[MQTT] {key} = {value}")

    def send_confirmed(key: str, value) -> bool:
        if value is None:
            return False
        if stable_filter.confirm(key, value):
            send(key, value)
            return True
        return False

    def republish_state(key: str) -> None:
        if key in last_published:
            client.publish(f"{base_topic}/{key}", str(last_published[key]), retain=True)

    def republish_param_state(param_key: str) -> None:
        republish_state(param_key)
        if param_key in ("pozadovana_teplota_kotle_ut", "nocni_korekce", "ekonomicka_korekce"):
            republish_state("zadana_teplota")
        elif param_key == "teplota_vypnuti_cerpadla_tuv":
            republish_state("teplota_vypnuti_cerpadla_tuv_num")
            republish_state("water_heater_mode")
        if is_temp_off_select_param(get_writable_param_spec(param_key)):
            republish_state(f"{param_key}_select")

    def publish_param_write_result(param_key: str, final_val: int | None, final_is_off: bool) -> None:
        nonlocal last_numeric_tuv_target
        spec = get_writable_param_spec(param_key)
        if param_key == "teplota_vypnuti_cerpadla_tuv":
            if final_is_off:
                send(param_key, tr["off_label"])
                send("teplota_vypnuti_cerpadla_tuv_num", "None")
                send("teplota_vypnuti_cerpadla_tuv_select", tr["off_label"])
                send("water_heater_mode", "off")
            elif final_val is not None:
                last_numeric_tuv_target = final_val
                send(param_key, f"{final_val} °C")
                send("teplota_vypnuti_cerpadla_tuv_num", final_val)
                send("teplota_vypnuti_cerpadla_tuv_select", f"{final_val} °C")
                send("water_heater_mode", "eco")
        elif spec is not None and spec.is_bool:
            send(param_key, "ON" if final_val else "OFF")
        elif is_temp_off_select_param(spec):
            send(param_key, "None" if final_is_off else final_val)
            if final_is_off:
                send(f"{param_key}_select", tr["off_label"])
            elif final_val is not None:
                send(f"{param_key}_select", f"{final_val} °C")
        elif param_key == "pozadovana_teplota_kotle_ut":
            if final_val is not None:
                send(param_key, final_val)
        else:
            send(param_key, 0 if final_is_off else final_val)

    def set_operation(state_code: str, detail: str = "", last_result: str | None = None) -> None:
        nonlocal last_op_state, last_op_result
        if last_result is not None:
            last_op_result = last_result
        label = tr["operation_states"].get(state_code, state_code)
        op_info = {
            "state": state_code,
            "label": label,
            "detail": detail,
            "last_result": last_op_result,
        }
        send("stav_operace", label)
        send("stav_operace_attributes", json.dumps(op_info, ensure_ascii=False))
        diag_msg = None
        if state_code != last_op_state or last_result is not None:
            diag_msg = f"{label}" + (f" – {detail}" if detail else "") + (f" | {last_result}" if last_result else "")
            last_op_state = state_code
        web_state.set_operation_update(op_info, diag_message=diag_msg)

    def publish_rs485_stats(force: bool = False) -> None:
        nonlocal last_web_stats_update, last_mqtt_stats_publish, last_stats_sig
        now_s = time.monotonic()
        need_web = force or (now_s - last_web_stats_update) >= 5.0
        if not need_web:
            return
        last_web_stats_update = now_s
        attrs = rs485_diag.to_attributes(strict_crc=strict_crc, connection=conn_label)
        web_state.update(rs485_stats=attrs)
        sig = (attrs["quality_pct"], attrs["frames_crc_err"], attrs["serial_reconnects"])
        if force or sig != last_stats_sig or (now_s - last_mqtt_stats_publish) >= 30.0:
            last_mqtt_stats_publish = now_s
            last_stats_sig = sig
            send("rs485_kvalita", attrs["quality_pct"])
            send("rs485_kvalita_attributes", json.dumps(attrs, ensure_ascii=False), quiet=not debug)

    def write_rs485(packet: bytes, is_button_press: bool) -> None:
        nonlocal button_pressed
        ser.write(packet)
        ser.flush()
        button_pressed = is_button_press
        rs485_diag.record_tx()

    def is_tx_nav_state() -> bool:
        if nav_state in (
                "SEND_SINGLE", "RELEASE_SINGLE",
                "SEND_HOME_START", "RELEASE_HOME_START",
                "SEND_UP", "RELEASE_UP",
                "SEND_HOME_END", "RELEASE_HOME_END",
                "PARAMS_SEND_HOME_START", "PARAMS_RELEASE_HOME_START",
                "PARAMS_SEND_DOWN", "PARAMS_RELEASE_DOWN",
        ):
            return True
        if nav_state == "PRESET_MODE":
            return "SEND" in preset_ctrl.state or "RELEASE" in preset_ctrl.state
        if nav_state == "PARAM_WRITE":
            return "SEND" in param_write_ctrl.state or "RELEASE" in param_write_ctrl.state
        if nav_state == "SERVICE_READ":
            return "SEND" in service_read_ctrl.state or "RELEASE" in service_read_ctrl.state
        if nav_state == "TIME_SYNC":
            return "SEND" in time_sync_ctrl.state or "RELEASE" in time_sync_ctrl.state
        if nav_state == "MANUAL_CTRL":
            return "SEND" in manual_ctrl.state or "RELEASE" in manual_ctrl.state
        return False

    def _drain_non_stop_commands() -> None:
        while True:
            try:
                cmd_queue.get_nowait()
            except queue.Empty:
                break

    def dequeue_next_command() -> None:
        nonlocal nav_state, active_btn, press_count, power_cooldown_until
        nonlocal pending_climate_mode, suppress_lcd_preview, next_auto_refresh
        nonlocal params_step, params_same_count, params_last_snapshot
        nonlocal next_auto_time_sync_allowed, last_user_activity_at
        nonlocal time_sync_mode_tag, time_sync_wait_announced
        nonlocal manual_last_activity_at

        if nav_state != "IDLE":
            return

        next_item = None
        if not priority_queue.empty():
            next_item = priority_queue.get_nowait()
        elif not cmd_queue.empty():
            next_item = cmd_queue.get_nowait()

        if next_item is not None:
            action, arg = next_item
            if arg != "auto":
                last_user_activity_at = time.monotonic()
            if action == "climate_mode" and arg == "off":
                _drain_non_stop_commands()
            elif action == "manual_mode" and arg is False:
                _drain_non_stop_commands()
            if in_manual_mode and action in (
                    "climate_mode",
                    "preset_mode",
                    "water_heater_on",
                    "climate_target_temp",
                    "set_param",
                    "synchronizovat_cas",
                    "nacist_teploty",
                    "nacist_parametry",
                    "nacist_servisni_parametry",
            ):
                msg = "Ruční ovládání je aktivní – nejprve ho ukončete."
                print(f"[RS485][SEC] Příkaz '{action}' zamítnut (aktivní ruční ovládání).")
                if action == "set_param":
                    republish_param_state(arg[0])
                elif action == "climate_target_temp":
                    republish_state("zadana_teplota")
                elif action == "water_heater_on":
                    republish_param_state("teplota_vypnuti_cerpadla_tuv")
                set_operation("idle", last_result=msg)
                return
            if action == "manual_mode":
                if arg and last_published.get("alarm") == "ON":
                    msg = "Aktivace ručního ovládání zamítnuta (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state("rucni_ovladani")
                    set_operation("idle", last_result=msg)
                elif manual_ctrl.start_mode(arg, is_main_screen, stable_snapshot, stable_edit_mode):
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    if arg:
                        manual_last_activity_at = time.monotonic()
                    suppress_lcd_preview = False
                    nav_state = "MANUAL_CTRL"
                    set_operation("manual_control", detail="ON" if arg else "OFF")
                else:
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    republish_state("rucni_ovladani")
                    set_operation("idle", last_result=manual_ctrl.last_message)
            elif action == "manual_toggle":
                dev, want_on = arg
                tkey = ManualControlController.DEVICE_KEYS[dev]
                if want_on and last_published.get("alarm") == "ON":
                    msg = f"Zapnutí ručního zařízení '{dev}' zamítnuto (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state(tkey)
                    set_operation("idle", last_result=msg)
                elif manual_ctrl.start_toggle(dev, want_on, in_manual_mode, confirmed_status_byte):
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    manual_last_activity_at = time.monotonic()
                    nav_state = "MANUAL_CTRL"
                    set_operation("manual_control", detail=f"{dev}={'ON' if want_on else 'OFF'}")
                else:
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    republish_state(tkey)
                    set_operation("idle", last_result=manual_ctrl.last_message)
            elif action == "manual_fan_speed":
                if last_published.get("alarm") == "ON":
                    msg = "Změna ručních otáček ventilátoru zamítnuta (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state("rucni_otacky_ventilatoru")
                    set_operation("idle", last_result=msg)
                elif manual_ctrl.start_fan_speed(arg, in_manual_mode, confirmed_status_byte, stable_snapshot):
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    manual_last_activity_at = time.monotonic()
                    nav_state = "MANUAL_CTRL"
                    set_operation("manual_control", detail=f"fan={arg}%")
                else:
                    print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                    republish_state("rucni_otacky_ventilatoru")
                    set_operation("idle", last_result=manual_ctrl.last_message)
            elif action == "climate_mode":
                if arg == "heat" and last_published.get("alarm") == "ON":
                    msg = "Zapnutí kotle (climate_mode=heat) zamítnuto (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state("climate_mode")
                    set_operation("idle", last_result=msg)
                else:
                    pending_climate_mode = arg
            elif action == "preset_mode":
                if last_published.get("alarm") == "ON":
                    msg = "Přepnutí pracovního režimu zamítnuto (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state("rezim")
                    set_operation("idle", last_result=msg)
                elif preset_ctrl.start(arg, is_main_screen, current_mode_code or last_published.get("rezim_kod")):
                    print(f"[RS485] Climate: {preset_ctrl.last_message}")
                    nav_state = "PRESET_MODE"
                    set_operation("switching_mode", detail=str(arg))
                else:
                    print(f"[RS485] Climate: {preset_ctrl.last_message}")
                    set_operation("idle", last_result=preset_ctrl.last_message)
            elif action == "water_heater_on":
                if last_published.get("water_heater_mode") == "eco":
                    msg = "Bojler TUV je už aktivní (eco), přeskakuji."
                    print(f"[RS485] {msg}")
                    set_operation("idle", last_result=msg)
                elif last_published.get("alarm") == "ON":
                    msg = "Zapnutí bojleru TUV zamítnuto (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_param_state("teplota_vypnuti_cerpadla_tuv")
                    set_operation("idle", last_result=msg)
                elif param_write_ctrl.start(
                        "teplota_vypnuti_cerpadla_tuv",
                        last_numeric_tuv_target,
                        is_main_screen,
                ):
                    print(f"[RS485] Bojler TUV: {param_write_ctrl.last_message}")
                    nav_state = "PARAM_WRITE"
                    set_operation(
                        "writing_param",
                        detail=f"teplota_vypnuti_cerpadla_tuv={last_numeric_tuv_target}",
                    )
                else:
                    print(f"[RS485] Bojler TUV: {param_write_ctrl.last_message}")
                    republish_param_state("teplota_vypnuti_cerpadla_tuv")
                    set_operation("idle", last_result=param_write_ctrl.last_message)
            elif action == "climate_target_temp":
                requested_temp = int(arg)
                if last_published.get("alarm") == "ON":
                    msg = "Změna cílové teploty climate zamítnuta (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_state("zadana_teplota")
                    set_operation("idle", last_result=msg)
                else:
                    param_key, param_val, reason = resolve_climate_target_write(
                        requested_temp,
                        mode_code=last_published.get("rezim_kod"),
                        effective_tzad=last_published.get("zadana_teplota"),
                        base_temp=last_published.get("pozadovana_teplota_kotle_ut"),
                        night_corr=last_published.get("nocni_korekce"),
                        eco_corr=last_published.get("ekonomicka_korekce"),
                        dhw_priority=(last_published.get("priorita_tuv") == "ON"),
                    )
                    print(f"[RS485] Climate teplota: {reason}")
                    if param_write_ctrl.start(param_key, param_val, is_main_screen):
                        print(f"[RS485] Zápis parametru: {param_write_ctrl.last_message}")
                        nav_state = "PARAM_WRITE"
                        set_operation("writing_param", detail=f"{param_key}={param_val}")
                    else:
                        print(f"[RS485] Zápis parametru: {param_write_ctrl.last_message}")
                        republish_param_state(param_key)
                        republish_state("zadana_teplota")
                        set_operation("idle", last_result=param_write_ctrl.last_message)
            elif action == "set_param":
                param_key, target_val = arg
                if last_published.get("alarm") == "ON":
                    msg = f"Zápis parametru '{param_key}' zamítnut (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    republish_param_state(param_key)
                    set_operation("idle", last_result=msg)
                elif param_write_ctrl.start(param_key, target_val, is_main_screen):
                    print(f"[RS485] Zápis parametru: {param_write_ctrl.last_message}")
                    nav_state = "PARAM_WRITE"
                    spec_d = get_writable_param_spec(param_key)
                    if spec_d is not None and spec_d.is_bool:
                        t_lbl = "ANO" if target_val else "NE"
                    elif spec_d is not None and spec_d.allow_off and target_val == 0:
                        t_lbl = "VYP"
                    else:
                        t_lbl = target_val
                    set_operation("writing_param", detail=f"{param_key}={t_lbl}")
                else:
                    print(f"[RS485] Zápis parametru: {param_write_ctrl.last_message}")
                    republish_param_state(param_key)
                    set_operation("idle", last_result=param_write_ctrl.last_message)
            elif action == "synchronizovat_cas":
                if last_time_sync_done_at is not None and (time.monotonic() - last_time_sync_done_at) < 15.0:
                    print("[RS485] Synchronizace času: přeskočeno (právě dokončeno).")
                    return
                if last_published.get("alarm") == "ON":
                    msg = "Synchronizace času zamítnuta (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    if arg == "auto":
                        next_auto_time_sync_allowed = time.monotonic() + AUTO_TIME_SYNC_RETRY_COOLDOWN
                    set_operation("idle", last_result=msg)
                elif time_sync_ctrl.start(
                        is_main_screen,
                        wait_for_minute_boundary=True,
                        initial_drift_minutes=last_published.get("odchylka_casu_kotle"),
                ):
                    time_sync_active.set()
                    time_sync_mode_tag = "auto" if arg == "auto" else "manual"
                    time_sync_wait_announced = False
                    suppress_lcd_preview = (arg == "auto")
                    nav_state = "TIME_SYNC"
                    if time_sync_ctrl.state == "WAIT_SYNC_WINDOW":
                        set_operation("waiting_time_sync", detail=time_sync_mode_tag)
                    else:
                        print(f"[RS485] Synchronizace času: {time_sync_ctrl.last_message}")
                        set_operation("syncing_time", detail=time_sync_mode_tag)
            elif action == "nacist_teploty":
                seen_temps.clear()
                press_count = 0
                suppress_lcd_preview = (arg == "auto")
                if refresh_interval > 0:
                    next_auto_refresh = time.monotonic() + refresh_interval
                if is_main_screen:
                    nav_state = "SEND_UP"
                    set_operation("reading_temps", detail="auto" if arg == "auto" else "manual")
                elif arg != "auto":
                    nav_state = "SEND_HOME_START"
                    set_operation("reading_temps", detail="manual")
                else:
                    suppress_lcd_preview = False
            elif action == "nacist_parametry":
                print("[RS485] Makro: spouštím načítání parametrů kotle...")
                seen_temps.clear()
                params_step = 0
                params_same_count = 0
                params_last_snapshot = None
                press_count = 0
                suppress_lcd_preview = (arg == "auto")
                set_operation("reading_params", detail="auto" if arg == "auto" else "manual")
                if is_main_screen:
                    nav_state = "PARAMS_SEND_DOWN"
                else:
                    nav_state = "PARAMS_SEND_HOME_START"
            elif action == "nacist_servisni_parametry":
                if last_published.get("alarm") == "ON":
                    msg = "Načítání servisních parametrů zamítnuto (aktivní alarm kotle)."
                    print(f"[RS485][SEC] {msg}")
                    set_operation("idle", last_result=msg)
                elif service_read_ctrl.start(is_main_screen):
                    print(f"[RS485] Servisní menu: {service_read_ctrl.last_message}")
                    suppress_lcd_preview = False
                    nav_state = "SERVICE_READ"
                    set_operation("reading_service_params", detail="manual")
            elif action in active_buttons:
                if action == "zap_vyp":
                    if not in_manual_mode and time.monotonic() < power_cooldown_until:
                        print("[RS485] Ochranná prodleva vypínače aktivní, přeskakuji stisk.")
                    else:
                        active_btn = (tr["buttons"][action], active_buttons[action][1])
                        press_count = 0
                        if not in_manual_mode:
                            power_cooldown_until = time.monotonic() + POWER_COOLDOWN_SECONDS
                        nav_state = "SEND_SINGLE"
                        set_operation("button_press", detail=action)
                else:
                    active_btn = (tr["buttons"][action], active_buttons[action][1])
                    press_count = 0
                    nav_state = "SEND_SINGLE"
                    set_operation("button_press", detail=action)

        if (
                nav_state == "IDLE"
                and pending_climate_mode is not None
                and not in_manual_mode
                and time.monotonic() >= power_cooldown_until
        ):
            current_state = last_published.get("kotel_zapnuty")
            if pending_climate_mode == "heat" and last_published.get("alarm") == "ON":
                msg = "Zapnutí kotle (climate_mode=heat) zamítnuto (aktivní alarm kotle)."
                print(f"[RS485][SEC] {msg}")
                republish_state("climate_mode")
                set_operation("idle", last_result=msg)
            elif current_state is None or not is_main_screen:
                print(
                    "[RS485] Climate: stav kotle není potvrzen na hlavní obrazovce, "
                    "přeskakuji bezpečně přepnutí."
                )
            else:
                current_on = current_state == "ON"
                want_on = pending_climate_mode == "heat"
                if current_on != want_on:
                    active_btn = (tr["buttons"]["zap_vyp"], active_buttons["zap_vyp"][1])
                    press_count = 0
                    power_cooldown_until = time.monotonic() + POWER_COOLDOWN_SECONDS
                    nav_state = "SEND_SINGLE"
                    set_operation("button_press", detail="zap_vyp")
                else:
                    print(f"[RS485] Climate: kotel už je ve stavu {pending_climate_mode}, přeskakuji.")
            pending_climate_mode = None

    def parse_menu_page(snapshot: tuple[str, str, str, str]) -> None:
        nonlocal last_numeric_tuv_target
        for key, value in parse_menu_values(snapshot, tr).items():
            send(key, value)
            if key == "teplota_vypnuti_cerpadla_tuv":
                num_val = extract_numeric_param_value(key, value)
                if num_val is not None:
                    last_numeric_tuv_target = num_val
                    send("teplota_vypnuti_cerpadla_tuv_num", num_val)
                    send("water_heater_mode", "eco")
                else:
                    send("teplota_vypnuti_cerpadla_tuv_num", "None")
                    send("water_heater_mode", "off")
            spec = get_writable_param_spec(key)
            if is_temp_off_select_param(spec):
                sel_num = extract_numeric_param_value(key, value)
                if sel_num is None:
                    send(f"{key}_select", tr["off_label"])
                elif spec.min_val <= sel_num <= spec.max_val:
                    send(f"{key}_select", f"{sel_num} °C")

    def publish_combined_alarm() -> None:
        if lcd_alarm_res is not None and lcd_alarm_res.active:
            send("alarm", "ON")
            send("alarm_typ", tr["alarm_types"].get(lcd_alarm_res.code, lcd_alarm_res.code))
            send("porucha_cidla", "ON" if lcd_alarm_res.sensor_fault else "OFF")
            send(
                "porucha_cidla_detail",
                tr["sensor_faults"].get(lcd_alarm_res.sensor_code, lcd_alarm_res.sensor_code),
            )
            attrs_json = json.dumps(
                {
                    "code": lcd_alarm_res.code,
                    "sensor": lcd_alarm_res.sensor_code,
                    "raw_text": lcd_alarm_res.raw_text,
                },
                ensure_ascii=False,
            )
            send("alarm_attributes", attrs_json)
        elif hw_alarm_active:
            send("alarm", "ON")
            send("alarm_typ", tr["alarm_types"]["generic_alarm"])
            send("porucha_cidla", "OFF")
            send("porucha_cidla_detail", tr["sensor_faults"]["none"])
            attrs_json = json.dumps(
                {
                    "code": "generic_alarm",
                    "sensor": "none",
                    "raw_text": "HW_ALARM_LED",
                },
                ensure_ascii=False,
            )
            send("alarm_attributes", attrs_json)
        elif lcd_alarm_res is not None:
            send("alarm", "OFF")
            send("alarm_typ", tr["alarm_types"]["none"])
            send("porucha_cidla", "OFF")
            send("porucha_cidla_detail", tr["sensor_faults"]["none"])
            attrs_json = json.dumps(
                {
                    "code": "none",
                    "sensor": "none",
                    "raw_text": "",
                },
                ensure_ascii=False,
            )
            send("alarm_attributes", attrs_json)

    def update_climate_states() -> None:
        is_on = last_published.get("kotel_zapnuty")
        if is_on is None:
            return
        if is_on == "OFF":
            send("climate_mode", "off")
            send("climate_action", "off")
        else:
            send("climate_mode", "heat")
            vent_on = last_published.get("ventilator") == "ON"
            stav = str(last_published.get("stav_kotle", ""))
            is_heating = vent_on or is_boiler_heating_state(stav)
            send("climate_action", "heating" if is_heating else "idle")

    def update_manual_control_states() -> None:
        nonlocal in_manual_mode, last_manual_fan_pct
        nonlocal manual_mode_entered_at, manual_last_activity_at, manual_feeder_started_at
        was_manual = in_manual_mode
        if is_main_screen or not stable_edit_mode:
            in_manual_mode = False
        elif stable_snapshot is not None:
            in_manual_mode = is_manual_control_page(stable_snapshot)
        now_m = time.monotonic()
        if in_manual_mode and not was_manual:
            manual_mode_entered_at = now_m
            manual_last_activity_at = now_m
        elif not in_manual_mode:
            manual_mode_entered_at = None
            manual_last_activity_at = None
            manual_feeder_started_at = None
        feeder_manual_on = in_manual_mode and bool(confirmed_status_byte & STATUS_BIT_FEEDER)
        if feeder_manual_on:
            if manual_feeder_started_at is None:
                manual_feeder_started_at = now_m
        else:
            manual_feeder_started_at = None
        send("rucni_ovladani", "ON" if in_manual_mode else "OFF")
        send("rucni_podavac", "ON" if feeder_manual_on else "OFF")
        send("rucni_ventilator", "ON" if (in_manual_mode and (confirmed_status_byte & STATUS_BIT_FAN)) else "OFF")
        send("rucni_cerpadlo", "ON" if (in_manual_mode and (confirmed_status_byte & STATUS_BIT_CH_PUMP)) else "OFF")
        if in_manual_mode and (confirmed_status_byte & STATUS_BIT_FAN) and stable_snapshot is not None:
            pct = parse_manual_fan_speed(stable_snapshot)
            if pct is not None:
                last_manual_fan_pct = pct
                send("rucni_otacky_ventilatoru", pct)

    auto_info = f"každých {auto_refresh_minutes} min" if refresh_interval > 0 else "vypnuto"
    debug_info = "ZAPNUT" if debug else "vypnut"
    raw_btn_info = "povolena" if cfg["allow_raw_buttons"] else "zakázána"
    write_info = "povolen" if cfg["allow_parameter_write"] else "zakázán"
    svc_write_info = "povolen" if cfg["allow_service_write"] else "zakázán"
    manual_ctrl_info = "povoleno" if cfg["allow_manual_control"] else "zakázáno"
    crc_info = "přísné" if strict_crc else "pasivní (debug)"
    auto_params_info = "zapnuto" if auto_params_pending else "vypnuto"
    time_sync_info = f"práh {auto_time_sync_threshold} min" if auto_time_sync_threshold > 0 else "jen ručně"
    print(
        f"Kovarson Panda v{ADDON_VERSION} -> MQTT běží na {conn_label} ({cfg['baud_rate']} baud), "
        f"adresa panelu: {tx_line_id}, CRC-8: {crc_info}, "
        f"auto-načítání teplot: {auto_info}, auto-parametry po startu: {auto_params_info}, "
        f"auto-sync času: {time_sync_info}, "
        f"surová tlačítka: {raw_btn_info}, zápis parametrů: {write_info}, "
        f"zápis servisních parametrů: {svc_write_info}, ruční ovládání: {manual_ctrl_info}, debug: {debug_info}"
    )
    update_manual_control_states()
    set_operation("idle")
    publish_rs485_stats(force=True)

    try:
        while not stop_event.is_set():
            now = time.monotonic()

            # Otevření / znovupřipojení sériového portu (nebo TCP/RFC2217 URL) s backoffem
            if ser is None or not ser.is_open:
                try:
                    ser = open_serial_connection(cfg)
                    serial_retry_delay = 2.0
                    tx_stale_skip_streak = 0
                    strict_crc_consecutive_drops = 0
                    buf.clear()
                    stable_filter.reset()
                    print(f"[RS485] Spojení {conn_label} otevřeno.")
                except (serial.SerialException, OSError) as exc:
                    if rs485_online:
                        rs485_online = False
                        set_availability(False)
                    print(f"[RS485] Nelze otevřít {conn_label} ({exc}), další pokus za {int(serial_retry_delay)} s...")
                    if stop_event.wait(serial_retry_delay):
                        break
                    serial_retry_delay = min(serial_retry_delay * 2.0, 30.0)
                    continue

            # Vedlejší úlohy spouštíme jen mezi rámci (nikdy uprostřed příjmu bajtů rámce!)
            if not buf:
                if nav_state == "WAIT_HOME" and now >= wait_until:
                    press_count = 0
                    nav_state = "SEND_UP"
                elif nav_state == "SINGLE_COOLDOWN" and now >= wait_until:
                    nav_state = "IDLE"
                    suppress_lcd_preview = False
                    set_operation("idle", last_result=single_done_msg)
                elif nav_state == "WAIT_DATA" and (len(seen_temps) >= 4 or now >= wait_until):
                    press_count = 0
                    return_retries = 0
                    nav_state = "SEND_HOME_END"
                elif nav_state == "PARAMS_WAIT_HOME" and now >= wait_until:
                    press_count = 0
                    params_step = 0
                    params_same_count = 0
                    params_last_snapshot = None
                    nav_state = "PARAMS_SEND_DOWN"
                elif nav_state == "PARAMS_WAIT_PAGE":
                    early_ready = (
                            stable_snapshot is not None
                            and stable_snapshot != params_last_snapshot
                            and now >= params_step_sent_at + 0.35
                    )
                    if now >= wait_until or early_ready:
                        current_snap = stable_snapshot if stable_snapshot is not None else prev_snapshot
                        if debug:
                            print(f"[DEBUG][PARAMS] Krok {params_step + 1}: {current_snap}")
                        if stable_snapshot is not None:
                            parse_menu_page(stable_snapshot)

                        if current_snap is not None and current_snap == params_last_snapshot:
                            params_same_count += 1
                        elif current_snap is not None:
                            params_same_count = 0
                            params_last_snapshot = current_snap
                            params_step += 1
                        else:
                            params_same_count += 1

                        if stable_edit_mode:
                            print(
                                "[RS485][SEC] Makro načítání parametrů: detekován neočekávaný editační režim, ruším a vracím DOMŮ.")
                            press_count = 0
                            return_retries = 0
                            nav_state = "SEND_HOME_END"
                        else:
                            # Konec menu po návratu na hlavní obrazovku nebo po 3 stejných stránkách za sebou
                            if (params_step > 1 and is_main_screen) or (params_same_count >= 3) or (
                                    params_step >= PARAMS_MAX_STEPS):
                                summary_msg = f"Načítání parametrů dokončeno ({params_step} stránek)."
                                print(f"[RS485] Makro: {summary_msg}")
                                if is_main_screen:
                                    nav_state = "IDLE"
                                    suppress_lcd_preview = False
                                    set_operation("idle", last_result=summary_msg)
                                else:
                                    press_count = 0
                                    return_retries = 0
                                    nav_state = "SEND_HOME_END"
                            else:
                                press_count = 0
                                nav_state = "PARAMS_SEND_DOWN"
                elif nav_state == "VERIFY_HOME":
                    if is_main_screen:
                        nav_state = "IDLE"
                        suppress_lcd_preview = False
                        set_operation("idle", last_result="Dokončeno")
                    elif now >= wait_until:
                        if return_retries < 4:
                            return_retries += 1
                            press_count = 0
                            print(f"[RS485] Makro: displej se nevrátil, opakuji DOMŮ ({return_retries}/4)...")
                            nav_state = "SEND_HOME_END"
                        else:
                            msg = "Nepodařilo se potvrdit návrat na hlavní obrazovku."
                            print(f"[RS485] Makro: {msg}")
                            nav_state = "IDLE"
                            suppress_lcd_preview = False
                            set_operation("idle", last_result=msg)
                elif nav_state == "PRESET_MODE":
                    preset_outcome = preset_ctrl.tick(
                        now,
                        is_main_screen,
                        current_mode_code or last_published.get("rezim_kod"),
                    )
                    if preset_outcome is not None:
                        if preset_ctrl.last_message:
                            print(f"[RS485] Climate: {preset_ctrl.last_message}")
                        nav_state = "IDLE"
                        suppress_lcd_preview = False
                        if current_mode_code:
                            send("rezim_kod", current_mode_code)
                            send("rezim", tr["mode_names"].get(current_mode_code.upper(), current_mode_code))
                        if preset_outcome == "aborted":
                            republish_state("rezim")
                        set_operation("idle", last_result=preset_ctrl.last_message)
                elif nav_state == "PARAM_WRITE":
                    write_outcome = param_write_ctrl.tick(
                        now, is_main_screen, stable_snapshot, tr, edit_mode=stable_edit_mode
                    )
                    if write_outcome is not None:
                        pkey = param_write_ctrl.last_param_key
                        if param_write_ctrl.last_message:
                            print(f"[RS485] Zápis parametru: {param_write_ctrl.last_message}")
                        if write_outcome == "done" and pkey:
                            publish_param_write_result(pkey, param_write_ctrl.final_value,
                                                       param_write_ctrl.final_is_off)
                        elif write_outcome == "aborted" and pkey:
                            republish_param_state(pkey)
                        nav_state = "IDLE"
                        suppress_lcd_preview = False
                        set_operation("idle", last_result=param_write_ctrl.last_message)
                elif nav_state == "SERVICE_READ":
                    svc_outcome = service_read_ctrl.tick(
                        now,
                        is_main_screen,
                        stable_snapshot,
                        on_page=parse_menu_page,
                        edit_mode=stable_edit_mode,
                    )
                    if svc_outcome is not None:
                        if service_read_ctrl.last_message:
                            print(f"[RS485] Servisní menu: {service_read_ctrl.last_message}")
                        nav_state = "IDLE"
                        suppress_lcd_preview = False
                        set_operation("idle", last_result=service_read_ctrl.last_message)
                elif nav_state == "TIME_SYNC":
                    prev_sync_state = time_sync_ctrl.state
                    sync_outcome = time_sync_ctrl.tick(
                        now,
                        is_main_screen,
                        stable_snapshot,
                        datetime.now(local_tz),
                        edit_mode=stable_edit_mode,
                    )
                    if sync_outcome is not None:
                        time_sync_active.clear()
                        if sync_outcome == "done":
                            last_time_sync_done_at = now
                        if time_sync_ctrl.last_message:
                            print(f"[RS485] Synchronizace času: {time_sync_ctrl.last_message}")
                        cooldown = AUTO_TIME_SYNC_SUCCESS_COOLDOWN if sync_outcome == "done" else AUTO_TIME_SYNC_RETRY_COOLDOWN
                        next_auto_time_sync_allowed = now + cooldown
                        drift_exceeded_since = None
                        nav_state = "IDLE"
                        suppress_lcd_preview = False
                        set_operation("idle", last_result=time_sync_ctrl.last_message)
                    elif (
                            time_sync_ctrl.state == "WAIT_SYNC_WINDOW"
                            and not time_sync_wait_announced
                            and time_sync_ctrl.commit_dt is not None
                    ):
                        time_sync_wait_announced = True
                        commit_str = time_sync_ctrl.commit_dt.strftime("%H:%M:00")
                        print(f"[RS485] Synchronizace času: {time_sync_ctrl.last_message}")
                        set_operation("waiting_time_sync", detail=f"{time_sync_mode_tag} ({commit_str})")
                    elif prev_sync_state == "WAIT_SYNC_WINDOW" and time_sync_ctrl.state != "WAIT_SYNC_WINDOW":
                        commit_str = (
                            time_sync_ctrl.commit_dt.strftime("%H:%M:00")
                            if time_sync_ctrl.commit_dt
                            else time_sync_mode_tag
                        )
                        print(f"[RS485] Synchronizace času: {time_sync_ctrl.last_message}")
                        set_operation("syncing_time", detail=f"{time_sync_mode_tag} ({commit_str})")
                elif nav_state == "MANUAL_CTRL":
                    manual_outcome = manual_ctrl.tick(
                        now,
                        is_main_screen,
                        stable_snapshot,
                        stable_edit_mode,
                        confirmed_status_byte,
                    )
                    if manual_outcome is not None:
                        if manual_ctrl.last_message:
                            print(f"[RS485] Ruční ovládání: {manual_ctrl.last_message}")
                        if manual_ctrl.final_fan_pct is not None:
                            last_manual_fan_pct = manual_ctrl.final_fan_pct
                            send("rucni_otacky_ventilatoru", manual_ctrl.final_fan_pct)
                        update_manual_control_states()
                        if manual_outcome == "aborted" and manual_ctrl.last_target_key:
                            republish_state(manual_ctrl.last_target_key)
                        nav_state = "IDLE"
                        set_operation("idle", last_result=manual_ctrl.last_message)

                # Pokud čeká automatická synchronizace času ještě na hlavní obrazovce před :00,
                # ruční příkaz uživatele má přednost a automatickou synchronizaci odloží.
                if (
                        nav_state == "TIME_SYNC"
                        and time_sync_ctrl.state == "WAIT_SYNC_WINDOW"
                        and suppress_lcd_preview
                        and (not priority_queue.empty() or not cmd_queue.empty())
                ):
                    print("[RS485] Odkládám čekající automatickou synchronizaci času kvůli ručnímu příkazu.")
                    time_sync_ctrl.reset()
                    time_sync_active.clear()
                    nav_state = "IDLE"
                    suppress_lcd_preview = False
                    set_operation("idle")

                # Okamžité vyjmutí příkazu z fronty mimo kritické TX okno RS485
                if nav_state == "IDLE" and (
                        not priority_queue.empty() or not cmd_queue.empty() or pending_climate_mode is not None
                ):
                    dequeue_next_command()

                if now >= next_housekeeping_at:
                    next_housekeeping_at = now + 0.1

                    cur_mqtt_online = mqtt_connected.is_set()
                    if cur_mqtt_online:
                        mqtt_disconnected_since = None
                    elif mqtt_disconnected_since is None:
                        mqtt_disconnected_since = now
                    if cur_mqtt_online != last_web_mqtt_online:
                        last_web_mqtt_online = cur_mqtt_online
                        web_state.update(mqtt_online=cur_mqtt_online)

                    # Bezpečnostní watchdog pro ruční ovládání (podavač, výpadek MQTT, dlouhá nečinnost)
                    if in_manual_mode and nav_state == "IDLE" and priority_queue.empty():
                        if (
                                manual_feeder_started_at is not None
                                and (now - manual_feeder_started_at) >= MANUAL_FEEDER_MAX_SECONDS
                        ):
                            print(
                                f"[RS485][SEC] Bezpečnostní watchdog: ruční podavač běžel déle než "
                                f"{int(MANUAL_FEEDER_MAX_SECONDS)} s, automaticky vypínám."
                            )
                            manual_feeder_started_at = now
                            try:
                                priority_queue.put_nowait(("manual_toggle", ("feeder", False)))
                            except queue.Full:
                                pass
                        elif (
                                mqtt_disconnected_since is not None
                                and (now - mqtt_disconnected_since) >= MANUAL_MQTT_DISCONNECT_GRACE_SECONDS
                        ):
                            print(
                                f"[RS485][SEC] Výpadek MQTT během ručního ovládání (>{int(MANUAL_MQTT_DISCONNECT_GRACE_SECONDS)} s), "
                                "automaticky ukončuji ruční režim."
                            )
                            mqtt_disconnected_since = now
                            try:
                                priority_queue.put_nowait(("manual_mode", False))
                            except queue.Full:
                                pass
                        elif (
                                manual_last_activity_at is not None
                                and (now - manual_last_activity_at) >= MANUAL_MODE_IDLE_TIMEOUT_SECONDS
                        ):
                            print(
                                f"[RS485][SEC] Bezpečnostní watchdog: ruční ovládání bez aktivity déle než "
                                f"{int(MANUAL_MODE_IDLE_TIMEOUT_SECONDS)} s, automaticky ukončuji."
                            )
                            manual_last_activity_at = now
                            try:
                                priority_queue.put_nowait(("manual_mode", False))
                            except queue.Full:
                                pass

                    with rejected_params_lock:
                        pending_rejects = list(rejected_params)
                        rejected_params.clear()
                    for rkey in pending_rejects:
                        republish_param_state(rkey)

                    if need_state_resync.is_set() and mqtt_connected.is_set():
                        need_state_resync.clear()
                        set_availability(rs485_online, force=True)
                        for k, v in list(last_published.items()):
                            client.publish(f"{base_topic}/{k}", str(v), retain=True)
                    elif need_availability_sync.is_set():
                        need_availability_sync.clear()
                        set_availability(rs485_online, force=True)

                    if rs485_online and (now - last_valid_frame_at) > RS485_OFFLINE_TIMEOUT:
                        rs485_online = False
                        set_availability(False)
                        print("[RS485] Varování: více než 60 s bez platného rámce, označuji zařízení jako offline.")

                    publish_rs485_stats(force=False)

                    # Periodická aktualizace odchylky času kotle (i když se minuta kotle nezměnila)
                    if (
                            now - last_drift_check_at) >= 5.0 and rs485_online and is_main_screen and "cas_kotle" in last_published:
                        last_drift_check_at = now
                        now_dt_check = datetime.now(local_tz)
                        drift = compute_clock_drift_minutes(last_published["cas_kotle"], now_dt_check)
                        if drift is not None:
                            send("odchylka_casu_kotle", drift)

                    # Automatická synchronizace času kotle při trvalé odchylce >= práh (max 1× za sekundu)
                    user_quiet = (now - last_user_activity_at) >= USER_ACTIVITY_QUIET_SECONDS
                    if (
                            auto_time_sync_threshold > 0
                            and rs485_online
                            and nav_state == "IDLE"
                            and not in_manual_mode
                            and (now - last_time_sync_check_at) >= 1.0
                    ):
                        last_time_sync_check_at = now
                        now_dt_sync = datetime.now(local_tz)
                        cur_drift = last_published.get("odchylka_casu_kotle")
                        expected_day = tr["day_names"].get(DAY_KEYS_ORDER[now_dt_sync.weekday()])
                        day_mismatch = (
                                "den_v_tydnu" in last_published
                                and last_published["den_v_tydnu"] != expected_day
                        )
                        needs_sync = (
                                             isinstance(cur_drift, int) and abs(cur_drift) >= auto_time_sync_threshold
                                     ) or day_mismatch
                        if not needs_sync or not user_quiet or not is_main_screen:
                            drift_exceeded_since = None
                        elif cmd_queue.empty():
                            if drift_exceeded_since is None:
                                drift_exceeded_since = now
                            elif (
                                    (now - drift_exceeded_since) >= AUTO_TIME_SYNC_CONFIRM_SECONDS
                                    and now >= next_auto_time_sync_allowed
                                    and last_published.get("alarm") != "ON"
                            ):
                                print(
                                    f"[AUTO] Odchylka času kotle ({cur_drift} min, nesoulad dne: {day_mismatch}) "
                                    f"překročila práh {auto_time_sync_threshold} min, spouštím synchronizaci..."
                                )
                                try:
                                    cmd_queue.put_nowait(("synchronizovat_cas", "auto"))
                                except queue.Full:
                                    pass
                                drift_exceeded_since = None

                    # Jednorázové automatické načtení parametrů kotle po startu
                    if (
                            auto_params_pending
                            and now >= auto_params_at
                            and nav_state == "IDLE"
                            and not in_manual_mode
                            and cmd_queue.empty()
                            and rs485_online
                    ):
                        if not user_quiet:
                            auto_params_at = last_user_activity_at + USER_ACTIVITY_QUIET_SECONDS
                        elif last_published.get("alarm") == "ON" or not is_main_screen:
                            auto_params_at = now + 60.0
                        else:
                            print("[AUTO] Spouštím jednorázové načtení parametrů kotle po startu...")
                            try:
                                cmd_queue.put_nowait(("nacist_parametry", "auto"))
                            except queue.Full:
                                pass
                            auto_params_pending = False

                    # Plánovač automatického načítání teplot (s pojistkou proti rušení menu a při aktivním alarmu)
                    if (
                            refresh_interval > 0
                            and now >= next_auto_refresh
                            and nav_state == "IDLE"
                            and not in_manual_mode
                            and cmd_queue.empty()
                    ):
                        if not user_quiet:
                            next_auto_refresh = last_user_activity_at + USER_ACTIVITY_QUIET_SECONDS
                        elif last_published.get("alarm") == "ON":
                            print("[AUTO] Aktivní alarm kotle, odkládám automatické načítání teplot o 60 s.")
                            next_auto_refresh = now + 60.0
                        elif is_main_screen and rs485_online:
                            print(
                                f"[AUTO] Spouštím automatické načtení teplot (další za {auto_refresh_minutes} min)...")
                            try:
                                cmd_queue.put_nowait(("nacist_teploty", "auto"))
                            except queue.Full:
                                pass
                            next_auto_refresh = now + refresh_interval
                        elif rs485_online:
                            print("[AUTO] Displej není na hlavní obrazovce (někdo je v menu), odkládám o 60 s.")
                            next_auto_refresh = now + 60.0

            try:
                b = ser.read(1)
            except (serial.SerialException, OSError) as exc:
                print(f"[RS485] Chyba čtení ze sériového portu ({exc}), restartuji připojení...")
                try:
                    ser.close()
                except OSError:
                    pass
                ser = None
                nav_state = "IDLE"
                preset_ctrl.reset()
                param_write_ctrl.reset()
                service_read_ctrl.reset()
                time_sync_ctrl.reset()
                time_sync_active.clear()
                manual_ctrl.reset()
                in_manual_mode = False
                confirmed_status_byte = 0
                suppress_lcd_preview = False
                button_pressed = False
                is_main_screen = False
                current_mode_code = None
                prev_snapshot = None
                stable_snapshot = None
                stable_edit_mode = False
                update_manual_control_states()
                tx_stale_skip_streak = 0
                buf.clear()
                stable_filter.reset()
                rs485_diag.record_reconnect()
                publish_rs485_stats(force=True)
                set_operation("idle", last_result="Chyba čtení RS485")
                if rs485_online:
                    rs485_online = False
                    set_availability(False)
                continue

            if not b:
                continue
            buf.extend(b)

            if len(buf) >= 19 and buf[-19] == 0xaa and buf[-1] == 0x00:
                frame = bytes(buf[-19:])
                line_id = frame[1]
                is_std_header = 0 <= line_id <= 5 and frame[3] == (0x90 + line_id)
                accepted = False
                is_alt_mode = False
                crc_checked = False
                crc_ok = False
                calc_full = 0
                calc_no_sync = 0

                if is_std_header:
                    if strict_crc:
                        crc_ok, calc_full, calc_no_sync = verify_incoming_frame_crc(frame)
                        rs485_diag.record_frame(crc_ok)
                        crc_checked = True
                        if not crc_ok:
                            strict_crc_consecutive_drops += 1
                            if strict_crc_consecutive_drops >= 50 and not strict_crc_warned:
                                strict_crc_warned = True
                                print(
                                    "[RS485] Varování: 50 po sobě jdoucích rámců neprošlo kontrolou CRC-8. "
                                    "Pokud se doplněk nepřipojí (jiná revize firmware), zkuste nastavit strict_crc: false."
                                )
                            web_state.append_diag(
                                "CRC",
                                f"line={line_id} rx=0x{frame[17]:02x} calc_full=0x{calc_full:02x} calc_no_sync=0x{calc_no_sync:02x}",
                            )
                            if debug:
                                debug_crc_logged.add(line_id)
                                print(
                                    f"[DEBUG][CRC] line={line_id} rx=0x{frame[17]:02x} "
                                    f"crc(0:17)=0x{calc_full:02x} crc(1:17)=0x{calc_no_sync:02x} ok={crc_ok}"
                                )
                            buf.clear()
                            continue
                    accepted = True
                elif 0 <= line_id <= 5:
                    accepted, is_alt_mode, crc_ok, calc_full, calc_no_sync = classify_incoming_frame(
                        frame, strict_crc=strict_crc
                    )
                    crc_checked = True
                    if accepted:
                        rs485_diag.record_frame(crc_ok)

                if accepted:
                    strict_crc_consecutive_drops = 0
                    last_valid_frame_at = time.monotonic()
                    post_tx_logs: list[str] = []
                    post_tx_op: tuple[str, str] | None = None

                    # Vysílání v okně pro emulovaný displej (hned po paketu aa <tx_line_id> – bez blokujících operací)
                    if line_id == tx_line_id and is_tx_nav_state():
                        in_waiting = getattr(ser, "in_waiting", 0)
                        if isinstance(in_waiting, int) and in_waiting > 0 and tx_stale_skip_streak < MAX_TX_STALE_SKIPS:
                            tx_stale_skip_streak += 1
                            rs485_diag.record_tx_stale_skip()
                        else:
                            tx_stale_skip_streak = 0
                            try:
                                if nav_state == "SEND_SINGLE":
                                    write_rs485(active_btn[1], True)
                                    press_count += 1
                                    if press_count >= PRESS_COUNT:
                                        post_tx_logs.append(f"[RS485] Stisknuto: {active_btn[0]}")
                                        release_count = 0
                                        nav_state = "RELEASE_SINGLE"
                                elif nav_state == "RELEASE_SINGLE":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        wait_until = time.monotonic() + SINGLE_RELEASE_COOLDOWN_SECONDS
                                        single_done_msg = f"Stisknuto: {active_btn[0]}" if active_btn else "Dokončeno"
                                        nav_state = "SINGLE_COOLDOWN"
                                elif nav_state == "SEND_HOME_START":
                                    write_rs485(active_buttons["zpet"][1], True)
                                    press_count += 1
                                    if press_count >= PRESS_COUNT:
                                        post_tx_logs.append("[RS485] Makro: DOMŮ (reset obrazovky)")
                                        release_count = 0
                                        nav_state = "RELEASE_HOME_START"
                                elif nav_state == "RELEASE_HOME_START":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        prev_snapshot = None
                                        stable_snapshot = None
                                        stable_edit_mode = False
                                        wait_until = time.monotonic() + 0.4
                                        nav_state = "WAIT_HOME"
                                elif nav_state == "SEND_UP":
                                    write_rs485(active_buttons["sipka_nahoru"][1], True)
                                    press_count += 1
                                    if press_count >= PRESS_COUNT:
                                        post_tx_logs.append("[RS485] Makro: NAHORU")
                                        release_count = 0
                                        nav_state = "RELEASE_UP"
                                elif nav_state == "RELEASE_UP":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        nav_state = "WAIT_DATA"
                                        wait_until = time.monotonic() + 1.5
                                elif nav_state == "SEND_HOME_END":
                                    if seen_temps or not is_main_screen:
                                        write_rs485(active_buttons["zpet"][1], True)
                                        press_count += 1
                                        if press_count >= PRESS_COUNT:
                                            if return_retries == 0 and seen_temps:
                                                summary = ", ".join(f"{k}={v}" for k, v in seen_temps.items())
                                                post_tx_logs.append(
                                                    f"[RS485] Makro: DOMŮ (načteno {len(seen_temps)}/4: {summary})")
                                            release_count = 0
                                            nav_state = "RELEASE_HOME_END"
                                    else:
                                        post_tx_logs.append("[RS485] Makro: obrazovka se nepřepnula, ruším návrat.")
                                        nav_state = "IDLE"
                                        suppress_lcd_preview = False
                                        post_tx_op = ("idle", "Obrazovka se nepřepnula")
                                elif nav_state == "RELEASE_HOME_END":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        prev_snapshot = None
                                        stable_snapshot = None
                                        stable_edit_mode = False
                                        wait_until = time.monotonic() + 0.35
                                        nav_state = "VERIFY_HOME"
                                elif nav_state == "PARAMS_SEND_HOME_START":
                                    write_rs485(active_buttons["zpet"][1], True)
                                    press_count += 1
                                    if press_count >= PRESS_COUNT:
                                        release_count = 0
                                        nav_state = "PARAMS_RELEASE_HOME_START"
                                elif nav_state == "PARAMS_RELEASE_HOME_START":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        prev_snapshot = None
                                        stable_snapshot = None
                                        stable_edit_mode = False
                                        wait_until = time.monotonic() + 0.4
                                        nav_state = "PARAMS_WAIT_HOME"
                                elif nav_state == "PARAMS_SEND_DOWN":
                                    write_rs485(active_buttons["sipka_dolu"][1], True)
                                    press_count += 1
                                    if press_count >= PRESS_COUNT:
                                        release_count = 0
                                        nav_state = "PARAMS_RELEASE_DOWN"
                                elif nav_state == "PARAMS_RELEASE_DOWN":
                                    write_rs485(btn_idle, False)
                                    release_count += 1
                                    if release_count >= RELEASE_COUNT:
                                        prev_snapshot = None
                                        stable_snapshot = None
                                        stable_edit_mode = False
                                        params_step_sent_at = time.monotonic()
                                        wait_until = params_step_sent_at + 1.1
                                        nav_state = "PARAMS_WAIT_PAGE"
                                elif nav_state == "PRESET_MODE":
                                    tx_action = preset_ctrl.next_tx_action(time.monotonic())
                                    if tx_action is not None:
                                        btn_name, is_press = tx_action
                                        write_rs485(active_buttons[btn_name][1] if is_press else btn_idle, is_press)
                                        if not is_press and preset_ctrl.state == "WAIT_HOME":
                                            prev_snapshot = None
                                            stable_snapshot = None
                                            stable_edit_mode = False
                                elif nav_state == "PARAM_WRITE":
                                    tx_action = param_write_ctrl.next_tx_action(time.monotonic())
                                    if tx_action is not None:
                                        btn_name, is_press = tx_action
                                        write_rs485(active_buttons[btn_name][1] if is_press else btn_idle, is_press)
                                        if not is_press and param_write_ctrl.state in (
                                                "HOME_START_WAIT",
                                                "SERVICE_FIND_WAIT",
                                                "SERVICE_ENTER_WAIT",
                                                "FIND_WAIT_PAGE",
                                                "RETURN_WAIT_HOME",
                                        ):
                                            prev_snapshot = None
                                            stable_snapshot = None
                                            stable_edit_mode = False
                                elif nav_state == "SERVICE_READ":
                                    tx_action = service_read_ctrl.next_tx_action(time.monotonic())
                                    if tx_action is not None:
                                        btn_name, is_press = tx_action
                                        write_rs485(active_buttons[btn_name][1] if is_press else btn_idle, is_press)
                                        if not is_press and service_read_ctrl.state in (
                                                "HOME_START_WAIT",
                                                "FIND_SERVICE_WAIT",
                                                "ENTER_SERVICE_WAIT",
                                                "SCAN_WAIT_PAGE",
                                                "RETURN_WAIT_HOME",
                                        ):
                                            prev_snapshot = None
                                            stable_snapshot = None
                                            stable_edit_mode = False
                                elif nav_state == "TIME_SYNC":
                                    tx_action = time_sync_ctrl.next_tx_action(time.monotonic())
                                    if tx_action is not None:
                                        btn_name, is_press = tx_action
                                        write_rs485(active_buttons[btn_name][1] if is_press else btn_idle, is_press)
                                        if not is_press and time_sync_ctrl.state in (
                                                "HOME_START_WAIT",
                                                "FIND_WAIT_PAGE",
                                                "SUBMENU_ENTER_WAIT",
                                                "NEXT_FIELD_WAIT_UP",
                                                "RETURN_WAIT_HOME",
                                        ):
                                            prev_snapshot = None
                                            stable_snapshot = None
                                            stable_edit_mode = False
                                elif nav_state == "MANUAL_CTRL":
                                    tx_action = manual_ctrl.next_tx_action(time.monotonic())
                                    if tx_action is not None:
                                        btn_name, is_press = tx_action
                                        write_rs485(active_buttons[btn_name][1] if is_press else btn_idle, is_press)
                                        if not is_press and manual_ctrl.state in (
                                                "HOME_START_WAIT",
                                                "FIND_WAIT_PAGE",
                                                "RETURN_WAIT_HOME",
                                        ):
                                            prev_snapshot = None
                                            stable_snapshot = None
                                            stable_edit_mode = False
                            except (serial.SerialException, OSError) as exc:
                                print(f"[RS485] Chyba zápisu na sériový port ({exc}), restartuji připojení...")
                                try:
                                    ser.close()
                                except OSError:
                                    pass
                                ser = None
                                nav_state = "IDLE"
                                preset_ctrl.reset()
                                param_write_ctrl.reset()
                                service_read_ctrl.reset()
                                time_sync_ctrl.reset()
                                time_sync_active.clear()
                                manual_ctrl.reset()
                                in_manual_mode = False
                                confirmed_status_byte = 0
                                suppress_lcd_preview = False
                                button_pressed = False
                                is_main_screen = False
                                current_mode_code = None
                                prev_snapshot = None
                                stable_snapshot = None
                                stable_edit_mode = False
                                update_manual_control_states()
                                tx_stale_skip_streak = 0
                                buf.clear()
                                stable_filter.reset()
                                rs485_diag.record_reconnect()
                                publish_rs485_stats(force=True)
                                set_operation("idle", last_result="Chyba zápisu RS485")
                                if rs485_online:
                                    rs485_online = False
                                    set_availability(False)
                                continue

                    # Nekritické kontroly a výpisy provádíme až PO odeslání paketu v TX okně
                    if not crc_checked:
                        crc_ok, calc_full, calc_no_sync = verify_incoming_frame_crc(frame)
                        rs485_diag.record_frame(crc_ok)
                        if not crc_ok:
                            web_state.append_diag(
                                "CRC",
                                f"line={line_id} rx=0x{frame[17]:02x} calc_full=0x{calc_full:02x} calc_no_sync=0x{calc_no_sync:02x}",
                            )
                        if debug and (line_id not in debug_crc_logged or not crc_ok):
                            debug_crc_logged.add(line_id)
                            print(
                                f"[DEBUG][CRC] line={line_id} rx=0x{frame[17]:02x} "
                                f"crc(0:17)=0x{calc_full:02x} crc(1:17)=0x{calc_no_sync:02x} ok={crc_ok}"
                            )
                    elif debug and not is_alt_mode and line_id not in debug_crc_logged:
                        debug_crc_logged.add(line_id)
                        print(
                            f"[DEBUG][CRC] line={line_id} rx=0x{frame[17]:02x} "
                            f"crc(0:17)=0x{calc_full:02x} crc(1:17)=0x{calc_no_sync:02x} ok={crc_ok}"
                        )

                    if is_alt_mode and (line_id, frame[3]) not in seen_alt_headers:
                        seen_alt_headers.add((line_id, frame[3]))
                        alt_msg = f"ALT line={line_id} f3=0x{frame[3]:02x} hex={frame.hex(' ')}"
                        if debug:
                            print(f"[DEBUG][FRAME-ALT] {alt_msg}")
                        web_state.append_diag("FRAME", alt_msg)

                    for log_msg in post_tx_logs:
                        print(log_msg)
                    if post_tx_op is not None:
                        set_operation(post_tx_op[0], last_result=post_tx_op[1])

                    if not rs485_online:
                        rs485_online = True
                        set_availability(True)

                    if debug and is_std_header and line_id not in debug_logged_lines:
                        debug_logged_lines.add(line_id)
                        print(f"[DEBUG][FRAME] Ukázkový rámec řádku {line_id}: {frame.hex(' ')}")

                    status_byte = frame[2]
                    payload = frame[5:17]
                    text = decode_lcd_payload(payload)

                    # 1. Stavové bity (všech 8 diod na panelu) – ověřeny 2 shodnými rámci po sobě
                    if stable_filter.confirm("_status_byte", status_byte):
                        confirmed_status_byte = status_byte
                        send("podavac", "ON" if (status_byte & STATUS_BIT_FEEDER) else "OFF")
                        send("ventilator", "ON" if (status_byte & STATUS_BIT_FAN) else "OFF")
                        send("cerpadlo", "ON" if (status_byte & STATUS_BIT_CH_PUMP) else "OFF")
                        send("cerpadlo_tuv", "ON" if (status_byte & STATUS_BIT_DHW_PUMP) else "OFF")
                        send("cerpadlo_podlahovky", "ON" if (status_byte & STATUS_BIT_FLOOR_PUMP) else "OFF")
                        send("cerpadlo_cirkulace", "ON" if (status_byte & STATUS_BIT_CIRC_PUMP) else "OFF")
                        send("pokojovy_termostat", "ON" if (status_byte & STATUS_BIT_THERMOSTAT) else "OFF")
                        send("alarm_dioda", "ON" if (status_byte & STATUS_BIT_ALARM) else "OFF")
                        send("status_bajt", f"0x{status_byte:02x}")
                        hw_alarm_active = bool(status_byte & STATUS_BIT_ALARM)
                        publish_combined_alarm()
                        if status_byte != last_web_status_byte:
                            web_state.update(status_byte=status_byte)
                            web_state.append_diag("STATUS", format_status_byte_diff(last_web_status_byte, status_byte))
                            last_web_status_byte = status_byte
                        if debug and status_byte != last_debug_status_byte:
                            print(f"[DEBUG][STATUS] {format_status_byte_diff(last_debug_status_byte, status_byte)}")
                            last_debug_status_byte = status_byte
                        update_climate_states()
                        update_manual_control_states()

                    # 2. Rozpoznání hlavní obrazovky + sestavení stabilního snímku stránky (L0..L3)
                    if line_id == 0:
                        page_lines.clear()
                        page_raw_payloads.clear()
                        page_lines[0] = text
                        page_raw_payloads[0] = payload
                        m_time = re.match(r"^(\d{1,2}:\d{2})\s+(.*)$", text)
                        if m_time:
                            was_main = is_main_screen
                            is_main_screen = True
                            if not was_main:
                                update_manual_control_states()
                            if send_confirmed("cas_kotle", m_time.group(1)):
                                drift = compute_clock_drift_minutes(m_time.group(1), datetime.now(local_tz))
                                if drift is not None:
                                    send("odchylka_casu_kotle", drift)
                            mode_code = m_time.group(2).strip()
                            if mode_code and stable_filter.confirm("rezim_kod", mode_code):
                                current_mode_code = mode_code
                                if nav_state != "PRESET_MODE":
                                    send("rezim_kod", mode_code)
                                    send("rezim", tr["mode_names"].get(mode_code.upper(), mode_code))
                        else:
                            is_main_screen = False
                    elif line_id in (1, 2, 3):
                        page_lines[line_id] = text
                        page_raw_payloads[line_id] = payload
                        if line_id == 3 and len(page_lines) == 4:
                            snap = (page_lines[0], page_lines[1], page_lines[2], page_lines[3])
                            if nav_state == "PARAM_WRITE":
                                param_write_ctrl.on_live_snapshot(snap, tr)
                            elif nav_state == "TIME_SYNC":
                                time_sync_ctrl.on_live_snapshot(snap)
                            elif nav_state == "MANUAL_CTRL":
                                live_edit = is_alt_mode or (page_raw_payloads.get(3, b"")[:1] == b"\x01")
                                manual_ctrl.on_live_snapshot(snap, edit_mode=live_edit)
                            if snap == prev_snapshot:
                                cur_edit_mode = is_alt_mode or (page_raw_payloads.get(3, b"")[:1] == b"\x01")
                                stable_snapshot = snap
                                stable_edit_mode = cur_edit_mode
                                update_manual_control_states()
                                if debug and stable_snapshot != last_debug_snapshot:
                                    print(f"[DEBUG][LCD] main={is_main_screen} snap={stable_snapshot}")
                                    for idx in range(4):
                                        raw = page_raw_payloads.get(idx, b"")
                                        if any(x not in (0, 3) and not (32 <= x <= 126) for x in raw):
                                            print(f"[DEBUG][LCD-HEX] L{idx}={raw.hex(' ')}")
                                    last_debug_snapshot = stable_snapshot
                                if stable_snapshot != last_web_snapshot or cur_edit_mode != last_web_edit_mode:
                                    web_state.update(
                                        lcd_lines=list(stable_snapshot),
                                        is_main_screen=is_main_screen,
                                        edit_mode=cur_edit_mode,
                                    )
                                    if stable_snapshot != last_web_snapshot:
                                        web_state.append_diag(
                                            "LCD",
                                            f"main={is_main_screen} | " + " | ".join(stable_snapshot),
                                        )
                                        last_web_snapshot = stable_snapshot
                                    last_web_edit_mode = cur_edit_mode
                                if not suppress_lcd_preview:
                                    lcd_state, lcd_attrs = format_lcd_preview(
                                        stable_snapshot,
                                        is_main_screen,
                                        edit_mode=cur_edit_mode,
                                    )
                                    send("lcd_displej", lcd_state)
                                    send("lcd_displej_attributes", json.dumps(lcd_attrs, ensure_ascii=False))
                                dhw_prio = detect_dhw_priority(stable_snapshot, is_main_screen)
                                if dhw_prio is not None:
                                    send("priorita_tuv", "ON" if dhw_prio else "OFF")
                                lcd_alarm_res = detect_alarm(stable_snapshot, is_main_screen)
                                publish_combined_alarm()
                                if lcd_alarm_res is not None and lcd_alarm_res.active and not is_main_screen and lcd_alarm_res.raw_text:
                                    send("stav_kotle", lcd_alarm_res.raw_text)
                                if nav_state == "IDLE" and not is_main_screen:
                                    parse_menu_page(stable_snapshot)
                            prev_snapshot = snap

                    # 3. Hodnoty podle obsahu textu (s kontrolou fyzikálních mezí a 2-rámcovou shodou)
                    m_tzad = re.search(r"Tzad\s*=\s*(\d+)", text)
                    if m_tzad and nav_state != "PRESET_MODE":
                        tzad = int(m_tzad.group(1))
                        if _in_range(tzad, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                            send_confirmed("zadana_teplota", tzad)

                    for prefix_lbl, key in (
                            ("Ttuv", "teplota_tuv"),
                            ("Tpod", "teplota_podavace"),
                            ("Tcir", "teplota_cirkulace"),
                            ("Tpdl", "teplota_podlahovky"),
                    ):
                        m = re.search(rf"{prefix_lbl}\s*=\s*(\d+(?:\.\d+)?)", text)
                        if m:
                            val = float(m.group(1))
                            if _in_range(val, TEMP_MIN, TEMP_MAX) and send_confirmed(key, val):
                                if nav_state in ("SEND_UP", "RELEASE_UP", "WAIT_DATA"):
                                    seen_temps[prefix_lbl] = val

                    # 4. Aktuální teplota kotle na řádku 04 (chodí na všech obrazovkách)
                    if line_id == 4 and payload[3] == 0 and payload[4] == 0:
                        raw_temp = payload[:3].decode("ascii", errors="ignore")
                        if raw_temp.isdigit():
                            temp_val = round(int(raw_temp) / 10.0, 1)
                            if _in_range(temp_val, TEMP_MIN, TEMP_MAX):
                                send_confirmed("teplota_kotle", temp_val)

                    # 5. Řádky specifické pro hlavní obrazovku
                    if is_main_screen and line_id == 3 and text and "=" not in text:
                        if send_confirmed("stav_kotle", text):
                            is_off = is_boiler_off_state(text)
                            send("kotel_zapnuty", "OFF" if is_off else "ON")
                            update_climate_states()

                buf.clear()
            elif len(buf) > 64:
                now_raw = time.monotonic()
                if (
                        rs485_online
                        and (now_raw - last_valid_frame_at) > 1.5
                        and len(buf) >= 38
                        and (now_raw - last_raw_dump_at) >= 3.0
                ):
                    last_raw_dump_at = now_raw
                    raw_hex = bytes(buf[-38:]).hex(" ")
                    if debug:
                        print(f"[DEBUG][RAW-UNRECOGNIZED] {raw_hex}")
                    web_state.append_diag("RAW", raw_hex)
                del buf[:-19]

    finally:
        # Bezpečné uvolnění případně stisknutého tlačítka a ukončení ručního režimu před zavřením portu
        if ser is not None and ser.is_open:
            try:
                if button_pressed:
                    ser.write(btn_idle)
                    ser.flush()
            except (serial.SerialException, OSError):
                pass
            if in_manual_mode:
                print(
                    "[RS485][SEC] Ukončení doplňku během aktivního ručního ovládání – "
                    "odesílám OK (ENTER) pro bezpečné ukončení ručního režimu."
                )
                safe_exit_manual_mode_on_shutdown(
                    ser,
                    active_buttons["enter"][1],
                    btn_idle,
                    tx_line_id,
                    timeout=1.5,
                )
            try:
                ser.close()
            except OSError:
                pass

        # Publikace stavu offline před odpojením od MQTT
        if web_server is not None:
            web_server.stop()
        try:
            if mqtt_connected.is_set():
                info = client.publish(availability_topic, "offline", qos=1, retain=True)
                info.wait_for_publish(timeout=1.5)
        except Exception:
            pass
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            pass
        print("[SYS] Doplněk korektně ukončen.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
