# Home Assistant Add-on: Kovarson Panda

RS485 → MQTT most pro kotel **Kovarson Panda** s automatickým objevováním entit (MQTT Auto-Discovery) a entitou
`climate`.

---

## Nastavení

1. Připojte **USB–RS485 převodník** (ideálně galvanicky izolovaný) k datovým svorkám `INFO+` / `INFO−` kotle nebo
   dálkového panelu (57600 baud). Alternativně lze použít síťový převodník RS485–ETH/Wi-Fi přes `serial_url`
   (`socket://host:port` nebo `rfc2217://host:port`).
2. V záložce **Konfigurace** vyberte sériový port (`serial_port`, ideálně `/dev/serial/by-id/...`) nebo vyplňte `serial_url`.
3. Pro vestavěný doplněk **Mosquitto broker** ponechte `mqtt_host: "core-mosquitto"` a prázdné `mqtt_user` /
   `mqtt_pass` – doplněk automaticky načte přihlašovací údaje ze služby Home Assistant Supervisor (`mqtt:want`). Pro
   externí broker zadejte adresu, port, přihlašovací údaje a doporučujeme zapnout TLS (`mqtt_tls: true`).
4. Spusťte doplněk – po zachycení platných rámců ze sběrnice RS485 přejde stav `<base_topic>/availability` na `online` a
   entity v Home Assistantu budou dostupné. V postranním panelu HA se navíc otevře živý virtuální panel kotle (**Ingress Web UI**, `enable_web_ui: true`).

---

## Bezpečnostní doporučení

Protože doplněk komunikuje přímo s řídicí jednotkou fyzického kotle na tuhá paliva, dodržujte prosím následující zásady:

- **Přímá tlačítka panelu (`allow_raw_buttons`)**: Ve výchozím nastavení (`false`) jsou skryta a zakázána všechna 6
  přímých tlačítek panelu (`sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp`), aby žádný klient
  na MQTT brokeru nemohl nechtěně proklikat menu či servisní nastavení kotle. Běžné čtení teplot, parametrů a bezpečné
  zapínání/vypínání kotle přes entitu `climate` funguje i při `allow_raw_buttons: false`. Volbu zapínejte pouze tehdy,
  pokud vzdálenou emulaci klávesnice skutečně potřebujete.
- **Zápis parametrů kotle z HA (`allow_parameter_write`)**: Ve výchozím nastavení (`false`) je zakázán. Po zapnutí
  zpřístupní nastavení cílové teploty `Tzad` v entitě `climate` (`35–90 °C`), **`11` konfiguračních `number` entit**
  (vč. zápisu `0 = VYP` u 3 časových/násobkových položek) a **`2` konfigurační `select` entity** s volbou `VYP / °C`
  (`teplota_zapnuti_cerpadla_ut`, `teplota_vypnuti_cerpadla_tuv`). Každý krok zápisu je ověřován přímo z LCD displeje
  (včetně bezpečnostní pojistky proti opuštění stránky parametru, návratu UI při odmítnutí a úplného zablokování zápisu
  při aktivním alarmu kotle).
- **Servisní menu (`nacist_servisni_parametry` a `allow_service_write`)**: Všech 18 položek podmenu *Servisní nastavení*
  je vystaveno jako diagnostické entity (`17` senzorů + `1` binární senzor `priorita_tuv_nastaveni`) a načítá se
  výhradně ručním tlačítkem **Načíst servisní parametry** (`nacist_servisni_parametry`, neběží samo po startu ani v
  intervalu; pokud jiný firmware vyžaduje PIN, makro to bezpečně pozná a vrátí se domů). Volitelný zápis přes
  samostatnou volbu **`allow_service_write`** (výchozí `false`) zpřístupní **`9` `number` entit** (5 z nich s `0 = VYP`),
  **`5` `select` entit** s volbou `VYP / 20–80 °C` a **`1` `switch` entitu** (`priorita_tuv_nastaveni`) s LCD ověřením
  každého kroku a blokací při alarmu. Bezpečnostní limity (**`Teplota podavače – alarm`**, **`Maximální teplota`**) a
  **`Jazyk`** zůstávají vždy **pouze pro čtení**.
  - *Čerpadla a okruhy:* `teplota_zapnuti_cerpadla_tuv`, `teplota_zapnuti_cerpadla_podlahovky`,
    `teplota_zapnuti_cerpadla_cirkulace`, `teplota_vypnuti_cerpadla_podlahovky`, `teplota_vypnuti_cerpadla_cirkulace`,
    `cas_vypnuti_cerpadla`, `priorita_tuv_nastaveni`.
  - *Spalování a regulace:* `hystereze`, `maximalni_vykon_ventilatoru`, `minimalni_vykon_ventilatoru`,
    `minimalni_teplota`, `doba_topeni`, `doba_uhasinani`, `doba_presypavani_paliva`, `cas_nedostatku_paliva`.
  - *Pouze pro čtení:* `teplota_podavace_alarm`, `maximalni_teplota`, `servis_jazyk`.
