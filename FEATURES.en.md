<div align="center">

<img height="72" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda Feature Coverage

**Comparison of the current add-on version against the full specification in the official PANDA controller manual.**

[![Back to README](https://img.shields.io/badge/Back-README.en.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.en.md)
[![Add-on Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Version&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

[Čeština](FEATURES.md) | **English**

</div>

---

**Legend:** ✅ Fully covered &nbsp;|&nbsp; 🟡 Partially covered &nbsp;|&nbsp; ❌ Not yet covered &nbsp;|&nbsp; 🔒 Intentionally disabled / read-only (safety)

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
| **DHW pump**                      |   ✅   | `cerpadlo_tuv` (`status_byte & 0x08`)        | Bit observed during midnight pump exercise (`0:00`, `0x24 → 0x2c → 0x3c`); awaiting load confirmation |
| **Underfloor heating pump**       |   ✅   | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Bit observed during midnight pump exercise (`0:00`, `0x2c → 0x3c`); awaiting load confirmation |
| **Circulation pump (secondary)**  |   ✅   | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Bit observed during midnight pump exercise (`0:00`, `0x04 → 0x24`); awaiting load confirmation |
| **Room thermostat (`TERMOSTAT`)** |   ✅   | `pokojovy_termostat` (`status_byte & 0x40`)  | Hardware-verified room target-reached indicator                       |
| **`ALARM` warning LED**           |   ✅   | `alarm_dioda` (`status_byte & 0x80`)         | Combined with LCD alarms into `alarm` (pending live alarm capture)    |

*(The raw hexadecimal status byte is exposed via the diagnostic `status_bajt` sensor to help map the remaining bits.)*

---

## 3. Control & Operating Modes (Sections 1.4.1, 5, 9)

| Feature (per manual)                                               | Status | Implementation                                                           | Notes                                                                                         |
|--------------------------------------------------------------------|:------:|--------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| Emulation of all 6 physical panel buttons                          |   ✅   | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Sent in the 3rd virtual display slot (address `02`)                                           |
| Boiler power on / off (feeder + fan)                               |   ✅   | `zap_vyp` button & `climate` (`off` / `heat`)                            | Includes state verification and a 2 s safety cooldown                                         |
| Switching operating modes (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |   ✅   | `zmena_rezimu` button & `climate` (`preset_mode`)                        | Direct selection (`cmd/preset_mode`) automatically cycles to the requested mode with loop protection |
| Changing target boiler temperature (`Tzad`) from HA                |   ✅   | `climate` (`+/-`, `35–90 °C`) & `number` (`pozadovana_teplota_kotle_ut`) | Gated by `allow_parameter_write: true`; smart offset handling in `D/N`, `EKO`, and `KAL` modes, blocked during alarms |
| Editing main menu parameters from HA                               |   ✅   | `11` `number` + `2` `select` (`OFF / °C`) entities (`cmd/set_<param>`)   | Gated by `allow_parameter_write: true`; bounds checks, page-title lock & blink handling     |
| Manual control / manual feeding (Section 5.3)                      |   ✅   | `rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru` | Opt-in `allow_manual_control: true`; real LED bits, `availability` interlocks, alarm blocking, and safe `OK` exit |
| Weekly schedule (`KAL`, Section 9.2)                               |   ❌   | —                                                                        | Reading or editing the 24-hour × 7-day schedule (offsets + DHW/C/P pumps) is not covered      |
| Setting boiler clock & date from HA (Section 5.7)                  |   ✅   | `odchylka_casu_kotle`, `synchronizovat_cas` button                       | Manual and auto sync with exact `:00` commit, **Waiting for :00** (`waiting_time_sync`) status, circular hour+minute lead & click dedup |
| DHW priority (`PRIOR. Ttuv`, Section 6.2.1)                        |   ✅   | `priorita_tuv` + `priorita_tuv_nastaveni` (`switch`)                     | Live LCD indication plus read/write setting in the service menu (`allow_service_write: true`) |
| Factory reset (Section 10.1)                                       |   🔒   | —                                                                        | Intentionally omitted as a dedicated button to avoid accidental resets                        |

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
> Of the 5 main menu parameters that the manual allows setting to `Vyp` / `Off`, the **2 temperature parameters**
(`teplota_zapnuti_cerpadla_ut` `25–70 °C` and `teplota_vypnuti_cerpadla_tuv` `30–80 °C`) are exposed as HA
**`select`** entities with options `[OFF, min °C, …, max °C]` (localized `off_label` across all 10 languages; the
optional `water_heater` entity continues to use `teplota_vypnuti_cerpadla_tuv_num`). The remaining **3 duration/multiplier
parameters** (`doba_podavani`, `nasobek_podavani`, `doba_profouknuti_ventilatoru`) use **`number`** entities where
**`0 = OFF`**.

---

## 5. Service Menu (Sections 4.2, 10.2)

All **18 verified items** inside **Service settings** (`v2.22c` firmware) are covered for **reading** (exclusively via
the manual **Read service parameters** button / `nacist_servisni_parametry` or passively while browsing; firmwares that
require a PIN safely abort and return home). **Optional writing** for 15 operational items is gated by the separate
opt-in option **`allow_service_write: true`** (default `false`): **`5` `select` entities** (`OFF / 20–80 °C`),
**`9` `number` entities** (5 of which use `0 = OFF`), and **`1` `switch` entity** (`priorita_tuv_nastaveni`). Safety
limits and language (`🔒`) remain strictly **read-only**.

| Service menu parameter                | Range / type            | Read | Write from HA | Add-on entity                        | Notes                                       |
|---------------------------------------|-------------------------|:----:|:-------------:|--------------------------------------|---------------------------------------------|
| Boiler language                       | language selection      |  ✅  |      🔒       | `servis_jazyk`                       | Intentionally read-only                     |
| DHW pump start temperature            | `Off / 20–80 °C`        |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_tuv`       | `select` (`OFF`, `20 °C` … `80 °C`)         |
| Underfloor pump start temperature     | `Off / 20–80 °C`        |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_podlahovky`| `select` (`OFF`, `20 °C` … `80 °C`)         |
| Circulation pump start temperature    | `Off / 20–80 °C`        |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_cirkulace` | `select` (`OFF`, `20 °C` … `80 °C`)         |
| Underfloor pump shutoff temperature   | `Off / 20–80 °C`        |  ✅  |      ✅       | `teplota_vypnuti_cerpadla_podlahovky`| `select` (`OFF`, `20 °C` … `80 °C`)         |
| Circulation pump shutoff temperature  | `Off / 20–80 °C`        |  ✅  |      ✅       | `teplota_vypnuti_cerpadla_cirkulace` | `select` (`OFF`, `20 °C` … `80 °C`)         |
| Extinguishing time                    | `Off / 1–24 h`          |  ✅  |      ✅       | `doba_uhasinani`                     | `number` (`0 = OFF`)                        |
| Heating time                          | `Off / 1–24 h`          |  ✅  |      ✅       | `doba_topeni`                        | `number` (`0 = OFF`)                        |
| Fuel transfer time                    | `Off / 1–60 min`        |  ✅  |      ✅       | `doba_presypavani_paliva`            | `number` (`0 = OFF`)                        |
| Feeder temperature – alarm            | temperature (`°C`)      |  ✅  |      🔒       | `teplota_podavace_alarm`             | Safety limit — intentionally read-only      |
| DHW priority (setting)                | `YES / NO`              |  ✅  |      ✅       | `priorita_tuv_nastaveni`             | `switch` (with direction-flip fallback)     |
| Pump shutoff delay (`TERM` mode)      | `Off / 1–60 min`        |  ✅  |      ✅       | `cas_vypnuti_cerpadla`               | `number` (`0 = OFF`)                        |
| Fuel shortage time                    | `Off / 1–240 min`       |  ✅  |      ✅       | `cas_nedostatku_paliva`              | `number` (`0 = OFF`)                        |
| Maximum fan power                     | `1–100`                 |  ✅  |      ✅       | `maximalni_vykon_ventilatoru`        | `number`                                    |
| Minimum fan power                     | `1–100`                 |  ✅  |      ✅       | `minimalni_vykon_ventilatoru`        | `number`                                    |
| Hysteresis                            | `1–15 °C`               |  ✅  |      ✅       | `hystereze`                          | `number`                                    |
| Maximum temperature                   | temperature (`°C`)      |  ✅  |      🔒       | `maximalni_teplota`                  | Safety limit — intentionally read-only      |
| Minimum temperature                   | `20–65 °C`              |  ✅  |      ✅       | `minimalni_teplota`                  | `number`                                    |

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
| Live LCD screen preview in HA                     |   ✅   | Publishes the current 4 LCD display lines to `lcd_displej` (JSON attributes `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`); suppressed during background auto-refresh |
| Configurable virtual display address              |   ✅   | Select panel address (`panel_address`: `1`, `2`, or `3`) in `config.yaml` with CRC-8 packet generation (`poly=0xD5`, reflected `0xAB`) |
| Incoming RS485 CRC-8 filtering                    |   ✅   | Passive `[DEBUG][CRC]` diagnostics plus optional strict frame dropping (`strict_crc: true`)                                             |
| Low-latency USB-RS485 (`1 ms`) & edit safety locks |  ✅   | Automatic FTDI `latency_timer=1ms`, single press + `2× btn_idle` release, and `edit_mode` safety abort guards (immediate `zpet` without saving) |
| Automatic parameter readout on startup            |   ✅   | Runs once ~35 s after startup (`auto_read_params_on_start: true`)                                                                       |
| Multilingual boiler display parser                |   ✅   | Supports menus, day codes, states, DHW priority, and alarms in `cs`, `sk`, `pl`, `en`, and `de`                                         |
| MQTT Availability (`LWT`)                         |   ✅   | Publishes `online` / `offline` availability status via MQTT LWT and when RS485 frames time out (> 60 s)                                                              |
| Direct `preset_mode` selection in `climate`       |   ✅   | Handles `cmd/preset_mode` by returning home, cycling to the requested operating mode, and detecting unavailable modes                                                |
| Re-sync on Home Assistant restart                 |   ✅   | Subscribes to `homeassistant/status` (`online`) to republish Auto-Discovery, availability, and latest states                                                         |
| Home Assistant Ingress Web UI                     |   ✅   | Photorealistic live Kovarson Panda front panel (backlit 4-line LCD with normal/edit/alarm colors, red 7-segment `°C`, 6 blue + 2 red LEDs with close-up icons, 6 clickable buttons with manual-mode icons) (`enable_web_ui: true`) |
| Native Lovelace card (`kovarson-panda-card.js`)   |   ✅   | Same photorealistic front panel on any HA dashboard (including mobile app & Nabu Casa, auto entity lookup across all 10 languages, served at `/api/card.js`)         |
| Network RS485 converters (`serial_url`)           |   ✅   | Supports `socket://host:port` and `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, ser2net) with zero extra dependencies                                   |
| Operation & CRC-8 diagnostics                     |   ✅   | `stav_operace` (incl. **Waiting for :00**) and `rs485_kvalita` (%) with JSON attributes (`tx_packets_sent`, `tx_stale_skips`); `OFF` writes via `select` (`°C`) and `0 = OFF` (`number`) |
| Opt-in `water_heater` & custom DHW name           |   ✅   | Opt-in `enable_water_heater` (default `false`) and `tuv_sensor_name` (e.g. *Radiator temperature*) for users repurposing the DHW input                               |
| Automation blueprints                             |   ✅   | Ready-to-use blueprints in `blueprints/automation/`: alarm alerts (`alarm_notification.yaml`) and weather-compensated `Tzad` curve (`equithermal_curve.yaml`)        |

---

> [!TIP]
> **Summary (what remains from the manual):** All sensors, alarms, main menu (13/13 read & write), service menu (18/18 read, 15/18 write; 3 safety/language items intentionally read-only), manual control (Section 5.3), exact `:00` clock sync, live Ingress panel, and Lovelace card are covered. The only remaining major items are:
> - **Weekly schedule `KAL`** (Section 9.2),
> - live verification of the hardware **`ALARM` LED bit (`0x80`)** during a real alarm.
