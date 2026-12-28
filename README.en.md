<div align="center">

<img height="84" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda for Home Assistant

**RS485 → MQTT bridge for Kovarson Panda boilers – live temperatures, component states, remote keypad control, automatic
menu parameter reading, and a Climate entity with MQTT Auto-Discovery.**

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
      Continuously reads the current and target boiler temperatures, operating mode, boiler state, and running indicators for the CH pump, fan, and fuel feeder from the <strong>RS485</strong> bus.
    </td>
    <td width="50%" valign="top">
      <strong>Automatic auxiliary temperature refresh</strong><br />
      Periodically switches to the sensor overview screen to read <strong>DHW</strong>, <strong>feeder</strong>, <strong>circulation</strong>, and <strong>underfloor heating</strong> temperatures – automatically deferring if someone is using the menu.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>User menu parameter readout</strong><br />
      A single button traverses the boiler menu to fetch fan speeds, feed timings, temperature offsets, pump thresholds, day of week, and controller firmware version.
    </td>
    <td width="50%" valign="top">
      <strong>Remote control as a 3rd virtual display</strong><br />
      Emulates the 3rd virtual control panel (address <code>02</code>) and supports pressing all 6 physical buttons (including power and mode switching) without conflicting with existing displays.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Climate entity &amp; MQTT Auto-Discovery</strong><br />
      Automatically registers the entire <strong>Kovarson Panda</strong> device in Home Assistant, including a <code>climate</code> entity for turning the boiler on/off and tracking heating status, with localized entity names in 10 languages.
    </td>
    <td width="50%" valign="top">
      <strong>Lightweight &amp; multi-architecture</strong><br />
      Runs as a minimal Alpine container on <code>amd64</code>, <code>aarch64</code>, <code>armv7</code>, and <code>i386</code>, supports <strong>TLS</strong> on port <code>8883</code>, and automatically cleans up obsolete discovery entities.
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
| `auto_time_sync_threshold_minutes` | `2`   | Clock drift threshold in minutes for automatic time sync *(`0` = disabled, manual button only; max once per 6 h)*                                                                         |
| `panel_address`        | `2`                | Virtual panel address on the RS485 bus *(`1`–`3`; must not collide with a physical panel)*                                                                                                |
| `strict_crc`           | `true`             | Strict CRC-8 validation for incoming RS485 frames *(set to `false` only if another firmware revision uses a different CRC)*                                                               |
| `allow_raw_buttons`    | `false`            | Expose all 6 raw physical panel buttons (`enter`, arrows, `zap_vyp`, …); default `false` keeps safe readout macros and the `climate` entity                                               |
| `allow_parameter_write` | `false`           | Enable `Tzad` target temperature on `climate` (`35–90 °C`) and 13 configuration `number` entities (incl. `OFF` writes) with LCD verification *(blocked during active alarms)*             |
| `enable_water_heater`  | `false`            | Enable optional native `water_heater` entity for the DHW sensor and pump *(keep `false` if the DHW input is repurposed, e.g. radiator water)*                                            |
| `tuv_sensor_name`      | `""`               | Optional custom display name for `teplota_tuv` *(e.g. `Radiator temperature`; empty = default localized name, `unique_id` unchanged)*                                                     |
| `enable_web_ui`        | `true`             | Enable the built-in Home Assistant **Ingress** web UI (live virtual boiler panel and RS485/CRC-8 diagnostics)                                                                             |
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
| **Boiler** (`kovarson_panda_climate`) | `off` / `heat`, action `heating` / `idle` / `off` | Current boiler temperature, power on/off control, and direct `preset_mode` switching (`Normal`, `Day / Night`, `Eco`, `Schedule`, `Room thermostat`) |

### Core Sensors & Temperatures

| Key (`<base_topic>/<key>`) | Unit | Description                                                                      |
|----------------------------|------|----------------------------------------------------------------------------------|
| `teplota_kotle`            | °C   | Boiler temperature *(updated continuously on all screens)*                       |
| `zadana_teplota`           | °C   | Target boiler temperature                                                        |
| `stav_kotle`               | —    | Text state from the main boiler screen                                           |
| `rezim`                    | —    | Operating mode (`Normal`, `Day / Night`, `Eco`, `Schedule`, `Room thermostat`)   |
| `teplota_tuv`              | °C   | DHW temperature *(updated via **Read other temperatures** macro / auto-refresh)* |
| `teplota_podavace`         | °C   | Feeder temperature *(macro / auto-refresh)*                                      |
| `teplota_cirkulace`        | °C   | Circulation temperature *(macro / auto-refresh)*                                 |
| `teplota_podlahovky`       | °C   | Underfloor heating temperature *(macro / auto-refresh)*                          |
| `alarm_typ`                | —    | Active alarm type parsed from LCD *(with JSON attributes on `<base_topic>/alarm_attributes`)* |
| `lcd_displej`              | —    | Live 4-line LCD display preview *(JSON attributes `line_1..line_4`, `screen`, `is_main_screen`)* |

### Binary Sensors (States & Indicators)