- **Ruční ovládání (`allow_manual_control`)**: Ve výchozím nastavení (`false`) je zakázáno a skryto. Po zapnutí
  zpřístupní `switch` **Ruční ovládání** (`rucni_ovladani`), 3 podmíněné přepínače (**Ruční podavač** `zap_vyp`,
  **Ruční ventilátor** `BACK`, **Ruční čerpadlo ÚT** `Režim`) a `number` **Ruční otáčky ventilátoru** (`10–100 %`,
  dostupné jen při běžícím ventilátoru v ručním režimu). Aktivace i zapínání výstupů je blokováno při alarmu kotle,
  během aktivního ručního režimu jsou pozastavena všechna automatická makra i běžné navigační příkazy a ukončení vždy
  probíhá bezpečně přes `OK` (nikdy neposílá `BACK` v aktivním zeleném režimu).
- **Entita bojleru TUV (`enable_water_heater`) a vlastní název čidla (`tuv_sensor_name`)**: Volba `enable_water_heater`
  je ve výchozím nastavení vypnutá (`false`), aby nepřidávala nežádoucí entitu uživatelům, kteří vstup TUV používají
  jinak (např. na měření teploty vody v radiátorech). V `tuv_sensor_name` lze navíc zadat vlastní zobrazovaný název
  entity `teplota_tuv` bez změny jejího `unique_id`.
- **Webové rozhraní (Home Assistant Ingress, `enable_web_ui`)**: Výchozí `true`. Vykresluje fotorealistický živý čelní
  panel jednotky Kovarson Panda (podsvícený 4řádkový LCD s barvami normální/edit/alarm, červený 7segmentový teploměr
  `°C`, 6 modrých + 2 červené stavové LED s ikonami a 6 klikacích tlačítek vč. ikon ručního ovládání), nabízí odkaz
  **`CARD`** (`/api/card.js`) ke stažení nativní Lovelace karty a stavový endpoint `/api/snapshot`. Server při běhu pod
  HA Supervisor přijímá spojení pouze z Ingress proxy (`172.30.32.2` / `localhost`).
- **Adresa virtuálního panelu (`panel_address`) a kontrola CRC-8 (`strict_crc`)**: Výchozí adresa `2` emuluje 3.
  panel na sběrnici RS485; pokud ji už obsazuje fyzický panel, změňte `panel_address` na `1` nebo `3`. Volba
  `strict_crc: true` (výchozí) zahazuje poškozené příchozí rámce RS485 podle ověřeného CRC-8 a při 50 po sobě jdoucích
  chybách vypíše varování do logu; `strict_crc: false` zůstává jako záloha pro případ jiné revize firmware s odlišným CRC.
- **Synchronizace času kotle (`auto_time_sync_threshold_minutes`)**: Senzor `odchylka_casu_kotle` porovnává čas kotle
  s lokálním časovým pásmem Home Assistantu. Při odchylce větší nebo rovné nastavenému prahu (výchozí `2` min,
  `0` = vypnuto) provede doplněk šetrnou automatickou synchronizaci s uložením přesně na hranici `:00` (potvrzení po
  65 s, stav **Čekání na :00** / `waiting_time_sync`, cooldown 6 hodin, deduplikace opakovaných kliknutí). Kdykoliv lze
  také použít tlačítko `synchronizovat_cas` (*Synchronizovat čas kotle*).
