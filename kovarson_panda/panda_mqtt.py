import json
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

try:
    import pwd
except ImportError:  # pragma: no cover - non-POSIX environments
    pwd = None

import paho.mqtt.client as mqtt
import serial

from i18n import TRANSLATIONS, resolve_language

# === KONSTANTY ===
OPTIONS_PATH = "/data/options.json"
SUPERVISOR_MQTT_SERVICE_URL = "http://supervisor/services/mqtt"
MAX_API_RESPONSE_BYTES = 65536
DISCOVERY_PREFIX = "homeassistant"

CMD_QUEUE_MAXSIZE = 16
MAX_CMD_PAYLOAD_BYTES = 64
POWER_COOLDOWN_SECONDS = 5.0
MACRO_DEBOUNCE_SECONDS = 2.0
RS485_OFFLINE_TIMEOUT = 60.0

BASE_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*$")
LOCAL_MQTT_HOSTS = frozenset({"core-mosquitto", "localhost", "127.0.0.1", "::1"})

# Fyzikální meze hodnot pro ochranu proti zarušeným RS485 rámcům
TEMP_MIN, TEMP_MAX = -20.0, 150.0
TARGET_TEMP_MIN, TARGET_TEMP_MAX = 0, 120
FAN_PCT_MIN, FAN_PCT_MAX = 0, 100
CORRECTION_MIN, CORRECTION_MAX = -30, 30
DURATION_MIN, DURATION_MAX = 0, 36000
MULTIPLIER_MIN, MULTIPLIER_MAX = 0, 100

# Pakety pro 3. virtuální displej (adresa 02)
BTN_IDLE = bytes.fromhex("55 02 00 30 54 3c 00")

# Formát: key: (icon, packet)
BUTTONS = {
    "sipka_nahoru": ("mdi:arrow-up-bold", bytes.fromhex("55 02 04 30 54 70 00")),
    "sipka_dolu":   ("mdi:arrow-down-bold", bytes.fromhex("55 02 06 30 54 56 00")),
    "zpet":         ("mdi:home", bytes.fromhex("55 02 02 30 54 1a 00")),
    "enter":        ("mdi:keyboard-return", bytes.fromhex("55 02 05 30 54 63 00")),
    "zmena_rezimu": ("mdi:tune", bytes.fromhex("55 02 01 30 54 2f 00")),
    "zap_vyp":      ("mdi:power", bytes.fromhex("55 02 03 30 54 09 00")),
}

DEVICE_INFO = {
    "identifiers": ["kovarson_panda_01"],
    "name": "Kovarson Panda",
    "manufacturer": "Kovarson",
    "model": "Panda RS485",
}

# Formát: key: (device_class, unit, state_class, entity_category)
SENSORS = {
    "teplota_kotle":                ("temperature", "°C", "measurement", None),
    "zadana_teplota":               ("temperature", "°C", "measurement", None),
    "stav_kotle":                   (None, None, None, None),
    "rezim":                        (None, None, None, None),
    "teplota_tuv":                  ("temperature", "°C", "measurement", None),
    "teplota_podavace":             ("temperature", "°C", "measurement", None),
    "teplota_cirkulace":            ("temperature", "°C", "measurement", None),
    "teplota_podlahovky":           ("temperature", "°C", "measurement", None),
    # Parametry kotle z uživatelského menu (načítají se tlačítkem "Načíst parametry kotle")
    "teplota_vypnuti_regulatoru":   ("temperature", "°C", "measurement", None),
    "otacky_ventilatoru":           (None, "%", "measurement", None),
    "otacky_ventilatoru_dozor":     (None, "%", "measurement", None),
    "doba_prestavky_ventilatoru":   ("duration", "min", "measurement", None),
    "doba_profouknuti_ventilatoru": ("duration", "s", "measurement", None),
    "nasobek_podavani":             (None, None, "measurement", None),
    "doba_mezi_podavanim":          ("duration", "s", "measurement", None),
    "doba_podavani":                ("duration", "s", "measurement", None),
    "teplota_vypnuti_cerpadla_tuv": (None, None, None, None),
    "teplota_zapnuti_cerpadla_ut":  ("temperature", "°C", "measurement", None),
    "ekonomicka_korekce":           (None, "°C", "measurement", None),
    "nocni_korekce":                (None, "°C", "measurement", None),
    "pozadovana_teplota_kotle_ut":  ("temperature", "°C", "measurement", None),
    # Diagnostika (v HA se zobrazí v sekci Diagnostika)
    "rezim_kod":                    (None, None, None, "diagnostic"),
    "cas_kotle":                    (None, None, None, "diagnostic"),
    "den_v_tydnu":                  (None, None, None, "diagnostic"),
    "verze_fw":                     (None, None, None, "diagnostic"),
    "status_bajt":                  (None, None, None, "diagnostic"),
}

