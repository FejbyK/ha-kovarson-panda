import re
import unicodedata
from dataclasses import dataclass

STATUS_BIT_FEEDER = 0x01
STATUS_BIT_FAN = 0x02
STATUS_BIT_CH_PUMP = 0x04
STATUS_BIT_DHW_PUMP = 0x08
STATUS_BIT_FLOOR_PUMP = 0x10
STATUS_BIT_CIRC_PUMP = 0x20
STATUS_BIT_THERMOSTAT = 0x40
STATUS_BIT_ALARM = 0x80

KNOWN_STATUS_BITS = {
    STATUS_BIT_FEEDER: "podavac",
    STATUS_BIT_FAN: "ventilator",
    STATUS_BIT_CH_PUMP: "cerpadlo",
    STATUS_BIT_DHW_PUMP: "cerpadlo_tuv",
    STATUS_BIT_FLOOR_PUMP: "cerpadlo_podlahovky",
    STATUS_BIT_CIRC_PUMP: "cerpadlo_cirkulace",
    STATUS_BIT_THERMOSTAT: "pokojovy_termostat",
    STATUS_BIT_ALARM: "alarm_dioda",
}

_AUX_TEMP_RE = re.compile(r"\b(?:ttuv|tpod|tcir|tpdl)\s*=")
_PURE_TZAD_RE = re.compile(r"tzad\s*=\s*\d+\s*°?c?")
_PURE_SETTING_VALUE_RE = re.compile(
    r"(?:-?\d+\s*(?:°?c|%|min|h|s)|\d+m\s*:\s*\d+s|\d+|vyp|zap|off|on|ano|ne|tak|nie|yes|no|ja|nein|v\d+.*)"
)
_CRITICAL_NON_SETTING_RE = re.compile(
    r"vadn|vymen|pretopen|prehrat|przegrz|overheat|uberhitz|zamrz|zamarz|frost|kles|spadek"
)

_MENU_TITLE_SUBSTRINGS = (
    # CS / SK
    "servisni nastaveni",
    "nastaveni casu",
    "rucni ovladani",
    "rucni podavani",
    "otacky ventilatoru",
    "doba prestavky",
    "doba profouknuti",
    "doba podavani",
    "doba mezi podavanim",
    "nasobek podavani",
    "ekonomicka korekce",
    "nocni korekce",
    "pozadovana teplota",
    "teplota vypnuti",
    "teplota zapnuti",
    "cas zjisteni",
    "cas vypnuti",
    "priorita",
    "hystereze",
    "minimalni teplota",
    "maximalni teplota",
    "min. vykon",
    "max. vykon",
    "doba topeni",
    "doba uhasinani",
    "presypani",
    "jazyk",
    "teplota podavace - alarm",
    "cas nedostatku",
    "doba presypavani",
    "maximalni vykon",
    "minimalni vykon",
    "teplota zap-",
    "teplota vyp-",
    "priorita t.u.v.",
    # PL
    "ustawienia serwisowe",
    "ustawienie czasu",
    "reczne sterowanie",
    "obroty wentylatora",
    "czas podawania",
    "przerwa podawania",
    "czas przedmuchu",
    "krotnosc podawania",
    "korekta ekonomiczna",
    "korekta nocna",
    "temperatura zadana",
    "temperatura zalaczenia",
    "temperatura wylaczenia",
    "temperatura podajnika",
    "czas braku",
    "maksymalna moc",
    "minimalna moc",
    # EN
    "service settings",
    "time settings",
    "manual control",
    "fan speed",
    "feed time",
    "feed pause",
    "target temp",
    "pump start",
    "pump stop",
    "eco offset",
    "night offset",
    "feeder alarm",
    "fuel shortage",
    "hysteresis",
    # DE
    "serviceeinstellung",
    "zeiteinstellung",
    "handbetrieb",
    "geblasedrehzahl",
    "forderzeit",
    "solltemperatur",
)

_SENSOR_PATTERNS = (
    ("dhw", re.compile(r"\b(?:ttuv|t\.?\s*u\.?\s*v\.?|tuv|bojler|c\.?\s*w\.?\s*u\.?|cwu|dhw|ww)\b|warmwasser")),
    ("feeder", re.compile(r"\b(?:tpod|t\.?\s*pod\.?)\b|podav|podajnik|feeder|schnecke")),
    ("circulation", re.compile(r"\b(?:tcir|t\.?\s*cir\.?)\b|cirk|cyrkul|\bcirc\b|zirkul")),
    ("underfloor", re.compile(r"\b(?:tpdl|t\.?\s*pdl\.?)\b|podlah|podlog|floor|boden")),
    ("boiler", re.compile(r"\b(?:u\.?\s*t\.?|c\.?\s*o\.?)\b|kotl|kotel|kociol|boiler|kessel")),
)

