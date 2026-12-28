<div align="center">

<img height="84" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Kovarson Panda pro Home Assistant

**RS485 → MQTT most pro kotel Kovarson Panda – živé teploty, stavy komponent, dálkové ovládání tlačítek, automatické
čtení parametrů z menu a entita Climate s MQTT Auto-Discovery.**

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
      Nepřetržitě čte ze sběrnice <strong>RS485</strong> (USB převodník i síťový TCP/RFC2217 bridge) aktuální i zadanou teplotu kotle, pracovní režim, stav kotle a indikaci běhu čerpadel, ventilátoru i podavače paliva.
    </td>
    <td width="50%" valign="top">
      <strong>Automatické načítání dalších teplot</strong><br />
      V nastavitelném intervalu samo krátce zobrazí přehled a načte teplotu <strong>TUV</strong>, <strong>podavače</strong>, <strong>cirkulace</strong> a <strong>podlahovky</strong> – s pojistkou proti rušení ruční práce v menu.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Čtení parametrů uživatelského menu</strong><br />
      Jedním tlačítkem projde nabídku kotle a vyčte otáčky ventilátoru, časy podávání, korekce, prahy čerpadel, den v týdnu i verzi firmware.
    </td>
    <td width="50%" valign="top">
      <strong>Dálkové ovládání jako 3. displej</strong><br />
      Emuluje 3. virtuální ovládací panel (adresa <code>02</code>) a umožňuje stisk všech 6 tlačítek (včetně vypínače a přepínání režimů) bez konfliktu se stávajícím panelem.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Entita Climate a MQTT Auto-Discovery</strong><br />
      Po připojení k brokeru automaticky zaregistruje celé zařízení <strong>Kovarson Panda</strong> včetně termostatu (<code>climate</code>) pro zapínání/vypínání kotle a přehled stavu topení.
    </td>
    <td width="50%" valign="top">
      <strong>Lehký provoz a podpora architektur</strong><br />
      Běží jako samostatný Alpine kontejner pro <code>amd64</code>, <code>aarch64</code>, <code>armv7</code> i <code>i386</code>, podporuje <strong>TLS</strong> na portu <code>8883</code> a čistí zastaralé entity.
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
| `auto_time_sync_threshold_minutes` | `2`   | Práh odchylky času kotle v minutách pro automatickou synchronizaci *(`0` = vypnuto, jen ruční tlačítko; max. 1× za 6 h)*                                                         |
| `panel_address`        | `2`                | Adresa emulovaného virtuálního panelu na sběrnici RS485 *(`1`–`3`; nesmí kolidovat s fyzickým panelem)*                                                                          |
| `strict_crc`           | `true`             | Přísná kontrola CRC-8 příchozích rámců *(vypněte na `false` jen pokud jiná revize firmware používá odlišné CRC)*                                                                    |
| `allow_raw_buttons`    | `false`            | Zpřístupní všech 6 přímých tlačítek fyzického panelu (`enter`, šipky, `zap_vyp`, …); výchozí `false` ponechává bezpečné čtení a entitu `climate`                                 |
| `allow_parameter_write` | `false`           | Zpřístupní zápis `Tzad` v entitě `climate` (`35–90 °C`) a 13 konfiguračních `number` entit (vč. stavu `VYP`) s ověřením každého kroku na LCD *(blokováno při alarmu)*            |
| `enable_water_heater`  | `false`            | Zapne volitelnou nativní entitu `water_heater` pro čidlo a čerpadlo TUV *(nechte `false`, pokud vstup TUV využíváte jinak, např. na radiátory)*                                  |
| `tuv_sensor_name`      | `""`               | Volitelný vlastní název entity `teplota_tuv` *(např. `Teplota radiátorů`; prázdné = výchozí název bez změny `unique_id`)*                                                        |
| `enable_web_ui`        | `true`             | Zapne vestavěné webové rozhraní v postranním panelu HA (**Ingress**) – živý virtuální panel kotle a diagnostika RS485                                                            |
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
| **Kotel** (`kovarson_panda_climate`) | `off` / `heat`, akce `heating` / `idle` / `off` | Přehled aktuální teploty kotle, zapnutí/vypnutí kotle a přímý výběr pracovního režimu (`Normální`, `Den / Noc`, `Ekonomický`, `Kalendář`, `Pokojový termostat`) přes `preset_mode` |

