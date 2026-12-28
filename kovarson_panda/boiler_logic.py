import re
from dataclasses import dataclass

from alarms import normalize_lcd_text

TARGET_TEMP_MIN, TARGET_TEMP_MAX = 0, 120
FAN_PCT_MIN, FAN_PCT_MAX = 0, 100
CORRECTION_MIN, CORRECTION_MAX = -30, 30
DURATION_MIN, DURATION_MAX = 0, 36000
MULTIPLIER_MIN, MULTIPLIER_MAX = 0, 100

_OFF_VALUES = frozenset({"VYP", "OFF", "WYL", "WYŁ", "AUS", "KI", "ВЫКЛ", "ВИМК", "ARRÊT", "ARRET"})
_BOOL_ON_VALUES = frozenset({"ANO", "YES", "TAK", "JA", "ZAP", "ON", "TRUE", "1"})
_BOOL_OFF_VALUES = frozenset({"NE", "NO", "NIE", "NEIN", "VYP", "OFF", "FALSE", "0"})
_DHW_PRIORITY_RE = re.compile(
    r"prior\.?\s*t\.?\s*t?u\.?\s*v\.?|priorit\w*\s+t\.?\s*u\.?\s*v\.?"
    r"|priorytet\s*c\.?\s*w\.?\s*u\.?|prior\.?\s*c\.?\s*w\.?\s*u\.?"
    r"|dhw\s*prior"
    r"|ww\s*prior|vorrang"
)

DAY_KEYS_ORDER: tuple[str, ...] = ("PO", "UT", "ST", "CT", "PA", "SO", "NE")

_FULL_DAY_PREFIXES: tuple[tuple[str, int], ...] = (
    ("pondel", 0), ("poniedz", 0), ("monday", 0), ("montag", 0),
    ("uter", 1), ("wtorek", 1), ("tuesday", 1), ("dienstag", 1),
    ("stred", 2), ("srod", 2), ("wednes", 2), ("mittwoch", 2),
    ("ctvrt", 3), ("stvr", 3), ("czwart", 3), ("thurs", 3), ("donner", 3),
    ("pate", 4), ("piat", 4), ("friday", 4), ("freitag", 4),
    ("sobot", 5), ("satur", 5), ("samstag", 5),
    ("nedel", 6), ("niedz", 6), ("sunday", 6), ("sonntag", 6),
)

DAY_CODE_ALIASES: dict[str, str] = {
    "PO": "PO", "PN": "PO", "MO": "PO",
    "UT": "UT", "WT": "UT", "TU": "UT", "DI": "UT",
    "ST": "ST", "SR": "ST", "WE": "ST", "MI": "ST",
    "CT": "CT", "CZ": "CT", "TH": "CT", "DO": "CT",
    "PA": "PA", "PT": "PA", "FR": "PA",
    "SO": "SO", "SB": "SO", "SA": "SO",
    "NE": "NE", "ND": "NE", "SU": "NE",
}


@dataclass(frozen=True)
class ParameterSpec:
    key: str
    min_val: int
    max_val: int
    step: int
    unit: str | None
    icon: str
    device_class: str | None
    allow_off: bool = False
    menu: str = "main"  # "main" or "service"
    is_bool: bool = False  # True for ANO/NE boolean toggles


WRITABLE_PARAMETERS: dict[str, ParameterSpec] = {
    "pozadovana_teplota_kotle_ut": ParameterSpec("pozadovana_teplota_kotle_ut", 35, 90, 1, "°C", "mdi:thermometer",
                                                 "temperature"),
    "nocni_korekce": ParameterSpec("nocni_korekce", -10, 10, 1, "°C", "mdi:weather-night", None),
    "ekonomicka_korekce": ParameterSpec("ekonomicka_korekce", -10, 0, 1, "°C", "mdi:leaf", None),
    "teplota_zapnuti_cerpadla_ut": ParameterSpec("teplota_zapnuti_cerpadla_ut", 25, 70, 1, "°C", "mdi:pump",
                                                 "temperature", allow_off=True),
    "teplota_vypnuti_cerpadla_tuv": ParameterSpec("teplota_vypnuti_cerpadla_tuv", 30, 80, 1, "°C", "mdi:water-boiler",
                                                  "temperature", allow_off=True),
    "doba_podavani": ParameterSpec("doba_podavani", 1, 205, 1, "s", "mdi:timer-outline", "duration", allow_off=True),
    "doba_mezi_podavanim": ParameterSpec("doba_mezi_podavanim", 1, 150, 1, "s", "mdi:timer-pause-outline", "duration"),
    "nasobek_podavani": ParameterSpec("nasobek_podavani", 1, 20, 1, None, "mdi:multiplication", None, allow_off=True),
    "doba_profouknuti_ventilatoru": ParameterSpec("doba_profouknuti_ventilatoru", 5, 59, 1, "s", "mdi:fan-clock",
                                                  "duration", allow_off=True),
    "doba_prestavky_ventilatoru": ParameterSpec("doba_prestavky_ventilatoru", 1, 99, 1, "min", "mdi:fan-off",
                                                "duration"),
    "otacky_ventilatoru": ParameterSpec("otacky_ventilatoru", 10, 100, 1, "%", "mdi:fan", None),
    "otacky_ventilatoru_dozor": ParameterSpec("otacky_ventilatoru_dozor", 10, 100, 1, "%", "mdi:fan-minus", None),
    "teplota_vypnuti_regulatoru": ParameterSpec("teplota_vypnuti_regulatoru", 25, 35, 1, "°C", "mdi:power-standby",
                                                "temperature"),
}