_SENSOR_FAULT_RE = re.compile(
    r"\bvadn|\bvymen|poruch\w*\s+cidl|chyb\w*\s+cidl|err\w*\s+cidl"
    r"|uszkodz\w*\s+czuj|czujnik\w*\s*(?:uszkodz|blad|awari)|(?:uszkodz|blad|awari)\w*.*czujnik|\bwymien"
    r"|fuhler\w*\s*(?:fehler|defekt)"
    r"|sensor\s*(?:error|err|fault|fail|defekt)"
)
_OVERHEAT_RE = re.compile(r"pretopen|\bp\s+etopen|\bstb\b|przegrz\w*.*(?:kryt|kotl|co)|overheat|uberhitz")
_FEEDER_OVERHEAT_RE = re.compile(
    r"teplot\w*\s+podav|podav\w*.*(?:alarm|prehr|p\s+eh)|(?:alarm|prehr|p\s+eh).*podav|prohor|t\.?\s*podav"
    r"|temp\w*\s+podajn|podajn\w*.*(?:alarm|przegrz)|feeder\s*(?:temp|overheat)|schneck\w*.*(?:temp|uberhitz)"
)
_OVERHEATING_RE = re.compile(r"prehrat|prehret|\bp\s+eh\s*r?at|przegrz|high\s*temp")
_TEMP_DROP_RE = re.compile(
    r"kles\w*\s+teplot|nedostat\w*\s+paliv|vyhas|bez\s+paliv"
    r"|spadek\s*temp|brak\s*(?:opalu|paliwa)"
    r"|temp\w*\s*drop|no\s*fuel|out\s*of\s*fuel"
    r"|temperaturabfall|kein\s*brennstoff"
)
_FROST_RE = re.compile(r"zamrz|\bmraz\b|zamarz|frost|freez")
_SHEAR_PIN_RE = re.compile(
    r"zavlack|\bz\s+vla\s*ck|zablok\w*\s+podav|pretiz\w*\s+podav|blok\w*\s+snek"
    r"|zawlecz|zablok\w*\s*podajn|feeder\s*jam|auger\s*jam|scherstift|blockiert"
)
_GENERIC_ALARM_RE = re.compile(
    r"\balarm\b|\bporucha\b|\bchyba\b|\bawaria\b|\bblad\b|\bfault\b|\berror\b|\bfehler\b|\bstorung\b")


@dataclass(frozen=True)
class AlarmResult:
    active: bool
    code: str
    sensor_fault: bool
    sensor_code: str
    raw_text: str


def format_status_byte_diff(prev: int | None, curr: int) -> str:
    if prev is None:
        active = []
        for bit in range(8):
            mask = 1 << bit
            if curr & mask:
                label = KNOWN_STATUS_BITS.get(mask, f"unknown_bit{bit}")
                active.append(f"+0x{mask:02x}({label})")
        details = ", ".join(active) if active else "none"
        return f"init 0x{curr:02x}: {details}"

    changes = []
    for bit in range(8):
        mask = 1 << bit
        was_set = bool(prev & mask)
        is_set = bool(curr & mask)
        if was_set != is_set:
            label = KNOWN_STATUS_BITS.get(mask, f"unknown_bit{bit}")
            sign = "+" if is_set else "-"
            changes.append(f"{sign}0x{mask:02x}({label})")
    details = ", ".join(changes) if changes else "no change"
    return f"0x{prev:02x} -> 0x{curr:02x}: {details}"


def normalize_lcd_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped.lower().replace("ł", "l")).strip()


def _is_menu_settings_page(norm_full: str, norm_l3: str) -> bool:
    if _AUX_TEMP_RE.search(norm_full):
        return True
    if any(title in norm_full for title in _MENU_TITLE_SUBSTRINGS):
        return True
    if _PURE_SETTING_VALUE_RE.fullmatch(norm_l3) and not _CRITICAL_NON_SETTING_RE.search(norm_full):
        return True
    return False


def _identify_faulty_sensor(norm_text: str) -> str:
    for sensor_code, pattern in _SENSOR_PATTERNS:
        if pattern.search(norm_text):
            return sensor_code
    return "unknown"


def detect_alarm(snapshot: tuple[str, str, str, str], is_main_screen: bool) -> AlarmResult | None:
    l0, l1, l2, l3 = snapshot

    if is_main_screen:
        relevant_lines = [
            line
            for line in (l1, l2, l3)
            if line.strip() and not _PURE_TZAD_RE.fullmatch(normalize_lcd_text(line))
        ]
        scan_text = " ".join(relevant_lines)
        raw_text = l3.strip() or " | ".join(line.strip() for line in relevant_lines if line.strip())
    else:
        relevant_lines = [line.strip() for line in snapshot if line.strip()]
        scan_text = " ".join(relevant_lines)
        raw_text = " | ".join(relevant_lines)
        if _is_menu_settings_page(normalize_lcd_text(scan_text), normalize_lcd_text(l3)):
            return None

    norm = normalize_lcd_text(scan_text)

    if _SENSOR_FAULT_RE.search(norm):
        return AlarmResult(
            active=True,
            code="sensor_fault",
            sensor_fault=True,
            sensor_code=_identify_faulty_sensor(norm),
            raw_text=raw_text,
        )
    if _FEEDER_OVERHEAT_RE.search(norm):
        return AlarmResult(
            active=True,
            code="feeder_overheat",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _OVERHEAT_RE.search(norm):
        return AlarmResult(
            active=True,
            code="overheat",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _OVERHEATING_RE.search(norm):
        return AlarmResult(
            active=True,
            code="overheating",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _TEMP_DROP_RE.search(norm):
        return AlarmResult(
            active=True,
            code="temp_drop",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _FROST_RE.search(norm):
        return AlarmResult(
            active=True,
            code="frost_protection",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _SHEAR_PIN_RE.search(norm):
        return AlarmResult(
            active=True,
            code="shear_pin",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )
    if _GENERIC_ALARM_RE.search(norm):
        return AlarmResult(
            active=True,
            code="generic_alarm",
            sensor_fault=False,
            sensor_code="none",
            raw_text=raw_text,
        )

    if is_main_screen:
        if not l3.strip():
            return None
        return AlarmResult(
            active=False,
            code="none",
            sensor_fault=False,
            sensor_code="none",
            raw_text="",
        )
    return None
