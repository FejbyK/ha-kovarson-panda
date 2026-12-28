<div align="center">

<img height="84" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Kovarson Panda pro Home Assistant

**RS485 → MQTT most pro kotel Kovarson Panda – živé teploty, stavy komponent, čtení i zápis hlavního a servisního menu,
ruční ovládání, přesná synchronizace času, fotorealistický virtuální panel (Ingress Web UI i Lovelace karta) a entita
Climate s MQTT Auto-Discovery.**

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/addons/)
[![Verze](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/Dockerfile)
[![RS485 → MQTT](https://img.shields.io/badge/RS485-MQTT-DF0023?style=for-the-badge&labelColor=1F1F1F)](kovarson_panda/panda_mqtt.py)
[![MQTT Auto-Discovery](https://img.shields.io/badge/MQTT-Auto--Discovery-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery)

**Čeština** | [English](README.en.md)

</div>

---

## Co doplněk umí

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Živé teploty a stavy komponent</strong><br />
      Nepřetržitě čte ze sběrnice <strong>RS485</strong> (USB převodník i síťový TCP/RFC2217 bridge) s výchozí přísnou kontrolou <strong>CRC-8</strong> (<code>strict_crc: true</code>) aktuální i zadanou teplotu kotle, pracovní režim, stav kotle, alarmy a všech 8 stavových LED.
    </td>
    <td width="50%" valign="top">
      <strong>Automatické načítání dalších teplot</strong><br />
      V nastavitelném intervalu samo krátce zobrazí přehled a načte teplotu <strong>TUV</strong>, <strong>podavače</strong>, <strong>cirkulace</strong> a <strong>podlahovky</strong> – s pojistkou proti rušení ruční práce v menu i ručního režimu.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Hlavní i servisní menu (čtení i zápis)</strong><br />
      Čte i volitelně zapisuje všech <strong>13 položek hlavního menu</strong> (<code>11 number + 2 select</code> s <code>VYP</code>) a čte všech <strong>18 položek servisního menu</strong> (<code>nacist_servisni_parametry</code>; zápis 15 provozních položek přes <code>allow_service_write</code>, 3 bezpečnostní/jazykové položky 🔒 jen pro čtení).
    </td>
    <td width="50%" valign="top">
      <strong>Dálkové a ruční ovládání + virtuální panel</strong><br />
      Emuluje virtuální panel (adresa <code>1–3</code>, automatická nízká latence FTDI <code>1 ms</code>), nabízí opt-in <strong>ruční ovládání</strong> (<code>allow_manual_control</code>: podavač, ventilátor + otáčky %, čerpadlo ÚT) a fotorealistické <strong>Ingress Web UI</strong> i nativní <strong>Lovelace kartu</strong>.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Climate, synchronizace času a 10 jazyků</strong><br />
      Entita <code>climate</code> s chytrou prací s korekcemi v režimech <code>D/N</code>, <code>EKO</code> a <code>KAL</code>, přímým výběrem <code>preset_mode</code>, přesnou synchronizací času na <code>:00</code> (stav <em>Čekání na :00</em>), volitelným <code>water_heater</code> / <code>tuv_sensor_name</code> a překlady v 10 jazycích.
    </td>
    <td width="50%" valign="top">
      <strong>Lehký provoz, zabezpečení a Blueprinty</strong><br />
      Samostatný Alpine kontejner pro <code>amd64</code>, <code>aarch64</code>, <code>armv7</code> i <code>i386</code>, podpora <strong>TLS</strong> na portu <code>8883</code>, připravené Blueprinty automatizací a automatické mazání zastaralých entit.
    </td>
  </tr>
</table>

---

## Rychlá instalace

[![Přidat repozitář do Home Assistantu](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FFejbyK%2Fha-kovarson-panda)

> [!TIP]
> Před instalací mějte v Home Assistantu funkční **MQTT broker** (např. oficiální doplněk **Mosquitto broker**) spolu s
přidanou integrací **MQTT** a připojený **USB–RS485 převodník** na sběrnici kotle.

1. Klikněte na tlačítko **Přidat repozitář do Home Assistantu** nahoře *(nebo v HA: **Nastavení → Doplňky → Obchod s
   doplňky → ⋮ → Repozitáře** → `https://github.com/FejbyK/ha-kovarson-panda`)*.
2. V obchodě s doplňky najděte a nainstalujte **Kovarson Panda**.
3. V záložce **Konfigurace** nastavte cestu k sériovému portu (`serial_port`) a přihlašovací údaje k MQTT brokeru.
4. Spusťte doplněk – po připojení k MQTT se zařízení **Kovarson Panda** automaticky objeví v **Nastavení → Zařízení a
   služby → MQTT**.

<details>
<summary>Ruční spuštění (Docker) a tipy k zapojení</summary>

- **Stabilní název sériového portu**: místo `/dev/ttyUSB0` je vhodné zadat pevnou cestu z `/dev/serial/by-id/...` *(
  najdete v HA: **Nastavení → Systém → Hardware → Veškerý hardware**)*.
- **Sběrnice RS485**: kotel komunikuje rychlostí `57600 baud`; doplněk naslouchá 19bajtovým rámcům displeje a odesílá
  příkazy ve slotu 3. virtuálního displeje (po paketu `aa 02`).
- **Šifrované MQTT (TLS)**: při nastavení `mqtt_tls: true` nebo `mqtt_port: 8883` doplněk aktivuje TLS šifrování s
  ověřením certifikátu (pro vlastní CA lze nastavit `mqtt_ca_cert`, např. `/ssl/ca.crt`).
- **Ruční spuštění v Dockeru bez HA Supervisoru**:
  ```bash
  docker build -t kovarson-panda ./kovarson_panda
  docker run -d --name kovarson-panda \
    --device=/dev/ttyUSB0:/dev/ttyUSB0 \
    -v /cesta/k/options.json:/data/options.json:ro \
    --restart unless-stopped \
    kovarson-panda
  ```

</details>

---

## Hardware a zapojení (USB–RS485)

### Doporučený převodník

> [!TIP]
> Pro trvalé připojení k řídicí jednotce kotle volte ideálně převodník s **galvanickou izolací** (chrání kotel i server
s Home Assistantem před zemními smyčkami a přepětím), čipem **FTDI (`FT232RNL` / `FT232RL`)** nebo **CP2102** a
**automatickým přepínáním směru TX/RX**. Kvalitní čip navíc mívá unikátní sériové číslo, takže si port v HA udrží
stabilní cestu `/dev/serial/by-id/...`.

| Převodník                                                   | Čip                   | Izolace a ochrana             | Poznámka                                                                                                        |
|-------------------------------------------------------------|-----------------------|-------------------------------|-----------------------------------------------------------------------------------------------------------------|
| **Waveshare USB TO RS485 (C)** *(doporučeno)*               | `FT232RNL`            | **Galvanická** + TVS / ESD    | Ideální volba ke kotli – šroubovací svorkovnice (`A+`, `B-`, `GND`), stavové LED a bezproblémová podpora v HAOS |
| **DSD TECH SH-U11F**                                        | `FT232RL`             | **Galvanická**                | Izolovaná alternativa s odolným USB-B konektorem, svorkovnicí a podporou RS485/RS422                            |
| **Waveshare Industrial USB TO RS485** / **DSD TECH SH-U10** | `FT232RNL` / `CP2102` | Ne *(Waveshare má TVS / ESD)* | Levnější ověřená varianta s nativní podporou v Linuxu; vhodná, pokud nevyžadujete galvanickou izolaci           |

*(Nejlevnějším neizolovaným převodníkům s čipem `CH340` je lepší se vyhnout – často postrádají přepěťovou ochranu i
unikátní sériové číslo, takže se jejich adresa `/dev/ttyUSB*` může po restartu měnit.)*

### Schéma zapojení ke kotli

Dálkové panely jednotky PANDA se řetězí za sebe (viz kap. 3 manuálu, Obr. č. 5) – převodník lze proto zapojit **dvěma
způsoby**:

1. **Se stávajícím dálkovým panelem *(řetězově)*** – z kotle vede 4žílový kabel do dálkového panelu (např. panel č. 1 v
   domě) a **z tohoto panelu se vyvedou 2 datové vodiče (`INFO+`, `INFO−`) do USB–RS485 převodníku**. Není nutné tahat
   další kabel až ke kotli.
2. **Bez dalšího dálkového panelu *(napřímo)*** – USB–RS485 převodník se připojí přímo na **zadní panel řídicí jednotky
   PANDA** do bílého 4pinového konektoru **č. 15** (*Konektor připojení dálkových ovladačů*, vpravo dole pod žlutým
   cinch konektorem pokojového termostatu).

V obou případech se do USB–RS485 převodníku zapojují **pouze 2 datové vodiče `INFO+` a `INFO−`** – převodník je napájen
z USB portu Home Assistantu.

> [!CAUTION]
> Před jakýmkoliv zapojováním nebo odpojováním konektorů **vždy vypojte přívodní kabel řídicí jednotky ze sítě 230 V**.
Napájecí piny (`12V+` a `12V−`) slouží výhradně pro napájení fyzických dálkových panelů – **nikdy nepřipojujte `12V+` na
datové svorky RS485**, jinak hrozí poškození řídicí jednotky, panelu i převodníku.

```mermaid
flowchart TB
    subgraph A["Varianta se stávajícím dálkovým panelem (řetězové zapojení)"]
        direction LR
        PANDA_A["Kovarson Panda\n(Panel č. 0 – konektor č. 15)"]
        PANEL_A["Dálkový panel\n(např. Panel č. 1)"]
        RS485_A["USB–RS485 převodník\n(Virtuální panel č. 2)"]
        HA_A["Home Assistant\n(MQTT Add-on)"]
        PANDA_A -- " 4 žíly: 12V+, 12V−,\nINFO+, INFO− " --> PANEL_A
        PANEL_A -- " 2 střední piny:\nINFO+ → A+, INFO− → B− " --> RS485_A
        RS485_A -- " USB (57600 baud) " --> HA_A
    end

    subgraph B["Varianta bez dálkového panelu (přímé zapojení)"]
        direction LR
        PANDA_B["Kovarson Panda\n(Panel č. 0 – konektor č. 15)"]
        RS485_B["USB–RS485 převodník\n(Virtuální panel č. 2)"]
        HA_B["Home Assistant\n(MQTT Add-on)"]
        PANDA_B -- " 2 spodní piny:\nINFO+ → A+, INFO− → B− " --> RS485_B
        RS485_B -- " USB (57600 baud) " --> HA_B
    end
```

<details>
<summary>Rozložení pinů na kotli (konektor č. 15) i na dálkovém panelu a adresy panelů</summary>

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
               A+      B−   (svorky USB–RS485 převodníku; přesné pořadí viz štítek na zadní straně panelu)
```

| Signál     | Konektor č. 15 (kotel) | Konektor dálkového panelu          | Barva žíly | Svorka na USB–RS485                     |
|------------|------------------------|------------------------------------|------------|-----------------------------------------|
| **12V +**  | Horní levý pin         | Krajní kolík *(viz štítek panelu)* | Červená    | **Nezapojovat** *(jen napájení panelu)* |
| **12V −**  | Horní pravý pin        | Krajní kolík *(viz štítek panelu)* | Modrá      | **Nezapojovat** *(jen napájení panelu)* |
| **INFO +** | Dolní levý pin         | Střední kolík                      | Černá      | **`A+` (`D+`)**                         |
| **INFO −** | Dolní pravý pin        | Střední kolík                      | Bílá       | **`B−` (`D−`)**                         |

*(Použijte 2žílový vodič min. 0,5 mm²; pokud ze sběrnice nechodí čitelná data, zkuste prohodit vodiče `A+` a `B−`.)*

- **Adresy panelů**: jednotka PANDA podporuje celkem 4 panely s adresami `0` (hlavní panel na kotli), `1`, `2` a `3`.
  Tento doplněk emuluje **panel s adresou `2`** (3. virtuální displej), proto při řetězovém zapojení nesmí být připojen
  fyzický dálkový panel s adresou `2` *(např. kombinace hlavní panel `0` → dálkový panel `1` → USB–RS485 jako virtuální
  panel `2` funguje bez konfliktu)*.

</details>

---

## Konfigurace

Parametry se nastavují v rozhraní Home Assistantu v záložce **Konfigurace** doplňku (`kovarson_panda/config.yaml`):

| Volba                  | Výchozí hodnota    | Popis                                                                                                                                                                            |
|------------------------|--------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `serial_port`          | `"/dev/ttyUSB0"`   | Sériový port USB–RS485 převodníku *(výběr TTY zařízení, doporučeno `/dev/serial/by-id/...`)*                                                                                     |
| `serial_url`           | `""`               | Volitelná URL síťového RS485 převodníku (`socket://host:port` nebo `rfc2217://host:port`); při vyplnění má přednost před `serial_port`                                           |
| `baud_rate`            | `57600`            | Přenosová rychlost sběrnice RS485 (`1200–115200`)                                                                                                                                |
| `mqtt_host`            | `"core-mosquitto"` | Adresa MQTT brokeru *(pro HA Mosquitto doplněk ponechte výchozí; přihlašovací údaje lze načíst automaticky přes Supervisor)*                                                     |
| `mqtt_port`            | `1883`             | Port MQTT brokeru *(port `8883` automaticky aktivuje TLS)*                                                                                                                       |
| `mqtt_user`            | `""`               | Uživatelské jméno MQTT brokeru *(volitelné; při výchozím `core-mosquitto` se načte ze služby Supervisoru)*                                                                       |
| `mqtt_pass`            | `""`               | Heslo MQTT brokeru *(volitelné)*                                                                                                                                                 |
| `mqtt_tls`             | `false`            | Zapne TLS šifrování pro spojení s MQTT brokerem *(na portu `8883` aktivní automaticky)*                                                                                          |
| `mqtt_tls_insecure`    | `false`            | Přeskočí ověření TLS certifikátu a hostname *(nedoporučeno – pouze pro testování se self-signed certifikátem bez vlastní CA)*                                                    |
| `mqtt_ca_cert`         | `""`               | Absolutní cesta k vlastnímu CA certifikátu *(např. `/ssl/ca.crt`; prázdné = systémové certifikáty)*                                                                              |
| `base_topic`           | `"kovarson_panda"` | Kořenový MQTT topic pro publikování stavů i příjem příkazů *(pouze znaky `A-Z`, `a-z`, `0-9`, `_`, `-`, `/`)*                                                                    |
| `auto_refresh_minutes` | `5`                | Interval automatického načítání doplňkových teplot v minutách *(`0` = vypnuto; první běh 15 s po startu)*                                                                        |
| `auto_read_params_on_start` | `true`        | Jednorázově projde menu kotle cca 35 s po startu a načte všechny parametry *(na hlavní obrazovce a bez alarmu)*                                                                  |
| `auto_time_sync_threshold_minutes` | `2`   | Práh odchylky času kotle v minutách pro automatickou synchronizaci s přesným uložením na `:00` a stavem *Čekání na :00* *(`0` = vypnuto, jen ruční tlačítko; max. 1× za 6 h)* |
| `panel_address`        | `2`                | Adresa emulovaného virtuálního panelu na sběrnici RS485 *(`1`–`3`; nesmí kolidovat s fyzickým panelem)*                                                                          |
| `strict_crc`           | `true`             | Přísná kontrola CRC-8 příchozích rámců *(vypněte na `false` jen pokud jiná revize firmware používá odlišné CRC)*                                                                    |
| `allow_raw_buttons`    | `false`            | Zpřístupní všech 6 přímých tlačítek fyzického panelu (`enter`, šipky, `zap_vyp`, …); výchozí `false` ponechává bezpečné čtení a entitu `climate`                                 |
| `allow_parameter_write` | `false`           | Zpřístupní zápis `Tzad` v entitě `climate` (`35–90 °C`, chytrá práce s korekcemi v `D/N`, `EKO`, `KAL`), `11` `number` entit a `2` `select` entity (`VYP / °C`) s ověřením na LCD *(blokováno při alarmu)* |
| `allow_service_write`  | `false`            | Zpřístupní zápis 15 položek servisního menu (`9` `number`, `5` `select` s `VYP / 20–80 °C`, `1` `switch` `priorita_tuv_nastaveni`); `teplota_podavace_alarm`, `maximalni_teplota` a `servis_jazyk` zůstávají vždy jen pro čtení |
| `allow_manual_control` | `false`            | Zpřístupní 5 entit pro **ruční ovládání** (`rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru`) s `availability` zámky a blokací při alarmu |
| `enable_water_heater`  | `false`            | Zapne volitelnou nativní entitu `water_heater` pro čidlo a čerpadlo TUV *(nechte `false`, pokud vstup TUV využíváte jinak, např. na radiátory)*                                  |
| `tuv_sensor_name`      | `""`               | Volitelný vlastní název entity `teplota_tuv` *(např. `Teplota radiátorů`; prázdné = výchozí název bez změny `unique_id`)*                                                        |
| `enable_web_ui`        | `true`             | Zapne vestavěné webové rozhraní v postranním panelu HA (**Ingress**) – fotorealistický živý čelní panel kotle včetně odkazu `CARD` ke stažení Lovelace karty                     |
| `language`             | `"auto"`           | Jazyk názvů entit: `auto` *(zjistí jazyk z Home Assistantu; podporováno 10 jazyků: `cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`, ostatní → `en`)* nebo ruční volba |
| `debug`                | `false`            | Podrobné ladicí logování průchodu stránek menu do logu doplňku                                                                                                                   |

> [!IMPORTANT]
> **Jak funguje čtení stránek po sběrnici RS485:** Řídicí jednotka po sběrnici vždy posílá **pouze text a hodnoty z té
jedné stránky, která je aktuálně zobrazena na displeji** *(nepřetržitě chodí jen aktuální teplota kotle a stavové
diody)*. Pokud chce doplněk vyčíst doplňkové teploty (`TUV`, `podavač`, `cirkulace`, `podlahovka`) nebo parametry z
menu, musí na příslušnou stránku **skutečně překliknout** a poté se vrátit na hlavní obrazovku – toto krátké přepnutí se
proto **projeví na všech připojených displejích** (na kotli i na dálkových panelech).
>
> Aby doplněk nerušil při ručním ovládání, automatické načítání teplot (`auto_refresh_minutes`) se spouští jen tehdy,
> když je displej na hlavní obrazovce; pokud někdo zrovna prochází menu na fyzickém panelu, makro se samo odloží o 60
> sekund.

---

## Přehled entit

<details>
<summary>Zobrazit kompletní seznam vytvářených entit (MQTT Auto-Discovery)</summary>

### Termostat (`climate`)

| Entita / Topic                       | Režimy a akce                                   | Popis                                                                                                                                                                    |
|--------------------------------------|-------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Kotel** (`kovarson_panda_climate`) | `off` / `heat`, akce `heating` / `idle` / `off` | Aktuální teplota kotle, zapnutí/vypnutí, přímý výběr `preset_mode` (`Normální`, `Den / Noc`, `Ekonomický`, `Kalendář`, `Pokojový termostat`) a při `allow_parameter_write: true` také cílová teplota `Tzad` (`35–90 °C`) s chytrou prací s korekcemi v režimech `D/N`, `EKO` a `KAL` |

*(Při zapnutí `enable_water_heater: true` se navíc vytvoří volitelná entita **`water_heater`** pro čidlo a čerpadlo TUV využívající číselný stav `teplota_vypnuti_cerpadla_tuv_num`.)*

### Základní senzory a teploty

| Klíč (`<base_topic>/<klíč>`) | Jednotka | Popis                                                                                                   |
|------------------------------|----------|---------------------------------------------------------------------------------------------------------|
| `teplota_kotle`              | °C       | Aktuální teplota kotle *(aktualizuje se nepřetržitě na všech obrazovkách)*                              |
| `zadana_teplota`             | °C       | Zadaná teplota kotle                                                                                    |
| `stav_kotle`                 | —        | Textový stav kotle z hlavní obrazovky *(např. Regulace, Dozor, Vypnut)*                                 |
| `rezim`                      | —        | Přeložený název pracovního režimu *(Normální, Den / Noc, Ekonomický, Kalendář, Pokojový termostat)*     |
| `teplota_tuv`                | °C       | Teplota TUV *(volitelný vlastní název přes `tuv_sensor_name`; načítáno makrem / automaticky)*           |
| `teplota_podavace`           | °C       | Teplota podavače *(načítáno makrem / automaticky)*                                                      |
| `teplota_cirkulace`          | °C       | Teplota cirkulace *(načítáno makrem / automaticky)*                                                     |
| `teplota_podlahovky`         | °C       | Teplota podlahovky *(načítáno makrem / automaticky)*                                                    |
| `alarm_typ`                  | —        | Typ aktivního alarmu z displeje *(s JSON atributy `<base_topic>/alarm_attributes`)*                     |
| `lcd_displej`                | —        | Živý náhled 4 řádků LCD displeje *(JSON atributy `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`)* |

### Binární senzory (stavy a indikátory)

| Klíč (`<base_topic>/<klíč>`) | Třída     | Popis                                                                                     |
|------------------------------|-----------|-------------------------------------------------------------------------------------------|
| `kotel_zapnuty`              | `power`   | Indikátor zapnutého / vypnutého kotle                                                     |
| `cerpadlo`                   | `running` | Běh oběhového čerpadla *(bit `0x04` stavového bajtu)*                                     |
| `ventilator`                 | `running` | Běh ventilátoru *(bit `0x02` stavového bajtu)*                                            |
| `podavac`                    | `running` | Běh podavače paliva *(bit `0x01` stavového bajtu)*                                        |
| `cerpadlo_tuv`               | `running` | Čerpadlo TUV *(bit `0x08`, pozorován při půlnočním protočení `0:00`)*                     |
| `cerpadlo_podlahovky`        | `running` | Čerpadlo podlahového topení *(bit `0x10`, pozorován při půlnočním protočení `0:00`)*      |
| `cerpadlo_cirkulace`         | `running` | Cirkulační čerpadlo *(bit `0x20`, pozorován při půlnočním protočení `0:00`)*              |
| `pokojovy_termostat`         | —         | Pokojový termostat *(bit `0x40` stavového bajtu, dosažena teplota v místnosti)*           |
| `alarm`                      | `problem` | Aktivní alarm kotle *(LCD text nebo HW dioda `0x80`)*                                     |
| `alarm_dioda`                | `problem` | Diagnostická indikace HW kontrolky `ALARM` *(bit `0x80` stavového bajtu)*                 |
| `porucha_cidla`              | `problem` | Diagnostická indikace poruchy teplotního čidla                                            |
| `priorita_tuv`               | —         | Indikace aktivní priority TUV (`PRIOR. Ttuv`) na hlavní obrazovce                         |
| `priorita_tuv_nastaveni`     | —         | Diagnostický stav priority TUV ze servisního menu *(při `allow_service_write: true` také `switch`)* |

### Parametry kotle z hlavního menu (13 položek)

*(Načítají se automaticky po startu při `auto_read_params_on_start: true`, tlačítkem **Načíst parametry kotle** nebo pasivně při procházení menu. Při `allow_parameter_write: true` se vytvoří `11` `number` entit — u 3 časových/násobkových položek znamená `0 = VYP` — a `2` `select` entity s volbami `VYP / °C` pro čerpadla ÚT a TUV.)*

| Klíč (`<base_topic>/<klíč>`)   | Jednotka | Popis                                                    |
|--------------------------------|----------|----------------------------------------------------------|
| `pozadovana_teplota_kotle_ut`  | °C       | Požadovaná teplota kotle ÚT                              |
| `teplota_vypnuti_regulatoru`   | °C       | Teplota vypnutí regulátoru                               |
| `teplota_zapnuti_cerpadla_ut`  | °C       | Teplota zapnutí čerpadla ÚT                              |
| `teplota_vypnuti_cerpadla_tuv` | —        | Teplota vypnutí čerpadla TUV *(hodnota v °C nebo `VYP`)* |
| `ekonomicka_korekce`           | °C       | Ekonomická korekce                                       |
| `nocni_korekce`                | °C       | Noční korekce                                            |
| `otacky_ventilatoru`           | %        | Otáčky ventilátoru                                       |
| `otacky_ventilatoru_dozor`     | %        | Otáčky ventilátoru v dozoru                              |
| `doba_prestavky_ventilatoru`   | min      | Doba přestávky ventilátoru                               |
| `doba_profouknuti_ventilatoru` | s        | Doba profouknutí ventilátoru                             |
| `doba_podavani`                | s        | Doba podávání                                            |
| `doba_mezi_podavanim`          | s        | Doba mezi podáváním *(přepočteno na sekundy)*            |
| `nasobek_podavani`             | —        | Násobek podávání                                         |

### Parametry servisního menu (18 položek)

*(Načítají se výhradně ručním tlačítkem **Načíst servisní parametry** nebo pasivně při procházení. Při `allow_service_write: true` se zpřístupní zápis 15 položek: `9` `number`, `5` `select` s `VYP / 20–80 °C` a `1` `switch`; bezpečnostní limity a jazyk 🔒 jsou vždy jen pro čtení.)*

| Klíč (`<base_topic>/<klíč>`)           | Typ zápisu (`allow_service_write`) | Popis                                     |
|----------------------------------------|:----------------------------------:|-------------------------------------------|
| `servis_jazyk`                         | 🔒 jen pro čtení                   | Jazyk kotle                               |
| `teplota_zapnuti_cerpadla_tuv`         | `select` (`VYP / 20–80 °C`)        | Teplota zapnutí čerpadla TUV              |
| `teplota_zapnuti_cerpadla_podlahovky`  | `select` (`VYP / 20–80 °C`)        | Teplota zapnutí čerpadla podlahovky       |
| `teplota_zapnuti_cerpadla_cirkulace`   | `select` (`VYP / 20–80 °C`)        | Teplota zapnutí cirkulačního čerpadla     |
| `teplota_vypnuti_cerpadla_podlahovky`  | `select` (`VYP / 20–80 °C`)        | Teplota vypnutí čerpadla podlahovky       |
| `teplota_vypnuti_cerpadla_cirkulace`   | `select` (`VYP / 20–80 °C`)        | Teplota vypnutí cirkulačního čerpadla     |
| `doba_uhasinani`                       | `number` (`0 = VYP`, `1–24 h`)     | Doba uhasínání                            |
| `doba_topeni`                          | `number` (`0 = VYP`, `1–24 h`)     | Doba topení                               |
| `doba_presypavani_paliva`              | `number` (`0 = VYP`, `1–60 min`)   | Doba přesypávání paliva                   |
| `teplota_podavace_alarm`               | 🔒 jen pro čtení                   | Teplota podavače – alarm *(bezpeč. limit)*|
| `priorita_tuv_nastaveni`               | `switch` (`ANO / NE`)              | Priorita TUV *(nastavení)*                |
| `cas_vypnuti_cerpadla`                 | `number` (`0 = VYP`, `1–60 min`)   | Čas vypnutí čerpadla *(režim `TERM`)*     |
| `cas_nedostatku_paliva`                | `number` (`0 = VYP`, `1–240 min`)  | Čas nedostatku paliva                     |
| `maximalni_vykon_ventilatoru`          | `number` (`1–100`)                 | Maximální výkon ventilátoru               |
| `minimalni_vykon_ventilatoru`          | `number` (`1–100`)                 | Minimální výkon ventilátoru               |
| `hystereze`                            | `number` (`1–15 °C`)               | Hystereze                                 |
| `maximalni_teplota`                    | 🔒 jen pro čtení                   | Maximální teplota *(bezpeč. limit)*       |
| `minimalni_teplota`                    | `number` (`20–65 °C`)              | Minimální teplota                         |

### Ruční ovládání (5 entit, `allow_manual_control: true`)

| Klíč (`<base_topic>/<klíč>`) | Typ / dostupnost                                      | Popis                                                                       |
|------------------------------|-------------------------------------------------------|-----------------------------------------------------------------------------|
| `rucni_ovladani`             | `switch` (`cmd/manual_mode`)                          | Vstoupí do zeleného režimu `Rucni ovladani` (`OK`) / bezpečně ho ukončí (`OK`) |
| `rucni_podavac`              | `switch` *(jen při `rucni_ovladani = ON`)*            | Ruční podavač (`zap_vyp`, bit `0x01`; bez `5 s` prodlevy vypínače)          |
| `rucni_ventilator`           | `switch` *(jen při `rucni_ovladani = ON`)*            | Ruční ventilátor (`zpet` / `BACK`, bit `0x02`)                              |
| `rucni_cerpadlo`             | `switch` *(jen při `rucni_ovladani = ON`)*            | Ruční čerpadlo ÚT (`zmena_rezimu`, bit `0x04`)                              |
| `rucni_otacky_ventilatoru`   | `number` `10–100 %` *(jen při `rucni_ventilator = ON`)* | Ruční otáčky ventilátoru ověřené přímo z LCD displeje                       |

### Tlačítka, makra a diagnostika

| Klíč / Akce                               | Typ              | Popis                                                                                      |
|-------------------------------------------|------------------|--------------------------------------------------------------------------------------------|
| `nacist_teploty`                          | Tlačítko (makro) | **Načíst ostatní teploty** – krátce zobrazí přehled teplot a vrátí displej zpět domů       |
| `nacist_parametry`                        | Tlačítko (makro) | **Načíst parametry kotle** – projde hlavní menu šipkou dolů a aktualizuje všechny parametry |
| `nacist_servisni_parametry`               | Tlačítko (makro) | **Načíst servisní parametry** – ručně projde servisní menu *(s bezpečnou detekcí PINu)*    |
| `synchronizovat_cas`                      | Tlačítko (makro) | **Synchronizovat čas kotle** – nastaví hodiny, minuty a den přesně na hranici `:00`        |
| `sipka_nahoru` / `sipka_dolu`             | Tlačítko         | **Šipka nahoru** / **Šipka dolů**                                                          |
| `zpet` / `enter`                          | Tlačítko         | **Domů (Zpět)** / **ENTER (Potvrdit)**                                                     |
| `zmena_rezimu` / `zap_vyp`                | Tlačítko         | **Změna režimu (NOR/D/N/EKO)** / **Vypínač (Zap/Vyp)**                                     |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostika      | Kód pracovního režimu, aktuální čas kotle a den v týdnu                                    |
| `verze_fw` / `status_bajt`                | Diagnostika      | Verze firmware řídicí jednotky a hexadecimální stavový bajt (`0x..`)                       |
| `porucha_cidla_detail`                    | Diagnostika      | Detailní určení vadného teplotního čidla                                                   |
| `odchylka_casu_kotle`                     | Diagnostika      | Odchylka času kotle od času Home Assistantu (min)                                          |
| `stav_operace`                            | Diagnostika      | Aktuální stav operace *(vč. Čekání na :00, Ruční ovládání, Načítání servisních parametrů)* |
| `rs485_kvalita`                           | Diagnostika      | Kvalita příjmu RS485 podle CRC-8 (%, okno 200 rámců, `tx_packets_sent`, `tx_stale_skips`) |

</details>

<details>
<summary>Virtuální panel kotle v Home Assistantu (nativní Lovelace karta + Markdown alternativa)</summary>

### Doporučeno: vlastní fotorealistická Lovelace karta (`kovarson-panda-card.js`)

Karta vykresluje stejný živý čelní panel jako Ingress Web UI (4řádkový podsvícený LCD displej měnící barvu podle režimu /
editace / alarmu, červený 7segmentový teploměr `°C`, 6 modrých a 2 červené LED s ikonami panelu a 6 klikacích tlačítek).
Funguje i v mobilní aplikaci a vzdáleně přes Nabu Casa a entity si automaticky najde ve všech 10 jazycích.

1. Stáhněte `kovarson-panda-card.js` z webového rozhraní doplňku (najetím do pravého dolního rohu → **`CARD`**, endpoint
   `/api/card.js`, nebo přímo z repozitáře `kovarson_panda/kovarson-panda-card.js`) a uložte jej do
   `/config/www/kovarson-panda-card.js`.
2. V HA otevřete **Nastavení → Ovládací panely → Zdroje → Přidat zdroj**, zadejte URL `/local/kovarson-panda-card.js` a
   typ **JavaScript modul**.
3. Přidejte kartu na libovolný dashboard:

```yaml
type: custom:kovarson-panda-card
```

*(Pro ovládání přes 6 tlačítek zapněte `allow_raw_buttons: true`.)*

### Alternativa: vestavěná Markdown karta bez vlastního JS

Karta používá jen vestavěné Lovelace karty (bez HACS). Pro funkčnost 6 tlačítek panelu zapněte `allow_raw_buttons: true`.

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
      **Teplota kotle:** {{ temp }} °C
      **Stavové LED:**
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_podavac', 'on') else '⚪' }} Podavač
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_ventilator', 'on') else '⚪' }} Ventilátor
      {{ '🟢' if is_state('binary_sensor.kovarson_panda_cerpadlo', 'on') else '⚪' }} Čerpadlo
      {{ '🔴' if is_state('binary_sensor.kovarson_panda_pokojovy_termostat', 'on') else '⚪' }} Termostat
      {{ '🚨' if is_state('binary_sensor.kovarson_panda_alarm', 'on') else '⚪' }} Alarm
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.kovarson_panda_sipka_nahoru
        name: Nahoru
        icon: mdi:arrow-up-bold
      - type: button
        entity: button.kovarson_panda_enter
        name: ENTER
        icon: mdi:keyboard-return
      - type: button
        entity: button.kovarson_panda_zmena_rezimu
        name: Režim
        icon: mdi:tune
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.kovarson_panda_sipka_dolu
        name: Dolů
        icon: mdi:arrow-down-bold
      - type: button
        entity: button.kovarson_panda_zpet
        name: Zpět
        icon: mdi:home
      - type: button
        entity: button.kovarson_panda_zap_vyp
        name: Zap/Vyp
        icon: mdi:power
```

</details>

<details>
<summary>RS485 protokol, MQTT topicy a řešení problémů</summary>

- **RS485 rámce a časování**: doplněk čte 19bajtové pakety (`0xAA … 0x00`, řádky `0..5`) s výchozí přísnou kontrolou
  CRC-8 (`strict_crc: true`, záloha `strict_crc: false`), detekuje zelený editační/ruční režim přes `frame[3]`
  (`0xb0–0xb5`) i `L3[0] == 0x01` a na FTDI převodnících automaticky snižuje USB `latency_timer` na `1 ms` (přesný `1×`
  stisk + `2× btn_idle` uvolnění). Stránky menu vyhodnocuje až po dvou shodných snímcích za sebou.
- **MQTT topicy**:
    - Dostupnost (LWT): `<base_topic>/availability` *(`online` / `offline`, při výpadku RS485 > 60 s nebo ukončení
      doplňku přechází do `offline`)*
    - Stavy senzorů: `<base_topic>/<klíč>` *(s příznakem `retain: true`, potvrzeno 2 shodnými rámci po sobě a kontrolou
      fyzikálních mezí)*
    - Příkazy tlačítek a maker: `<base_topic>/cmd/<akce>` *(retainované příkazy jsou ignorovány; vyžadován přesný
      payload `PRESS`, případně `heat` / `off` pro `climate_mode`; přímá tlačítka vyžadují `allow_raw_buttons: true`)*
    - Auto-Discovery: `homeassistant/<doména>/kovarson_panda/<klíč>/config`

| Problém                            | Řešení                                                                                                                                    |
|------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| **Nelze otevřít sériový port**     | Ověřte připojení USB–RS485 převodníku a cestu v `serial_port` (*Nastavení → Systém → Hardware → Veškerý hardware*).                       |
| **Chyba připojení k MQTT**         | Zkontrolujte `mqtt_host`, `mqtt_port`, `mqtt_user` a `mqtt_pass`; pro vestavěný Mosquitto broker použijte `core-mosquitto` a port `1883`. |
| **Nepřicházejí žádná data**        | Zkontrolujte zapojení vodičů A/B na RS485 převodníku a ověřte rychlost `baud_rate: 57600`.                                                |
| **Doplňkové teploty jsou prázdné** | Počkejte 15 s po startu nebo stiskněte **Načíst ostatní teploty**; ujistěte se, že displej kotle je na hlavní obrazovce.                  |
| **Parametry kotle chybí**          | Parametry hlavního menu se při `auto_read_params_on_start: true` načítají cca 35 s po startu (nebo tlačítkem **Načíst parametry kotle**); servisní menu se čte ručním tlačítkem **Načíst servisní parametry**. |

</details>

---

## Pokrytí funkcí kotle

Přehled toho, co doplněk aktuálně umí oproti kompletnímu manuálu řídicí jednotky PANDA a co je v plánu doplnit, je
detailně rozepsán v samostatném souboru **[FEATURES.md](FEATURES.md)**.

| Oblast dle manuálu                           | Stav | Shrnutí                                                                                                                                                            |
|----------------------------------------------|:----:|--------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Teploty a základní stavy**                 |  ✅  | Všech 5 teplotních čidel, `Tzad`, stav kotle, režim, čas, den v týdnu a verze FW                                                                                   |
| **Parametry hlavního menu (13 položek)**     |  ✅  | Čtení (vč. auto-načtení po startu) i volitelný LCD-ověřený zápis (`11 number + 2 select` s `VYP`, chytrá korekce `Tzad` v `D/N`, `EKO`, `KAL`)                     |
| **Servisní menu (18 položek) a alarmy**      |  ✅  | Všechny alarmy a poruchy čidel + 18/18 čtení servisního menu (`nacist_servisni_parametry`), volitelný zápis 15/18, 3 bezpečnostní/jazykové položky 🔒 jen pro čtení |
| **Ovládání, ruční režim a pracovní režimy**  |  🟡  | Všech 6 tlačítek, `climate`, priorita TUV (čtení i zápis), synchronizace času na `:00` i plné **ruční ovládání** (kap. 5.3); nepokrytý zbývá jen týdenní kalendář `KAL` |
| **Stavové diody panelu (8 indikátorů)**      |  ✅  | `0x01`, `0x02`, `0x04`, `0x40` ověřeny na kotli; `0x08`, `0x10`, `0x20` pozorovány při půlnočním protočení `0:00`; `0x80` čeká na živý alarm                       |
| **Web UI (Ingress), Lovelace karta a RS485** |  ✅  | Fotorealistický panel, nativní karta `kovarson-panda-card.js`, `serial_url`, výchozí `strict_crc: true`, `1 ms` USB latence a Blueprinty automatizací              |

---

## Informace o projektu

- Neoficiální doplněk pro Home Assistant určený pro automatické kotle **Kovarson Panda** připojené přes sběrnici
  **RS485**.
- **Správce**: Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repozitář**: [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