# Verified from real v2.22c Service Menu traversal: safety limits (teplota_podavace_alarm,
# maximalni_teplota) and language (servis_jazyk) are intentionally excluded (read-only).
SERVICE_WRITABLE_PARAMETERS: dict[str, ParameterSpec] = {
    "teplota_zapnuti_cerpadla_tuv": ParameterSpec("teplota_zapnuti_cerpadla_tuv", 20, 80, 1, "°C", "mdi:water-boiler",
                                                  "temperature", allow_off=True, menu="service"),
    "teplota_zapnuti_cerpadla_podlahovky": ParameterSpec("teplota_zapnuti_cerpadla_podlahovky", 20, 80, 1, "°C",
                                                         "mdi:heating-coil", "temperature", allow_off=True,
                                                         menu="service"),
    "teplota_zapnuti_cerpadla_cirkulace": ParameterSpec("teplota_zapnuti_cerpadla_cirkulace", 20, 80, 1, "°C",
                                                        "mdi:pump", "temperature", allow_off=True, menu="service"),
    "teplota_vypnuti_cerpadla_podlahovky": ParameterSpec("teplota_vypnuti_cerpadla_podlahovky", 20, 80, 1, "°C",
                                                         "mdi:heating-coil", "temperature", allow_off=True,
                                                         menu="service"),
    "teplota_vypnuti_cerpadla_cirkulace": ParameterSpec("teplota_vypnuti_cerpadla_cirkulace", 20, 80, 1, "°C",
                                                        "mdi:pump", "temperature", allow_off=True, menu="service"),
    "doba_uhasinani": ParameterSpec("doba_uhasinani", 1, 24, 1, "h", "mdi:fire-off", "duration", allow_off=True,
                                    menu="service"),
    "doba_topeni": ParameterSpec("doba_topeni", 1, 24, 1, "h", "mdi:fire", "duration", allow_off=True, menu="service"),
    "doba_presypavani_paliva": ParameterSpec("doba_presypavani_paliva", 1, 60, 1, "min", "mdi:transfer-right",
                                             "duration", allow_off=True, menu="service"),
    "priorita_tuv_nastaveni": ParameterSpec("priorita_tuv_nastaveni", 0, 1, 1, None, "mdi:water-boiler-auto", None,
                                            allow_off=False, menu="service", is_bool=True),
    "cas_vypnuti_cerpadla": ParameterSpec("cas_vypnuti_cerpadla", 1, 60, 1, "min", "mdi:pump-off", "duration",
                                          allow_off=True, menu="service"),
    "cas_nedostatku_paliva": ParameterSpec("cas_nedostatku_paliva", 1, 240, 1, "min", "mdi:fuel", "duration",
                                           allow_off=True, menu="service"),
    "maximalni_vykon_ventilatoru": ParameterSpec("maximalni_vykon_ventilatoru", 1, 100, 1, None, "mdi:fan-chevron-up",
                                                 None, allow_off=False, menu="service"),
    "minimalni_vykon_ventilatoru": ParameterSpec("minimalni_vykon_ventilatoru", 1, 100, 1, None, "mdi:fan-chevron-down",
                                                 None, allow_off=False, menu="service"),
    "hystereze": ParameterSpec("hystereze", 1, 15, 1, "°C", "mdi:thermometer-lines", None, allow_off=False,
                               menu="service"),
    "minimalni_teplota": ParameterSpec("minimalni_teplota", 20, 65, 1, "°C", "mdi:thermometer-low", "temperature",
                                       allow_off=False, menu="service"),
}

# Verified from real v2.22c menu traversal order: these 8 parameters are closer via UP from main screen.
MENU_SEARCH_UP_PARAMS: frozenset[str] = frozenset({
    "pozadovana_teplota_kotle_ut",
    "nocni_korekce",
    "ekonomicka_korekce",
    "teplota_zapnuti_cerpadla_ut",
    "teplota_vypnuti_cerpadla_tuv",
    "doba_podavani",
    "doba_mezi_podavanim",
    "nasobek_podavani",
})

# Items closer via UP from 'Jazyk' in real v2.22c Service Menu traversal order.
SERVICE_MENU_SEARCH_UP_PARAMS: frozenset[str] = frozenset({
    "priorita_tuv_nastaveni",
    "cas_vypnuti_cerpadla",
    "cas_nedostatku_paliva",
    "maximalni_vykon_ventilatoru",
    "minimalni_vykon_ventilatoru",
    "hystereze",
    "minimalni_teplota",
})