# Formát: key: (device_class, entity_category)
BINARY_SENSORS = {
    "kotel_zapnuty": ("power", None),
    "cerpadlo":      ("running", None),
    "ventilator":    ("running", None),
    "podavac":       ("running", None),
}

# Staré / nepoužívané entity, které se při startu automaticky smažou z HA
OBSOLETE_DISCOVERY_TOPICS = [
    f"{DISCOVERY_PREFIX}/sensor/kovarson_panda/teplota_radiatory/config",
    f"{DISCOVERY_PREFIX}/button/kovarson_panda/skenovat_stranky/config",
]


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


def _in_range(value: float | int, low: float | int, high: float | int) -> bool:
    return low <= value <= high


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
    return cleaned


def validate_ca_cert_path(path: str) -> str:
    cleaned = str(path or "").strip()
    if not cleaned:
        return ""
    if "\x00" in cleaned or not os.path.isabs(cleaned) or ".." in re.split(r"[/\\]", cleaned):
        raise ValueError(f"Neplatná cesta mqtt_ca_cert '{cleaned}': musí jít o absolutní cestu bez '..'.")
    real_path = os.path.realpath(cleaned)
    if not os.path.isfile(real_path):
        raise ValueError(f"Soubor CA certifikátu neexistuje: '{cleaned}'.")
    return real_path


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

    allow_raw_buttons = bool(opts.get("allow_raw_buttons", False))
    language = str(opts.get("language") or "auto").strip().lower()
    debug = bool(opts.get("debug", False))

    return {
        "serial_port": serial_port,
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
        "allow_raw_buttons": allow_raw_buttons,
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
        with urllib.request.urlopen(req, timeout=5) as resp:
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
        print(f"[MQTT] Načtena konfigurace MQTT ze služby Home Assistant Supervisor ({cfg['mqtt_host']}:{cfg['mqtt_port']}).")
        return True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def build_tls_context(cfg: dict) -> ssl.SSLContext | None:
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
        if cfg["mqtt_ca_cert"]:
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


def drop_privileges(target_user: str = "appuser", extra_gids: set[int] | None = None) -> None:
    """Trvale sníží oprávnění procesu z root na neprivilegovaného uživatele."""
    if pwd is None or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return

    try:
        pw = pwd.getpwnam(target_user)
    except KeyError:
        print(f"[SEC][VAROVÁNÍ] Uživatel '{target_user}' v systému neexistuje, oprávnění nelze snížit.")
        return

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
        cfg_payload = {
            "name": tr["sensors"][key],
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
        client.publish(f"{DISCOVERY_PREFIX}/sensor/kovarson_panda/{key}/config", json.dumps(cfg_payload), retain=True)

    for key, (dev_class, entity_category) in BINARY_SENSORS.items():
        cfg_payload = {
            "name": tr["binary_sensors"][key],
            "unique_id": f"kovarson_panda_{key}",
            "state_topic": f"{base_topic}/{key}",
            "payload_on": "ON",
            "payload_off": "OFF",
            "device_class": dev_class,
            "device": DEVICE_INFO,
            **avail_fields,
        }
        if entity_category:
            cfg_payload["entity_category"] = entity_category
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
    client.publish(f"{DISCOVERY_PREFIX}/button/kovarson_panda/nacist_teploty/config", json.dumps(macro_cfg), retain=True)

    params_cfg = {
        "name": tr["buttons"]["nacist_parametry"],
        "unique_id": "kovarson_panda_nacist_parametry",
        "command_topic": f"{base_topic}/cmd/nacist_parametry",
        "payload_press": "PRESS",
        "icon": "mdi:tune-variant",
        "device": DEVICE_INFO,
        **avail_fields,
    }
    client.publish(f"{DISCOVERY_PREFIX}/button/kovarson_panda/nacist_parametry/config", json.dumps(params_cfg), retain=True)

    # Entita typu Climate (Termostat) bez tlačítek +/- pro úpravu teploty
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
    client.publish(f"{DISCOVERY_PREFIX}/climate/kovarson_panda/kotel/config", json.dumps(climate_cfg), retain=True)
    raw_info = "povolena" if allow_raw_buttons else "zakázána"
    print(f"[MQTT] Auto-Discovery konfigurace (jazyk: {lang}, surová tlačítka: {raw_info}) odeslána.")


def build_command_handler(
    cfg: dict,
    cmd_queue: queue.Queue,
    clock=time.monotonic,
):
    """Vytvoří bezpečný MQTT on_message callback s validací retain, payloadu, oprávnění a limitů fronty."""
    prefix = f"{cfg['base_topic']}/cmd/"
    allow_raw_buttons = cfg["allow_raw_buttons"]
    last_macro_time: dict[str, float] = {}

    def on_message(c, userdata, msg):
        if getattr(msg, "retain", False):
            print(f"[MQTT][SEC] Ignoruji retainovaný příkaz na topicu {msg.topic}.")
            return
        if not msg.topic.startswith(prefix):
            return
        if len(msg.payload) > MAX_CMD_PAYLOAD_BYTES:
            print(f"[MQTT][SEC] Ignoruji nadměrný payload ({len(msg.payload)} B) na topicu {msg.topic}.")
            return

        action = msg.topic[len(prefix):]
        payload = msg.payload.decode("utf-8", errors="ignore").strip().lower()

        item = None
        if action == "climate_mode":
            if payload in ("heat", "off"):
                item = ("climate_mode", payload)
            else:
                return
        elif action in ("nacist_teploty", "nacist_parametry"):
            if payload != "press":
                return
            now_m = clock()
            if (now_m - last_macro_time.get(action, -MACRO_DEBOUNCE_SECONDS)) < MACRO_DEBOUNCE_SECONDS:
                return
            last_macro_time[action] = now_m
            item = (action, None)
        elif action in BUTTONS:
            if not allow_raw_buttons:
                print(f"[MQTT][SEC] Příkaz '{action}' zamítnut (allow_raw_buttons=false).")
                return
            if payload != "press":
                return
            item = (action, None)
        else:
            return

        try:
            cmd_queue.put_nowait(item)
            if action == "climate_mode":
                print(f"[MQTT] Požadavek Climate režim: {payload}")
            else:
                print(f"[MQTT] Příkaz do fronty: {action}")
        except queue.Full:
            print(f"[MQTT][SEC] Fronta příkazů je plná (max {cmd_queue.maxsize}), příkaz '{action}' zahozen.")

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
):
    base_topic = cfg["base_topic"]
    on_message = build_command_handler(cfg, cmd_queue)

    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        def on_connect(c, userdata, flags, reason_code, properties):
            if reason_code == 0:
                print(f"[MQTT] Úspěšně připojeno k {cfg['mqtt_host']}:{cfg['mqtt_port']}")
                c.subscribe(f"{base_topic}/cmd/+", qos=1)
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
            print(f"[MQTT] Nelze se připojit k {cfg['mqtt_host']}:{cfg['mqtt_port']} ({exc}), další pokus za {int(retry_delay)} s...")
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

    # 1. Načtení a validace konfigurace (před snížením oprávnění kvůli právům /data/options.json v HAOS)
    try:
        cfg = load_config(OPTIONS_PATH)
    except (OSError, ValueError) as exc:
        print(f"[CONFIG] Kritická chyba konfigurace: {exc}", file=sys.stderr)
        return 1

    # 2. Jednorázové využití SUPERVISOR_TOKEN při startu a okamžité odstranění z prostředí
    supervisor_token = os.environ.pop("SUPERVISOR_TOKEN", None)
    try:
        lang, lang_source = resolve_language(cfg["language"], supervisor_token=supervisor_token)
        resolve_supervisor_mqtt(cfg, supervisor_token)
    finally:
        supervisor_token = None

    tr = get_translations(lang)
    print(f"[LANG] Aktivní jazyk entit: {lang} (zdroj: {lang_source})")

    # 3. Příprava TLS kontextu (načtení volitelného CA souboru z /ssl ještě před drop_privileges)
    try:
        tls_ctx = build_tls_context(cfg)
    except (OSError, ssl.SSLError) as exc:
        print(f"[SEC] Kritická chyba inicializace TLS: {exc}", file=sys.stderr)
        return 1

    # 4. Zjištění GID sériového portu a snížení oprávnění na neprivilegovaného uživatele
    extra_gids, needs_early_open = inspect_serial_permissions(cfg["serial_port"])
    ser = None
    if needs_early_open:
        try:
            ser = serial.Serial(cfg["serial_port"], cfg["baud_rate"], timeout=1)
        except (serial.SerialException, OSError) as exc:
            print(f"[RS485] Varování: nelze předem otevřít {cfg['serial_port']} ({exc}).")

    try:
        drop_privileges("appuser", extra_gids=extra_gids)
    except (OSError, RuntimeError) as exc:
        print(f"[SEC] Kritická chyba při snižování oprávnění: {exc}", file=sys.stderr)
        if ser is not None and ser.is_open:
            ser.close()
        return 1

    base_topic = cfg["base_topic"]
    availability_topic = f"{base_topic}/availability"
    debug = cfg["debug"]
    auto_refresh_minutes = cfg["auto_refresh_minutes"]

    cmd_queue: queue.Queue = queue.Queue(maxsize=CMD_QUEUE_MAXSIZE)
    mqtt_connected = threading.Event()
    need_availability_sync = threading.Event()

    client = create_mqtt_client(
        cfg=cfg,
        lang=lang,
        cmd_queue=cmd_queue,
        tls_ctx=tls_ctx,
        availability_topic=availability_topic,
        mqtt_connected=mqtt_connected,
        need_availability_sync=need_availability_sync,
        stop_event=stop_event,
    )
    if client is None:
        if ser is not None and ser.is_open:
            ser.close()
        return 0

    buf = bytearray()
    last_published: dict = {}
    stable_filter = StableFilter(required_matches=2)
    is_main_screen = False
    rs485_online = False
    availability_published: str | None = None
    last_valid_frame_at = 0.0
    debug_logged_lines: set[int] = set()
    button_pressed = False

    nav_state = "IDLE"
    wait_until = 0.0
    press_count = 0
    return_retries = 0
    active_btn = None
    seen_temps: dict = {}
    pending_climate_mode = None
    power_cooldown_until = 0.0

    # Stav pro makro načítání parametrů menu (šipkou dolů)
    params_step = 0
    params_same_count = 0
    params_last_snapshot = None
    PARAMS_MAX_STEPS = 30

    # Aktuální 4 řádky displeje + ověření stability (2 shodné snímky po sobě proti promíchání řádků)
    page_lines: dict[int, str] = {}
    prev_snapshot = None
    stable_snapshot = None

    refresh_interval = auto_refresh_minutes * 60 if auto_refresh_minutes > 0 else 0
    # První automatické načtení proběhne 15 s po startu, další každých auto_refresh_minutes minut
    next_auto_refresh = (time.monotonic() + 15.0) if refresh_interval > 0 else 0.0
    serial_retry_delay = 2.0

    def set_availability(online: bool, force: bool = False) -> None:
        nonlocal availability_published
        state = "online" if online else "offline"
        if mqtt_connected.is_set() and (force or availability_published != state):
            client.publish(availability_topic, state, qos=1, retain=True)
            availability_published = state
            print(f"[MQTT] availability = {state}")

    def send(key: str, value) -> None:
        if value is not None and last_published.get(key) != value:
            client.publish(f"{base_topic}/{key}", str(value), retain=True)
            last_published[key] = value
            print(f"[MQTT] {key} = {value}")

    def send_confirmed(key: str, value) -> bool:
        if value is None:
            return False
        if stable_filter.confirm(key, value):
            send(key, value)
            return True
        return False

    def write_rs485(packet: bytes, is_button_press: bool) -> None:
        nonlocal button_pressed
        ser.write(packet)
        ser.flush()
        button_pressed = is_button_press

    def parse_menu_page(snapshot: tuple[str, str, str, str]) -> None:
        l0, l1, l2, l3 = snapshot
        title = f"{l0} {l1} {l2}".lower()

        if "nastaveni" in title and "casu" in title:
            m = re.search(r"\d{1,2}:\d{2}\s+([A-Za-z]{2})", l3)
            if m:
                day_code = m.group(1).upper()
                send("den_v_tydnu", tr["day_names"].get(day_code, day_code))

        elif "servisni" in title and "nastaveni" in title:
            if l3.lower().startswith("v"):
                fw = f"{l3} ({l2})" if l2 else l3
                send("verze_fw", fw)

        elif "teplota" in title and "vypnuti" in title and "regulatoru" in title:
            m = re.search(r"(\d+)\s*°C", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    send("teplota_vypnuti_regulatoru", val)

        elif "otacky" in title and "ventilatoru" in title and "dozoru" in title:
            m = re.search(r"(\d+)\s*%", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                    send("otacky_ventilatoru_dozor", val)

        elif "otacky" in title and "ventilatoru" in title and "dozoru" not in title:
            m = re.search(r"(\d+)\s*%", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                    send("otacky_ventilatoru", val)

        elif "doba" in title and "prestavky" in title and "ventilatoru" in title:
            m = re.search(r"(\d+)\s*min", l3, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    send("doba_prestavky_ventilatoru", val)

        elif "doba" in title and "profouknuti" in title and "ventilatoru" in title:
            m = re.search(r"(\d+)\s*s$", l3, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    send("doba_profouknuti_ventilatoru", val)

        elif "nasobek" in title and "podavani" in title:
            m = re.fullmatch(r"\d+", l3)
            if m:
                val = int(l3)
                if _in_range(val, MULTIPLIER_MIN, MULTIPLIER_MAX):
                    send("nasobek_podavani", val)

        elif "doba" in title and "mezi" in title and "podavanim" in title:
            m = re.search(r"(\d+)m\s*:\s*(\d+)s", l3, re.IGNORECASE)
            if m:
                total_sec = int(m.group(1)) * 60 + int(m.group(2))
                if _in_range(total_sec, DURATION_MIN, DURATION_MAX):
                    send("doba_mezi_podavanim", total_sec)

        elif "doba" in title and "podavani" in title and "mezi" not in title:
            m = re.search(r"(\d+)\s*s$", l3, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    send("doba_podavani", val)

        elif "t.u.v." in title and "vyp" in title:
            if l3 == "VYP":
                send("teplota_vypnuti_cerpadla_tuv", tr["off_label"])
            elif "°C" in l3:
                m = re.search(r"(\d+)\s*°C", l3)
                if m and _in_range(int(m.group(1)), TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    send("teplota_vypnuti_cerpadla_tuv", l3)

        elif "teplota" in title and "zapnuti" in title and "cerpadla" in title:
            m = re.search(r"(\d+)\s*°C", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    send("teplota_zapnuti_cerpadla_ut", val)

        elif "ekonomicka" in title and "korekce" in title:
            m = re.search(r"(-?\d+)\s*°C", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, CORRECTION_MIN, CORRECTION_MAX):
                    send("ekonomicka_korekce", val)

        elif "nocni" in title and "korekce" in title:
            m = re.search(r"(-?\d+)\s*°C", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, CORRECTION_MIN, CORRECTION_MAX):
                    send("nocni_korekce", val)

        elif "pozadovana" in title and "teplota" in title and "kotle" in title:
            m = re.search(r"(\d+)\s*°C", l3)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    send("pozadovana_teplota_kotle_ut", val)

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
            stav = str(last_published.get("stav_kotle", "")).lower()
            is_heating = vent_on or any(w in stav for w in ("regulac", "topen", "roztop", "heat", "regul"))
            send("climate_action", "heating" if is_heating else "idle")

    auto_info = f"každých {auto_refresh_minutes} min" if refresh_interval > 0 else "vypnuto"
    debug_info = "ZAPNUT" if debug else "vypnut"
    raw_btn_info = "povolena" if cfg["allow_raw_buttons"] else "zakázána"
    print(
        f"Kovarson Panda -> MQTT běží na {cfg['serial_port']} ({cfg['baud_rate']} baud), "
        f"auto-načítání teplot: {auto_info}, surová tlačítka: {raw_btn_info}, debug: {debug_info}"
    )

    try:
        while not stop_event.is_set():
            now = time.monotonic()

            if need_availability_sync.is_set():
                need_availability_sync.clear()
                set_availability(rs485_online, force=True)

            if rs485_online and (now - last_valid_frame_at) > RS485_OFFLINE_TIMEOUT:
                rs485_online = False
                set_availability(False)
                print("[RS485] Varování: více než 60 s bez platného rámce, označuji zařízení jako offline.")

            # Otevření / znovupřipojení sériového portu s backoffem
            if ser is None or not ser.is_open:
                try:
                    ser = serial.Serial(cfg["serial_port"], cfg["baud_rate"], timeout=1)
                    serial_retry_delay = 2.0
                    buf.clear()
                    stable_filter.reset()
                    print(f"[RS485] Sériový port {cfg['serial_port']} otevřen.")
                except (serial.SerialException, OSError) as exc:
                    if rs485_online:
                        rs485_online = False
                        set_availability(False)
                    print(f"[RS485] Nelze otevřít {cfg['serial_port']} ({exc}), další pokus za {int(serial_retry_delay)} s...")
                    if stop_event.wait(serial_retry_delay):
                        break
                    serial_retry_delay = min(serial_retry_delay * 2.0, 30.0)
                    continue

            if nav_state == "WAIT_HOME" and now >= wait_until:
                press_count = 0
                nav_state = "SEND_UP"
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
            elif nav_state == "PARAMS_WAIT_PAGE" and now >= wait_until:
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

                # Konec menu po návratu na hlavní obrazovku nebo po 2 stejných stránkách za sebou
                if (params_step > 1 and is_main_screen) or (params_same_count >= 2) or (params_step >= PARAMS_MAX_STEPS):
                    print(f"[RS485] Makro: načítání parametrů dokončeno ({params_step} stránek).")
                    if is_main_screen:
                        nav_state = "IDLE"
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
                elif now >= wait_until:
                    if return_retries < 4:
                        return_retries += 1
                        press_count = 0
                        print(f"[RS485] Makro: displej se nevrátil, opakuji DOMŮ ({return_retries}/4)...")
                        nav_state = "SEND_HOME_END"
                    else:
                        print("[RS485] Makro: nepodařilo se potvrdit návrat na hlavní obrazovku.")
                        nav_state = "IDLE"

            # Plánovač automatického načítání teplot (s pojistkou proti rušení menu)
            if refresh_interval > 0 and now >= next_auto_refresh and nav_state == "IDLE" and cmd_queue.empty():
                if is_main_screen and rs485_online:
                    print(f"[AUTO] Spouštím automatické načtení teplot (další za {auto_refresh_minutes} min)...")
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
                button_pressed = False
                is_main_screen = False
                buf.clear()
                stable_filter.reset()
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

                if 0 <= line_id <= 5 and frame[3] == (0x90 + line_id):
                    last_valid_frame_at = time.monotonic()
                    if not rs485_online:
                        rs485_online = True
                        set_availability(True)

                    if debug and line_id not in debug_logged_lines:
                        debug_logged_lines.add(line_id)
                        print(f"[DEBUG][FRAME] Ukázkový rámec řádku {line_id}: {frame.hex(' ')}")

                    # Vysílání v okně pro 3. displej (hned po paketu aa 02)
                    if line_id == 2:
                        try:
                            if nav_state == "IDLE":
                                if not cmd_queue.empty():
                                    action, arg = cmd_queue.get_nowait()
                                    if action == "climate_mode":
                                        pending_climate_mode = arg
                                    elif action == "nacist_teploty":
                                        seen_temps.clear()
                                        press_count = 0
                                        if refresh_interval > 0:
                                            next_auto_refresh = time.monotonic() + refresh_interval
                                        if is_main_screen:
                                            nav_state = "SEND_UP"
                                        elif arg != "auto":
                                            nav_state = "SEND_HOME_START"
                                    elif action == "nacist_parametry":
                                        print("[RS485] Makro: spouštím načítání parametrů kotle...")
                                        seen_temps.clear()
                                        params_step = 0
                                        params_same_count = 0
                                        params_last_snapshot = None
                                        press_count = 0
                                        if is_main_screen:
                                            nav_state = "PARAMS_SEND_DOWN"
                                        else:
                                            nav_state = "PARAMS_SEND_HOME_START"
                                    elif action in BUTTONS:
                                        if action == "zap_vyp":
                                            if time.monotonic() < power_cooldown_until:
                                                print("[RS485] Ochranná prodleva vypínače aktivní, přeskakuji stisk.")
                                            else:
                                                active_btn = (tr["buttons"][action], BUTTONS[action][1])
                                                press_count = 0
                                                power_cooldown_until = time.monotonic() + POWER_COOLDOWN_SECONDS
                                                nav_state = "SEND_SINGLE"
                                        else:
                                            active_btn = (tr["buttons"][action], BUTTONS[action][1])
                                            press_count = 0
                                            nav_state = "SEND_SINGLE"

                                if nav_state == "IDLE" and pending_climate_mode is not None and time.monotonic() >= power_cooldown_until:
                                    current_state = last_published.get("kotel_zapnuty")
                                    if current_state is None or not is_main_screen:
                                        print(
                                            "[RS485] Climate: stav kotle není potvrzen na hlavní obrazovce, "
                                            "přeskakuji bezpečně přepnutí."
                                        )
                                    else:
                                        current_on = current_state == "ON"
                                        want_on = pending_climate_mode == "heat"
                                        if current_on != want_on:
                                            active_btn = (tr["buttons"]["zap_vyp"], BUTTONS["zap_vyp"][1])
                                            press_count = 0
                                            power_cooldown_until = time.monotonic() + POWER_COOLDOWN_SECONDS
                                            nav_state = "SEND_SINGLE"
                                        else:
                                            print(f"[RS485] Climate: kotel už je ve stavu {pending_climate_mode}, přeskakuji.")
                                    pending_climate_mode = None

                            if nav_state == "SEND_SINGLE":
                                write_rs485(active_btn[1], True)
                                press_count += 1
                                if press_count >= 2:
                                    print(f"[RS485] Stisknuto: {active_btn[0]}")
                                    nav_state = "RELEASE_SINGLE"
                            elif nav_state == "SEND_HOME_START":
                                write_rs485(BUTTONS["zpet"][1], True)
                                press_count += 1
                                if press_count >= 2:
                                    print("[RS485] Makro: DOMŮ (reset obrazovky)")
                                    nav_state = "RELEASE_HOME_START"
                            elif nav_state == "RELEASE_HOME_START":
                                write_rs485(BTN_IDLE, False)
                                wait_until = time.monotonic() + 0.4
                                nav_state = "WAIT_HOME"
                            elif nav_state == "SEND_UP":
                                write_rs485(BUTTONS["sipka_nahoru"][1], True)
                                press_count += 1
                                if press_count >= 2:
                                    print("[RS485] Makro: NAHORU")
                                    nav_state = "RELEASE_UP"
                            elif nav_state == "RELEASE_UP":
                                write_rs485(BTN_IDLE, False)
                                nav_state = "WAIT_DATA"
                                wait_until = time.monotonic() + 1.5
                            elif nav_state == "SEND_HOME_END":
                                if seen_temps or not is_main_screen:
                                    write_rs485(BUTTONS["zpet"][1], True)
                                    press_count += 1
                                    if press_count >= 2:
                                        if return_retries == 0 and seen_temps:
                                            summary = ", ".join(f"{k}={v}" for k, v in seen_temps.items())
                                            print(f"[RS485] Makro: DOMŮ (načteno {len(seen_temps)}/4: {summary})")
                                        nav_state = "RELEASE_HOME_END"
                                else:
                                    print("[RS485] Makro: obrazovka se nepřepnula, ruším návrat.")
                                    nav_state = "IDLE"
                            elif nav_state == "RELEASE_HOME_END":
                                write_rs485(BTN_IDLE, False)
                                wait_until = time.monotonic() + 0.35
                                nav_state = "VERIFY_HOME"
                            elif nav_state == "RELEASE_SINGLE":
                                write_rs485(BTN_IDLE, False)
                                nav_state = "IDLE"
                            elif nav_state == "PARAMS_SEND_HOME_START":
                                write_rs485(BUTTONS["zpet"][1], True)
                                press_count += 1
                                if press_count >= 2:
                                    nav_state = "PARAMS_RELEASE_HOME_START"
                            elif nav_state == "PARAMS_RELEASE_HOME_START":
                                write_rs485(BTN_IDLE, False)
                                wait_until = time.monotonic() + 0.4
                                nav_state = "PARAMS_WAIT_HOME"
                            elif nav_state == "PARAMS_SEND_DOWN":
                                write_rs485(BUTTONS["sipka_dolu"][1], True)
                                press_count += 1
                                if press_count >= 2:
                                    nav_state = "PARAMS_RELEASE_DOWN"
                            elif nav_state == "PARAMS_RELEASE_DOWN":
                                write_rs485(BTN_IDLE, False)
                                prev_snapshot = None
                                stable_snapshot = None
                                wait_until = time.monotonic() + 1.1
                                nav_state = "PARAMS_WAIT_PAGE"
                        except (serial.SerialException, OSError) as exc:
                            print(f"[RS485] Chyba zápisu na sériový port ({exc}), restartuji připojení...")
                            try:
                                ser.close()
                            except OSError:
                                pass
                            ser = None
                            nav_state = "IDLE"
                            button_pressed = False
                            buf.clear()
                            stable_filter.reset()
                            if rs485_online:
                                rs485_online = False
                                set_availability(False)
                            continue

                    status_byte = frame[2]
                    payload = frame[5:17]
                    text = "".join("°" if x == 3 else (chr(x) if 32 <= x <= 126 else " ") for x in payload).strip()

                    # 1. Stavové bity (diody na panelu) – ověřeny 2 shodnými rámci po sobě
                    if stable_filter.confirm("_status_byte", status_byte):
                        send("cerpadlo", "ON" if (status_byte & 0x04) else "OFF")
                        send("ventilator", "ON" if (status_byte & 0x02) else "OFF")
                        send("podavac", "ON" if (status_byte & 0x01) else "OFF")
                        send("status_bajt", f"0x{status_byte:02x}")
                        update_climate_states()

                    # 2. Rozpoznání hlavní obrazovky + sestavení stabilního snímku stránky (L0..L3)
                    if line_id == 0:
                        page_lines.clear()
                        page_lines[0] = text
                        m_time = re.match(r"^(\d{1,2}:\d{2})\s+(.*)$", text)
                        if m_time:
                            is_main_screen = True
                            send_confirmed("cas_kotle", m_time.group(1))
                            mode_code = m_time.group(2).strip()
                            if mode_code and stable_filter.confirm("rezim_kod", mode_code):
                                send("rezim_kod", mode_code)
                                send("rezim", tr["mode_names"].get(mode_code.upper(), mode_code))
                        else:
                            is_main_screen = False
                    elif line_id in (1, 2, 3):
                        page_lines[line_id] = text
                        if line_id == 3 and len(page_lines) == 4:
                            snap = (page_lines[0], page_lines[1], page_lines[2], page_lines[3])
                            if snap == prev_snapshot:
                                stable_snapshot = snap
                                if nav_state == "IDLE" and not is_main_screen:
                                    parse_menu_page(stable_snapshot)
                            prev_snapshot = snap

                    # 3. Hodnoty podle obsahu textu (s kontrolou fyzikálních mezí a 2-rámcovou shodou)
                    m_tzad = re.search(r"Tzad\s*=\s*(\d+)", text)
                    if m_tzad:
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
                            is_off = "vypnut" in text.lower() or text.strip().lower() == "off"
                            send("kotel_zapnuty", "OFF" if is_off else "ON")
                            update_climate_states()

                buf.clear()
            elif len(buf) > 64:
                del buf[:-19]

    finally:
        # Bezpečné uvolnění případně stisknutého tlačítka před zavřením portu
        if ser is not None and ser.is_open:
            try:
                if button_pressed:
                    ser.write(BTN_IDLE)
                    ser.flush()
            except (serial.SerialException, OSError):
                pass
            try:
                ser.close()
            except OSError:
                pass

        # Publikace stavu offline před odpojením od MQTT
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
