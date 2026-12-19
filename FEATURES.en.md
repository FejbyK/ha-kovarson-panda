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
| **DHW pump**                      |   ❌   | —                                   | Remaining bits of `status_bajt` are not yet decoded |
| **Underfloor heating pump**       |   ❌   | —                                   | Remaining bits of `status_bajt` are not yet decoded |
| **Circulation pump (secondary)**  |   ❌   | —                                   | Remaining bits of `status_bajt` are not yet decoded |
| **Room thermostat (`TERMOSTAT`)** |   ❌   | —                                   | Room target-reached indicator is not yet decoded    |
| **`ALARM` warning LED**           |   ❌   | —                                   | Not yet decoded as a dedicated `binary_sensor`      |

*(The raw hexadecimal status byte is exposed via the diagnostic `status_bajt` sensor to help map the remaining bits.)*

---

## 3. Control & Operating Modes (Sections 1.4.1, 5, 9)

| Feature (per manual)                                               | Status | Implementation                                                           | Notes                                                                                         |
|--------------------------------------------------------------------|:------:|--------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| Emulation of all 6 physical panel buttons                          |   ✅   | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Sent in the 3rd virtual display slot (address `02`)                                           |
| Boiler power on / off (feeder + fan)                               |   ✅   | `zap_vyp` button & `climate` (`off` / `heat`)                            | Includes state verification and a 2 s safety cooldown                                         |
| Switching operating modes (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |   🟡   | `zmena_rezimu` button                                                    | Cyclic button press works; direct `climate` `preset_mode` selection is not yet handled        |
| Changing target boiler temperature (`Tzad`) from HA                |   ❌   | —                                                                        | `climate` entity does not yet expose target temperature controls (`+/-`) or a `number` entity |
| Editing main menu parameters from HA                               |   ❌   | —                                                                        | Currently read-only; writing values back to the menu is not implemented                       |
| Manual control / manual feeding (Section 5.3)                      |   ❌   | —                                                                        | No dedicated switches/macros for manual feeder, fan (+ speed), or CH pump control             |
| Weekly schedule (`KAL`, Section 9.2)                               |   ❌   | —                                                                        | Reading or editing the 24-hour × 7-day schedule (offsets + DHW/C/P pumps) is not covered      |
| Setting boiler clock & date from HA (Section 5.7)                  |   ❌   | —                                                                        | E.g. automatic time sync after power outages > 48 h                                           |
| DHW priority (`PRIOR. Ttuv`, Section 6.2.1)                        |   ❌   | —                                                                        | Display indication and toggling of DHW priority are not parsed separately                     |
| Factory reset (Section 10.1)                                       |   ❌   | —                                                                        | Intentionally omitted as a dedicated button to avoid accidental resets                        |

---

## 4. Main Menu Parameters (Sections 4.1, 10.1)

All **13 user-configurable parameters** from the PANDA main menu are covered for **reading** via the **Read boiler
parameters** macro (or passively during manual menu navigation); **writing from HA** is not yet implemented.

| Menu parameter                 | Manual range     | Read | Write from HA | Add-on entity                  |
|--------------------------------|------------------|:----:|:-------------:|--------------------------------|
| Target CH boiler temperature   | `35–90 °C`       |  ✅  |      ❌       | `pozadovana_teplota_kotle_ut`  |
| Night offset                   | `-10 to +10 °C`  |  ✅  |      ❌       | `nocni_korekce`                |
| Eco offset                     | `0 to -10 °C`    |  ✅  |      ❌       | `ekonomicka_korekce`           |
| CH pump start temperature      | `Off / 25–70 °C` |  ✅  |      ❌       | `teplota_zapnuti_cerpadla_ut`  |
| DHW pump shutoff temperature   | `Off / °C`       |  ✅  |      ❌       | `teplota_vypnuti_cerpadla_tuv` |
| Feed duration                  | `Off / 1–205 s`  |  ✅  |      ❌       | `doba_podavani`                |
| Feed pause duration            | `1–150 s`        |  ✅  |      ❌       | `doba_mezi_podavanim`          |
| Feed multiplier (standby)      | `Off / 1–20`     |  ✅  |      ❌       | `nasobek_podavani`             |
| Fan purge duration             | `Off / 5–59 s`   |  ✅  |      ❌       | `doba_profouknuti_ventilatoru` |
| Fan pause duration             | `1–99 min`       |  ✅  |      ❌       | `doba_prestavky_ventilatoru`   |
| Fan speed                      | `10–100 %`       |  ✅  |      ❌       | `otacky_ventilatoru`           |
| Standby fan speed              | `10–100 %`       |  ✅  |      ❌       | `otacky_ventilatoru_dozor`     |
| Controller shutoff temperature | `25–35 °C`       |  ✅  |      ❌       | `teplota_vypnuti_regulatoru`   |

> [!NOTE]
> For parameters that the manual allows setting to `Vyp` / `Off` (`CH pump start temperature`, `Feed duration`,
`Feed multiplier`, `Fan purge duration`), the parser currently handles the text `VYP` state only for
`teplota_vypnuti_cerpadla_tuv`; the others expect numeric values.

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

| Alarm / fault (per manual)                        | Display message (CZ)                             | Status | Notes                                                                               |
|---------------------------------------------------|--------------------------------------------------|:------:|-------------------------------------------------------------------------------------|
| Boiler overheating (> 90 °C) / STB thermal cutout | `PŘETOPENÍ`                                      |   🟡   | May appear only as raw text in `stav_kotle`; no dedicated alarm `binary_sensor` yet |
| Boiler high-temp warning (80–90 °C)               | `PŘEHŘÁTÍ`                                       |   🟡   | Same as above – dedicated alarm entity for HA notifications pending                 |
| Feeder overheating (burn-back protection)         | `TEPLOTA PODAVAČE`                               |   🟡   | Same as above – can currently be monitored via HA automations on `teplota_podavace` |
| Temperature drop / out of fuel                    | `KLESÁ TEPLOTA`                                  |   🟡   | No dedicated alarm `binary_sensor` yet                                              |
| Frost protection (< 5 °C)                         | `ZAMRZNUTÍ`                                      |   🟡   | No dedicated alarm `binary_sensor` yet                                              |
| Temperature sensor faults (Section 8.7)           | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |   ❌   | No dedicated fault detection or per-sensor diagnostic entity yet                    |

---

## 7. Add-on & Home Assistant / MQTT Enhancements

| Area                                              | Status | Description                                                                                                                                                                               |
|---------------------------------------------------|:------:|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Automatic / manual entity language (10 languages) |   ✅   | Auto-detects language from Home Assistant (`language: auto`) or lets you force `cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`, keeping identical `unique_id`s and MQTT topics |
| Live LCD screen preview in HA                     |   ❌   | Publish the current 4 LCD display lines as a text entity for easier remote button navigation                                                                                              |
| Configurable virtual display address              |   ❌   | Allow choosing panel address (`1`, `2`, or `3`) in `config.yaml` instead of hardcoding address `02`                                                                                       |
| MQTT Availability (`LWT`)                         |   ✅   | Publishes `online` / `offline` availability status via MQTT LWT and when RS485 frames time out (> 60 s)                                                                                   |
| Direct `preset_mode` selection in `climate`       |   ❌   | Handle `cmd/preset_mode` by automatically cycling to the requested operating mode                                                                                                         |