def get_writable_param_spec(param_key: str) -> ParameterSpec | None:
    """Return ParameterSpec from WRITABLE_PARAMETERS or SERVICE_WRITABLE_PARAMETERS."""
    spec = WRITABLE_PARAMETERS.get(param_key)
    if spec is not None:
        return spec
    return SERVICE_WRITABLE_PARAMETERS.get(param_key)


def is_temp_off_select_param(spec: ParameterSpec | None) -> bool:
    """Return True for temperature parameters with OFF ('VYP') state exposed as HA select."""
    return bool(spec is not None and spec.allow_off and spec.unit == "°C" and not spec.is_bool)


def _in_range(value: float | int, low: float | int, high: float | int) -> bool:
    return low <= value <= high


def is_off_param_value(raw_value) -> bool:
    """Return True if a raw parameter representation represents the OFF ('VYP') state."""
    if raw_value is None or isinstance(raw_value, bool):
        return False
    cleaned = str(raw_value).strip()
    return cleaned == "None" or cleaned.upper() in _OFF_VALUES


def extract_numeric_param_value(param_key: str, raw_value) -> int | None:
    """Extract an integer value for a writable menu parameter (None for OFF/'None')."""
    if get_writable_param_spec(param_key) is None:
        return None
    if isinstance(raw_value, bool) or raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return int(round(raw_value))
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if not cleaned or cleaned == "None" or cleaned.upper() in _OFF_VALUES:
            return None
        m = re.search(r"-?\d+", cleaned)
        if m:
            return int(m.group(0))
    return None


def extract_editable_param_value(param_key: str, raw_value) -> int | None:
    """Extract editable integer value where OFF ('VYP') maps to spec.min_val - 1 for allow_off params."""
    spec = get_writable_param_spec(param_key)
    if spec is None:
        return None
    if spec.is_bool:
        if isinstance(raw_value, bool):
            return 1 if raw_value else 0
        if isinstance(raw_value, (int, float)) and int(round(raw_value)) in (0, 1):
            return int(round(raw_value))
        if raw_value is None:
            return None
        cleaned = str(raw_value).strip().upper()
        if cleaned in _BOOL_ON_VALUES:
            return 1
        if cleaned in _BOOL_OFF_VALUES:
            return 0
        return None
    if spec.allow_off:
        if is_off_param_value(raw_value):
            return spec.min_val - 1
        if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool) and int(round(raw_value)) == 0:
            return spec.min_val - 1
    return extract_numeric_param_value(param_key, raw_value)


def is_boiler_off_state(text: str) -> bool:
    norm = normalize_lcd_text(text)
    if not norm:
        return False
    return (
            "vypnut" in norm
            or "wylacz" in norm
            or norm in ("off", "wyl", "aus", "stopped", "gestoppt")
    )


def is_boiler_heating_state(text: str) -> bool:
    norm = normalize_lcd_text(text)
    if not norm:
        return False
    return any(
        w in norm
        for w in (
            "regulac", "topen", "roztop", "kuren",
            "praca", "rozpal", "grzan", "regul",
            "heat", "run", "ignit",
            "heiz", "betrieb", "zund",
        )
    )


def _is_time_setup(title: str) -> bool:
    return (
            ("nastaveni" in title and "casu" in title)
            or ("ustaw" in title and "czas" in title)
            or ("time" in title and "set" in title)
            or ("zeit" in title and "einst" in title)
    )


def _is_service_menu(title: str) -> bool:
    return (
            ("servisni" in title and "nastaveni" in title)
            or ("serwis" in title and "ustaw" in title)
            or ("service" in title and "set" in title)
            or ("service" in title and "einst" in title)
    )


def _is_manual_control(title: str) -> bool:
    return (
            ("rucni" in title and ("ovladan" in title or "podav" in title))
            or ("reczn" in title and ("sterow" in title or "podaw" in title))
            or ("manual" in title and ("control" in title or "feed" in title))
            or ("handbetrieb" in title or ("manuell" in title and ("steuer" in title or "betrieb" in title)))
    )


def _is_controller_shutoff(title: str) -> bool:
    return (
            ("teplot" in title and "vypnut" in title and "regulat" in title)
            or ("temp" in title and "wylacz" in title and "sterow" in title)
            or (("shutoff" in title or "turn off" in title) and ("control" in title or "regulat" in title))
            or ("abschalt" in title and "regler" in title)
    )


def _is_fan_standby_speed(title: str) -> bool:
    return (
            ("otack" in title and "ventilat" in title and "dozor" in title)
            or ("obrot" in title and "wentyl" in title and "podtrzym" in title)
            or ("fan" in title and ("standby" in title or "hold" in title or "maint" in title))
            or ("geblas" in title and ("standby" in title or "erhalt" in title))
    )


def _is_fan_speed(title: str) -> bool:
    return (
            ("otack" in title and "ventilat" in title and "dozor" not in title)
            or ("obrot" in title and "wentyl" in title and "podtrzym" not in title)
            or ("fan" in title and "speed" in title and "standby" not in title and "hold" not in title)
            or ("geblas" in title and "drehzahl" in title and "standby" not in title)
    )