### Základní senzory a teploty

| Klíč (`<base_topic>/<klíč>`) | Jednotka | Popis                                                                                               |
|------------------------------|----------|-----------------------------------------------------------------------------------------------------|
| `teplota_kotle`              | °C       | Aktuální teplota kotle *(aktualizuje se nepřetržitě na všech obrazovkách)*                          |
| `zadana_teplota`             | °C       | Zadaná teplota kotle                                                                                |
| `stav_kotle`                 | —        | Textový stav kotle z hlavní obrazovky *(např. Regulace, Dozor, Vypnut)*                             |
| `rezim`                      | —        | Přeložený název pracovního režimu *(Normální, Den / Noc, Ekonomický, Kalendář, Pokojový termostat)* |
| `teplota_tuv`                | °C       | Teplota TUV *(načítáno makrem **Načíst ostatní teploty** / automaticky)*                            |
| `teplota_podavace`           | °C       | Teplota podavače *(načítáno makrem / automaticky)*                                                  |
| `teplota_cirkulace`          | °C       | Teplota cirkulace *(načítáno makrem / automaticky)*                                                 |
| `teplota_podlahovky`         | °C       | Teplota podlahovky *(načítáno makrem / automaticky)*                                                |
| `alarm_typ`                  | —        | Typ aktivního alarmu z displeje *(s JSON atributy `<base_topic>/alarm_attributes`)*                 |
| `lcd_displej`                | —        | Živý náhled 4 řádků LCD displeje *(JSON atributy `line_1..line_4`, `screen`, `is_main_screen`)*     |

### Binární senzory (stavy a indikátory)

| Klíč (`<base_topic>/<klíč>`) | Třída     | Popis                                                                               |
|------------------------------|-----------|-------------------------------------------------------------------------------------|
| `kotel_zapnuty`              | `power`   | Indikátor zapnutého / vypnutého kotle                                               |
| `cerpadlo`                   | `running` | Běh oběhového čerpadla *(bit `0x04` stavového bajtu)*                               |
| `ventilator`                 | `running` | Běh ventilátoru *(bit `0x02` stavového bajtu)*                                      |
| `podavac`                    | `running` | Běh podavače paliva *(bit `0x01` stavového bajtu)*                                  |
| `cerpadlo_tuv`               | `running` | Čerpadlo TUV *(bit `0x08` stavového bajtu, dle manuálu kap. 1.4.2)*                 |
| `cerpadlo_podlahovky`        | `running` | Čerpadlo podlahového topení *(bit `0x10` stavového bajtu, dle manuálu kap. 1.4.2)*  |
| `cerpadlo_cirkulace`         | `running` | Cirkulační čerpadlo *(bit `0x20` stavového bajtu, dle manuálu kap. 1.4.2)*          |
| `pokojovy_termostat`         | —         | Pokojový termostat *(bit `0x40` stavového bajtu, dosažena teplota v místnosti)*     |
| `alarm`                      | `problem` | Aktivní alarm kotle *(LCD text nebo HW dioda `0x80`)*                               |
| `alarm_dioda`                | `problem` | Diagnostická indikace HW kontrolky `ALARM` *(bit `0x80` stavového bajtu)*           |
| `porucha_cidla`              | `problem` | Diagnostická indikace poruchy teplotního čidla                                      |
| `priorita_tuv`               | —         | Indikace aktivní priority TUV (`PRIOR. Ttuv`) na hlavní obrazovce                   |

### Parametry kotle z uživatelského menu

*(Načítají se automaticky po startu při `auto_read_params_on_start: true`, tlačítkem **Načíst parametry kotle** nebo pasivně při procházení menu. Při `allow_parameter_write: true` se pro všech 13 položek vytvoří také konfigurační `number` entity `cmd/set_<klíč>`.)*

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

### Tlačítka, makra a diagnostika

