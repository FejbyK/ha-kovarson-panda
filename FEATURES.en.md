<div align="center">

<img height="72" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda Feature Coverage

Comparison of what the add-on currently supports against the official PANDA controller manual.

[![Back to README](https://img.shields.io/badge/Back-README.en.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.en.md)
[![Add-on Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Version&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

[Čeština](FEATURES.md) | **English**

</div>

---

**Legend:** ✅ Supported &nbsp;|&nbsp; 🟡 Partial &nbsp;|&nbsp; ❌ Not implemented &nbsp;|&nbsp; 🔒 Intentionally
read-only / disabled (safety)

---

## 1. Temperature Sensors & Core Values

| Feature (per manual)                                                              | Status | Add-on entity                          | Notes                                                      |
|-----------------------------------------------------------------------------------|:------:|----------------------------------------|------------------------------------------------------------|
| CH boiler temperature                                                             |   ✅   | `teplota_kotle`                        | Read continuously from line `04` across all screens        |
| Target boiler temperature (`Tzad`)                                                |   ✅   | `zadana_teplota`                       | Read from the main screen                                  |
| DHW tank temperature (`Ttuv`)                                                     |   ✅   | `teplota_tuv`                          | Via **Read other temperatures** macro and auto-refresh     |
| Feeder temperature (`Tpod`)                                                       |   ✅   | `teplota_podavace`                     | Via **Read other temperatures** macro and auto-refresh     |
| Circulation temperature (`Tcir`)                                                  |   ✅   | `teplota_cirkulace`                    | Via **Read other temperatures** macro and auto-refresh     |
| Underfloor heating temperature (`Tpdl`)                                           |   ✅   | `teplota_podlahovky`                   | Via **Read other temperatures** macro and auto-refresh     |
| Boiler operating state (`VYPNUTÝ`, `TOPENÍ`, `REGULACE`, `DOZOR`, `UHASÍNÁNÍ`, …) |   ✅   | `stav_kotle`, `kotel_zapnuty`          | Also reflected in the `climate` entity state               |
| Operating mode (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`)                               |   ✅   | `rezim`, `rezim_kod`                   | Localized mode name plus raw code                          |
| Clock, day of week & firmware version                                             |   ✅   | `cas_kotle`, `den_v_tydnu`, `verze_fw` | Clock from main screen; day and firmware during menu scans |

---

## 2. Front-Panel Status LEDs (Section 1.4.2)

| Panel indicator                   | Status | Entity / bit                                 | Notes                                                                             |
|-----------------------------------|:------:|----------------------------------------------|-----------------------------------------------------------------------------------|
| **Fuel feeder**                   |   ✅   | `podavac` (`status_byte & 0x01`)             | Verified on hardware                                                              |
| **Fan**                           |   ✅   | `ventilator` (`status_byte & 0x02`)          | Verified on hardware                                                              |
| **CH circulation pump**           |   ✅   | `cerpadlo` (`status_byte & 0x04`)            | Verified on hardware                                                              |
| **DHW pump**                      |   ✅   | `cerpadlo_tuv` (`status_byte & 0x08`)        | Observed during midnight pump exercise (`0:00`, `0x24 → 0x2c → 0x3c`)             |
| **Underfloor heating pump**       |   ✅   | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Observed during midnight pump exercise (`0:00`, `0x2c → 0x3c`)                    |
| **Circulation pump (secondary)**  |   ✅   | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Observed during midnight pump exercise (`0:00`, `0x04 → 0x24`)                    |
| **Room thermostat (`TERMOSTAT`)** |   ✅   | `pokojovy_termostat` (`status_byte & 0x40`)  | Verified on hardware (room target temperature reached)                            |
| **`ALARM` warning LED**           |   ✅   | `alarm_dioda` (`status_byte & 0x80`)         | Combined with LCD alarms into `alarm`; awaiting live verification on a real alarm |

The raw hexadecimal status byte is also available in the diagnostic `status_bajt` sensor.

---

## 3. Control & Operating Modes (Sections 1.4.1, 5, 9)

| Feature (per manual)                                               | Status | Implementation                                                                                      | Notes                                                                                            |
|--------------------------------------------------------------------|:------:|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------|
| Emulation of all 6 panel buttons                                   |   ✅   | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp`                            | Enabled via `allow_raw_buttons: true`; configurable panel address `1–3` (default `2`)            |
| Boiler power on / off (feeder + fan)                               |   ✅   | `zap_vyp` & `climate` (`off` / `heat`)                                                              | Checks current state and enforces a 5 s power cooldown                                           |
| Switching operating modes (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |   ✅   | `zmena_rezimu` & `climate` (`preset_mode`)                                                          | Direct selection cycles to the target mode and detects unavailable modes                         |
| Changing target boiler temperature (`Tzad`)                        |   ✅   | `climate` (`35–90 °C`) & `pozadovana_teplota_kotle_ut`                                              | Requires `allow_parameter_write: true`; handles offsets in `D/N`, `EKO`, `KAL`; blocked on alarm |
| Editing main menu parameters                                       |   ✅   | `11` `number` + `2` `select` (`OFF / °C`) entities                                                  | Requires `allow_parameter_write: true`; every step verified directly on the LCD                  |
| Manual control / manual feeding (Section 5.3)                      |   ✅   | `rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru` | Opt-in via `allow_manual_control: true`; reads actual LED bits, blocked on alarm, exits via `OK` |
| Weekly schedule (`KAL`, Section 9.2)                               |   ❌   | —                                                                                                   | Reading and editing the 7-day × 24-hour schedule is not implemented yet                          |
| Setting boiler clock & day (Section 5.7)                           |   ✅   | `odchylka_casu_kotle`, `synchronizovat_cas` button                                                  | Manual and automatic sync committing right on `:00` (*Waiting for :00* status)                   |
| DHW priority (`PRIOR. Ttuv`, Section 6.2.1)                        |   ✅   | `priorita_tuv` + `priorita_tuv_nastaveni` (`switch`)                                                | Live indicator from the main screen plus read/write setting in the service menu                  |
| Factory reset (Section 10.1)                                       |   🔒   | —                                                                                                   | Intentionally omitted as a button to prevent accidental resets                                   |

---

## 4. Main Menu Parameters (Sections 4.1, 10.1)

All 13 main menu parameters are read after startup (`auto_read_params_on_start: true`), via **Read boiler parameters**,
or passively while browsing. Enabling `allow_parameter_write: true` makes all 13 writable with LCD verification.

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
> Of the five parameters that support an `Off` state, the two pump temperatures (`teplota_zapnuti_cerpadla_ut` and
`teplota_vypnuti_cerpadla_tuv`) are exposed as `select` entities with `OFF` plus each `°C` value. The remaining three
(`doba_podavani`, `nasobek_podavani`, `doba_profouknuti_ventilatoru`) use `number` entities where `0 = OFF`.

---

## 5. Service Menu (Sections 4.2, 10.2)

All 18 items in **Service settings** (verified on `v2.22c` firmware) are read via the manual **Read service parameters**
button or passively while browsing. On firmware revisions that ask for a PIN, the macro detects the prompt and backs out
safely. Writing the 15 operational items is enabled separately via `allow_service_write: true`; safety limits and
language always stay read-only.

| Service menu parameter               | Range / type       | Read | Write from HA | Add-on entity                         | Notes                               |
|--------------------------------------|--------------------|:----:|:-------------:|---------------------------------------|-------------------------------------|
| Boiler language                      | language selection |  ✅  |      🔒       | `servis_jazyk`                        | Intentionally read-only             |
| DHW pump start temperature           | `Off / 20–80 °C`   |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_tuv`        | `select` (`OFF`, `20 °C` … `80 °C`) |
| Underfloor pump start temperature    | `Off / 20–80 °C`   |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_podlahovky` | `select` (`OFF`, `20 °C` … `80 °C`) |
| Circulation pump start temperature   | `Off / 20–80 °C`   |  ✅  |      ✅       | `teplota_zapnuti_cerpadla_cirkulace`  | `select` (`OFF`, `20 °C` … `80 °C`) |
| Underfloor pump shutoff temperature  | `Off / 20–80 °C`   |  ✅  |      ✅       | `teplota_vypnuti_cerpadla_podlahovky` | `select` (`OFF`, `20 °C` … `80 °C`) |
| Circulation pump shutoff temperature | `Off / 20–80 °C`   |  ✅  |      ✅       | `teplota_vypnuti_cerpadla_cirkulace`  | `select` (`OFF`, `20 °C` … `80 °C`) |
| Extinguishing time                   | `Off / 1–24 h`     |  ✅  |      ✅       | `doba_uhasinani`                      | `number` (`0 = OFF`)                |
| Heating time                         | `Off / 1–24 h`     |  ✅  |      ✅       | `doba_topeni`                         | `number` (`0 = OFF`)                |
| Fuel transfer time                   | `Off / 1–60 min`   |  ✅  |      ✅       | `doba_presypavani_paliva`             | `number` (`0 = OFF`)                |
| Feeder temperature – alarm           | temperature (`°C`) |  ✅  |      🔒       | `teplota_podavace_alarm`              | Safety limit – read-only            |
| DHW priority (setting)               | `YES / NO`         |  ✅  |      ✅       | `priorita_tuv_nastaveni`              | `switch`                            |
| Pump shutoff delay (`TERM` mode)     | `Off / 1–60 min`   |  ✅  |      ✅       | `cas_vypnuti_cerpadla`                | `number` (`0 = OFF`)                |
| Fuel shortage time                   | `Off / 1–240 min`  |  ✅  |      ✅       | `cas_nedostatku_paliva`               | `number` (`0 = OFF`)                |
| Maximum fan power                    | `1–100`            |  ✅  |      ✅       | `maximalni_vykon_ventilatoru`         | `number`                            |
| Minimum fan power                    | `1–100`            |  ✅  |      ✅       | `minimalni_vykon_ventilatoru`         | `number`                            |
| Hysteresis                           | `1–15 °C`          |  ✅  |      ✅       | `hystereze`                           | `number`                            |
| Maximum temperature                  | temperature (`°C`) |  ✅  |      🔒       | `maximalni_teplota`                   | Safety limit – read-only            |
| Minimum temperature                  | `20–65 °C`         |  ✅  |      ✅       | `minimalni_teplota`                   | `number`                            |

---

## 6. Alarms & Protections (Section 8)

Alarms and sensor faults are parsed from LCD text across all screens (filtering out menu, service, and manual-control
titles to avoid false positives) and exposed via `alarm`, `alarm_typ`, `porucha_cidla`, and `porucha_cidla_detail`. The
hardware `ALARM` LED bit (`0x80`) still awaits confirmation during a live alarm.

| Alarm / fault (per manual)                        | Display message (CZ)                             | Status | Entity / value                                                           |
|---------------------------------------------------|--------------------------------------------------|:------:|--------------------------------------------------------------------------|
| Boiler overheating (> 90 °C) / STB thermal cutout | `PŘETOPENÍ`                                      |   ✅   | `alarm` (`ON`), `alarm_typ` = Boiler overheat (`overheat`)               |
| Boiler high-temp warning (80–90 °C)               | `PŘEHŘÁTÍ`                                       |   ✅   | `alarm` (`ON`), `alarm_typ` = Boiler overheating (`overheating`)         |
| Feeder overheating (burn-back protection)         | `TEPLOTA PODAVAČE`                               |   ✅   | `alarm` (`ON`), `alarm_typ` = Feeder overheat (`feeder_overheat`)        |
| Temperature drop / out of fuel                    | `KLESÁ TEPLOTA`                                  |   ✅   | `alarm` (`ON`), `alarm_typ` = Temperature drop (`temp_drop`)             |
| Frost protection (< 5 °C)                         | `ZAMRZNUTÍ`                                      |   ✅   | `alarm` (`ON`), `alarm_typ` = Frost protection (`frost_protection`)      |
| Jammed feeder / electronic shear pin              | `ZÁVLAČKA` / feeder jam                          |   ✅   | `alarm` (`ON`), `alarm_typ` = Jammed feeder (`shear_pin`)                |
| Temperature sensor faults (Section 8.7)           | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |   ✅   | `alarm` (`ON`), `porucha_cidla` (`ON`), sensor in `porucha_cidla_detail` |

---

## 7. Home Assistant & MQTT Features

| Feature                                   | Status | Description                                                                                                                                   |
|-------------------------------------------|:------:|-----------------------------------------------------------------------------------------------------------------------------------------------|
| Entity language (10 languages)            |   ✅   | `language: auto` follows HA (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`), keeping `unique_id`s and MQTT topics unchanged      |
| Multilingual boiler LCD parser            |   ✅   | Parses menus, day names, boiler states, DHW priority, and alarms in `cs`, `sk`, `pl`, `en`, and `de`                                          |
| Live LCD preview in HA                    |   ✅   | `lcd_displej` sensor with `line_1..line_4`, `screen`, `is_main_screen`, and `edit_mode`; suppressed during background macros                  |
| Virtual panel (Ingress Web UI)            |   ✅   | Front panel directly in the HA sidebar (`enable_web_ui: true`) matching HA's light/dark theme                                                 |
| Lovelace card (`kovarson-panda-card.js`)  |   ✅   | Same front panel on any HA dashboard (including mobile app & Nabu Casa); auto-installed and registered on startup (`auto_install_card: true`) |
| Configurable panel address & CRC-8        |   ✅   | Select `panel_address` (`1–3`) and strict incoming CRC-8 validation (`strict_crc: true`, with `false` fallback for other firmware revs)       |
| Low USB latency & edit safety guards      |   ✅   | Automatic FTDI `latency_timer=1ms`, 1× press + 2× release, and immediate `BACK` abort if edit mode is entered unexpectedly                    |
| Network RS485 bridge (`serial_url`)       |   ✅   | Supports `socket://host:port` and `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, `ser2net`)                                       |
| Availability (LWT) & HA restart re-sync   |   ✅   | Switches to `offline` after 60 s without valid RS485 frames; republishes discovery and states on `homeassistant/status` (`online`)            |
| Operation & bus diagnostics               |   ✅   | `stav_operace` and `rs485_kvalita` (% CRC-8 over the last 200 frames plus TX counters)                                                        |
| Optional `water_heater` & custom DHW name |   ✅   | Opt-in `enable_water_heater` and `tuv_sensor_name` when the DHW sensor input is used for another heating loop                                 |
| Automation blueprints                     |   ✅   | Ready-to-use blueprints in `blueprints/automation/` for alarm notifications and weather-compensated `Tzad` control                            |

---

### What's left from the manual

- **Weekly schedule `KAL`** (Section 9.2) – reading and editing the 7-day time program.
- **Live confirmation of the `ALARM` LED bit (`0x80`)** during a real boiler alarm.