def _is_fan_pause(title: str) -> bool:
    return (
            ("dob" in title and "prestavk" in title and "ventilat" in title)
            or ("czas" in title and "przerw" in title and "wentyl" in title)
            or ("fan" in title and "pause" in title)
            or ("geblas" in title and "pause" in title)
    )


def _is_fan_purge(title: str) -> bool:
    return (
            ("dob" in title and "profouk" in title and "ventilat" in title)
            or ("czas" in title and "przedmuch" in title and "wentyl" in title)
            or ("fan" in title and ("purge" in title or "blow" in title))
            or ("geblas" in title and "ausblas" in title)
    )


def _is_feed_multiplier(title: str) -> bool:
    return (
            ("nasobek" in title and "podavan" in title)
            or ("krotnos" in title and "podawan" in title)
            or ("feed" in title and "multipl" in title)
            or ("forder" in title and "multiplik" in title)
    )


def _is_feed_pause(title: str) -> bool:
    return (
            ("dob" in title and "mezi" in title and "podavan" in title)
            or ("przerw" in title and "podawan" in title)
            or ("feed" in title and "pause" in title)
            or ("forder" in title and "pause" in title)
    )


def _is_feed_duration(title: str) -> bool:
    return (
            ("dob" in title and "podavan" in title and "mezi" not in title)
            or ("czas" in title and "podawan" in title and "przerw" not in title and "krotnos" not in title)
            or ("feed" in title and ("time" in title or "durat" in title) and "pause" not in title)
            or ("forder" in title and "zeit" in title and "pause" not in title)
    )


def _is_dhw_pump_stop(title: str) -> bool:
    return (
            ("t.u.v." in title and "vyp" in title)
            or (("c.w.u." in title or "cwu" in title) and ("wyl" in title or "temp" in title) and "zalacz" not in title)
            or ("dhw" in title and ("stop" in title or "off" in title or "shut" in title))
            or (("warmwasser" in title or "ww" in title) and "abschalt" in title)
    )


def _is_ch_pump_start(title: str) -> bool:
    if any(
            x in title
            for x in (
                    "t.u.v", "tuv", "c.w.u", "cwu", "podl", "cirk", "cyrk",
                    "floor", "circ", "zirk", "boden", "dhw", "warmwasser",
            )
    ):
        return False
    return (
            ("teplot" in title and "zapnut" in title and "cerpadl" in title)
            or ("temp" in title and "zalacz" in title and "pomp" in title)
            or (("ch" in title or "heat" in title) and "pump" in title and "start" in title)
            or ("heiz" in title and "pump" in title and "einschalt" in title)
    )


def _is_eco_correction(title: str) -> bool:
    return (
            ("ekonomick" in title and "korekc" in title)
            or ("korekt" in title and "eko" in title)
            or ("eco" in title and ("offset" in title or "corr" in title))
            or ("oko" in title and "korr" in title)
    )


def _is_night_correction(title: str) -> bool:
    return (
            ("nocn" in title and "korekc" in title)
            or ("korekt" in title and "noc" in title)
            or ("night" in title and ("offset" in title or "corr" in title))
            or ("nacht" in title and "korr" in title)
    )


def _is_target_boiler_temp(title: str) -> bool:
    return (
            ("pozadovan" in title and "teplot" in title and "kotl" in title)
            or ("zadan" in title and "temp" in title and "kotl" in title)
            or ("target" in title and ("boiler" in title or "ch" in title) and "temp" in title)
            or ("soll" in title and "kessel" in title and "temp" in title)
    )


def _is_service_language(title: str) -> bool:
    return title.strip() in ("jazyk", "jezyk", "language", "sprache")