| Key (`<base_topic>/<key>`) | Device class | Description                                                               |
|----------------------------|--------------|---------------------------------------------------------------------------|
| `kotel_zapnuty`            | `power`      | Boiler powered on / off                                                   |
| `cerpadlo`                 | `running`    | Circulation pump *(status byte bit `0x04`)*                               |
| `ventilator`               | `running`    | Fan *(status byte bit `0x02`)*                                            |
| `podavac`                  | `running`    | Fuel feeder *(status byte bit `0x01`)*                                    |
| `cerpadlo_tuv`             | `running`    | DHW pump *(status byte bit `0x08`, per manual Section 1.4.2)*             |
| `cerpadlo_podlahovky`      | `running`    | Underfloor heating pump *(status byte bit `0x10`, manual Section 1.4.2)*  |
| `cerpadlo_cirkulace`       | `running`    | Secondary circulation pump *(status byte bit `0x20`, manual Section 1.4.2)* |
| `pokojovy_termostat`       | —            | Room thermostat *(status byte bit `0x40`, room target reached)*           |
| `alarm`                    | `problem`    | Active boiler alarm *(LCD text or HW LED `0x80`)*                         |
| `alarm_dioda`              | `problem`    | Diagnostic HW `ALARM` indicator LED *(status byte bit `0x80`)*            |
| `porucha_cidla`            | `problem`    | Diagnostic temperature sensor fault indicator                             |
| `priorita_tuv`             | —            | Active DHW priority (`PRIOR. Ttuv`) indicator on the main screen          |

### Boiler Menu Parameters

*(Fetched automatically on startup when `auto_read_params_on_start: true`, on demand with **Read boiler parameters**, or passively while browsing the menu. When `allow_parameter_write: true`, 13 configuration `number` entities `cmd/set_<key>` are also created.)*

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

### Buttons, Macros & Diagnostics

| Key / Action                              | Type           | Description                                                                           |
|-------------------------------------------|----------------|---------------------------------------------------------------------------------------|
| `nacist_teploty`                          | Button (macro) | **Read other temperatures** – briefly views auxiliary temperatures and returns home   |
| `nacist_parametry`                        | Button (macro) | **Read boiler parameters** – steps down through the menu and refreshes all parameters |
| `synchronizovat_cas`                      | Button (macro) | **Sync boiler clock** – sets boiler hours, minutes, and day to match HA time          |
| `sipka_nahoru` / `sipka_dolu`             | Button         | **Arrow up** / **Arrow down**                                                         |
| `zpet` / `enter`                          | Button         | **Home (Back)** / **ENTER (Confirm)**                                                 |
| `zmena_rezimu` / `zap_vyp`                | Button         | **Change mode (NOR/D/N/EKO)** / **Power (On/Off)**                                    |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostic     | Raw mode code, boiler clock, and day of week                                          |
| `verze_fw` / `status_bajt`                | Diagnostic     | Controller firmware version and hexadecimal status byte (`0x..`)                      |
| `porucha_cidla_detail`                    | Diagnostic     | Identification of the specific faulty temperature sensor                              |
| `odchylka_casu_kotle`                     | Diagnostic     | Boiler clock drift compared to Home Assistant time (min)                              |
| `stav_operace`                            | Diagnostic     | Current operation state and last result (`<base_topic>/stav_operace_attributes`)      |
| `rs485_kvalita`                           | Diagnostic     | RS485 CRC-8 signal quality (%, rolling 200-frame window + counters in attributes)     |

</details>

<details>
<summary>Example Lovelace card – virtual Kovarson Panda panel</summary>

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

- **RS485 frames**: reads 19-byte frames (`0xAA … 0x00`, lines `0..5`) and only parses menu pages after two identical
  consecutive snapshots (prevents garbled lines during screen transitions).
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
| **Boiler parameters are missing**    | Parameters are not polled automatically – press **Read boiler parameters** once and enable `debug: true` to inspect the traversal log if needed. |

</details>

---

## Feature Coverage

A detailed breakdown of what the add-on currently supports versus the full Kovarson PANDA controller manual is
maintained in **[FEATURES.en.md](FEATURES.en.md)**.

| Area (per manual)                          | Status | Summary                                                                                                                                                |
|--------------------------------------------|:------:|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Temperatures & core states**             |   ✅   | All 5 temperature sensors, `Tzad`, boiler state, operating mode, clock, day of week, and firmware version                                              |
| **Main menu parameters (13 items)**        |   ✅   | Readout (incl. `OFF` states and startup auto-read) plus optional LCD-verified **writing from HA** (`allow_parameter_write: true`, incl. `Tzad` & `OFF`) |
| **Ingress Web UI & network RS485**         |   ✅   | Live virtual panel with RS485/CRC-8 diagnostics in the HA sidebar, TCP/RFC2217 bridge (`serial_url`), and automation blueprints                          |
| **Control & operating modes**              |   🟡   | All 6 buttons, `climate` (`off`/`heat`, `preset_mode`, optional `Tzad`), and DHW priority indication; manual feed mode and weekly schedule (`KAL`) pending |
| **Front-panel status LEDs (8 indicators)** |   ✅   | All 8 bits (`0x01`–`0x80`) decoded; `0x01`, `0x02`, `0x04`, `0x40` hardware-verified, remaining mapped per manual Section 1.4.2                      |
| **Alarms & service menu**                  |   🟡   | Alarm and sensor-fault entities via LCD text and HW LED `0x80`; service menu parameters (18 items) are not yet read or modified                      |

---

## Project Info

- Unofficial Home Assistant add-on for **Kovarson Panda** automatic boilers connected via the **RS485** bus.
- **Maintainer**: Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repository**: [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
