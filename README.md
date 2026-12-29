<div align="center">

<img height="84" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Kovarson Panda pro Home Assistant

Doplněk pro Home Assistant, který přes sběrnici **RS485** a **MQTT** napojí automatický kotel **Kovarson Panda**.
Čte teploty, stavy čerpadel, alarmy i parametry z menu kotle a po povolení umožňuje kotel z Home Assistantu také
ovládat.

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/addons/)
[![Verze](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/Dockerfile)
[![RS485 MQTT](https://img.shields.io/badge/RS485-MQTT-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/protocol.py)
[![Ingress Lovelace](https://img.shields.io/badge/Ingress-Lovelace-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/kovarson-panda-card.js)
[![Docker Multi-Arch](https://img.shields.io/badge/Docker-Multi--Arch-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/config.yaml)
[![Licence GPL-3.0](https://img.shields.io/badge/Licence-GPL--3.0-DF0023?style=for-the-badge&labelColor=1F1F1F)](LICENSE)

**Čeština** | [English](README.en.md)

</div>

---

## Co doplněk umí

- **Živé teploty a stav kotle:** Nepřetržitě čte ze sběrnice RS485 aktuální i zadanou teplotu kotle, provozní stav,
  pracovní režim, alarmy a všech 8 stavových diod na panelu.
- **Další teplotní čidla:** V nastaveném intervalu (nebo na stisk tlačítka) přepne na přehled teplot a načte TUV,
  podavač, cirkulaci a podlahové topení. Pokud někdo zrovna prochází menu na fyzickém panelu, načítání se samo odloží.
- **Hlavní i servisní menu:** Načte všech 13 položek hlavního menu a na vyžádání i 18 položek servisního menu. Zápis z
  Home Assistantu je ve výchozím nastavení vypnutý a zapíná se zvlášť pro hlavní a servisní menu. Bezpečnostní limity
  kotle a jazyk zůstávají vždy jen pro čtení.
- **Ovládání kotle a ruční režim:** Přidává entitu `climate` pro zapnutí/vypnutí kotle, přepínání režimů a (po povolení
  zápisu) změnu cílové teploty. Volitelně lze zapnout také ruční ovládání podavače, ventilátoru a čerpadla ÚT (např. při
  roztápění) nebo přímou emulaci 6 tlačítek panelu.
- **Synchronizace hodin kotle:** Sleduje odchylku hodin kotle oproti Home Assistantu a umí je automaticky seřídit přesně
  na celou minutu.
- **Virtuální panel kotle:** Zobrazuje živý čelní panel jednotky PANDA jak v postranním menu Home Assistantu (Ingress),
  tak jako kartu na libovolný dashboard.
- **Připojení a jazyky:** Funguje s USB–RS485 převodníkem i se síťovým RS485 převodníkem přes TCP/RFC2217. Entity se
  vytvářejí přes MQTT Auto-Discovery a jsou přeložené do 10 jazyků.

---

## Instalace

[![Přidat repozitář do Home Assistantu](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FFejbyK%2Fha-kovarson-panda)

Než začnete, mějte v Home Assistantu funkční **MQTT broker** (např. oficiální doplněk **Mosquitto broker**), zapnutou
integraci **MQTT** a připojený převodník RS485 ke kotli.

1. Klikněte na tlačítko výše, nebo v Home Assistantu přidejte repozitář ručně v **Nastavení → Aplikace → Nainstalovat
   aplikaci → ⋮ → Úložiště** (`https://github.com/FejbyK/ha-kovarson-panda`).
2. V obchodě najděte a nainstalujte **Kovarson Panda**.
3. V záložce **Konfigurace** vyberte sériový port (`serial_port`), případně zadejte `serial_url` u síťového převodníku.
   Pro vestavěný Mosquitto broker není potřeba měnit nastavení MQTT.
4. Spusťte doplněk. Jakmile začnou chodit data ze sběrnice, zařízení **Kovarson Panda** se samo objeví v **Nastavení →
   Zařízení a služby → MQTT**.

<details>
<summary>Spuštění mimo HA Supervisor (čistý Docker)</summary>

```bash
docker build -t kovarson-panda ./kovarson_panda
docker run -d --name kovarson-panda \
  --device=/dev/ttyUSB0:/dev/ttyUSB0 \
  -v /cesta/k/options.json:/data/options.json:ro \
  --restart unless-stopped \
  kovarson-panda
```

Kontejner běží na Alpine Linuxu a je stavěný pro `amd64`, `aarch64`, `armv7` i `i386`. Místo `/dev/ttyUSB0` je lepší
namapovat stabilní cestu z `/dev/serial/by-id/...`.

</details>

---

## Hardware a zapojení (RS485)

### Výběr převodníku

Ke kotli se vyplatí vzít převodník s **galvanickou izolací** (chrání elektroniku kotle i server před zemními smyčkami a
přepětím), čipem **FTDI (`FT232RNL` / `FT232RL`)** nebo **CP2102** a automatickým přepínáním směru TX/RX. Tyto čipy
mívají unikátní sériové číslo, takže v Home Assistantu drží stálou cestu `/dev/serial/by-id/...` (najdete ji v
**Nastavení → Systém → Hardware → Systémový hardware**). Na FTDI převodnících si doplněk sám snižuje USB latenci na
`1 ms`.

| Převodník                                                   | Čip                   | Izolace a ochrana      | Poznámka                                                                         |
|-------------------------------------------------------------|-----------------------|------------------------|----------------------------------------------------------------------------------|
| **Waveshare USB TO RS485 (C)** *(doporučeno)*               | `FT232RNL`            | Galvanická + TVS / ESD | Ověřená volba ke kotli, šroubovací svorkovnice (`A+`, `B−`, `GND`) a stavové LED |
| **DSD TECH SH-U11F**                                        | `FT232RL`             | Galvanická             | Alternativa s USB-B konektorem a svorkovnicí                                     |
| **Waveshare Industrial USB TO RS485** / **DSD TECH SH-U10** | `FT232RNL` / `CP2102` | Bez galvanické izolace | Levnější fungující varianta (Waveshare má aspoň TVS / ESD ochranu)               |

Levným neizolovaným převodníkům s čipem `CH340` je lepší se vyhnout. Často nemají žádnou přepěťovou ochranu ani unikátní
sériové číslo, takže se jejich `/dev/ttyUSB*` po restartu mění.

Pokud nemáte server s Home Assistantem blízko kotle ani dálkového panelu, můžete použít i síťový převodník RS485 na
Ethernet nebo Wi-Fi (např. Waveshare RS485 TO ETH, Elfin EW11 nebo `ser2net`) a v konfiguraci vyplnit `serial_url`.

### Zapojení ke kotli

Dálkové panely jednotky PANDA se na sběrnici řetězí za sebe (kap. 3 manuálu, Obr. č. 5), takže převodník zapojíte jedním
ze dvou způsobů:

1. **Za stávající dálkový panel (řetězově):** Z kotle už vede 4žílový kabel k dálkovému panelu (např. panel č. 1 v
   domě). Z jeho konektoru stačí vyvést jen 2 datové vodiče (`INFO+`, `INFO−`) do převodníku RS485 – nemusíte tahat nový
   kabel až do kotelny.
2. **Přímo na kotel:** Převodník připojte zezadu na řídicí jednotku PANDA do bílého 4pinového konektoru **č. 15**
   (*Konektor připojení dálkových ovladačů*, vpravo dole pod žlutým cinch konektorem pokojového termostatu).

V obou případech zapojujete do převodníku **pouze dva datové vodiče `INFO+` a `INFO−`**. USB převodník se napájí ze
serveru.

> [!CAUTION]
> Než budete cokoliv zapojovat nebo odpojovat, **vytáhněte přívodní kabel řídicí jednotky ze zásuvky 230 V**.
> Piny `12V+` a `12V−` napájejí pouze fyzické dálkové panely. **Nikdy nepřipojujte `12V+` na datové svorky RS485**,
zničíte tím převodník a riskujete poškození řídicí jednotky.

**Varianta 1 – za stávající dálkový panel (řetězové zapojení):**

```mermaid
flowchart LR
    PANDA_A["Kovarson Panda\n(Panel č. 0 – konektor č. 15)"]
    PANEL_A["Dálkový panel\n(např. Panel č. 1)"]
    RS485_A["USB–RS485 převodník\n(Virtuální panel, výchozí č. 2)"]
    HA_A["Home Assistant\n(MQTT Add-on)"]
    PANDA_A -- " 4 žíly: 12V+, 12V−,\nINFO+, INFO− " --> PANEL_A
    PANEL_A -- " 2 střední piny:\nINFO+ → A+, INFO− → B− " --> RS485_A
    RS485_A -- " USB (57600 baud) " --> HA_A
```

**Varianta 2 – přímo na řídicí jednotku:**

```mermaid
flowchart LR
    PANDA_B["Kovarson Panda\n(Panel č. 0 – konektor č. 15)"]
    RS485_B["USB–RS485 převodník\n(Virtuální panel, výchozí č. 2)"]
    HA_B["Home Assistant\n(MQTT Add-on)"]
    PANDA_B -- " 2 spodní piny:\nINFO+ → A+, INFO− → B− " --> RS485_B
    RS485_B -- " USB (57600 baud) " --> HA_B
```

<details>
<summary>Rozložení pinů na kotli (konektor č. 15), na dálkovém panelu a adresy panelů</summary>

```text
1) Zásuvka č. 15 na zadní straně řídicí jednotky PANDA:

    ┌─────────┬─────────┐
    │  12V +  │  12V −  │  ← horní řada: napájení (červená / modrá) – NEZAPOJOVAT na RS485!
    ├─────────┼─────────┤
    │  INFO+  │  INFO−  │  ← dolní řada: data RS485 (černá / bílá) → A+ / B−
    └─────────┴─────────┘

2) Konektor na dálkovém panelu (při řetězovém zapojení za panel):

    ┌───────┬───────┬───────┬───────┐
    │  12V  │ INFO+ │ INFO− │  12V  │
    │ (kraj)│(černá)│(bílá) │ (kraj)│
    └───────┴───┬───┴───┬───┴───────┘
                │       │
                ▼       ▼
               A+      B−   (přesné pořadí si pro jistotu ověřte na štítku zezadu panelu)
```

| Signál     | Konektor č. 15 (kotel) | Konektor dálkového panelu | Barva žíly | Svorka na USB–RS485 |
|------------|------------------------|---------------------------|------------|---------------------|
| **12V +**  | Horní levý pin         | Krajní pin                | Červená    | Nezapojovat         |
| **12V −**  | Horní pravý pin        | Krajní pin                | Modrá      | Nezapojovat         |
| **INFO +** | Dolní levý pin         | Střední pin               | Černá      | `A+` (`D+`)         |
| **INFO −** | Dolní pravý pin        | Střední pin               | Bílá       | `B−` (`D−`)         |

Použijte 2žílový kabel alespoň 0,5 mm². Pokud doplněk běží, ale ze sběrnice nic nechodí, zkuste prohodit vodiče `A+` a
`B−`.

**Adresy panelů:** Jednotka PANDA podporuje adresy `0` (hlavní panel na kotli), `1`, `2` a `3`. Doplněk ve výchozím
nastavení emuluje panel s adresou `2`. Pokud už fyzický dálkový panel s adresou `2` máte, změňte v konfiguraci volbu
`panel_address` na `1` nebo `3`, aby se panely na sběrnici nehádaly.

</details>

---

## Konfigurace

Vše se nastavuje v Home Assistantu v záložce **Konfigurace** doplňku (`kovarson_panda/config.yaml`):

| Volba                              | Výchozí            | Popis                                                                                                                                                                                                  |
|------------------------------------|--------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `serial_port`                      | `"/dev/ttyUSB0"`   | Sériový port USB–RS485 převodníku (doporučeno vybrat cestu z `/dev/serial/by-id/...`).                                                                                                                 |
| `serial_url`                       | `""`               | Adresa síťového RS485 převodníku (`socket://host:port` nebo `rfc2217://host:port`). Když je vyplněná, má přednost před `serial_port`.                                                                  |
| `baud_rate`                        | `57600`            | Rychlost sběrnice RS485 (`1200–115200`). Pro Kovarson Panda nechte `57600`.                                                                                                                            |
| `mqtt_host`                        | `"core-mosquitto"` | Adresa MQTT brokeru. Pro vestavěný Mosquitto doplněk nechte výchozí hodnotu – přihlašovací údaje si doplněk vytáhne sám přes Supervisor.                                                               |
| `mqtt_port`                        | `1883`             | Port MQTT brokeru. Port `8883` automaticky zapne TLS.                                                                                                                                                  |
| `mqtt_user`                        | `""`               | Uživatelské jméno k MQTT (nepovinné u `core-mosquitto`).                                                                                                                                               |
| `mqtt_pass`                        | `""`               | Heslo k MQTT (nepovinné u `core-mosquitto`).                                                                                                                                                           |
| `mqtt_tls`                         | `false`            | Zapne TLS šifrování pro MQTT (na portu `8883` se zapne samo).                                                                                                                                          |
| `mqtt_tls_insecure`                | `false`            | Vypne ověření TLS certifikátu a hostname. Používejte jen na testování se self-signed certifikátem bez vlastní CA.                                                                                      |
| `mqtt_ca_cert`                     | `""`               | Absolutní cesta k vlastnímu CA certifikátu (např. `/ssl/ca.crt`). Prázdné = systémové certifikáty.                                                                                                     |
| `base_topic`                       | `"kovarson_panda"` | Základní MQTT topic pro stavy a příkazy (povolené znaky `A-Z`, `a-z`, `0-9`, `_`, `-`, `/`).                                                                                                           |
| `auto_refresh_minutes`             | `5`                | Jak často automaticky načítat doplňkové teploty v minutách (`0` = vypnuto; první běh 15 s po startu).                                                                                                  |
| `auto_read_params_on_start`        | `true`             | Cca 35 s po startu jednou projde hlavní menu a načte parametry kotle (jen pokud je displej na hlavní obrazovce a není alarm).                                                                          |
| `auto_time_sync_threshold_minutes` | `2`                | Od jaké odchylky (v minutách) se mají hodiny kotle samy seřídit (`0` = vypnuto, synchronizace jen ručně tlačítkem; automatika běží max 1× za 6 h).                                                     |
| `panel_address`                    | `2`                | Adresa virtuálního panelu na sběrnici RS485 (`1`–`3`). Nesmí kolidovat s fyzickým dálkovým panelem.                                                                                                    |
| `strict_crc`                       | `true`             | Zahazuje poškozené rámce RS485 podle CRC-8. Vypněte jen v případě, že by jiná revize firmware kotle používala jiné CRC.                                                                                |
| `allow_raw_buttons`                | `false`            | Zpřístupní 6 přímých tlačítek fyzického panelu (i pro klikání na virtuálním panelu). Bez toho funguje čtení, makra a entita `climate`.                                                                 |
| `allow_parameter_write`            | `false`            | Povolí měnit cílovou teplotu `Tzad` v entitě `climate` (`35–90 °C`, v režimech `D/N`, `EKO` a `KAL` počítá s korekcemi) a zapisovat všech 13 parametrů hlavního menu. Při alarmu je zápis zablokovaný. |
| `allow_service_write`              | `false`            | Povolí zápis 15 provozních položek servisního menu (`9` číselných, `5` výběrových s `VYP` a přepínač priority TUV). Bezpečnostní limity a jazyk zůstávají vždy jen pro čtení.                          |
| `allow_manual_control`             | `false`            | Zpřístupní 5 entit pro ruční ovládání podavače, ventilátoru (včetně otáček v %) a čerpadla ÚT. Blokováno při alarmu.                                                                                   |
| `enable_water_heater`              | `false`            | Vytvoří nativní entitu `water_heater` pro TUV. Nechte vypnuté, pokud čidlo TUV používáte na něco jiného (třeba na teplotu radiátorů).                                                                  |
| `tuv_sensor_name`                  | `""`               | Vlastní název senzoru `teplota_tuv` v HA (např. `Teplota radiátorů`) beze změny `unique_id`.                                                                                                           |
| `enable_web_ui`                    | `true`             | Zapne virtuální panel kotle v postranním menu Home Assistantu (Ingress).                                                                                                                               |
| `auto_install_card`                | `true`             | Při startu zkopíruje `kovarson-panda-card.js` do `/config/www/kovarson_panda/` a automaticky zaregistruje Lovelace zdroj v HA (Storage mode).                                                          |
| `language`                         | `"auto"`           | Jazyk názvů entit: `auto` převezme jazyk z HA (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`, ostatní padají do `en`), nebo lze vybrat ručně.                                             |
| `debug`                            | `false`            | Podrobnější logování komunikace a průchodu menu do logu doplňku.                                                                                                                                       |

> [!IMPORTANT]
> **Jak funguje čtení menu a dalších teplot po RS485:**
> Řídicí jednotka po sběrnici nepřetržitě vysílá jen teplotu kotle a stavové LED. Texty a hodnoty z ostatních obrazovek
posílá vždy jen pro tu stránku, která je zrovna na displeji. Když doplněk čte teploty TUV/podavače/cirkulace/podlahovky
nebo parametry z menu, musí na příslušnou stránku skutečně překliknout a pak se vrátit domů – toto krátké přepnutí je
tedy vidět i na fyzických panelech.
>
> Automatické načítání se spouští jen z hlavní obrazovky a bez aktivního alarmu. Pokud někdo zrovna kliká na fyzickém
> panelu, doplněk akci sám odloží o 60 sekund.

---

## Virtuální panel a Lovelace karta

<p align="center">
  <img alt="Virtuální čelní panel kotle Kovarson Panda" src="docs/panel-preview.png" width="720" />
</p>

Virtuální panel kopíruje vzhled fyzické jednotky PANDA – 4řádkový podsvícený LCD displej (mění barvu při editaci a
alarmu), červený 7segmentový teploměr, všech 8 stavových diod i 6 tlačítek.

Je dostupný dvěma způsoby:

- **V postranním menu Home Assistantu (Ingress Web UI):** zapnutý automaticky přes `enable_web_ui: true`, pozadí se
  přizpůsobí světlému nebo tmavému motivu HA.
- **Jako karta na libovolný dashboard (`kovarson-panda-card.js`):** funguje i v mobilní aplikaci a vzdáleně přes Nabu
  Casa, entity si najde sama ve všech 10 jazycích.

### Přidání karty na dashboard

Při spuštění pod Home Assistant Supervisor (výchozí volba `auto_install_card: true`) doplněk kartu **sám nainstaluje**
do `/config/www/kovarson_panda/kovarson-panda-card.js` a zaregistruje (příp. při aktualizaci doplňku rovnou obnoví) jako
Lovelace zdroj.

1. Po spuštění doplňku obnovte stránku Home Assistantu *(pokud složka `/config/www` dříve neexistovala, jednou
   restartujte HA Core)*.
2. Na libovolném dashboardu klikněte na **Přidat kartu → Kovarson Panda**, nebo v YAML vložte:

```yaml
type: custom:kovarson-panda-card
```

<details>
<summary>Ruční instalace karty (YAML režim zdrojů nebo čistý Docker)</summary>

1. Stáhněte `kovarson-panda-card.js` z webového rozhraní doplňku (po najetí myší do pravého dolního rohu se objeví odkaz
   **`CARD`**) nebo přímo z repozitáře ([kovarson_panda/kovarson-panda-card.js](kovarson_panda/kovarson-panda-card.js))
   a uložte jej do `/config/www/kovarson_panda/kovarson-panda-card.js`.
2. V Home Assistantu otevřete **Nastavení → Ovládací panely → Zdroje → Přidat zdroj**, zadejte URL
   `/local/kovarson_panda/kovarson-panda-card.js` a typ **JavaScript modul** (v YAML režimu přidejte pod
   `lovelace: resources:`).

</details>

Ve výchozím nastavení panel pouze zobrazuje stav kotle. Pokud chcete přes 6 tlačítek kotel i ovládat, zapněte v
konfiguraci doplňku `allow_raw_buttons: true`. Další volitelné parametry karty (např. `disable_buttons: true` nebo ruční
přiřazení entit) najdete v [kovarson_panda/DOCS.md](kovarson_panda/DOCS.md).

---

## Automatizace (Blueprinty)

V repozitáři jsou připravené dvě šablony automatizací pro Home Assistant:

- **[alarm_notification.yaml](blueprints/automation/alarm_notification.yaml)** – pošle notifikaci na telefon při
  aktivním alarmu nebo poruše čidla včetně typu alarmu a textu z displeje, volitelně s opakováním.
- **[equithermal_curve.yaml](blueprints/automation/equithermal_curve.yaml)** – upravuje požadovanou teplotu kotle
  (`Tzad`) podle venkovní teploty po 2bodové ekvitermní křivce (vyžaduje `allow_parameter_write: true`).

---

## Přehled entit a technické detaily

<details>
<summary>Seznam vytvářených entit (MQTT Auto-Discovery)</summary>

### Termostat a bojler

| Entita / Unique ID                      | Režimy a akce                                   | Popis                                                                                                                                                                                                |
|-----------------------------------------|-------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Kotel** (`kovarson_panda_climate`)    | `off` / `heat`, akce `heating` / `idle` / `off` | Teplota kotle, zapnutí/vypnutí, přepínání režimů (`Normální`, `Den / Noc`, `Ekonomický`, `Kalendář`, `Pokojový termostat`) a při `allow_parameter_write: true` i cílová teplota `Tzad` (`35–90 °C`). |
| **TUV** (`kovarson_panda_water_heater`) | `off` / `eco`                                   | Volitelná entita bojleru při `enable_water_heater: true` (čtení z `teplota_tuv` a `teplota_vypnuti_cerpadla_tuv_num`, ovládání při `allow_parameter_write: true`).                                   |

### Základní senzory a teploty

| Klíč (`<base_topic>/<klíč>`) | Jednotka | Popis                                                                                          |
|------------------------------|----------|------------------------------------------------------------------------------------------------|
| `teplota_kotle`              | °C       | Aktuální teplota kotle (čte se nepřetržitě na všech obrazovkách)                               |
| `zadana_teplota`             | °C       | Zadaná teplota kotle                                                                           |
| `stav_kotle`                 | —        | Textový stav z hlavní obrazovky (např. Regulace, Dozor, Vypnut)                                |
| `rezim`                      | —        | Název aktivního pracovního režimu                                                              |
| `teplota_tuv`                | °C       | Teplota TUV (lze přejmenovat přes `tuv_sensor_name`; načítá se makrem / automaticky)           |
| `teplota_podavace`           | °C       | Teplota podavače (makro / automaticky)                                                         |
| `teplota_cirkulace`          | °C       | Teplota cirkulace (makro / automaticky)                                                        |
| `teplota_podlahovky`         | °C       | Teplota podlahového topení (makro / automaticky)                                               |
| `alarm_typ`                  | —        | Typ aktivního alarmu (s JSON atributy v `<base_topic>/alarm_attributes`)                       |
| `lcd_displej`                | —        | Aktuální 4 řádky displeje (atributy `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`) |

### Binární senzory (stavy a kontrolky)

| Klíč (`<base_topic>/<klíč>`) | Třída     | Popis                                                                                  |
|------------------------------|-----------|----------------------------------------------------------------------------------------|
| `kotel_zapnuty`              | `power`   | Kotel zapnutý / vypnutý                                                                |
| `cerpadlo`                   | `running` | Oběhové čerpadlo ÚT (bit `0x04`)                                                       |
| `ventilator`                 | `running` | Ventilátor (bit `0x02`)                                                                |
| `podavac`                    | `running` | Podavač paliva (bit `0x01`)                                                            |
| `cerpadlo_tuv`               | `running` | Čerpadlo TUV (bit `0x08`, pozorováno při půlnočním protočení v `0:00`)                 |
| `cerpadlo_podlahovky`        | `running` | Čerpadlo podlahového topení (bit `0x10`, pozorováno v `0:00`)                          |
| `cerpadlo_cirkulace`         | `running` | Cirkulační čerpadlo (bit `0x20`, pozorováno v `0:00`)                                  |
| `pokojovy_termostat`         | —         | Pokojový termostat – dosažena teplota v místnosti (bit `0x40`)                         |
| `alarm`                      | `problem` | Aktivní alarm kotle (z textu LCD nebo HW diody `0x80`)                                 |
| `alarm_dioda`                | `problem` | Diagnostická indikace HW kontrolky `ALARM` (bit `0x80`)                                |
| `porucha_cidla`              | `problem` | Diagnostická indikace poruchy teplotního čidla                                         |
| `priorita_tuv`               | —         | Aktivní priorita TUV (`PRIOR. Ttuv`) na hlavní obrazovce                               |
| `priorita_tuv_nastaveni`     | —         | Nastavení priority TUV ze servisního menu (při `allow_service_write: true` i `switch`) |

### Parametry hlavního menu (13 položek)

Načítají se jednou po startu (při `auto_read_params_on_start: true`), tlačítkem **Načíst parametry kotle** nebo pasivně
při ručním procházení menu. Při `allow_parameter_write: true` vznikne `11` entit typu `number` (u časových/násobkových
položek s volbou vypnutí platí `0 = VYP`) a `2` entity typu `select` (`VYP / °C`) pro čerpadla ÚT a TUV.

| Klíč (`<base_topic>/<klíč>`)   | Jednotka | Popis                                             |
|--------------------------------|----------|---------------------------------------------------|
| `pozadovana_teplota_kotle_ut`  | °C       | Požadovaná teplota kotle ÚT                       |
| `teplota_vypnuti_regulatoru`   | °C       | Teplota vypnutí regulátoru                        |
| `teplota_zapnuti_cerpadla_ut`  | °C       | Teplota zapnutí čerpadla ÚT (zápis přes `select`) |
| `teplota_vypnuti_cerpadla_tuv` | —        | Teplota vypnutí čerpadla TUV (`°C` nebo `VYP`)    |
| `ekonomicka_korekce`           | °C       | Ekonomická korekce                                |
| `nocni_korekce`                | °C       | Noční korekce                                     |
| `otacky_ventilatoru`           | %        | Otáčky ventilátoru                                |
| `otacky_ventilatoru_dozor`     | %        | Otáčky ventilátoru v dozoru                       |
| `doba_prestavky_ventilatoru`   | min      | Doba přestávky ventilátoru                        |
| `doba_profouknuti_ventilatoru` | s        | Doba profouknutí ventilátoru                      |
| `doba_podavani`                | s        | Doba podávání                                     |
| `doba_mezi_podavanim`          | s        | Doba mezi podáváním (přepočteno na sekundy)       |
| `nasobek_podavani`             | —        | Násobek podávání                                  |

### Parametry servisního menu (18 položek)

Načítají se výhradně ručním tlačítkem **Načíst servisní parametry** nebo pasivně při ručním procházení (nikdy samy po
startu). Při `allow_service_write: true` lze měnit 15 položek (`9` `number`, `5` `select` a `1` `switch`); bezpečnostní
limity a jazyk zůstávají vždy jen pro čtení.

| Klíč (`<base_topic>/<klíč>`)          |   Zápis (`allow_service_write`)   | Popis                                 |
|---------------------------------------|:---------------------------------:|---------------------------------------|
| `servis_jazyk`                        |         🔒 jen pro čtení          | Jazyk kotle                           |
| `teplota_zapnuti_cerpadla_tuv`        |    `select` (`VYP / 20–80 °C`)    | Teplota zapnutí čerpadla TUV          |
| `teplota_zapnuti_cerpadla_podlahovky` |    `select` (`VYP / 20–80 °C`)    | Teplota zapnutí čerpadla podlahovky   |
| `teplota_zapnuti_cerpadla_cirkulace`  |    `select` (`VYP / 20–80 °C`)    | Teplota zapnutí cirkulačního čerpadla |
| `teplota_vypnuti_cerpadla_podlahovky` |    `select` (`VYP / 20–80 °C`)    | Teplota vypnutí čerpadla podlahovky   |
| `teplota_vypnuti_cerpadla_cirkulace`  |    `select` (`VYP / 20–80 °C`)    | Teplota vypnutí cirkulačního čerpadla |
| `doba_uhasinani`                      |  `number` (`0 = VYP`, `1–24 h`)   | Doba uhasínání                        |
| `doba_topeni`                         |  `number` (`0 = VYP`, `1–24 h`)   | Doba topení                           |
| `doba_presypavani_paliva`             | `number` (`0 = VYP`, `1–60 min`)  | Doba přesypávání paliva               |
| `teplota_podavace_alarm`              |         🔒 jen pro čtení          | Teplota podavače – alarm              |
| `priorita_tuv_nastaveni`              |       `switch` (`ANO / NE`)       | Priorita TUV (nastavení)              |
| `cas_vypnuti_cerpadla`                | `number` (`0 = VYP`, `1–60 min`)  | Čas vypnutí čerpadla (režim `TERM`)   |
| `cas_nedostatku_paliva`               | `number` (`0 = VYP`, `1–240 min`) | Čas nedostatku paliva                 |
| `maximalni_vykon_ventilatoru`         |        `number` (`1–100`)         | Maximální výkon ventilátoru           |
| `minimalni_vykon_ventilatoru`         |        `number` (`1–100`)         | Minimální výkon ventilátoru           |
| `hystereze`                           |       `number` (`1–15 °C`)        | Hystereze                             |
| `maximalni_teplota`                   |         🔒 jen pro čtení          | Maximální teplota                     |
| `minimalni_teplota`                   |       `number` (`20–65 °C`)       | Minimální teplota                     |

### Ruční ovládání (5 entit, `allow_manual_control: true`)

| Klíč (`<base_topic>/<klíč>`) | Typ a dostupnost                                  | Popis                                                                |
|------------------------------|---------------------------------------------------|----------------------------------------------------------------------|
| `rucni_ovladani`             | `switch` (`cmd/manual_mode`)                      | Vstoupí do režimu `Ruční ovládání` a při vypnutí ho ukončí přes `OK` |
| `rucni_podavac`              | `switch` (dostupné při `rucni_ovladani = ON`)     | Ruční podavač (`zap_vyp`, bit `0x01`, bez prodlevy vypínače)         |
| `rucni_ventilator`           | `switch` (dostupné při `rucni_ovladani = ON`)     | Ruční ventilátor (`BACK`, bit `0x02`)                                |
| `rucni_cerpadlo`             | `switch` (dostupné při `rucni_ovladani = ON`)     | Ruční čerpadlo ÚT (`Režim`, bit `0x04`)                              |
| `rucni_otacky_ventilatoru`   | `number` `10–100 %` (při `rucni_ventilator = ON`) | Otáčky ventilátoru v ručním režimu ověřené přímo z LCD               |

### Tlačítka, makra a diagnostika

| Klíč / Akce                               | Typ                                  | Popis                                                                           |
|-------------------------------------------|--------------------------------------|---------------------------------------------------------------------------------|
| `nacist_teploty`                          | Tlačítko (makro)                     | Načte ostatní teploty a vrátí displej zpět na hlavní obrazovku                  |
| `nacist_parametry`                        | Tlačítko (makro)                     | Projde hlavní menu a obnoví všech 13 parametrů                                  |
| `nacist_servisni_parametry`               | Tlačítko (makro)                     | Ručně projde servisní menu (pokud firmware vyžaduje PIN, makro se samo přeruší) |
| `synchronizovat_cas`                      | Tlačítko (makro)                     | Seřídí hodiny, minuty a den v týdnu s uložením přesně na `:00`                  |
| `sipka_nahoru` / `sipka_dolu`             | Tlačítko (`allow_raw_buttons: true`) | Šipka nahoru / Šipka dolů                                                       |
| `zpet` / `enter`                          | Tlačítko (`allow_raw_buttons: true`) | Domů (`BACK`) / `OK` (`ENTER`)                                                  |
| `zmena_rezimu` / `zap_vyp`                | Tlačítko (`allow_raw_buttons: true`) | Změna režimu / Vypínač (Zap/Vyp)                                                |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostika                          | Kód pracovního režimu, čas kotle a den v týdnu                                  |
| `verze_fw` / `status_bajt`                | Diagnostika                          | Verze firmware kotle a hexadecimální stavový bajt (`0x..`)                      |
| `porucha_cidla_detail`                    | Diagnostika                          | Určení konkrétního vadného teplotního čidla                                     |
| `odchylka_casu_kotle`                     | Diagnostika                          | Rozdíl mezi časem kotle a časem Home Assistantu (min)                           |
| `stav_operace`                            | Diagnostika                          | Aktuální operace (vč. čekání na `:00`, ručního režimu a posledního výsledku)    |
| `rs485_kvalita`                           | Diagnostika                          | Kvalita příjmu RS485 podle CRC-8 v % (klouzavé okno 200 rámců, TX statistiky)   |

</details>

<details>
<summary>Protokol RS485, MQTT topicy a řešení problémů</summary>

- **RS485 rámce:** Kotel posílá 19bajtové rámce (`0xAA … 0x00`, řádky `0..5`) rychlostí `57600 baud`. Doplněk kontroluje
  CRC-8 (`strict_crc: true`), rozpoznává zelený editační/ruční režim a vysílá stisky v časovém slotu nastavené adresy
  `panel_address` (1× stisk + 2× uvolnění). Stránky menu parsuje až po dvou shodných snímcích po sobě.
- **MQTT topicy:**
    - Dostupnost (LWT): `<base_topic>/availability` (`online` / `offline`; přechází do `offline` při ukončení doplňku
      nebo po 60 s bez platného rámce z RS485).
    - Stavy senzorů: `<base_topic>/<klíč>` (`retain: true`, kontrola fyzikálních mezí a stability přes 2 rámce).
    - Příkazy: `<base_topic>/cmd/<akce>` (retainované příkazy se ignorují; vyžadován přesný payload, např. `PRESS` u
      tlačítek nebo `heat` / `off` pro `climate_mode`).
    - Auto-Discovery: `homeassistant/<doména>/kovarson_panda/<klíč>/config`.

| Problém                            | Řešení                                                                                                                                                                                       |
|------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Nelze otevřít sériový port**     | Zkontrolujte připojení převodníku a cestu v `serial_port` (**Nastavení → Systém → Hardware → Veškerý hardware**).                                                                            |
| **Chyba připojení k MQTT**         | Ověřte `mqtt_host`, `mqtt_port`, `mqtt_user` a `mqtt_pass`. Pro vestavěný Mosquitto nechte `core-mosquitto` na portu `1883`.                                                                 |
| **Nepřicházejí žádná data**        | Zkuste prohodit vodiče `A+` a `B−` na převodníku a zkontrolujte `baud_rate: 57600`.                                                                                                          |
| **Doplňkové teploty jsou prázdné** | Počkejte 15 s po startu nebo klikněte na **Načíst ostatní teploty**. Displej kotle musí být na hlavní obrazovce.                                                                             |
| **Parametry kotle chybí**          | Hlavní menu se načítá cca 35 s po startu (při `auto_read_params_on_start: true`) nebo tlačítkem **Načíst parametry kotle**; servisní menu jen ručně tlačítkem **Načíst servisní parametry**. |

</details>

---

## Pokrytí funkcí kotle

Podrobné porovnání oproti oficiálnímu manuálu řídicí jednotky PANDA najdete v **[FEATURES.md](FEATURES.md)**.

V současné verzi jsou pokryté všechny teplotní senzory, alarmy, stavové diody, hlavní menu (čtení i zápis všech 13
položek), servisní menu (18/18 čtení, 15/18 zápis; 3 bezpečnostní/jazykové položky jen pro čtení), ruční ovládání i
synchronizace hodin. Z funkcí manuálu zbývá hlavně týdenní kalendář (`KAL`).

---

## O projektu

Neoficiální doplněk pro Home Assistant pro kotle **Kovarson Panda** připojené přes **RS485**.

- **Správce:** Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repozitář:** [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
- **Licence:** [GNU GPL v3.0](LICENSE) — Copyright © 2026 Fejby (FejbyK)