def _is_dhw_pump_start(title: str) -> bool:
    has_dhw = any(x in title for x in ("t.u.v", "tuv", "c.w.u", "cwu", "dhw", "warmwasser"))
    has_start = any(x in title for x in ("zapnut", "zalacz", "start", "einschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_dhw and has_start and has_pump


def _is_floor_pump_start(title: str) -> bool:
    has_floor = any(x in title for x in ("podl", "floor", "boden"))
    has_start = any(x in title for x in ("zapnut", "zalacz", "start", "einschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_floor and has_start and has_pump


def _is_circ_pump_start(title: str) -> bool:
    has_circ = any(x in title for x in ("cirk", "cyrk", "circ", "zirk"))
    has_start = any(x in title for x in ("zapnut", "zalacz", "start", "einschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_circ and has_start and has_pump


def _is_floor_pump_stop(title: str) -> bool:
    has_floor = any(x in title for x in ("podl", "floor", "boden"))
    has_stop = any(x in title for x in ("vypnut", "wylacz", "stop", "off", "shut", "abschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_floor and has_stop and has_pump


def _is_circ_pump_stop(title: str) -> bool:
    has_circ = any(x in title for x in ("cirk", "cyrk", "circ", "zirk"))
    has_stop = any(x in title for x in ("vypnut", "wylacz", "stop", "off", "shut", "abschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_circ and has_stop and has_pump


def _is_extinguish_time(title: str) -> bool:
    return (
            ("dob" in title and "uhasin" in title)
            or ("cas" in title and "vyhas" in title)
            or ("wygasz" in title)
            or ("extinguish" in title or "burnout" in title)
            or ("ausbrand" in title or "erlösch" in title or "erlosch" in title)
    )


def _is_heating_time(title: str) -> bool:
    return (
            ("dob" in title and "topen" in title)
            or ("dob" in title and "kuren" in title)
            or ("czas" in title and ("rozpal" in title or "paleni" in title or "grzani" in title))
            or ("heat" in title and "time" in title)
            or ("heiz" in title and "zeit" in title)
    )


def _is_fuel_transfer_time(title: str) -> bool:
    return (
            ("presyp" in title)
            or ("przesyp" in title)
            or ("transfer" in title and "fuel" in title)
            or ("umschutt" in title)
    )


def _is_feeder_alarm_temp(title: str) -> bool:
    has_feeder = any(x in title for x in ("podav", "podajn", "feeder", "schneck"))
    has_alarm = "alarm" in title or "overheat" in title or "uberhitz" in title
    has_temp = "teplot" in title or "temp" in title
    return has_feeder and has_alarm and has_temp


def _is_dhw_priority_setting(title: str) -> bool:
    return bool(_DHW_PRIORITY_RE.search(title))


def _is_pump_off_delay(title: str) -> bool:
    if "teplot" in title or "temp" in title:
        return False
    has_time = any(x in title for x in ("cas", "dob", "czas", "time", "delay", "zeit"))
    has_off = any(x in title for x in ("vypnut", "wylacz", "off", "stop", "abschalt"))
    has_pump = any(x in title for x in ("cerpadl", "pomp", "pump"))
    return has_time and has_off and has_pump


def _is_fuel_shortage_time(title: str) -> bool:
    return any(x in title for x in ("nedostat", "brak", "shortage", "lack", "mangel"))


def _is_fan_max_power(title: str) -> bool:
    has_max = any(x in title for x in ("maximaln", "maksymaln", "max.", "max "))
    has_fan = any(x in title for x in ("ventilat", "wentyl", "fan", "geblas"))
    has_power = any(x in title for x in ("vykon", "moc", "power", "leistung", "speed", "obrot"))
    return has_max and has_fan and has_power


def _is_fan_min_power(title: str) -> bool:
    has_min = any(x in title for x in ("minimaln", "min.", "min "))
    has_fan = any(x in title for x in ("ventilat", "wentyl", "fan", "geblas"))
    has_power = any(x in title for x in ("vykon", "moc", "power", "leistung", "speed", "obrot"))
    return has_min and has_fan and has_power


def _is_hysteresis(title: str) -> bool:
    return any(x in title for x in ("hysterez", "histerez", "hysteresis", "hysterese"))


def _is_max_boiler_temp(title: str) -> bool:
    if any(x in title for x in ("podav", "podajn", "alarm", "cerpadl", "t.u.v", "tuv", "pomp", "pump", "feeder")):
        return False
    has_max = any(x in title for x in ("maximaln", "maksymaln", "max.", "max "))
    has_temp = "teplot" in title or "temp" in title
    return has_max and has_temp


def _is_min_boiler_temp(title: str) -> bool:
    if any(x in title for x in ("podav", "podajn", "alarm", "cerpadl", "t.u.v", "tuv", "pomp", "pump", "feeder")):
        return False
    has_min = any(x in title for x in ("minimaln", "min.", "min "))
    has_temp = "teplot" in title or "temp" in title
    return has_min and has_temp


def parse_menu_values(snapshot: tuple[str, str, str, str], tr: dict) -> dict[str, object]:
    """Vyčte hodnoty z 4řádkového snímku menu (CS/SK/PL/EN/DE) včetně stavu VYP a servisního menu."""
    l0, l1, l2, l3 = snapshot
    title = re.sub(r"(?<=[a-z])-\s+", "", normalize_lcd_text(f"{l0} {l1} {l2}"))
    val_str = l3.strip()
    is_off = val_str.upper() in _OFF_VALUES
    result: dict[str, object] = {}

    if _is_time_setup(title):
        m = re.search(r"\d{1,2}:\d{2}\s+([A-Za-z]{2})", val_str)
        if m:
            raw_day = m.group(1).upper()
            canon_day = DAY_CODE_ALIASES.get(raw_day, raw_day)
            result["den_v_tydnu"] = tr["day_names"].get(canon_day, raw_day)

    elif _is_service_menu(title):
        if val_str.lower().startswith("v"):
            fw = f"{val_str} ({l2})" if l2 else val_str
            result["verze_fw"] = fw

    elif _is_service_language(title):
        if val_str and not re.fullmatch(r"[\d\*\-\s]+", val_str):
            result["servis_jazyk"] = val_str

    elif _is_feeder_alarm_temp(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["teplota_podavace_alarm"] = val

    elif _is_controller_shutoff(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["teplota_vypnuti_regulatoru"] = val

    elif _is_fan_standby_speed(title):
        m = re.search(r"(\d+)\s*%", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                result["otacky_ventilatoru_dozor"] = val

    elif _is_fan_speed(title):
        m = re.search(r"(\d+)\s*%", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                result["otacky_ventilatoru"] = val

    elif _is_fan_max_power(title):
        m = re.fullmatch(r"(\d+)\s*%?", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                result["maximalni_vykon_ventilatoru"] = val

    elif _is_fan_min_power(title):
        m = re.fullmatch(r"(\d+)\s*%?", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, FAN_PCT_MIN, FAN_PCT_MAX):
                result["minimalni_vykon_ventilatoru"] = val

    elif _is_fan_pause(title):
        m = re.search(r"(\d+)\s*min", val_str, re.IGNORECASE)
        if m:
            val = int(m.group(1))
            if _in_range(val, DURATION_MIN, DURATION_MAX):
                result["doba_prestavky_ventilatoru"] = val

    elif _is_fan_purge(title):
        if is_off:
            result["doba_profouknuti_ventilatoru"] = 0
        else:
            m = re.search(r"(\d+)\s*s$", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    result["doba_profouknuti_ventilatoru"] = val

    elif _is_feed_multiplier(title):
        if is_off:
            result["nasobek_podavani"] = 0
        elif re.fullmatch(r"\d+", val_str):
            val = int(val_str)
            if _in_range(val, MULTIPLIER_MIN, MULTIPLIER_MAX):
                result["nasobek_podavani"] = val

    elif _is_feed_pause(title):
        m = re.search(r"(\d+)m\s*:\s*(\d+)s", val_str, re.IGNORECASE)
        if m:
            total_sec = int(m.group(1)) * 60 + int(m.group(2))
            if _in_range(total_sec, DURATION_MIN, DURATION_MAX):
                result["doba_mezi_podavanim"] = total_sec

    elif _is_feed_duration(title):
        if is_off:
            result["doba_podavani"] = 0
        else:
            m = re.search(r"(\d+)\s*s$", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    result["doba_podavani"] = val

    elif _is_extinguish_time(title):
        if is_off:
            result["doba_uhasinani"] = 0
        else:
            m = re.search(r"(\d+)\s*h\b", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, 0, 100):
                    result["doba_uhasinani"] = val

    elif _is_heating_time(title):
        if is_off:
            result["doba_topeni"] = 0
        else:
            m = re.search(r"(\d+)\s*h\b", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, 0, 100):
                    result["doba_topeni"] = val

    elif _is_fuel_transfer_time(title):
        if is_off:
            result["doba_presypavani_paliva"] = 0
        else:
            m = re.search(r"(\d+)\s*min\b", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    result["doba_presypavani_paliva"] = val

    elif _is_pump_off_delay(title):
        if is_off:
            result["cas_vypnuti_cerpadla"] = 0
        else:
            m = re.search(r"(\d+)\s*min\b", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    result["cas_vypnuti_cerpadla"] = val

    elif _is_fuel_shortage_time(title):
        if is_off:
            result["cas_nedostatku_paliva"] = 0
        else:
            m = re.search(r"(\d+)\s*min\b", val_str, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                if _in_range(val, DURATION_MIN, DURATION_MAX):
                    result["cas_nedostatku_paliva"] = val

    elif _is_dhw_priority_setting(title):
        up = val_str.upper()
        if up in _BOOL_ON_VALUES:
            result["priorita_tuv_nastaveni"] = "ON"
        elif up in _BOOL_OFF_VALUES:
            result["priorita_tuv_nastaveni"] = "OFF"

    elif _is_dhw_pump_start(title):
        if is_off:
            result["teplota_zapnuti_cerpadla_tuv"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_zapnuti_cerpadla_tuv"] = val

    elif _is_floor_pump_start(title):
        if is_off:
            result["teplota_zapnuti_cerpadla_podlahovky"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_zapnuti_cerpadla_podlahovky"] = val

    elif _is_circ_pump_start(title):
        if is_off:
            result["teplota_zapnuti_cerpadla_cirkulace"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_zapnuti_cerpadla_cirkulace"] = val

    elif _is_floor_pump_stop(title):
        if is_off:
            result["teplota_vypnuti_cerpadla_podlahovky"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_vypnuti_cerpadla_podlahovky"] = val

    elif _is_circ_pump_stop(title):
        if is_off:
            result["teplota_vypnuti_cerpadla_cirkulace"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_vypnuti_cerpadla_cirkulace"] = val

    elif _is_dhw_pump_stop(title):
        if is_off:
            result["teplota_vypnuti_cerpadla_tuv"] = tr["off_label"]
        elif "°C" in val_str:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m and _in_range(int(m.group(1)), TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["teplota_vypnuti_cerpadla_tuv"] = val_str

    elif _is_ch_pump_start(title):
        if is_off:
            result["teplota_zapnuti_cerpadla_ut"] = "None"
        else:
            m = re.search(r"(\d+)\s*°C", val_str)
            if m:
                val = int(m.group(1))
                if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                    result["teplota_zapnuti_cerpadla_ut"] = val

    elif _is_eco_correction(title):
        m = re.search(r"(-?\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, CORRECTION_MIN, CORRECTION_MAX):
                result["ekonomicka_korekce"] = val

    elif _is_night_correction(title):
        m = re.search(r"(-?\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, CORRECTION_MIN, CORRECTION_MAX):
                result["nocni_korekce"] = val

    elif _is_hysteresis(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, 0, 30):
                result["hystereze"] = val

    elif _is_max_boiler_temp(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["maximalni_teplota"] = val

    elif _is_min_boiler_temp(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["minimalni_teplota"] = val

    elif _is_target_boiler_temp(title):
        m = re.search(r"(\d+)\s*°C", val_str)
        if m:
            val = int(m.group(1))
            if _in_range(val, TARGET_TEMP_MIN, TARGET_TEMP_MAX):
                result["pozadovana_teplota_kotle_ut"] = val

    return result


def is_time_setup_page(snapshot: tuple[str, str, str, str]) -> bool:
    """Zjistí, zda je zobrazena obrazovka nastavení času."""
    return _is_time_setup(normalize_lcd_text(" ".join(snapshot[:3])))


def is_service_menu_page(snapshot: tuple[str, str, str, str]) -> bool:
    """Zjistí, zda je zobrazena vstupní obrazovka servisního nastavení."""
    return _is_service_menu(normalize_lcd_text(" ".join(snapshot[:3])))


def is_manual_control_page(snapshot: tuple[str, str, str, str]) -> bool:
    """Zjistí, zda je zobrazena obrazovka ručního ovládání."""
    return _is_manual_control(normalize_lcd_text(" ".join(snapshot[:2])))


def parse_manual_fan_speed(snapshot: tuple[str, str, str, str]) -> int | None:
    """Načte aktuální otáčky ventilátoru (%) na obrazovce ručního ovládání."""
    if not is_manual_control_page(snapshot):
        return None
    for cell in (snapshot[2], snapshot[3]):
        m = re.search(r"(\d{1,3})\s*%", cell)
        if m:
            val = int(m.group(1))
            if 0 <= val <= 100:
                return val
    return None


_PIN_KEYWORD_RE = re.compile(r"\b(?:pin|kod|code|heslo|haslo|pass|password)\b")
_PIN_MASK_RE = re.compile(r"^[\*\-0]{3,6}$")


def is_pin_prompt_page(snapshot: tuple[str, str, str, str]) -> bool:
    """Zjistí, zda kotel při vstupu do servisního menu požaduje PIN / kód."""
    title_norm = normalize_lcd_text(" ".join(snapshot[:3]))
    if _PIN_KEYWORD_RE.search(title_norm):
        return True
    if _PIN_MASK_RE.fullmatch(snapshot[3].strip()) and not parse_menu_values(
            snapshot, {"off_label": "VYP", "day_names": {}}
    ):
        return True
    return False


def compute_clock_drift_minutes(boiler_hhmm: str, now_dt) -> int | None:
    """Spočítá odchylku času kotle od lokálního času v minutách ([-720, +720])."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(boiler_hhmm))
    if not m:
        return None
    h, minute = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= minute <= 59):
        return None
    diff = (h * 60 + minute) - (now_dt.hour * 60 + now_dt.minute)
    if diff > 720:
        diff -= 1440
    elif diff < -720:
        diff += 1440
    return diff


def parse_time_field(snapshot: tuple[str, str, str, str], field: str) -> int | None:
    """Vyčte hodnotu pole 'hour' (0..23), 'minute' (0..59) nebo 'day' (0..6 = PO..NE)."""
    l3 = snapshot[3].strip()
    norm_l3 = normalize_lcd_text(l3)
    if not norm_l3:
        return None

    if field == "hour":
        m = re.search(r"(\d{1,2})\s*:\s*(\d{2})", l3)
        if m:
            v = int(m.group(1))
            return v if 0 <= v <= 23 else None
        m = re.search(r"(\d{1,2})\s*:", l3)
        if m:
            v = int(m.group(1))
            return v if 0 <= v <= 23 else None
        m = re.search(r"\b(\d{1,2})\b", l3)
        if m:
            v = int(m.group(1))
            return v if 0 <= v <= 23 else None
        return None

    if field == "minute":
        m = re.search(r"(\d{1,2})\s*:\s*(\d{2})", l3)
        if m:
            v = int(m.group(2))
            return v if 0 <= v <= 59 else None
        m = re.search(r":\s*(\d{2})", l3)
        if m:
            v = int(m.group(1))
            return v if 0 <= v <= 59 else None
        m = re.search(r"\b(\d{1,2})\b", l3)
        if m:
            v = int(m.group(1))
            return v if 0 <= v <= 59 else None
        return None

    if field == "day":
        cleaned = re.sub(r"\d{1,2}\s*:\s*\d{2}", " ", norm_l3)
        for token in re.findall(r"[a-z]+", cleaned):
            up = token.upper()
            if up in DAY_CODE_ALIASES:
                return DAY_KEYS_ORDER.index(DAY_CODE_ALIASES[up])
            for prefix, day_idx in _FULL_DAY_PREFIXES:
                if token.startswith(prefix):
                    return day_idx
        return None

    return None


def circular_step_direction(current: int, target: int, modulo: int) -> str:
    """Vybere kratší směr krokování v kruhovém rozsahu (např. 23 -> 0 šipkou nahoru)."""
    up_dist = (target - current) % modulo
    down_dist = (current - target) % modulo
    return "sipka_nahoru" if up_dist <= down_dist else "sipka_dolu"


def detect_dhw_priority(snapshot: tuple[str, str, str, str], is_main_screen: bool) -> bool | None:
    """Zjistí z hlavní obrazovky indikaci priority TUV (PRIOR. Ttuv); mimo ni vrací None."""
    if not is_main_screen:
        return None
    norm = normalize_lcd_text(" ".join(snapshot[1:4]))
    return bool(_DHW_PRIORITY_RE.search(norm))


def format_lcd_preview(
        snapshot: tuple[str, str, str, str],
        is_main_screen: bool,
        edit_mode: bool = False,
) -> tuple[str, dict]:
    """Vytvoří stav (max 255 znaků) a JSON atributy pro entitu živého náhledu LCD displeje."""
    non_empty = [line for line in snapshot if line]
    state = (" | ".join(non_empty) if non_empty else "—")[:255]
    attrs = {
        "line_1": snapshot[0],
        "line_2": snapshot[1],
        "line_3": snapshot[2],
        "line_4": snapshot[3],
        "screen": "\n".join(snapshot),
        "is_main_screen": bool(is_main_screen),
        "edit_mode": bool(edit_mode),
    }
    return state, attrs


def _normalize_mode_token(text: str) -> str:
    norm = normalize_lcd_text(text)
    norm = re.sub(r"\s*/\s*", "/", norm)
    return re.sub(r"\s+", " ", norm).strip()


def resolve_preset_mode_code(payload: str, tr: dict) -> str | None:
    """Přeloží kód nebo lokalizovaný název režimu z HA na kanonický kód kotle."""
    norm = _normalize_mode_token(payload)
    if not norm:
        return None
    for code, label in tr["mode_names"].items():
        if norm == _normalize_mode_token(code) or norm == _normalize_mode_token(label):
            return code.upper()
    return None


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def resolve_climate_target_write(
        requested_temp: int,
        *,
        mode_code: str | None,
        effective_tzad: int | None,
        base_temp: int | None,
        night_corr: int | None,
        eco_corr: int | None,
        dhw_priority: bool = False,
) -> tuple[str, int, str]:
    """Rozhodne, zda cílovou teplotu z entity climate zapsat přes korekci (D/N, EKO), nebo kompenzovanou základní teplotu."""
    mode = (mode_code or "").strip().upper()
    if dhw_priority:
        target = _clamp(requested_temp, 35, 90)
        return (
            "pozadovana_teplota_kotle_ut",
            target,
            f"priorita TUV aktivní: zapisuji základní teplotu kotle {target} °C",
        )

    has_effective = isinstance(effective_tzad, int) and not isinstance(effective_tzad, bool)
    has_base = isinstance(base_temp, int) and not isinstance(base_temp, bool)
    has_night = isinstance(night_corr, int) and not isinstance(night_corr, bool)
    has_eco = isinstance(eco_corr, int) and not isinstance(eco_corr, bool)

    if has_effective and has_base:
        active_offset: int | None = effective_tzad - base_temp
    elif mode == "EKO" and has_eco:
        active_offset = eco_corr
    else:
        active_offset = None

    if (
            mode == "D/N"
            and has_base
            and active_offset is not None
            and active_offset != 0
            and ((has_night and active_offset == night_corr) or (not has_night and -10 <= active_offset <= 10))
    ):
        needed_corr = requested_temp - base_temp
        if -10 <= needed_corr <= 10:
            return (
                "nocni_korekce",
                needed_corr,
                f"režim D/N (noc): upravuji noční korekci na {needed_corr:+d} °C (základní {base_temp} °C zachována -> cíl {requested_temp} °C)",
            )

    if mode == "EKO" and has_base:
        needed_corr = requested_temp - base_temp
        if -10 <= needed_corr <= 0:
            return (
                "ekonomicka_korekce",
                needed_corr,
                f"režim EKO: upravuji ekonomickou korekci na {needed_corr:+d} °C (základní {base_temp} °C zachována -> cíl {requested_temp} °C)",
            )

    if active_offset is not None and active_offset != 0:
        new_base = _clamp(requested_temp - active_offset, 35, 90)
        return (
            "pozadovana_teplota_kotle_ut",
            new_base,
            f"kompenzuji aktivní korekci {active_offset:+d} °C: zapisuji základní teplotu {new_base} °C (cíl {requested_temp} °C)",
        )

    target = _clamp(requested_temp, 35, 90)
    return ("pozadovana_teplota_kotle_ut", target, f"zapisuji základní teplotu kotle {target} °C")


# Backwards compatibility re-export (moved to state_machine.py)
from state_machine import PresetModeController, ServiceMenuReadController  # noqa: E402, F401
