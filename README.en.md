<div align="center">

<img height="84" alt="Kovarson Logo" src="kovarson_panda/logo.png" />

# Kovarson Panda for Home Assistant

Home Assistant add-on that bridges a **Kovarson Panda** automatic boiler to **MQTT** over **RS485**.
Reads live temperatures, pump states, alarms, and menu parameters, and optionally lets you control the boiler from Home
Assistant.

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/addons/)
[![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Version&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/Dockerfile)
[![RS485 MQTT](https://img.shields.io/badge/RS485-MQTT-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/protocol.py)
[![Ingress Lovelace](https://img.shields.io/badge/Ingress-Lovelace-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/kovarson-panda-card.js)
[![Docker Multi-Arch](https://img.shields.io/badge/Docker-Multi--Arch-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/config.yaml)
[![License GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-DF0023?style=for-the-badge&labelColor=1F1F1F)](LICENSE)

[Čeština](README.md) | **English**

</div>

---

## What it does

- **Live temperatures and boiler state:** Continuously reads the current and target boiler temperatures, operating
  state, mode, alarms, and all 8 front-panel status LEDs from the RS485 bus.
- **Auxiliary temperature sensors:** Periodically (or on demand) steps to the sensor overview screen to read DHW,
  feeder, circulation, and underfloor temperatures. Automatically defers if someone is browsing the menu on a physical
  panel.
- **Main and service menus:** Reads all 13 main menu parameters and, on demand, all 18 service menu parameters. Writing
  from Home Assistant is off by default and enabled separately for the main and service menus. Safety limits and
  controller language stay read-only.
- **Boiler control and manual mode:** Provides a `climate` entity for power on/off, operating mode switching, and (when
  writes are enabled) target temperature. You can also opt in to manual control of the feeder, fan, and CH pump (useful
  during ignition), or direct emulation of the 6 physical buttons.
- **Clock sync:** Tracks boiler clock drift against Home Assistant and can automatically sync the clock right on the
  `:00` minute boundary.
- **Virtual front panel:** Mirrors the physical PANDA front panel both in the Home Assistant sidebar (Ingress) and as a
  dashboard Lovelace card.
- **Flexible connection and languages:** Works with USB–RS485 adapters as well as network RS485 bridges (TCP/RFC2217).
  Registers all entities via MQTT Auto-Discovery in 10 languages.

---

## Installation

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FFejbyK%2Fha-kovarson-panda)

Before installing, make sure you have a working **MQTT broker** (for example the official **Mosquitto broker** add-on),
the **MQTT** integration enabled in Home Assistant, and an RS485 converter wired to the boiler.

1. Click the button above, or add the repository manually in **Settings → Apps → Install app → ⋮ → Repositories**
   (`https://github.com/FejbyK/ha-kovarson-panda`).
2. Find **Kovarson Panda** in the Add-on Store and install it.
3. Open the **Configuration** tab and pick your serial port (`serial_port`), or enter `serial_url` if you use a network
   RS485 bridge. For the built-in Mosquitto add-on, the default MQTT settings work out of the box.
4. Start the add-on. Once valid RS485 frames arrive, the **Kovarson Panda** device shows up under **Settings → Devices &
   services → MQTT**.

<details>
<summary>Running standalone in Docker (without HA Supervisor)</summary>

```bash
docker build -t kovarson-panda ./kovarson_panda
docker run -d --name kovarson-panda \
  --device=/dev/ttyUSB0:/dev/ttyUSB0 \
  -v /path/to/options.json:/data/options.json:ro \
  --restart unless-stopped \
  kovarson-panda
```

The container runs on Alpine Linux and supports `amd64`, `aarch64`, `armv7`, and `i386`. Where possible, pass a
persistent `/dev/serial/by-id/...` device instead of `/dev/ttyUSB0`.

</details>

---

## Hardware & Wiring (RS485)

### Choosing a converter

For a permanent boiler hookup, pick a converter with **galvanic isolation** (protects both the boiler board and your HA
host against ground loops and voltage spikes), an **FTDI (`FT232RNL` / `FT232RL`)** or **CP2102** chip, and automatic
TX/RX direction switching. Good chips also expose a unique serial number so Home Assistant keeps a stable
`/dev/serial/by-id/...` path (see **Settings → System → Hardware → System Hardware**). On FTDI adapters the add-on
automatically lowers USB latency to `1 ms`.

| Converter                                                   | Chip                  | Isolation & protection | Notes                                                                              |
|-------------------------------------------------------------|-----------------------|------------------------|------------------------------------------------------------------------------------|
| **Waveshare USB TO RS485 (C)** *(recommended)*              | `FT232RNL`            | Galvanic + TVS / ESD   | Solid choice for boiler installs, screw terminals (`A+`, `B−`, `GND`), status LEDs |
| **DSD TECH SH-U11F**                                        | `FT232RL`             | Galvanic               | Isolated alternative with a USB-B connector and screw terminals                    |
| **Waveshare Industrial USB TO RS485** / **DSD TECH SH-U10** | `FT232RNL` / `CP2102` | Non-isolated           | Lower-cost reliable option (Waveshare still includes TVS / ESD protection)         |

Avoid cheap unbranded `CH340` dongles. They usually lack surge protection and unique serial numbers, so their
`/dev/ttyUSB*` path can shift across reboots.

If your Home Assistant server isn't near the boiler or remote panel, you can also use an Ethernet or Wi-Fi RS485 bridge
(such as Waveshare RS485 TO ETH, Elfin EW11, or `ser2net`) via `serial_url`.

### Wiring to the boiler

PANDA remote panels are daisy-chained on the same bus (manual section 3, Fig. 5), so there are two ways to wire the
converter:

1. **Behind an existing remote panel (daisy-chained):** A 4-wire cable already runs from the boiler to your remote panel
   (e.g. Panel #1 in the house). Tap just the 2 data wires (`INFO+`, `INFO−`) from that panel's connector to the RS485
   adapter — no need to run a second cable back to the boiler room.
2. **Directly to the boiler:** Connect to the white 4-pin socket **#15** on the rear panel of the PANDA controller
   (*Remote control connector*, bottom right below the yellow RCA room thermostat jack).

In both cases, wire **only the two data lines `INFO+` and `INFO−`** to the RS485 adapter. A USB converter takes its
power from the host.

> [!CAUTION]
> **Unplug the boiler controller from 230 V mains** before touching any wiring.
> The `12V+` and `12V−` pins are only for powering physical remote panels. **Never connect `12V+` to the RS485 data
terminals** — it will destroy the converter and can damage the boiler board.

**Option 1 – behind an existing remote panel (daisy-chained):**

```mermaid
flowchart LR
    PANDA_A["Kovarson Panda\n(Panel #0 – Connector #15)"]
    PANEL_A["Remote panel\n(e.g. Panel #1)"]
    RS485_A["USB–RS485 converter\n(Virtual panel, default #2)"]
    HA_A["Home Assistant\n(MQTT Add-on)"]
    PANDA_A -- " 4 wires: 12V+, 12V−,\nINFO+, INFO− " --> PANEL_A
    PANEL_A -- " 2 center pins:\nINFO+ → A+, INFO− → B− " --> RS485_A
    RS485_A -- " USB (57600 baud) " --> HA_A
```

**Option 2 – direct to the boiler controller:**

```mermaid
flowchart LR
    PANDA_B["Kovarson Panda\n(Panel #0 – Connector #15)"]
    RS485_B["USB–RS485 converter\n(Virtual panel, default #2)"]
    HA_B["Home Assistant\n(MQTT Add-on)"]
    PANDA_B -- " 2 bottom pins:\nINFO+ → A+, INFO− → B− " --> RS485_B
    RS485_B -- " USB (57600 baud) " --> HA_B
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
               A+      B−   (verify exact pin order on the panel's rear label)
```

| Signal     | Socket #15 (boiler) | Remote panel connector | Wire color (manual) | USB–RS485 terminal |
|------------|---------------------|------------------------|---------------------|--------------------|
| **12V +**  | Top-left pin        | Outer pin              | Red                 | Do not connect     |
| **12V −**  | Top-right pin       | Outer pin              | Blue                | Do not connect     |
| **INFO +** | Bottom-left pin     | Center pin             | Black               | `A+` (`D+`)        |
| **INFO −** | Bottom-right pin    | Center pin             | White               | `B−` (`D−`)        |

Use a 2-core cable of at least 0.5 mm². If the add-on starts cleanly but receives no valid frames, swap `A+` and `B−`.

**Panel addresses:** The PANDA bus supports addresses `0` (main boiler panel), `1`, `2`, and `3`. By default this add-on
emulates address `2`. If you already have a physical panel configured as address `2`, change `panel_address` to `1` or
`3` in the add-on configuration to avoid collisions.

</details>

---

## Configuration

All options live in the add-on's **Configuration** tab (`kovarson_panda/config.yaml`):

| Option                             | Default            | Description                                                                                                                                                                             |
|------------------------------------|--------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `serial_port`                      | `"/dev/ttyUSB0"`   | Serial port of the USB–RS485 converter (prefer a `/dev/serial/by-id/...` path).                                                                                                         |
| `serial_url`                       | `""`               | Network RS485 bridge URL (`socket://host:port` or `rfc2217://host:port`). Overrides `serial_port` when set.                                                                             |
| `baud_rate`                        | `57600`            | RS485 baud rate (`1200–115200`). Leave at `57600` for Kovarson Panda.                                                                                                                   |
| `mqtt_host`                        | `"core-mosquitto"` | MQTT broker host. Keep the default for HA's Mosquitto add-on to auto-fetch credentials from Supervisor.                                                                                 |
| `mqtt_port`                        | `1883`             | MQTT broker port. Port `8883` automatically enables TLS.                                                                                                                                |
| `mqtt_user`                        | `""`               | MQTT username (optional with `core-mosquitto`).                                                                                                                                         |
| `mqtt_pass`                        | `""`               | MQTT password (optional with `core-mosquitto`).                                                                                                                                         |
| `mqtt_tls`                         | `false`            | Enable TLS for MQTT (enabled automatically on port `8883`).                                                                                                                             |
| `mqtt_tls_insecure`                | `false`            | Skip TLS certificate and hostname verification. Only use for testing with a self-signed cert without a custom CA.                                                                       |
| `mqtt_ca_cert`                     | `""`               | Absolute path to a custom CA certificate (e.g. `/ssl/ca.crt`). Empty = system CAs.                                                                                                      |
| `base_topic`                       | `"kovarson_panda"` | Root MQTT topic for states and commands (`A-Z`, `a-z`, `0-9`, `_`, `-`, `/` only).                                                                                                      |
| `auto_refresh_minutes`             | `5`                | How often to fetch auxiliary temperatures in minutes (`0` = disabled; first run 15 s after startup).                                                                                    |
| `auto_read_params_on_start`        | `true`             | Walks the main menu once ~35 s after startup to load all boiler parameters (only when on the main screen with no alarm).                                                                |
| `auto_time_sync_threshold_minutes` | `2`                | Clock drift threshold in minutes that triggers automatic time sync (`0` = manual button only; auto sync runs at most once every 6 h).                                                   |
| `panel_address`                    | `2`                | Virtual panel address on the RS485 bus (`1`–`3`). Must not match any physical remote panel.                                                                                             |
| `strict_crc`                       | `true`             | Drops corrupted RS485 frames based on CRC-8. Only set to `false` if another controller firmware revision uses a different CRC.                                                          |
| `allow_raw_buttons`                | `false`            | Exposes the 6 physical panel buttons (also required to click buttons on the virtual panel). Reading, macros, and `climate` work without it.                                             |
| `allow_parameter_write`            | `false`            | Enables changing target temperature `Tzad` on `climate` (`35–90 °C`, accounting for offsets in `D/N`, `EKO`, and `KAL`) and writing all 13 main menu parameters. Blocked during alarms. |
| `allow_service_write`              | `false`            | Enables writing 15 operational service menu items (`9` number, `5` select with `OFF`, and the DHW priority switch). Safety limits and language stay read-only.                          |
| `allow_manual_control`             | `false`            | Exposes 5 entities for manual control of the feeder, fan (including speed %), and CH pump. Blocked during alarms.                                                                       |
| `enable_water_heater`              | `false`            | Registers a native `water_heater` entity for DHW. Leave off if you use the DHW sensor input for something else (like radiator temperature).                                             |
| `tuv_sensor_name`                  | `""`               | Custom display name for `teplota_tuv` in HA (e.g. `Radiator temperature`) without changing its `unique_id`.                                                                             |
| `enable_web_ui`                    | `true`             | Enables the virtual boiler panel in the Home Assistant sidebar (Ingress).                                                                                                               |
| `auto_install_card`                | `true`             | Copies `kovarson-panda-card.js` to `/config/www/kovarson_panda/` on startup and automatically registers it as a Lovelace resource (Storage mode).                                       |
| `language`                         | `"auto"`           | Entity language: `auto` follows Home Assistant (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`; others fall back to `en`), or pick manually.                                |
| `debug`                            | `false`            | Extra logging of RS485 traffic and menu traversal in the add-on log.                                                                                                                    |

> [!IMPORTANT]
> **How reading extra temperatures and menus works over RS485:**
> Only the primary boiler temperature and status LEDs are sent continuously. Everything else is broadcast only for
whichever screen is currently open on the display. To read DHW/feeder/circulation/underfloor temperatures or menu
parameters, the add-on actually navigates to those screens and returns home — so that brief page flip is visible on all
connected physical panels.
>
> Automatic refreshes only run from the main screen when no alarm is active. If someone is using a physical panel, the
> add-on postpones the refresh by 60 seconds.

---

## Virtual Panel & Lovelace Card

<p align="center">
  <img alt="Kovarson Panda virtual front panel" src="docs/panel-preview.png" width="720" />
</p>

The virtual panel mirrors the physical PANDA front face: 4-line backlit LCD (switching backlight color for normal, edit,
and alarm states), red 7-segment thermometer, all 8 status LEDs, and 6 buttons.

You can use it in two places:

- **Home Assistant sidebar (Ingress Web UI):** enabled by default (`enable_web_ui: true`), with light/dark background
  matching your HA theme.
- **Any dashboard via the custom Lovelace card (`kovarson-panda-card.js`):** works in the HA mobile app and remotely via
  Nabu Casa, and discovers entities automatically across all 10 languages.

### Adding the card to a dashboard

When running under Home Assistant Supervisor (default `auto_install_card: true`), the add-on **automatically installs**
the card to `/config/www/kovarson_panda/kovarson-panda-card.js` and registers (or updates on upgrade) the Lovelace
resource for you.

1. After starting the add-on, refresh Home Assistant in your browser *(if `/config/www` did not exist before, restart
   Home Assistant Core once)*.
2. On any dashboard click **Add card → Kovarson Panda**, or add it via YAML:

```yaml
type: custom:kovarson-panda-card
```

<details>
<summary>Manual installation (YAML resource mode or standalone Docker)</summary>

1. Download `kovarson-panda-card.js` from the add-on Web UI (hover the bottom-right corner and click **`CARD`**) or
   directly from the repository ([kovarson_panda/kovarson-panda-card.js](kovarson_panda/kovarson-panda-card.js)), and
   save it to `/config/www/kovarson_panda/kovarson-panda-card.js`.
2. In Home Assistant go to **Settings → Dashboards → Resources → Add Resource**, set URL to
   `/local/kovarson_panda/kovarson-panda-card.js` and type to **JavaScript Module** (or declare it under
   `lovelace: resources:` in YAML mode).

</details>

By default the panel is view-only. Enable `allow_raw_buttons: true` in the add-on configuration if you want the 6
buttons to be clickable. Optional YAML overrides (`disable_buttons: true`, custom entity IDs, etc.) are documented
in [kovarson_panda/DOCS.md](kovarson_panda/DOCS.md).

---

## Automations (Blueprints)

Two ready-to-import Home Assistant blueprints are included in the repository:

- **[alarm_notification.yaml](blueprints/automation/alarm_notification.yaml)** – sends a mobile notification when a
  boiler alarm or sensor fault triggers (with alarm type, LCD text, and optional repeat interval).
- **[equithermal_curve.yaml](blueprints/automation/equithermal_curve.yaml)** – adjusts the boiler target temperature
  (`Tzad`) from an outdoor temperature sensor using a 2-point curve (requires `allow_parameter_write: true`).

---

## Entities & Technical Details

<details>
<summary>Full list of created entities (MQTT Auto-Discovery)</summary>

### Thermostat & Water Heater

| Entity / Unique ID                      | Modes & actions                                   | Description                                                                                                                                                                             |
|-----------------------------------------|---------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Boiler** (`kovarson_panda_climate`)   | `off` / `heat`, action `heating` / `idle` / `off` | Boiler temperature, power on/off, preset modes (`Normal`, `Day / Night`, `Eco`, `Schedule`, `Room thermostat`), and target temp `Tzad` (`35–90 °C`) when `allow_parameter_write: true`. |
| **DHW** (`kovarson_panda_water_heater`) | `off` / `eco`                                     | Optional DHW entity when `enable_water_heater: true` (reads `teplota_tuv` and `teplota_vypnuti_cerpadla_tuv_num`; writable when `allow_parameter_write: true`).                         |

### Core Sensors & Temperatures

| Key (`<base_topic>/<key>`) | Unit | Description                                                                            |
|----------------------------|------|----------------------------------------------------------------------------------------|
| `teplota_kotle`            | °C   | Current boiler temperature (updated continuously on all screens)                       |
| `zadana_teplota`           | °C   | Target boiler temperature                                                              |
| `stav_kotle`               | —    | Text state from the main screen                                                        |
| `rezim`                    | —    | Active operating mode name                                                             |
| `teplota_tuv`              | °C   | DHW temperature (customizable via `tuv_sensor_name`; fetched via macro / auto-refresh) |
| `teplota_podavace`         | °C   | Feeder temperature (macro / auto-refresh)                                              |
| `teplota_cirkulace`        | °C   | Circulation temperature (macro / auto-refresh)                                         |
| `teplota_podlahovky`       | °C   | Underfloor heating temperature (macro / auto-refresh)                                  |
| `alarm_typ`                | —    | Active alarm type (with JSON attributes on `<base_topic>/alarm_attributes`)            |
| `lcd_displej`              | —    | Live 4-line LCD snapshot (`line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`)   |

### Binary Sensors (States & Indicators)

| Key (`<base_topic>/<key>`) | Device class | Description                                                                                   |
|----------------------------|--------------|-----------------------------------------------------------------------------------------------|
| `kotel_zapnuty`            | `power`      | Boiler powered on / off                                                                       |
| `cerpadlo`                 | `running`    | CH circulation pump (bit `0x04`)                                                              |
| `ventilator`               | `running`    | Fan (bit `0x02`)                                                                              |
| `podavac`                  | `running`    | Fuel feeder (bit `0x01`)                                                                      |
| `cerpadlo_tuv`             | `running`    | DHW pump (bit `0x08`, observed during midnight pump exercise at `0:00`)                       |
| `cerpadlo_podlahovky`      | `running`    | Underfloor heating pump (bit `0x10`, observed at `0:00`)                                      |
| `cerpadlo_cirkulace`       | `running`    | Secondary circulation pump (bit `0x20`, observed at `0:00`)                                   |
| `pokojovy_termostat`       | —            | Room thermostat target reached (bit `0x40`)                                                   |
| `alarm`                    | `problem`    | Active boiler alarm (LCD text or hardware LED `0x80`)                                         |
| `alarm_dioda`              | `problem`    | Diagnostic hardware `ALARM` LED (bit `0x80`)                                                  |
| `porucha_cidla`            | `problem`    | Diagnostic temperature sensor fault indicator                                                 |
| `priorita_tuv`             | —            | Active DHW priority (`PRIOR. Ttuv`) on the main screen                                        |
| `priorita_tuv_nastaveni`   | —            | DHW priority setting from the service menu (also a `switch` when `allow_service_write: true`) |

### Main Menu Parameters (13 items)

Loaded once after startup (`auto_read_params_on_start: true`), on demand via **Read boiler parameters**, or passively
while browsing the menu. When `allow_parameter_write: true`, the add-on exposes `11` `number` entities (`0 = OFF` for
optional durations/multiplier) and `2` `select` entities (`OFF / °C`) for the CH and DHW pumps.

| Key (`<base_topic>/<key>`)     | Unit | Description                                   |
|--------------------------------|------|-----------------------------------------------|
| `pozadovana_teplota_kotle_ut`  | °C   | Target CH boiler temperature                  |
| `teplota_vypnuti_regulatoru`   | °C   | Controller shutoff temperature                |
| `teplota_zapnuti_cerpadla_ut`  | °C   | CH pump start temperature (`select` on write) |
| `teplota_vypnuti_cerpadla_tuv` | —    | DHW pump shutoff temperature (`°C` or `OFF`)  |
| `ekonomicka_korekce`           | °C   | Eco offset                                    |
| `nocni_korekce`                | °C   | Night offset                                  |
| `otacky_ventilatoru`           | %    | Fan speed                                     |
| `otacky_ventilatoru_dozor`     | %    | Standby fan speed                             |
| `doba_prestavky_ventilatoru`   | min  | Fan pause duration                            |
| `doba_profouknuti_ventilatoru` | s    | Fan purge duration                            |
| `doba_podavani`                | s    | Feed duration                                 |
| `doba_mezi_podavanim`          | s    | Feed pause duration (converted to seconds)    |
| `nasobek_podavani`             | —    | Feed multiplier                               |

### Service Menu Parameters (18 items)

Read only via the manual **Read service parameters** button or passively while browsing (never run automatically on
startup). With `allow_service_write: true`, 15 items become writable (`9` `number`, `5` `select`, and `1` `switch`);
safety limits and language always remain read-only.

| Key (`<base_topic>/<key>`)            |   Write (`allow_service_write`)   | Description                          |
|---------------------------------------|:---------------------------------:|--------------------------------------|
| `servis_jazyk`                        |           🔒 read-only            | Boiler language                      |
| `teplota_zapnuti_cerpadla_tuv`        |    `select` (`OFF / 20–80 °C`)    | DHW pump start temperature           |
| `teplota_zapnuti_cerpadla_podlahovky` |    `select` (`OFF / 20–80 °C`)    | Underfloor pump start temperature    |
| `teplota_zapnuti_cerpadla_cirkulace`  |    `select` (`OFF / 20–80 °C`)    | Circulation pump start temperature   |
| `teplota_vypnuti_cerpadla_podlahovky` |    `select` (`OFF / 20–80 °C`)    | Underfloor pump shutoff temperature  |
| `teplota_vypnuti_cerpadla_cirkulace`  |    `select` (`OFF / 20–80 °C`)    | Circulation pump shutoff temperature |
| `doba_uhasinani`                      |  `number` (`0 = OFF`, `1–24 h`)   | Extinguishing time                   |
| `doba_topeni`                         |  `number` (`0 = OFF`, `1–24 h`)   | Heating time                         |
| `doba_presypavani_paliva`             | `number` (`0 = OFF`, `1–60 min`)  | Fuel transfer time                   |
| `teplota_podavace_alarm`              |           🔒 read-only            | Feeder temperature – alarm           |
| `priorita_tuv_nastaveni`              |       `switch` (`YES / NO`)       | DHW priority (setting)               |
| `cas_vypnuti_cerpadla`                | `number` (`0 = OFF`, `1–60 min`)  | Pump shutoff delay (`TERM` mode)     |
| `cas_nedostatku_paliva`               | `number` (`0 = OFF`, `1–240 min`) | Fuel shortage time                   |
| `maximalni_vykon_ventilatoru`         |        `number` (`1–100`)         | Maximum fan power                    |
| `minimalni_vykon_ventilatoru`         |        `number` (`1–100`)         | Minimum fan power                    |
| `hystereze`                           |       `number` (`1–15 °C`)        | Hysteresis                           |
| `maximalni_teplota`                   |           🔒 read-only            | Maximum temperature                  |
| `minimalni_teplota`                   |       `number` (`20–65 °C`)       | Minimum temperature                  |

### Manual Control (5 entities, `allow_manual_control: true`)

| Key (`<base_topic>/<key>`) | Type & availability                                | Description                                                         |
|----------------------------|----------------------------------------------------|---------------------------------------------------------------------|
| `rucni_ovladani`           | `switch` (`cmd/manual_mode`)                       | Enters `Manual control` mode and exits safely via `OK`              |
| `rucni_podavac`            | `switch` (available when `rucni_ovladani = ON`)    | Manual feeder (`zap_vyp`, bit `0x01`, skips the power settle delay) |
| `rucni_ventilator`         | `switch` (available when `rucni_ovladani = ON`)    | Manual fan (`BACK`, bit `0x02`)                                     |
| `rucni_cerpadlo`           | `switch` (available when `rucni_ovladani = ON`)    | Manual CH pump (`Mode`, bit `0x04`)                                 |
| `rucni_otacky_ventilatoru` | `number` `10–100 %` (when `rucni_ventilator = ON`) | Manual fan speed verified directly from the LCD                     |

### Buttons, Macros & Diagnostics

| Key / Action                              | Type                               | Description                                                                      |
|-------------------------------------------|------------------------------------|----------------------------------------------------------------------------------|
| `nacist_teploty`                          | Button (macro)                     | Reads auxiliary temperatures and returns to the main screen                      |
| `nacist_parametry`                        | Button (macro)                     | Steps through the main menu to refresh all 13 parameters                         |
| `nacist_servisni_parametry`               | Button (macro)                     | Manually scans the service menu (safely aborts if firmware asks for a PIN)       |
| `synchronizovat_cas`                      | Button (macro)                     | Syncs hours, minutes, and day of week right on the `:00` mark                    |
| `sipka_nahoru` / `sipka_dolu`             | Button (`allow_raw_buttons: true`) | Arrow up / Arrow down                                                            |
| `zpet` / `enter`                          | Button (`allow_raw_buttons: true`) | Home (`BACK`) / `OK` (`ENTER`)                                                   |
| `zmena_rezimu` / `zap_vyp`                | Button (`allow_raw_buttons: true`) | Change mode / Power (On/Off)                                                     |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostic                         | Raw mode code, boiler clock, and day of week                                     |
| `verze_fw` / `status_bajt`                | Diagnostic                         | Controller firmware version and hexadecimal status byte (`0x..`)                 |
| `porucha_cidla_detail`                    | Diagnostic                         | Identifies which specific temperature sensor has a fault                         |
| `odchylka_casu_kotle`                     | Diagnostic                         | Boiler clock drift compared to Home Assistant time (min)                         |
| `stav_operace`                            | Diagnostic                         | Current operation status (incl. waiting for `:00`, manual mode, and last result) |
| `rs485_kvalita`                           | Diagnostic                         | RS485 CRC-8 signal quality in % (200-frame rolling window, TX counters)          |

</details>

<details>
<summary>RS485 protocol, MQTT topics &amp; troubleshooting</summary>

- **RS485 frames:** The boiler sends 19-byte frames (`0xAA … 0x00`, lines `0..5`) at `57600 baud`. The add-on validates
  CRC-8 (`strict_crc: true`), detects green edit/manual mode, and transmits keypad frames in the slot matching
  `panel_address` (1× press + 2× release). Menu screens are only parsed after two identical consecutive snapshots.
- **MQTT topics:**
    - Availability (LWT): `<base_topic>/availability` (`online` / `offline`; switches to `offline` on shutdown or after
      60 s without a valid RS485 frame).
    - Sensor states: `<base_topic>/<key>` (`retain: true`, range-checked and confirmed across 2 consecutive frames).
    - Commands: `<base_topic>/cmd/<action>` (retained commands are ignored; exact payloads required, such as `PRESS` for
      buttons or `heat` / `off` for `climate_mode`).
    - Auto-Discovery: `homeassistant/<domain>/kovarson_panda/<key>/config`.

| Problem                              | What to check                                                                                                                                                                           |
|--------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Cannot open serial port**          | Check that the converter is plugged in and matches `serial_port` (**Settings → System → Hardware → All Hardware**).                                                                     |
| **MQTT connection failed**           | Verify `mqtt_host`, `mqtt_port`, `mqtt_user`, and `mqtt_pass`. Use `core-mosquitto` on port `1883` for the built-in Mosquitto add-on.                                                   |
| **No data arriving from the bus**    | Try swapping `A+` and `B−` on the RS485 converter and verify `baud_rate: 57600`.                                                                                                        |
| **Auxiliary temperatures are empty** | Wait 15 s after startup or press **Read other temperatures**. Make sure the boiler display is on the main screen.                                                                       |
| **Boiler parameters are missing**    | Main menu parameters load ~35 s after startup (`auto_read_params_on_start: true`) or via **Read boiler parameters**; service menu parameters only load via **Read service parameters**. |

</details>

---

## Feature Coverage

See **[FEATURES.en.md](FEATURES.en.md)** for a full comparison against the official Kovarson PANDA controller manual.

All temperature sensors, alarms, status LEDs, main menu parameters (13/13 read & write), service menu parameters (18/18
read, 15/18 write; 3 safety/language items read-only), manual control, and clock sync are implemented. The main things
left from the manual are the weekly schedule (`KAL`).

---

## About

Unofficial Home Assistant add-on for **Kovarson Panda** boilers over **RS485**.

- **Maintainer:** Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repository:** [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
- **License:** [GNU GPL v3.0](LICENSE) — Copyright © 2026 Fejby (FejbyK)
