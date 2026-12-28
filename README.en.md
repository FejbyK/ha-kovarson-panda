<div align="center">

<img height="84" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda for Home Assistant

**RS485 → MQTT bridge for Kovarson Panda boilers – live temperatures, component states, main & service menu read/write,
manual control, exact `:00` clock sync, photorealistic virtual panel (Ingress Web UI & native Lovelace card), and a
Climate entity with MQTT Auto-Discovery.**

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/addons/)
[![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Version&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/Dockerfile)
[![RS485 → MQTT](https://img.shields.io/badge/RS485-MQTT-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/panda_mqtt.py)
[![MQTT Auto-Discovery](https://img.shields.io/badge/MQTT-Auto--Discovery-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery)

[Čeština](README.md) | **English**

</div>

---

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Live temperatures &amp; component states</strong><br />
      Continuously reads the current and target boiler temperatures, operating mode, boiler state, alarms, and all 8 status LEDs from the <strong>RS485</strong> bus (USB or TCP/RFC2217 bridge) with strict <strong>CRC-8</strong> validation enabled by default (<code>strict_crc: true</code>).
    </td>
    <td width="50%" valign="top">
      <strong>Automatic auxiliary temperature refresh</strong><br />
      Periodically switches to the sensor overview screen to read <strong>DHW</strong>, <strong>feeder</strong>, <strong>circulation</strong>, and <strong>underfloor heating</strong> temperatures – automatically deferring during manual browsing or manual control mode.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Main &amp; service menu (read &amp; write)</strong><br />
      Reads and optionally writes all <strong>13 main menu items</strong> (<code>11 number + 2 select</code> with <code>OFF</code>) and reads all <strong>18 service menu items</strong> (<code>nacist_servisni_parametry</code>; opt-in write for 15 items via <code>allow_service_write</code>, 3 safety/language items 🔒 read-only).
    </td>
    <td width="50%" valign="top">
      <strong>Remote &amp; manual control + virtual panel</strong><br />
      Emulates a virtual display panel (address <code>1–3</code>, automatic FTDI <code>1 ms</code> low-latency), adds opt-in <strong>manual control</strong> (<code>allow_manual_control</code>: feeder, fan + speed %, CH pump), and provides a photorealistic <strong>Ingress Web UI</strong> &amp; native <strong>Lovelace card</strong>.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Climate, exact clock sync &amp; 10 languages</strong><br />
      <code>climate</code> entity with smart offset handling in <code>D/N</code>, <code>EKO</code>, and <code>KAL</code>, direct <code>preset_mode</code>, exact <code>:00</code> clock sync (<em>Waiting for :00</em>), optional <code>water_heater</code> / <code>tuv_sensor_name</code>, and 10 entity languages.
    </td>
    <td width="50%" valign="top">
      <strong>Lightweight, secure &amp; blueprints</strong><br />
      Minimal Alpine container for <code>amd64</code>, <code>aarch64</code>, <code>armv7</code>, and <code>i386</code>, <strong>TLS</strong> support on port <code>8883</code>, ready-to-use automation blueprints, and automatic cleanup of obsolete entities.
    </td>
  </tr>
</table>

---

## Quick Installation

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FFejbyK%2Fha-kovarson-panda)

> [!TIP]
> Before installing, make sure you have a working **MQTT broker** (e.g. the official **Mosquitto broker** add-on) with
the **MQTT** integration enabled in Home Assistant, and a **USB–RS485 converter** wired to the boiler bus.

1. Click the **Add repository to Home Assistant** button above *(or in HA go to **Settings → Add-ons → Add-on
   Store → ⋮ → Repositories** → `https://github.com/FejbyK/ha-kovarson-panda`)*.
2. Search for **Kovarson Panda** in the Add-on Store and install it.
3. Open the **Configuration** tab, set your serial port (`serial_port`) and MQTT broker credentials.
4. Start the add-on – once connected to MQTT, the **Kovarson Panda** device automatically appears under **Settings →
   Devices & services → MQTT**.

<details>
<summary>Standalone Docker run and wiring tips</summary>

- **Stable serial device path**: instead of `/dev/ttyUSB0`, use a persistent `/dev/serial/by-id/...` path *(found in HA
  under **Settings → System → Hardware → All Hardware**)*.
- **RS485 bus**: the boiler communicates at `57600 baud`; the add-on listens to 19-byte display frames and transmits
  virtual keypad frames in the 3rd display slot (immediately after packet `aa 02`).
- **Encrypted MQTT (TLS)**: setting `mqtt_tls: true` or `mqtt_port: 8883` enables TLS encryption with strict certificate
  verification (for a custom CA, set `mqtt_ca_cert`, e.g. `/ssl/ca.crt`).
- **Running standalone in Docker (without HA Supervisor)**:
  ```bash
  docker build -t kovarson-panda ./kovarson_panda
  docker run -d --name kovarson-panda \
    --device=/dev/ttyUSB0:/dev/ttyUSB0 \
    -v /path/to/options.json:/data/options.json:ro \
    --restart unless-stopped \
    kovarson-panda
  ```

</details>

---

## Hardware & Wiring (USB–RS485)

### Recommended Converter

> [!TIP]
> For permanent connection to a boiler controller, choose a converter with **galvanic isolation** (protects both the
boiler board and your Home Assistant host from ground loops and voltage spikes), an **FTDI (`FT232RNL` / `FT232RL`)** or
**CP2102** chip, and **automatic TX/RX direction switching**. Quality chips also include a unique serial number so Home
Assistant keeps a stable `/dev/serial/by-id/...` path.

| Converter                                                   | Chip                  | Isolation & protection         | Notes                                                                                                             |
|-------------------------------------------------------------|-----------------------|--------------------------------|-------------------------------------------------------------------------------------------------------------------|
| **Waveshare USB TO RS485 (C)** *(recommended)*              | `FT232RNL`            | **Galvanic** + TVS / ESD       | Ideal for boiler installations – screw terminals (`A+`, `B-`, `GND`), status LEDs, and plug-and-play HAOS support |
| **DSD TECH SH-U11F**                                        | `FT232RL`             | **Galvanic**                   | Isolated alternative with a rugged USB-B connector, screw terminals, and RS485/RS422 support                      |
| **Waveshare Industrial USB TO RS485** / **DSD TECH SH-U10** | `FT232RNL` / `CP2102` | No *(Waveshare has TVS / ESD)* | Budget-friendly reliable option with native Linux drivers; suitable when galvanic isolation is not required       |

*(Avoid the cheapest unbranded non-isolated `CH340` dongles – they often lack surge protection and unique serial
numbers, causing `/dev/ttyUSB*` assignments to shift after reboots.)*

### Boiler Wiring Diagram

PANDA remote control panels are daisy-chained on a shared bus (see manual section 3, Fig. 5), so the converter can be
wired in **two ways**:

1. **With an existing remote display *(daisy-chained)*** – a 4-wire cable runs from the boiler to the existing remote
   panel (e.g. Panel #1 inside the house), and **2 data wires (`INFO+`, `INFO−`) continue from that panel to the
   USB–RS485 converter**. No need to pull a second cable all the way back to the boiler.
2. **Without a remote display *(direct)*** – connect the USB–RS485 converter directly to the **rear panel of the PANDA
   controller**, into the white 4-pin connector **#15** (*Remote control connector*, bottom right below the yellow RCA
   room thermostat jack).

In both cases, connect **only the 2 data wires (`INFO+` and `INFO−`)** to the USB–RS485 converter – the converter is
powered from your Home Assistant USB port.

> [!CAUTION]
> **Always unplug the controller from 230 V mains** before connecting or disconnecting any wiring. The power pins
(`12V+` and `12V−`) are strictly for powering physical remote panels – **never connect `12V+` to the RS485 data
terminals**, or you risk damaging the boiler controller, panel, and converter.

```mermaid
flowchart TB
    subgraph A["With an existing remote panel (daisy-chained)"]
        direction LR
        PANDA_A["Kovarson Panda\n(Panel #0 – Connector #15)"]
        PANEL_A["Remote panel\n(e.g. Panel #1)"]
        RS485_A["USB–RS485 converter\n(Virtual panel #2)"]
        HA_A["Home Assistant\n(MQTT Add-on)"]
        PANDA_A -- " 4 wires: 12V+, 12V−,\nINFO+, INFO− " --> PANEL_A
        PANEL_A -- " 2 center pins:\nINFO+ → A+, INFO− → B− " --> RS485_A
        RS485_A -- " USB (57600 baud) " --> HA_A
    end

    subgraph B["Without a remote panel (direct connection)"]
        direction LR
        PANDA_B["Kovarson Panda\n(Panel #0 – Connector #15)"]
        RS485_B["USB–RS485 converter\n(Virtual panel #2)"]
        HA_B["Home Assistant\n(MQTT Add-on)"]
        PANDA_B -- " 2 bottom pins:\nINFO+ → A+, INFO− → B− " --> RS485_B
        RS485_B -- " USB (57600 baud) " --> HA_B
    end
```

<details>
<summary>Connector #15 &amp; remote panel pinout and panel addresses</summary>

```text
1) Socket #15 on the rear panel of the PANDA controller:

    ┌─────────┬─────────┐
    │  12V +  │  12V −  │  ← top row: power (red / blue) – DO NOT connect to RS485!
    ├─────────┼─────────┤
    │  INFO+  │  INFO−  │  ← bottom row: RS485 data (black / white) → A+ / B−
    └─────────┴─────────┘

2) Connector on a remote display panel (when daisy-chaining from the panel):

    ┌───────┬───────┬───────┬───────┐
    │  12V  │ INFO+ │ INFO− │  12V  │
    │(outer)│(black)│(white)│(outer)│
    └───────┴───┬───┴───┬───┴───────┘
                │       │
                ▼       ▼
               A+      B−   (USB–RS485 terminals; verify exact order on the panel's rear label)
```

| Signal     | Socket #15 (boiler) | Remote panel connector        | Wire color (manual) | USB–RS485 terminal                      |
|------------|---------------------|-------------------------------|---------------------|-----------------------------------------|
| **12V +**  | Top-left pin        | Outer pin *(see panel label)* | Red                 | **Do not connect** *(panel power only)* |
| **12V −**  | Top-right pin       | Outer pin *(see panel label)* | Blue                | **Do not connect** *(panel power only)* |
| **INFO +** | Bottom-left pin     | Center pin                    | Black               | **`A+` (`D+`)**                         |
| **INFO −** | Bottom-right pin    | Center pin                    | White               | **`B−` (`D−`)**                         |

*(Use a 2-core cable, min. 0.5 mm²; if no readable data arrives, try swapping `A+` and `B−`.)*

- **Panel addresses**: the PANDA controller supports up to 4 panels with addresses `0` (main boiler panel), `1`, `2`,
  and `3`. This add-on emulates **address `2`** (3rd virtual display), so do not connect a physical remote panel with
  address `2` at the same time *(for example, main panel `0` → remote panel `1` → USB–RS485 as virtual panel `2` works
  cleanly without collisions)*.

</details>

---

## Configuration

Configure the add-on in Home Assistant under the **Configuration** tab (`kovarson_panda/config.yaml`):

| Option                 | Default            | Description                                                                                                                                                                               |
|------------------------|--------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `serial_port`          | `"/dev/ttyUSB0"`   | Serial port of the USB–RS485 converter *(TTY device picker, recommended: `/dev/serial/by-id/...`)*                                                                                        |
| `serial_url`           | `""`               | Optional URL for a TCP/RFC2217 RS485 bridge (`socket://host:port` or `rfc2217://host:port`); overrides `serial_port` when set                                                            |
| `baud_rate`            | `57600`            | RS485 bus baud rate (`1200–115200`)                                                                                                                                                       |
| `mqtt_host`            | `"core-mosquitto"` | MQTT broker hostname or IP *(keep default for HA's Mosquitto add-on; credentials can be auto-discovered via Supervisor)*                                                                  |
| `mqtt_port`            | `1883`             | MQTT broker port *(port `8883` automatically enables TLS)*                                                                                                                                |
| `mqtt_user`            | `""`               | MQTT username *(optional; auto-populated from Supervisor service when using default `core-mosquitto`)*                                                                                    |
| `mqtt_pass`            | `""`               | MQTT password *(optional)*                                                                                                                                                                |
| `mqtt_tls`             | `false`            | Enable TLS encryption for the MQTT connection *(automatically active on port `8883`)*                                                                                                     |
| `mqtt_tls_insecure`    | `false`            | Skip TLS certificate and hostname verification *(not recommended – testing with self-signed certificates without a custom CA only)*                                                       |
| `mqtt_ca_cert`         | `""`               | Absolute path to a custom CA certificate *(e.g. `/ssl/ca.crt`; empty = system CAs)*                                                                                                       |
| `base_topic`           | `"kovarson_panda"` | Root MQTT topic for publishing states and receiving commands *(only `A-Z`, `a-z`, `0-9`, `_`, `-`, `/` allowed)*                                                                          |
| `auto_refresh_minutes` | `5`                | Interval in minutes for automatically reading auxiliary temperatures *(`0` = disabled; first run 15 s after startup)*                                                                     |
| `auto_read_params_on_start` | `true`        | Traverses the boiler menu once ~35 s after startup to read all parameters *(when on the main screen with no active alarm)*                                                                |
| `auto_time_sync_threshold_minutes` | `2`   | Clock drift threshold in minutes for automatic time sync with exact `:00` commit and *Waiting for :00* status *(`0` = disabled, manual button only; max once per 6 h)* |
| `panel_address`        | `2`                | Virtual panel address on the RS485 bus *(`1`–`3`; must not collide with a physical panel)*                                                                                                |
| `strict_crc`           | `true`             | Strict CRC-8 validation for incoming RS485 frames *(set to `false` only if another firmware revision uses a different CRC)*                                                               |
| `allow_raw_buttons`    | `false`            | Expose all 6 raw physical panel buttons (`enter`, arrows, `zap_vyp`, …); default `false` keeps safe readout macros and the `climate` entity                                               |
| `allow_parameter_write` | `false`           | Enable `Tzad` target temperature on `climate` (`35–90 °C`, smart offset handling in `D/N`, `EKO`, `KAL`), `11` `number` entities, and `2` `select` entities (`OFF / °C`) with LCD verification *(blocked during alarms)* |
| `allow_service_write`  | `false`            | Enable writing 15 service menu items (`9` `number`, `5` `select` with `OFF / 20–80 °C`, `1` `switch` `priorita_tuv_nastaveni`); `teplota_podavace_alarm`, `maximalni_teplota`, and `servis_jazyk` always remain read-only |
| `allow_manual_control` | `false`            | Expose 5 entities for **manual control** (`rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru`) with `availability` interlocks and alarm blocking |
| `enable_water_heater`  | `false`            | Enable optional native `water_heater` entity for the DHW sensor and pump *(keep `false` if the DHW input is repurposed, e.g. radiator water)*                                            |
| `tuv_sensor_name`      | `""`               | Optional custom display name for `teplota_tuv` *(e.g. `Radiator temperature`; empty = default localized name, `unique_id` unchanged)*                                                     |
| `enable_web_ui`        | `true`             | Enable the built-in Home Assistant **Ingress** web UI – photorealistic live front panel with a `CARD` link to download the native Lovelace card                                          |
| `language`             | `"auto"`           | Entity name language: `auto` *(detects Home Assistant's language; 10 languages supported: `cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`, others → `en`)* or manual selection |
| `debug`                | `false`            | Verbose menu page traversal logging in the add-on log                                                                                                                                     |

> [!IMPORTANT]
> **How reading pages over RS485 works:** The controller only broadcasts **the content of the single page currently
shown on the display** *(except the primary boiler temperature and status LEDs, which are sent continuously)*. To read
auxiliary temperatures (`DHW`, `feeder`, `circulation`, `underfloor`) or menu parameters located on other pages, the
add-on **physically navigates to those pages** and then returns to the home screen – this brief page switch is therefore
**visible on all connected panels** (both the boiler panel and remote displays).
>
> To avoid interrupting manual operation, automatic temperature refresh (`auto_refresh_minutes`) only triggers when the
> display is on the main screen; if someone is currently browsing the menu on a physical panel, the macro automatically
> postpones by 60 seconds.

---

## Entities Overview

<details>
<summary>Show full list of created entities (MQTT Auto-Discovery)</summary>

### Thermostat (`climate`)

| Entity / Unique ID                    | Modes & actions                                   | Description                                                                                                                                 |
|---------------------------------------|---------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| **Boiler** (`kovarson_panda_climate`) | `off` / `heat`, action `heating` / `idle` / `off` | Current boiler temperature, power on/off control, direct `preset_mode` switching (`Normal`, `Day / Night`, `Eco`, `Schedule`, `Room thermostat`), and when `allow_parameter_write: true`, target temperature `Tzad` (`35–90 °C`) with smart offset handling in `D/N`, `EKO`, and `KAL` |

*(When `enable_water_heater: true` is set, an optional **`water_heater`** entity is also registered for the DHW sensor and pump using `teplota_vypnuti_cerpadla_tuv_num`.)*

### Core Sensors & Temperatures

| Key (`<base_topic>/<key>`) | Unit | Description                                                                                                   |
|----------------------------|------|---------------------------------------------------------------------------------------------------------------|
| `teplota_kotle`            | °C   | Boiler temperature *(updated continuously on all screens)*                                                    |
| `zadana_teplota`           | °C   | Target boiler temperature                                                                                     |
| `stav_kotle`               | —    | Text state from the main boiler screen                                                                        |
| `rezim`                    | —    | Operating mode (`Normal`, `Day / Night`, `Eco`, `Schedule`, `Room thermostat`)                                |
| `teplota_tuv`              | °C   | DHW temperature *(optional custom name via `tuv_sensor_name`; updated via macro / auto-refresh)*              |
| `teplota_podavace`         | °C   | Feeder temperature *(macro / auto-refresh)*                                                                   |
| `teplota_cirkulace`        | °C   | Circulation temperature *(macro / auto-refresh)*                                                              |
| `teplota_podlahovky`       | °C   | Underfloor heating temperature *(macro / auto-refresh)*                                                       |
| `alarm_typ`                | —    | Active alarm type parsed from LCD *(with JSON attributes on `<base_topic>/alarm_attributes`)*                 |
| `lcd_displej`              | —    | Live 4-line LCD display preview *(JSON attributes `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`)* |

### Binary Sensors (States & Indicators)

| Key (`<base_topic>/<key>`) | Device class | Description                                                                     |
|----------------------------|--------------|---------------------------------------------------------------------------------|
| `kotel_zapnuty`            | `power`      | Boiler powered on / off                                                         |
| `cerpadlo`                 | `running`    | Circulation pump *(status byte bit `0x04`)*                                     |
| `ventilator`               | `running`    | Fan *(status byte bit `0x02`)*                                                  |
| `podavac`                  | `running`    | Fuel feeder *(status byte bit `0x01`)*                                          |
| `cerpadlo_tuv`             | `running`    | DHW pump *(bit `0x08`, observed during midnight pump exercise `0:00`)*          |
| `cerpadlo_podlahovky`      | `running`    | Underfloor heating pump *(bit `0x10`, observed during midnight exercise `0:00`)*|
| `cerpadlo_cirkulace`       | `running`    | Secondary circulation pump *(bit `0x20`, observed during midnight exercise `0:00`)* |
| `pokojovy_termostat`       | —            | Room thermostat *(status byte bit `0x40`, room target reached)*                 |
| `alarm`                    | `problem`    | Active boiler alarm *(LCD text or HW LED `0x80`)*                               |
| `alarm_dioda`              | `problem`    | Diagnostic HW `ALARM` indicator LED *(status byte bit `0x80`)*                  |
| `porucha_cidla`            | `problem`    | Diagnostic temperature sensor fault indicator                                   |
| `priorita_tuv`             | —            | Active DHW priority (`PRIOR. Ttuv`) indicator on the main screen                |
| `priorita_tuv_nastaveni`   | —            | Diagnostic DHW priority setting from the service menu *(also a `switch` when `allow_service_write: true`)* |

### Main Menu Parameters (13 items)

*(Fetched automatically on startup when `auto_read_params_on_start: true`, on demand with **Read boiler parameters**, or passively while browsing the menu. When `allow_parameter_write: true`, `11` `number` entities — 3 duration/multiplier items map `0 = OFF` — and `2` `select` entities (`OFF / °C`) for the CH and DHW pumps are created.)*

| Key (`<base_topic>/<key>`)     | Unit | Description                                        |
|--------------------------------|------|----------------------------------------------------|
| `pozadovana_teplota_kotle_ut`  | °C   | Target CH boiler temperature                       |
| `teplota_vypnuti_regulatoru`   | °C   | Controller shutoff temperature                     |
| `teplota_zapnuti_cerpadla_ut`  | °C   | CH pump start temperature                          |
| `teplota_vypnuti_cerpadla_tuv` | —    | DHW pump shutoff temperature *(°C value or `OFF`)* |
| `ekonomicka_korekce`           | °C   | Eco offset                                         |
| `nocni_korekce`                | °C   | Night offset                                       |
| `otacky_ventilatoru`           | %    | Fan speed                                          |
| `otacky_ventilatoru_dozor`     | %    | Standby fan speed                                  |
| `doba_prestavky_ventilatoru`   | min  | Fan pause duration                                 |
| `doba_profouknuti_ventilatoru` | s    | Fan purge duration                                 |
| `doba_podavani`                | s    | Feed duration                                      |
| `doba_mezi_podavanim`          | s    | Feed pause duration *(converted to seconds)*       |
| `nasobek_podavani`             | —    | Feed multiplier                                    |

### Service Menu Parameters (18 items)

*(Read exclusively via the manual **Read service parameters** button or passively while browsing. Setting `allow_service_write: true` enables writing 15 items: `9` `number`, `5` `select` with `OFF / 20–80 °C`, and `1` `switch`; safety limits and language 🔒 always remain read-only.)*

| Key (`<base_topic>/<key>`)             | Write type (`allow_service_write`) | Description                                 |
|----------------------------------------|:----------------------------------:|---------------------------------------------|
| `servis_jazyk`                         | 🔒 read-only                       | Boiler language                             |
| `teplota_zapnuti_cerpadla_tuv`         | `select` (`OFF / 20–80 °C`)        | DHW pump start temperature                  |
| `teplota_zapnuti_cerpadla_podlahovky`  | `select` (`OFF / 20–80 °C`)        | Underfloor pump start temperature           |
| `teplota_zapnuti_cerpadla_cirkulace`   | `select` (`OFF / 20–80 °C`)        | Circulation pump start temperature          |
| `teplota_vypnuti_cerpadla_podlahovky`  | `select` (`OFF / 20–80 °C`)        | Underfloor pump shutoff temperature         |
| `teplota_vypnuti_cerpadla_cirkulace`   | `select` (`OFF / 20–80 °C`)        | Circulation pump shutoff temperature        |
| `doba_uhasinani`                       | `number` (`0 = OFF`, `1–24 h`)     | Extinguishing time                          |
| `doba_topeni`                          | `number` (`0 = OFF`, `1–24 h`)     | Heating time                                |
| `doba_presypavani_paliva`              | `number` (`0 = OFF`, `1–60 min`)   | Fuel transfer time                          |
| `teplota_podavace_alarm`               | 🔒 read-only                       | Feeder temperature – alarm *(safety limit)* |
| `priorita_tuv_nastaveni`               | `switch` (`YES / NO`)              | DHW priority *(setting)*                    |
| `cas_vypnuti_cerpadla`                 | `number` (`0 = OFF`, `1–60 min`)   | Pump shutoff delay *(`TERM` mode)*          |
| `cas_nedostatku_paliva`                | `number` (`0 = OFF`, `1–240 min`)  | Fuel shortage time                          |
| `maximalni_vykon_ventilatoru`          | `number` (`1–100`)                 | Maximum fan power                           |
| `minimalni_vykon_ventilatoru`          | `number` (`1–100`)                 | Minimum fan power                           |
| `hystereze`                            | `number` (`1–15 °C`)               | Hysteresis                                  |
| `maximalni_teplota`                    | 🔒 read-only                       | Maximum temperature *(safety limit)*        |
| `minimalni_teplota`                    | `number` (`20–65 °C`)              | Minimum temperature                         |

### Manual Control (5 entities, `allow_manual_control: true`)

| Key (`<base_topic>/<key>`) | Type / availability                                    | Description                                                                   |
|----------------------------|--------------------------------------------------------|-------------------------------------------------------------------------------|
| `rucni_ovladani`           | `switch` (`cmd/manual_mode`)                           | Enters green `Rucni ovladani` mode (`OK`) / exits safely via `OK`             |
| `rucni_podavac`            | `switch` *(available when `rucni_ovladani = ON`)*      | Manual feeder (`zap_vyp`, bit `0x01`; bypasses `5 s` power cooldown)          |
| `rucni_ventilator`         | `switch` *(available when `rucni_ovladani = ON`)*      | Manual fan (`zpet` / `BACK`, bit `0x02`)                                      |
| `rucni_cerpadlo`           | `switch` *(available when `rucni_ovladani = ON`)*      | Manual CH pump (`zmena_rezimu`, bit `0x04`)                                   |
| `rucni_otacky_ventilatoru` | `number` `10–100 %` *(available when `rucni_ventilator = ON`)* | Manual fan speed verified directly from the LCD display               |

### Buttons, Macros & Diagnostics

| Key / Action                              | Type           | Description                                                                              |
|-------------------------------------------|----------------|------------------------------------------------------------------------------------------|
| `nacist_teploty`                          | Button (macro) | **Read other temperatures** – briefly views auxiliary temperatures and returns home      |
| `nacist_parametry`                        | Button (macro) | **Read boiler parameters** – steps down through the main menu and refreshes parameters   |
| `nacist_servisni_parametry`               | Button (macro) | **Read service parameters** – manually scans the service menu *(with safe PIN guard)*    |
| `synchronizovat_cas`                      | Button (macro) | **Sync boiler clock** – sets hours, minutes, and day accurately on the `:00` boundary    |
| `sipka_nahoru` / `sipka_dolu`             | Button         | **Arrow up** / **Arrow down**                                                            |
| `zpet` / `enter`                          | Button         | **Home (Back)** / **ENTER (Confirm)**                                                    |
| `zmena_rezimu` / `zap_vyp`                | Button         | **Change mode (NOR/D/N/EKO)** / **Power (On/Off)**                                       |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostic     | Raw mode code, boiler clock, and day of week                                             |
| `verze_fw` / `status_bajt`                | Diagnostic     | Controller firmware version and hexadecimal status byte (`0x..`)                         |
| `porucha_cidla_detail`                    | Diagnostic     | Identification of the specific faulty temperature sensor                                 |
| `odchylka_casu_kotle`                     | Diagnostic     | Boiler clock drift compared to Home Assistant time (min)                                 |
| `stav_operace`                            | Diagnostic     | Current operation state *(incl. Waiting for :00, Manual control, Reading service params)*|
| `rs485_kvalita`                           | Diagnostic     | RS485 CRC-8 signal quality (%, 200-frame window, `tx_packets_sent`, `tx_stale_skips`)    |

</details>

<details>
<summary>Virtual Kovarson Panda panel in Home Assistant (native Lovelace card + Markdown fallback)</summary>

### Recommended: native photorealistic Lovelace card (`kovarson-panda-card.js`)

Renders the same live front panel as the Ingress Web UI (backlit 4-line LCD changing color for normal / edit / alarm
modes, red 7-segment `°C` readout, 6 blue + 2 red LEDs with panel icons, and 6 clickable buttons). Works in the HA
mobile app and remotely via Nabu Casa, with automatic entity discovery across all 10 languages.

1. Download `kovarson-panda-card.js` from the add-on Web UI (hover the bottom-right corner → **`CARD`**, endpoint
   `/api/card.js`, or directly from `kovarson_panda/kovarson-panda-card.js`) and save it to
   `/config/www/kovarson-panda-card.js`.
2. In HA go to **Settings → Dashboards → Resources → Add Resource**, set URL `/local/kovarson-panda-card.js` and type
   **JavaScript Module**.
3. Add the card to any dashboard:

```yaml
type: custom:kovarson-panda-card
```

*(Enable `allow_raw_buttons: true` for the 6 clickable buttons.)*

### Alternative: built-in Markdown card (no custom JS)

Uses built-in Lovelace cards only (no HACS required). Enable `allow_raw_buttons: true` for the 6 physical buttons.

```yaml
type: vertical-stack
cards:
  - type: markdown
    title: Kovarson Panda
    content: >-
      {% set scr = state_attr('sensor.kovarson_panda_lcd_displej', 'screen') %}
      {% set temp = states('sensor.kovarson_panda_teplota_kotle') %}
      ```text
      {{ scr if scr else states('sensor.kovarson_panda_lcd_displej') }}
      ```
      **Boiler temperature:** {{ temp }} °C
      **Status LEDs:**
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_podavac', 'on') else '⚪' }} Feeder
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_ventilator', 'on') else '⚪' }} Fan
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_cerpadlo', 'on') else '⚪' }} Pump
      {{ '🔴' if is_state('binary_sensor.kovarson_panda_pokojovy_termostat', 'on') else '⚪' }} Thermostat
      {{ '🚨' if is_state('binary_sensor.kovarson_panda_alarm', 'on') else '⚪' }} Alarm
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.kovarson_panda_sipka_nahoru
        name: Up
        icon: mdi:arrow-up-bold
      - type: button
        entity: button.kovarson_panda_enter
        name: ENTER
        icon: mdi:keyboard-return
      - type: button
        entity: button.kovarson_panda_zmena_rezimu
        name: Mode
        icon: mdi:tune
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.kovarson_panda_sipka_dolu
        name: Down
        icon: mdi:arrow-down-bold
      - type: button
        entity: button.kovarson_panda_zpet
        name: Back
        icon: mdi:home
      - type: button
        entity: button.kovarson_panda_zap_vyp
        name: Power
        icon: mdi:power
```

</details>

<details>
<summary>RS485 protocol, MQTT topics &amp; troubleshooting</summary>

- **RS485 frames & timing**: reads 19-byte frames (`0xAA … 0x00`, lines `0..5`) with strict CRC-8 enabled by default
  (`strict_crc: true`, `strict_crc: false` fallback), detects green edit/manual mode via both `frame[3]` (`0xb0–0xb5`)
  and `L3[0] == 0x01`, and automatically sets FTDI USB `latency_timer` to `1 ms` (single press + `2× btn_idle` release).
  Menu pages are parsed only after two identical consecutive snapshots.
- **MQTT topics**:
    - Availability (LWT): `<base_topic>/availability` *(`online` / `offline`; switches to `offline` on shutdown or if no
      valid RS485 frame arrives for 60 s)*
    - Sensor states: `<base_topic>/<key>` *(published with `retain: true`, confirmed across 2 consecutive frames with
      physical bounds checking)*
    - Button & macro commands: `<base_topic>/cmd/<action>` *(retained commands are ignored; exact payload `PRESS`, or
      `heat` / `off` for `climate_mode` required; raw panel buttons require `allow_raw_buttons: true`)*
    - Auto-Discovery: `homeassistant/<domain>/kovarson_panda/<key>/config`

| Issue                                | Solution                                                                                                                                         |
|--------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------|
| **Cannot open serial port**          | Verify the USB–RS485 adapter connection and `serial_port` path (*Settings → System → Hardware → All Hardware*).                                  |
| **MQTT connection failed**           | Check `mqtt_host`, `mqtt_port`, `mqtt_user`, and `mqtt_pass`; use `core-mosquitto` and port `1883` for the built-in Mosquitto add-on.            |
| **No data from the bus**             | Check `A+` / `B−` polarity on the RS485 converter and ensure `baud_rate` is `57600`.                                                             |
| **Auxiliary temperatures are empty** | Wait 15 s after startup or press **Read other temperatures**; make sure the boiler display is on the main screen.                                |
| **Boiler parameters are missing**    | Main menu parameters load automatically ~35 s after startup when `auto_read_params_on_start: true` (or via **Read boiler parameters**); service menu parameters load via **Read service parameters**. |

</details>

---

## Feature Coverage

A detailed breakdown of what the add-on currently supports versus the full Kovarson PANDA controller manual is
maintained in **[FEATURES.en.md](FEATURES.en.md)**.

| Area (per manual)                          | Status | Summary                                                                                                                                                    |
|--------------------------------------------|:------:|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Temperatures & core states**             |   ✅   | All 5 temperature sensors, `Tzad`, boiler state, operating mode, clock, day of week, and firmware version                                                  |
| **Main menu parameters (13 items)**        |   ✅   | Readout (incl. startup auto-read) plus optional LCD-verified writes (`11 number + 2 select` with `OFF`, smart `Tzad` offset handling in `D/N`, `EKO`, `KAL`) |
| **Service menu (18 items) & alarms**       |   ✅   | All alarms and sensor faults plus 18/18 service menu readout (`nacist_servisni_parametry`), optional write for 15/18, 3 safety/language items 🔒 read-only |
| **Control, manual mode & operating modes** |   🟡   | All 6 buttons, `climate`, DHW priority (read & write), exact `:00` clock sync, and full **manual control** (Section 5.3); only weekly schedule `KAL` remains |
| **Front-panel status LEDs (8 indicators)** |   ✅   | `0x01`, `0x02`, `0x04`, `0x40` verified on hardware; `0x08`, `0x10`, `0x20` observed during midnight exercise `0:00`; `0x80` awaiting live alarm capture   |
| **Ingress Web UI, Lovelace card & RS485**  |   ✅   | Photorealistic front panel, native `kovarson-panda-card.js`, `serial_url`, default `strict_crc: true`, `1 ms` USB latency, and automation blueprints       |

---

## Project Info

- Unofficial Home Assistant add-on for **Kovarson Panda** automatic boilers connected via the **RS485** bus.
- **Maintainer**: Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repository**: [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
