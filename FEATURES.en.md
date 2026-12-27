<div align="center">

<img height="72" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda Feature Coverage

**Comparison of the current add-on version against the full specification in the official PANDA controller manual.**

[![Back to README](https://img.shields.io/badge/Back-README.en.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.en.md)
[![Add-on Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Version&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

[Čeština](FEATURES.md) | **English**

</div>

---

**Legend:** ✅ Fully covered &nbsp;|&nbsp; 🟡 Partially covered &nbsp;|&nbsp; ❌ Not yet covered

---

## 1. Temperature Sensors & Core Values

| Feature (per manual)                                                              | Status | Entity / implementation                | Notes                                                          |
|-----------------------------------------------------------------------------------|:------:|----------------------------------------|----------------------------------------------------------------|
| CH boiler temperature                                                             |   ✅   | `teplota_kotle`                        | Read continuously from line `04` across all screens            |
| Target boiler temperature (`Tzad`)                                                |   ✅   | `zadana_teplota`                       | Parsed directly from display text                              |
| DHW tank temperature (`Ttuv`)                                                     |   ✅   | `teplota_tuv`                          | Fetched via **Read other temperatures** macro and auto-refresh |
| Feeder temperature (`Tpod`)                                                       |   ✅   | `teplota_podavace`                     | Fetched via **Read other temperatures** macro and auto-refresh |
| Circulation temperature (`Tcir`)                                                  |   ✅   | `teplota_cirkulace`                    | Fetched via **Read other temperatures** macro and auto-refresh |
| Underfloor heating temperature (`Tpdl`)                                           |   ✅   | `teplota_podlahovky`                   | Fetched via **Read other temperatures** macro and auto-refresh |
| Boiler operating state (`VYPNUTÝ`, `TOPENÍ`, `REGULACE`, `DOZOR`, `UHASÍNÁNÍ`, …) |   ✅   | `stav_kotle`, `kotel_zapnuty`          | Read from the main screen and reflected in `climate`           |
| Operating mode (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`)                               |   ✅   | `rezim`, `rezim_kod`                   | Code translated to localized mode name                         |
| Clock, day of week & firmware version                                             |   ✅   | `cas_kotle`, `den_v_tydnu`, `verze_fw` | Clock from main screen; day and firmware from menu             |

---

## 2. Front-Panel Status LEDs & Outputs (Section 1.4.2)

| Panel indicator                   | Status | Entity / bit                        | Notes                                               |
|-----------------------------------|:------:|-------------------------------------|-----------------------------------------------------|
| **Fuel feeder**                   |   ✅   | `podavac` (`status_byte & 0x01`)    | Binary sensor for feeder motor state                |
| **Fan**                           |   ✅   | `ventilator` (`status_byte & 0x02`) | Binary sensor for fan state                         |
| **CH circulation pump**           |   ✅   | `cerpadlo` (`status_byte & 0x04`)   | Binary sensor for central heating pump state        |
| **DHW pump**                      |   ✅   | `cerpadlo_tuv` (`status_byte & 0x08`)        | Pending live confirmation (mapped per manual Section 1.4.2 LED order) |
| **Underfloor heating pump**       |   ✅   | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Pending live confirmation (mapped per manual Section 1.4.2 LED order) |
| **Circulation pump (secondary)**  |   ✅   | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Pending live confirmation (mapped per manual Section 1.4.2 LED order) |
| **Room thermostat (`TERMOSTAT`)** |   ✅   | `pokojovy_termostat` (`status_byte & 0x40`)  | Hardware-verified room target-reached indicator                       |
| **`ALARM` warning LED**           |   ✅   | `alarm_dioda` (`status_byte & 0x80`)         | Combined with LCD alarms into `alarm` (pending live confirmation)     |

*(The raw hexadecimal status byte is exposed via the diagnostic `status_bajt` sensor to help map the remaining bits.)*

---

## 3. Control & Operating Modes (Sections 1.4.1, 5, 9)

| Feature (per manual)                                               | Status | Implementation                                                           | Notes                                                                                         |
|--------------------------------------------------------------------|:------:|--------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| Emulation of all 6 physical panel buttons                          |   ✅   | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Sent in the 3rd virtual display slot (address `02`)                                           |
| Boiler power on / off (feeder + fan)                               |   ✅   | `zap_vyp` button & `climate` (`off` / `heat`)                            | Includes state verification and a 2 s safety cooldown                                         |
| Switching operating modes (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |   ✅   | `zmena_rezimu` button & `climate` (`preset_mode`)                        | Direct selection (`cmd/preset_mode`) automatically cycles to the requested mode with loop protection |
| Changing target boiler temperature (`Tzad`) from HA                |   ✅   | `climate` (`+/-`, `35–90 °C`) & `number` (`pozadovana_teplota_kotle_ut`) | Gated by `allow_parameter_write: true`; LCD-verified stepping, blocked during active alarms |
| Editing main menu parameters from HA                               |   ✅   | 13 configuration `number` entities (`cmd/set_<param>`)                   | Gated by `allow_parameter_write: true`; bounds checks, page-title lock & blink handling     |
| Manual control / manual feeding (Section 5.3)                      |   ❌   | —                                                                        | No dedicated switches/macros for manual feeder, fan (+ speed), or CH pump control             |
| Weekly schedule (`KAL`, Section 9.2)                               |   ❌   | —                                                                        | Reading or editing the 24-hour × 7-day schedule (offsets + DHW/C/P pumps) is not covered      |
| Setting boiler clock & date from HA (Section 5.7)                  |   ✅   | `odchylka_casu_kotle`, `synchronizovat_cas` button                       | Manual and automatic clock sync (hours → minutes → day, `auto_time_sync_threshold_minutes`, 6 h cooldown) |
| DHW priority (`PRIOR. Ttuv`, Section 6.2.1)                        |   🟡   | `priorita_tuv`                                                           | Display indication is parsed as a binary sensor; toggling from HA is not yet implemented             |
| Factory reset (Section 10.1)                                       |   ❌   | —                                                                        | Intentionally omitted as a dedicated button to avoid accidental resets                        |

---

## 4. Main Menu Parameters (Sections 4.1, 10.1)

All **13 user-configurable parameters** from the PANDA main menu are covered for **reading** (automatically ~35 s after startup when `auto_read_params_on_start: true`, via the **Read boiler parameters** macro, or passively while browsing the menu) and for **writing from HA** (`allow_parameter_write: true`, with step-by-step LCD verification).

| Menu parameter                 | Manual range     | Read | Write from HA | Add-on entity                  |
|--------------------------------|------------------|:----:|:-------------:|--------------------------------|
| Target CH boiler temperature   | `35–90 °C`       |  ✅  |      ✅       | `pozadovana_teplota_kotle_ut`  |
| Night offset                   | `-10 to +10 °C`  |  ✅  |      ✅       | `nocni_korekce`                |
| Eco offset                     | `0 to -10 °C`    |  ✅  |      ✅       | `ekonomicka_korekce`           |
| CH pump start temperature      | `Off / 25–70 °C` |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_ut`  |
| DHW pump shutoff temperature   | `Off / 30–80 °C` |  ✅  |      ✅       | `teplota_vypnuti_cerpadla_tuv` |
| Feed duration                  | `Off / 1–205 s`  |  ✅  |      ✅       | `doba_podavani`                |
| Feed pause duration            | `1–150 s`        |  ✅  |      ✅       | `doba_mezi_podavanim`          |
| Feed multiplier (standby)      | `Off / 1–20`     |  ✅  |      ✅       | `nasobek_podavani`             |
| Fan purge duration             | `Off / 5–59 s`   |  ✅  |      ✅       | `doba_profouknuti_ventilatoru` |
| Fan pause duration             | `1–99 min`       |  ✅  |      ✅       | `doba_prestavky_ventilatoru`   |
| Fan speed                      | `10–100 %`       |  ✅  |      ✅       | `otacky_ventilatoru`           |
| Standby fan speed              | `10–100 %`       |  ✅  |      ✅       | `otacky_ventilatoru_dozor`     |
| Controller shutoff temperature | `25–35 °C`       |  ✅  |      ✅       | `teplota_vypnuti_regulatoru`   |

> [!NOTE]
> For all 5 parameters that the manual allows setting to `Vyp` / `Off` (`CH pump start temperature`, `DHW pump shutoff temperature`,
`Feed duration`, `Feed multiplier`, `Fan purge duration`), the parser handles disabled states (`VYP` / `OFF` / `WYŁ` / `AUS` / `KI`):
returning `0` for durations and multiplier, `"None"` (`unknown` in HA) for `teplota_zapnuti_cerpadla_ut`, and the localized `off_label` for `teplota_vypnuti_cerpadla_tuv`.

---

## 5. Service Menu (Sections 4.2, 10.2)

From the **Service settings** section, the add-on currently reads only the **firmware version** (`verze_fw`). Parameters
inside the service menu are not yet read or modified:

| Service parameter group    | Read | Write from HA | Items per manual                                                                                                            |
|----------------------------|:----:|:-------------:|-----------------------------------------------------------------------------------------------------------------------------|
| Boiler limits & regulation |  ❌  |      ❌       | `language`, `min temperature` (35–55 °C), `max temperature` (60–90 °C), `hysteresis` (1–5 °C)                               |
| Fan (non-standard models)  |  ❌  |      ❌       | `min fan power` (20–70 %), `max fan power` (20–70 %)                                                                        |
| Safety & burn-out          |  ❌  |      ❌       | `out-of-fuel detection time`, `feeder alarm temperature`, `fuel push-out time`, `heating timeout`, `extinguishing time`     |
| Pumps & room thermostat    |  ❌  |      ❌       | `pump off interval` (`TERM` mode), `DHW priority`, start/stop temperatures for `DHW`, `circulation`, and `underfloor` pumps |

---

## 6. Alarms & Protections (Section 8)

Alarms and sensor faults are detected from LCD text across all screens (with guards against false positives on user and service menu pages) and exposed via `alarm`, `alarm_typ` (with JSON attributes on `kovarson_panda/alarm_attributes`), `porucha_cidla`, and `porucha_cidla_detail`. The hardware `ALARM` LED bit in `status_bajt` is awaiting live alarm capture.

| Alarm / fault (per manual)                        | Display message (CZ)                             | Status | Notes                                                                                     |
|---------------------------------------------------|--------------------------------------------------|:------:|-------------------------------------------------------------------------------------------|
| Boiler overheating (> 90 °C) / STB thermal cutout | `PŘETOPENÍ`                                      |   ✅   | `alarm` (`ON`), `alarm_typ` = Boiler overheat (`overheat`)                                |
| Boiler high-temp warning (80–90 °C)               | `PŘEHŘÁTÍ`                                       |   ✅   | `alarm` (`ON`), `alarm_typ` = Boiler overheating (`overheating`)                          |
| Feeder overheating (burn-back protection)         | `TEPLOTA PODAVAČE`                               |   ✅   | `alarm` (`ON`), `alarm_typ` = Feeder overheat (`feeder_overheat`)                         |
| Temperature drop / out of fuel                    | `KLESÁ TEPLOTA`                                  |   ✅   | `alarm` (`ON`), `alarm_typ` = Temperature drop / out of fuel (`temp_drop`)                |
| Frost protection (< 5 °C)                         | `ZAMRZNUTÍ`                                      |   ✅   | `alarm` (`ON`), `alarm_typ` = Frost protection (`frost_protection`)                       |
| Jammed feeder / electronic shear pin              | `ZÁVLAČKA` / feeder jam                          |   ✅   | `alarm` (`ON`), `alarm_typ` = Jammed feeder (shear pin) (`shear_pin`)                     |
| Temperature sensor faults (Section 8.7)           | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |   ✅   | `alarm` (`ON`), `porucha_cidla` (`ON`), faulty sensor in `porucha_cidla_detail`           |

---

## 7. Add-on & Home Assistant / MQTT Enhancements

| Area                                              | Status | Description                                                                                                                                                                               |
|---------------------------------------------------|:------:|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Automatic / manual entity language (10 languages) |   ✅   | Auto-detects language from Home Assistant (`language: auto`) or lets you force `cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`, keeping identical `unique_id`s and MQTT topics |
| Live LCD screen preview in HA                     |   ✅   | Publishes the current 4 LCD display lines to `lcd_displej` (JSON attributes `line_1..line_4`, `screen`, `is_main_screen`); suppressed during background auto-refresh |
| Configurable virtual display address              |   ✅   | Select panel address (`panel_address`: `1`, `2`, or `3`) in `config.yaml` with CRC-8 packet generation (`poly=0xD5`, reflected `0xAB`) |
| Incoming RS485 CRC-8 filtering                    |   ✅   | Passive `[DEBUG][CRC]` diagnostics plus optional strict frame dropping (`strict_crc: true`)                                             |
| Automatic parameter readout on startup            |   ✅   | Runs once ~35 s after startup (`auto_read_params_on_start: true`)                                                                       |
| Multilingual boiler display parser                |   ✅   | Supports menus, day codes, states, DHW priority, and alarms in `cs`, `sk`, `pl`, `en`, and `de`                                         |
| MQTT Availability (`LWT`)                         |   ✅   | Publishes `online` / `offline` availability status via MQTT LWT and when RS485 frames time out (> 60 s)                                                              |
| Direct `preset_mode` selection in `climate`       |   ✅   | Handles `cmd/preset_mode` by returning home, cycling to the requested operating mode, and detecting unavailable modes                                                |
| Re-sync on Home Assistant restart                 |   ✅   | Subscribes to `homeassistant/status` (`online`) to republish Auto-Discovery, availability, and latest states                                                         |
| Home Assistant Ingress Web UI                     |   ✅   | Built-in live virtual boiler panel (LCD, 8 LEDs, controls, parameters) and RS485 Diagnostics tab (`enable_web_ui: true`) with LCD log copy and JSON export           |
| Network RS485 converters (`serial_url`)           |   ✅   | Supports `socket://host:port` and `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, ser2net) with zero extra dependencies                                   |
| Operation & CRC-8 diagnostics                     |   ✅   | `stav_operace` and `rs485_kvalita` (%) sensors with JSON attributes; `OFF` (`0` / `VYP`) write support for all 5 main menu parameters that allow disabling           |
| Opt-in `water_heater` & custom DHW name           |   ✅   | Opt-in `enable_water_heater` (default `false`) and `tuv_sensor_name` (e.g. *Radiator temperature*) for users repurposing the DHW input                               |
| Automation blueprints                             |   ✅   | Ready-to-use blueprints in `blueprints/automation/`: alarm alerts (`alarm_notification.yaml`) and weather-compensated `Tzad` curve (`equithermal_curve.yaml`)        |
