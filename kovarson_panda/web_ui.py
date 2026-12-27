"""Self-contained Home Assistant Ingress Web UI for Kovarson Panda (virtual LCD & RS485 diagnostics)."""

from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Callable

from boiler_logic import WRITABLE_PARAMETERS

MAX_BODY_BYTES = 512
DEFAULT_INGRESS_PORT = 8099
HA_INGRESS_ALLOWED_IPS = frozenset({"172.30.32.2", "127.0.0.1", "::1"})


def _normalize_client_ip(addr: str) -> str:
    ip = str(addr or "").strip()
    if ip.lower().startswith("::ffff:"):
        return ip[7:]
    return ip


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
            "strict_crc": False,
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
        return {
            "seq": self.seq,
            "lcd_lines": list(self.lcd_lines),
            "is_main_screen": self.is_main_screen,
            "rs485_online": self.rs485_online,
            "mqtt_online": self.mqtt_online,
            "status_byte": self.status_byte,
            "values": dict(self.values),
            "operation": dict(self.operation),
            "rs485_stats": dict(self.rs485_stats),
            "config": dict(self.config_info),
            "param_specs": param_specs,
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
:root {
  --bg: #0f1419;
  --card: #182028;
  --card-alt: #1f2a34;
  --border: #2a3744;
  --text: #e6edf3;
  --muted: #8b9bb0;
  --accent: #e03131;
  --ok: #2f9e44;
  --warn: #f08c00;
  --bad: #e03131;
  --lcd-bg: #103224;
  --lcd-fg: #96f2a8;
  --lcd-border: #1e6043;
  --lcd-alarm-bg: #3b1114;
  --lcd-alarm-fg: #ffb4b4;
  --lcd-alarm-border: #a61e24;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.4;
}
.container {
  max-width: 1080px;
  margin: 0 auto;
  padding: 16px;
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 16px;
  margin-bottom: 14px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 1.15rem;
  font-weight: 700;
}
.brand-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--accent);
  box-shadow: 0 0 10px rgba(224,49,49,0.7);
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.badge {
  font-size: 0.78rem;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--card-alt);
  border: 1px solid var(--border);
  color: var(--muted);
  font-weight: 600;
}
.badge.ok { color: #b2f2bb; border-color: #2b8a3e; background: rgba(47,158,68,0.18); }
.badge.bad { color: #ffc9c9; border-color: #c92a2a; background: rgba(224,49,49,0.2); }
.badge.warn { color: #ffe066; border-color: #e67700; background: rgba(240,140,0,0.18); }
.tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 14px;
}
.tab-btn {
  padding: 8px 16px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--card);
  color: var(--muted);
  font-weight: 600;
  cursor: pointer;
}
.tab-btn.active {
  color: var(--text);
  background: var(--card-alt);
  border-color: var(--accent);
}
.tab-pane { display: none; }
.tab-pane.active { display: block; }
.grid-2 {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
  margin-bottom: 14px;
}
.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
}
.card h2 {
  margin: 0 0 12px 0;
  font-size: 0.95rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
}
.lcd {
  font-family: "JetBrains Mono", "Fira Code", Consolas, monospace;
  background: var(--lcd-bg);
  color: var(--lcd-fg);
  border: 2px solid var(--lcd-border);
  border-radius: 10px;
  padding: 14px 16px;
  font-size: clamp(1rem, 2.5vw, 1.35rem);
  line-height: 1.45;
  white-space: pre;
  overflow-x: auto;
  min-height: 132px;
  box-shadow: inset 0 0 18px rgba(0,0,0,0.45);
  margin-bottom: 12px;
}
.lcd.alarm {
  background: var(--lcd-alarm-bg);
  color: var(--lcd-alarm-fg);
  border-color: var(--lcd-alarm-border);
}
.leds {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 14px;
}
@media (max-width: 560px) {
  .leds { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.led-item {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 0.8rem;
  padding: 6px 8px;
  border-radius: 8px;
  background: var(--card-alt);
  border: 1px solid var(--border);
  color: var(--muted);
}
.led-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #3a4654;
  flex-shrink: 0;
}
.led-item.on { color: var(--text); border-color: #2b8a3e; }
.led-item.on .led-dot { background: #40c057; box-shadow: 0 0 8px #40c057; }
.led-item.on.alarm-led { border-color: #c92a2a; }
.led-item.on.alarm-led .led-dot { background: #fa5252; box-shadow: 0 0 8px #fa5252; }
.btn-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}
button.ctrl {
  padding: 9px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--card-alt);
  color: var(--text);
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}
button.ctrl:hover:not(:disabled) { border-color: #5c7080; background: #263340; }
button.ctrl:active:not(:disabled) { transform: translateY(1px); }
button.ctrl:disabled { opacity: 0.42; cursor: not-allowed; }
button.ctrl.primary { border-color: #2b8a3e; background: rgba(47,158,68,0.2); }
button.ctrl.danger { border-color: #c92a2a; background: rgba(224,49,49,0.2); }
.btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.btn-row button.ctrl { flex: 1 1 auto; }
.hint {
  margin-top: 8px;
  font-size: 0.78rem;
  color: var(--muted);
}
.temps-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
}
.temp-box {
  background: var(--card-alt);
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 10px 12px;
}
.temp-label { font-size: 0.76rem; color: var(--muted); margin-bottom: 4px; }
.temp-val { font-size: 1.35rem; font-weight: 700; }
.params-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
.params-table th, .params-table td {
  padding: 7px 6px;
  border-bottom: 1px solid var(--border);
  text-align: left;
}
.params-table th { color: var(--muted); font-weight: 600; font-size: 0.78rem; }
.param-edit {
  display: flex;
  gap: 5px;
  align-items: center;
}
.param-edit input {
  width: 72px;
  padding: 4px 6px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg);
  color: var(--text);
}
.toast {
  position: fixed;
  right: 16px;
  bottom: 16px;
  background: #24303c;
  border: 1px solid var(--border);
  color: var(--text);
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 0.85rem;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.2s;
  max-width: 360px;
}
.toast.show { opacity: 1; }
.toast.err { border-color: #c92a2a; background: #3b1719; }
.diag-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}
.diag-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}
.diag-log {
  background: #0a0e12;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px;
  font-family: "JetBrains Mono", Consolas, monospace;
  font-size: 0.78rem;
  max-height: 440px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
.diag-line { padding: 2px 0; border-bottom: 1px solid #161d24; }
.diag-kind-LCD { color: #74c0fc; }
.diag-kind-STATUS { color: #ffd43b; }
.diag-kind-CRC { color: #ff8787; }
.diag-kind-OP { color: #8ce99a; }
</style>
</head>
<body>
<div class="container">
  <div class="topbar">
    <div class="brand">
      <span class="brand-dot"></span>
      <span>Kovarson Panda</span>
      <span class="badge" id="b-version">v1.12.0</span>
    </div>
    <div class="badges">
      <span class="badge" id="b-rs485">RS485: —</span>
      <span class="badge" id="b-mqtt">MQTT: —</span>
      <span class="badge" id="b-crc">CRC: —</span>
      <span class="badge" id="b-op">Operace: —</span>
    </div>
  </div>

  <div class="tabs">
    <button class="tab-btn active" data-tab="panel">Panel kotle</button>
    <button class="tab-btn" data-tab="diag">Diagnostika RS485</button>
  </div>

  <div id="tab-panel" class="tab-pane active">
    <div class="grid-2">
      <div class="card">
        <h2>Živý LCD displej a stavové LED</h2>
        <div class="lcd" id="lcd-screen">Načítám data...</div>
        <div class="leds" id="leds-grid"></div>
        <div class="btn-row">
          <button class="ctrl primary" id="btn-power-on">Zapnout kotel</button>
          <button class="ctrl danger" id="btn-power-off">Vypnout kotel</button>
        </div>
        <div class="btn-row" id="modes-row"></div>
        <div class="btn-row">
          <button class="ctrl" data-cmd="nacist_teploty" data-val="PRESS">Načíst teploty</button>
          <button class="ctrl" data-cmd="nacist_parametry" data-val="PRESS">Načíst parametry</button>
          <button class="ctrl" data-cmd="synchronizovat_cas" data-val="PRESS">Sync času</button>
        </div>
      </div>

      <div class="card">
        <h2>Teploty a stav</h2>
        <div class="temps-grid" id="temps-grid"></div>
        <h2 style="margin-top:16px">Fyzická tlačítka panelu</h2>
        <div class="btn-grid">
          <button class="ctrl raw-btn" data-cmd="sipka_nahoru" data-val="PRESS">▲ Nahoru</button>
          <button class="ctrl raw-btn" data-cmd="enter" data-val="PRESS">ENTER</button>
          <button class="ctrl raw-btn" data-cmd="zmena_rezimu" data-val="PRESS">Režim</button>
          <button class="ctrl raw-btn" data-cmd="sipka_dolu" data-val="PRESS">▼ Dolů</button>
          <button class="ctrl raw-btn" data-cmd="zpet" data-val="PRESS">Zpět (Domů)</button>
          <button class="ctrl raw-btn" data-cmd="zap_vyp" data-val="PRESS">Zap / Vyp</button>
        </div>
        <div class="hint" id="raw-hint"></div>
      </div>
    </div>

    <div class="card">
      <h2>Parametry kotle z menu</h2>
      <div class="hint" id="write-hint" style="margin:0 0 8px 0"></div>
      <div style="overflow-x:auto">
        <table class="params-table">
          <thead>
            <tr>
              <th>Parametr</th>
              <th>Aktuální hodnota</th>
              <th>Úprava</th>
            </tr>
          </thead>
          <tbody id="params-body"></tbody>
        </table>
      </div>
    </div>
  </div>

  <div id="tab-diag" class="tab-pane">
    <div class="card">
      <h2>Statistiky RS485 a CRC-8</h2>
      <div class="diag-stats" id="diag-stats"></div>
      <div class="diag-toolbar">
        <button class="ctrl" id="btn-copy-lcd">Kopírovat LCD log</button>
        <a class="ctrl" style="text-decoration:none;display:inline-block" href="./api/diagnostics" download="kovarson-panda-diagnostics.json">Stáhnout diagnostiku (JSON)</a>
        <span class="hint" style="margin:0">Tip: při zátopu otevři RUČNÍ OVLÁDÁNÍ na kotli a klikni na Kopírovat LCD log.</span>
      </div>
      <div class="diag-log" id="diag-log"></div>
    </div>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
(function() {
  const LED_KEYS = [
    ["podavac", false],
    ["ventilator", false],
    ["cerpadlo", false],
    ["cerpadlo_tuv", false],
    ["cerpadlo_podlahovky", false],
    ["cerpadlo_cirkulace", false],
    ["pokojovy_termostat", false],
    ["alarm_dioda", true],
  ];
  const MODE_CODES = ["NOR", "D/N", "EKO", "KAL", "TERM"];
  const TEMP_KEYS = [
    ["teplota_kotle", "°C"],
    ["zadana_teplota", "°C"],
    ["teplota_tuv", "°C"],
    ["teplota_podavace", "°C"],
    ["teplota_cirkulace", "°C"],
    ["teplota_podlahovky", "°C"],
    ["stav_kotle", ""],
    ["rezim", ""],
    ["cas_kotle", ""],
    ["alarm_typ", ""],
  ];

  let latestState = null;
  let toastTimer = null;
  let paramsBuiltForWrite = null;

  function showToast(msg, isErr) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = "toast show" + (isErr ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = "toast"; }, 3500);
  }

  async function sendCommand(action, value) {
    try {
      const resp = await fetch("./api/command", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, value }),
      });
      const data = await resp.json().catch(() => ({ ok: resp.ok, message: resp.statusText }));
      showToast(data.message || (data.ok ? "Odesláno" : "Chyba"), !resp.ok);
    } catch (e) {
      showToast("Chyba komunikace s doplňkem: " + e.message, true);
    }
  }

  function setBadge(id, text, cls) {
    const el = document.getElementById(id);
    el.textContent = text;
    el.className = "badge" + (cls ? " " + cls : "");
  }

  function render(state) {
    latestState = state;
    const vals = state.values || {};
    const cfg = state.config || {};
    const labels = state.labels || {};
    const sensorLabels = labels.sensors || {};
    const binLabels = labels.binary_sensors || {};
    const modeNames = labels.mode_names || {};

    if (cfg.version) {
      document.getElementById("b-version").textContent = "v" + cfg.version;
    }
    setBadge("b-rs485", "RS485: " + (state.rs485_online ? "online" : "offline"), state.rs485_online ? "ok" : "bad");
    setBadge("b-mqtt", "MQTT: " + (state.mqtt_online ? "online" : "offline"), state.mqtt_online ? "ok" : "bad");
    const stats = state.rs485_stats || {};
    const q = typeof stats.quality_pct === "number" ? stats.quality_pct.toFixed(1) + "%" : "—";
    setBadge("b-crc", "CRC: " + q, stats.frames_total > 0 ? (stats.quality_pct >= 98 ? "ok" : "warn") : "");
    const op = state.operation || {};
    setBadge("b-op", op.label || "Nečinný", op.state && op.state !== "idle" ? "warn" : "");

    // LCD
    const lcd = document.getElementById("lcd-screen");
    const lines = (state.lcd_lines || ["", "", "", ""]).map(l => l || "");
    lcd.textContent = lines.some(Boolean) ? lines.join("\n") : "(čekám na rámce RS485)";
    lcd.className = "lcd" + (vals.alarm === "ON" ? " alarm" : "");

    // LEDs
    const ledsGrid = document.getElementById("leds-grid");
    ledsGrid.textContent = "";
    for (const [k, isAlarm] of LED_KEYS) {
      const on = vals[k] === "ON";
      const item = document.createElement("div");
      item.className = "led-item" + (on ? " on" : "") + (isAlarm ? " alarm-led" : "");
      const dot = document.createElement("span");
      dot.className = "led-dot";
      const lbl = document.createElement("span");
      lbl.textContent = binLabels[k] || k;
      item.appendChild(dot);
      item.appendChild(lbl);
      ledsGrid.appendChild(item);
    }

    // Modes
    const modesRow = document.getElementById("modes-row");
    if (!modesRow.dataset.built) {
      modesRow.dataset.built = "1";
      for (const code of MODE_CODES) {
        const b = document.createElement("button");
        b.className = "ctrl";
        b.textContent = modeNames[code] || code;
        b.addEventListener("click", () => sendCommand("preset_mode", code));
        modesRow.appendChild(b);
      }
    }

    // Raw buttons toggle
    const allowRaw = !!cfg.allow_raw_buttons;
    document.querySelectorAll(".raw-btn").forEach(btn => { btn.disabled = !allowRaw; });
    document.getElementById("raw-hint").textContent = allowRaw
      ? "Přímá tlačítka jsou povolena (allow_raw_buttons: true)."
      : "Přímá tlačítka jsou vypnuta pro bezpečnost. Zapněte allow_raw_buttons v konfiguraci doplňku.";

    // Temps
    const tempsGrid = document.getElementById("temps-grid");
    tempsGrid.textContent = "";
    for (const [k, unit] of TEMP_KEYS) {
      const box = document.createElement("div");
      box.className = "temp-box";
      const l = document.createElement("div");
      l.className = "temp-label";
      l.textContent = (k === "teplota_tuv" && cfg.tuv_label) ? cfg.tuv_label : (sensorLabels[k] || k);
      const v = document.createElement("div");
      v.className = "temp-val";
      const raw = vals[k];
      v.textContent = (raw === undefined || raw === null || raw === "") ? "—" : (unit ? `${raw} ${unit}` : String(raw));
      box.appendChild(l);
      box.appendChild(v);
      tempsGrid.appendChild(box);
    }

    // Parameters table
    const allowWrite = !!cfg.allow_parameter_write;
    document.getElementById("write-hint").textContent = allowWrite
      ? "Zápis parametrů je povolen (allow_parameter_write: true). Každý krok je ověřován přímo na LCD displeji."
      : "Zápis parametrů je pouze pro čtení (allow_parameter_write: false).";
    const specs = state.param_specs || {};
    const tbody = document.getElementById("params-body");
    if (paramsBuiltForWrite !== allowWrite) {
      tbody.textContent = "";
      paramsBuiltForWrite = allowWrite;
      for (const [pkey, spec] of Object.entries(specs)) {
        const tr = document.createElement("tr");
        const tdName = document.createElement("td");
        tdName.textContent = sensorLabels[pkey] || pkey;
        const tdVal = document.createElement("td");
        tdVal.id = "pval-" + pkey;
        tdVal.textContent = "—";
        const tdEdit = document.createElement("td");
        if (allowWrite) {
          const wrap = document.createElement("div");
          wrap.className = "param-edit";
          const inp = document.createElement("input");
          inp.type = "number";
          inp.min = spec.min;
          inp.max = spec.max;
          inp.step = spec.step;
          inp.id = "pinp-" + pkey;
          const bSet = document.createElement("button");
          bSet.className = "ctrl";
          bSet.textContent = "Uložit";
          bSet.addEventListener("click", () => {
            if (inp.value !== "") sendCommand("set_" + pkey, inp.value);
          });
          wrap.appendChild(inp);
          wrap.appendChild(bSet);
          if (spec.allow_off) {
            const bOff = document.createElement("button");
            bOff.className = "ctrl";
            bOff.textContent = labels.off_label || "VYP";
            bOff.addEventListener("click", () => sendCommand("set_" + pkey, "OFF"));
            wrap.appendChild(bOff);
          }
          tdEdit.appendChild(wrap);
        } else {
          tdEdit.textContent = "—";
        }
        tr.appendChild(tdName);
        tr.appendChild(tdVal);
        tr.appendChild(tdEdit);
        tbody.appendChild(tr);
      }
    }
    for (const [pkey, spec] of Object.entries(specs)) {
      const tdVal = document.getElementById("pval-" + pkey);
      if (!tdVal) continue;
      const raw = vals[pkey];
      if (raw === undefined || raw === null || raw === "") {
        tdVal.textContent = "—";
      } else if (raw === "None") {
        tdVal.textContent = labels.off_label || "VYP";
      } else {
        tdVal.textContent = spec.unit && !String(raw).includes(spec.unit) ? `${raw} ${spec.unit}` : String(raw);
      }
    }

    // Diagnostics stats
    const ds = document.getElementById("diag-stats");
    ds.textContent = "";
    const statItems = [
      ["Kvalita CRC-8", q],
      ["Rámce celkem", stats.frames_total ?? 0],
      ["CRC OK", stats.frames_crc_ok ?? 0],
      ["CRC chyby", stats.frames_crc_err ?? 0],
      ["TX pakety", stats.tx_packets_sent ?? 0],
      ["TX stale skipy", stats.tx_stale_skips ?? 0],
      ["Reconnecty", stats.serial_reconnects ?? 0],
      ["Připojení", cfg.connection || "—"],
      ["Status bajt", typeof state.status_byte === "number" ? "0x" + state.status_byte.toString(16).padStart(2, "0") : "—"],
      ["Hlavní obrazovka", state.is_main_screen ? "ANO" : "NE"],
    ];
    for (const [k, v] of statItems) {
      const box = document.createElement("div");
      box.className = "temp-box";
      const l = document.createElement("div");
      l.className = "temp-label";
      l.textContent = k;
      const val = document.createElement("div");
      val.style.fontWeight = "700";
      val.textContent = String(v);
      box.appendChild(l);
      box.appendChild(val);
      ds.appendChild(box);
    }

    // Diagnostics log
    const logEl = document.getElementById("diag-log");
    logEl.textContent = "";
    const entries = (state.diag_log || []).slice().reverse();
    for (const e of entries) {
      const row = document.createElement("div");
      row.className = "diag-line diag-kind-" + (e.kind || "INFO");
      row.textContent = `[${e.ts || ""}] [${e.kind || "INFO"}] ${e.message || ""}`;
      logEl.appendChild(row);
    }
  }

  // Tab switching
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    });
  });

  // Fixed button handlers
  document.getElementById("btn-power-on").addEventListener("click", () => sendCommand("climate_mode", "heat"));
  document.getElementById("btn-power-off").addEventListener("click", () => sendCommand("climate_mode", "off"));
  document.querySelectorAll("[data-cmd]").forEach(btn => {
    btn.addEventListener("click", () => sendCommand(btn.dataset.cmd, btn.dataset.val));
  });

  document.getElementById("btn-copy-lcd").addEventListener("click", async () => {
    const entries = ((latestState && latestState.diag_log) || [])
      .filter(e => e.kind === "LCD" || e.kind === "STATUS" || e.kind === "OP")
      .map(e => `[${e.ts}] [${e.kind}] ${e.message}`)
      .join("\n");
    const text = entries || "(žádné LCD záznamy)";
    try {
      await navigator.clipboard.writeText(text);
      showToast("LCD log zkopírován do schránky.");
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      showToast("LCD log zkopírován do schránky.");
    }
  });

  // Initial load + SSE stream
  fetch("./api/state").then(r => r.json()).then(render).catch(() => {});
  if (window.EventSource) {
    const es = new EventSource("./api/events");
    es.onmessage = (ev) => {
      try {
        render(JSON.parse(ev.data));
      } catch (_) {}
    };
  }
})();
</script>
</body>
</html>
"""


class WebUIServer:
    """HTTP + SSE server serving the Home Assistant Ingress panel."""

    def __init__(
        self,
        state: WebUIState,
        dispatch_command: Callable[[str, object], tuple[int, str]],
        bind_host: str = "0.0.0.0",
        port: int = DEFAULT_INGRESS_PORT,
        allowed_ips: set[str] | frozenset[str] | None = None,
    ) -> None:
        self.state = state
        self.dispatch_command = dispatch_command
        self.bind_host = bind_host
        self.port = int(port)
        self.allowed_ips = frozenset(_normalize_client_ip(ip) for ip in allowed_ips) if allowed_ips is not None else None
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

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                return

            def _check_access(self) -> bool:
                if allowed_ips is None:
                    return True
                client_ip = _normalize_client_ip(self.client_address[0] if self.client_address else "")
                if client_ip not in allowed_ips:
                    self._send_json(403, {"ok": False, "message": "Forbidden"})
                    return False
                return True

            def _normalized_path(self) -> str:
                raw = self.path.split("?", 1)[0]
                if raw != "/" and raw.endswith("/"):
                    return raw.rstrip("/")
                return raw or "/"

            def _send_common_headers(self, no_store: bool = False) -> None:
                self.send_header("X-Content-Type-Options", "nosniff")
                if no_store:
                    self.send_header("Cache-Control", "no-store")

            def _send_json(self, code: int, payload: dict, extra_headers: dict[str, str] | None = None) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._send_common_headers(no_store=True)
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
                    self._send_common_headers(no_store=False)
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
                elif path == "/api/events":
                    self._handle_sse()
                else:
                    self._send_json(404, {"ok": False, "message": "Not found"})

            def _handle_sse(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self._send_common_headers(no_store=True)
                self.end_headers()
                try:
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
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return

            def do_POST(self) -> None:  # noqa: N802
                if not self._check_access():
                    return
                path = self._normalized_path()
                if path != "/api/command":
                    self._send_json(404, {"ok": False, "message": "Not found"})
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
                raw = self.rfile.read(length)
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

        class _ReusableHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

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