| Klíč / Akce                               | Typ              | Popis                                                                                |
|-------------------------------------------|------------------|--------------------------------------------------------------------------------------|
| `nacist_teploty`                          | Tlačítko (makro) | **Načíst ostatní teploty** – krátce zobrazí přehled teplot a vrátí displej zpět domů |
| `nacist_parametry`                        | Tlačítko (makro) | **Načíst parametry kotle** – projde menu šipkou dolů a aktualizuje všechny parametry |
| `synchronizovat_cas`                      | Tlačítko (makro) | **Synchronizovat čas kotle** – nastaví hodiny, minuty a den podle času HA            |
| `sipka_nahoru` / `sipka_dolu`             | Tlačítko         | **Šipka nahoru** / **Šipka dolů**                                                    |
| `zpet` / `enter`                          | Tlačítko         | **Domů (Zpět)** / **ENTER (Potvrdit)**                                               |
| `zmena_rezimu` / `zap_vyp`                | Tlačítko         | **Změna režimu (NOR/D/N/EKO)** / **Vypínač (Zap/Vyp)**                               |
| `rezim_kod` / `cas_kotle` / `den_v_tydnu` | Diagnostika      | Kód pracovního režimu, aktuální čas kotle a den v týdnu                              |
| `verze_fw` / `status_bajt`                | Diagnostika      | Verze firmware řídicí jednotky a hexadecimální stavový bajt (`0x..`)                 |
| `porucha_cidla_detail`                    | Diagnostika      | Detailní určení vadného teplotního čidla                                             |
| `odchylka_casu_kotle`                     | Diagnostika      | Odchylka času kotle od času Home Assistantu (min)                                    |
| `stav_operace`                            | Diagnostika      | Aktuální stav operace a poslední výsledek (`<base_topic>/stav_operace_attributes`)   |
| `rs485_kvalita`                           | Diagnostika      | Kvalita příjmu RS485 podle CRC-8 (%, okno 200 rámců + čítače v atributech)           |

</details>

<details>
<summary>Ukázková Lovelace karta – virtuální panel kotle Kovarson Panda</summary>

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

- **RS485 rámce**: doplněk čte 19bajtové pakety (`0xAA … 0x00`, řádky `0..5`) a vyhodnocuje stránky menu až po dvou
  shodných snímcích za sebou (ochrana proti promíchání řádků při přepínání obrazovek).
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
| **Parametry kotle chybí**          | Parametry se nenačítají automaticky – spusťte tlačítko **Načíst parametry kotle** a pro kontrolu v logu případně zapněte `debug: true`.   |

</details>

---

## Pokrytí funkcí kotle

Přehled toho, co doplněk aktuálně umí oproti kompletnímu manuálu řídicí jednotky PANDA a co je v plánu doplnit, je
detailně rozepsán v samostatném souboru **[FEATURES.md](FEATURES.md)**.

| Oblast dle manuálu                       | Stav | Shrnutí                                                                                                                           |
|------------------------------------------|:----:|-----------------------------------------------------------------------------------------------------------------------------------|
| **Teploty a základní stavy**             |  ✅  | Všech 5 teplotních čidel, `Tzad`, stav kotle, režim, čas, den v týdnu a verze FW                                                  |
| **Parametry hlavního menu (13 položek)** |  ✅  | Čtení (vč. `VYP` a auto-načtení po startu) i volitelný LCD-ověřený **zápis z HA** (`allow_parameter_write: true`, vč. `Tzad` i `VYP`)            |
| **Web UI (Ingress) a síťové RS485**      |  ✅  | Živý virtuální panel kotle s RS485/CRC-8 diagnostikou v postranním panelu HA, podpora TCP/RFC2217 (`serial_url`) a Blueprinty automatizací        |
| **Ovládání a pracovní režimy**           |  🟡  | Všech 6 tlačítek, `climate` (`off`/`heat`, `preset_mode`, volitelné `Tzad`) a indikace priority TUV; chybí ruční režim a kalendář `KAL`         |
| **Stavové diody panelu (8 indikátorů)**  |  ✅  | Všech 8 bitů (`0x01`–`0x80`) dekódováno; bity `0x01`, `0x02`, `0x04`, `0x40` ověřeny na kotli, ostatní dle pořadí v manuálu kap. 1.4.2          |
| **Alarmy a servisní menu**               |  🟡  | Alarmy a poruchy čidel z LCD i diody `0x80`; servisní parametry (18 položek) zatím nejsou čteny ani upravovány                                   |

---

## Informace o projektu

- Neoficiální doplněk pro Home Assistant určený pro automatické kotle **Kovarson Panda** připojené přes sběrnici
  **RS485**.
- **Správce**: Fejby ([@FejbyK](https://github.com/FejbyK))
- **Repozitář**: [github.com/FejbyK/ha-kovarson-panda](https://github.com/FejbyK/ha-kovarson-panda)