- **Izolace MQTT přístupu (ACL)**: Vytvořte pro doplněk vyhrazeného MQTT uživatele a v konfiguraci Mosquitto omezte
  ostatním IoT zařízením oprávnění zapisovat do příkazového topicu `<base_topic>/cmd/#`.
- **Šifrované MQTT (TLS)**: Při připojení k brokeru mimo lokální `core-mosquitto` vždy zapněte `mqtt_tls: true` (nebo
  port `8883`) s ověřením certifikátu (`mqtt_tls_insecure: false`). Pro vlastní CA vložte certifikát do `/ssl/` a
  zadejte cestu do `mqtt_ca_cert` (např. `/ssl/ca.crt`).
- **Oprávnění doplňku (`homeassistant_api: true`)**: Doplněk toto oprávnění využívá výhradně jednorázově při startu k
  automatickému zjištění jazyka Home Assistantu (`language: auto`) a případnému načtení vestavěné MQTT služby.
  Bezprostředně po startu doplněk odstraní `SUPERVISOR_TOKEN` z prostředí procesu a trvale sníží svá oprávnění na
  neprivilegovaného uživatele `appuser`.
- **Ochrana proti retainovaným příkazům a rušení**: Doplněk ignoruje retainované zprávy na `<base_topic>/cmd/+`,
  vyžaduje přesný payload (`PRESS`, resp. `heat`/`off`), aplikuje `5 s` ochrannou prodlevu vypínače (mimo aktivní ruční
  režim, aby šel podavač okamžitě zastavit) a publikuje hodnoty z RS485 až po shodném potvrzení ve dvou po sobě
  jdoucích rámcích a kontrole fyzikálních mezí.
- **Dostupnost (LWT)**: Pokud doplněk spadne, odpojí se převodník nebo po dobu 60 s nepřijde žádný platný rámec z kotle,
  přepne se `<base_topic>/availability` na `offline`, takže v Home Assistantu nezůstanou zastaralé teploty prezentovány
  jako aktuální.

---

## Virtuální panel kotle v Home Assistantu (karta)

### Doporučeno: vlastní fotorealistická Lovelace karta (`kovarson-panda-card.js`)

Karta vykresluje stejný živý čelní panel jako Ingress Web UI (4řádkový LCD displej s podsvícením podle režimu/alarmu,
7segmentový LED teploměr `°C`, 6 modrých a 2 červené kontrolky a 6 klikacích tlačítek), funguje i v mobilní aplikaci
a vzdáleně přes Nabu Casa a entity si automaticky najde ve všech 10 jazycích.

1. Stáhněte soubor `kovarson-panda-card.js` z webového rozhraní doplňku (najetím do pravého dolního rohu → **`CARD`**,
   nebo přímo z repozitáře `kovarson_panda/kovarson-panda-card.js`) a uložte jej do `/config/www/kovarson-panda-card.js`.
2. V Home Assistantu přejděte do **Nastavení → Ovládací panely → Zdroje → Přidat zdroj**, zadejte URL
   `/local/kovarson-panda-card.js` a typ **JavaScript modul**.
3. Na libovolném dashboardu přidejte kartu **Kovarson Panda** (nebo v YAML):

```yaml
type: custom:kovarson-panda-card
```

Pro ovládání přes 6 fyzických tlačítek zapněte v konfiguraci doplňku `allow_raw_buttons: true`. Volitelně lze zadat
`entity_prefix`, `disable_buttons: true` nebo konkrétní `lcd_entity`, `temperature_entity`, `status_entity`,
`alarm_entity`, `climate_entity` a `buttons`.

### Alternativa: vestavěná Markdown karta bez vlastního JS

Níže uvedená karta používá pouze vestavěné Lovelace karty (`vertical-stack`, `markdown`, `horizontal-stack`, `button`) – není potřeba žádný doplněk z HACS. Pro fungování 6 fyzických tlačítek zapněte v konfiguraci doplňku `allow_raw_buttons: true`. *(Názvy entit si případně upravte podle jazyka svého HA.)*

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
