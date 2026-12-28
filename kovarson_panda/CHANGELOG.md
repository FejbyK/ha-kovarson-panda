## 1.14.0

- **Ruční ovládání kotle (`ManualControlController`, kap. 5.3):** Nová opt-in volba `allow_manual_control: false`
  přidává 5 entit pro roztápění a servis podle reálného chování firmware `v2.22c`:
    - `switch` **Ruční ovládání** (`rucni_ovladani`, `cmd/manual_mode`): vyhledá stránku `Ruční ovládání`, vstoupí do
      zeleného režimu přes `OK` a po dokončení jej ukončí opět přes `OK` (v aktivním režimu nikdy neposílá `BACK`,
      protože `BACK` přepíná ventilátor).
    - `switch` **Ruční podavač** (`rucni_podavac`, `zap_vyp` / bit `0x01`), **Ruční ventilátor** (`rucni_ventilator`,
      `BACK` / bit `0x02`) a **Ruční čerpadlo ÚT** (`rucni_cerpadlo`, `Režim` / bit `0x04`): stav čtený přímo z LED bitů
      kotle, mimo ruční režim jsou v HA nedostupné (`availability_mode: all`).
    - `number` **Ruční otáčky ventilátoru** (`rucni_otacky_ventilatoru`, `10–100 %`): dostupné jen při zapnutém
      ventilátoru v ručním režimu, s ověřením každého kroku na LCD.
- **Pojistky ručního režimu:** Blokace aktivace i spínání při alarmu kotle, zákaz běžných navigačních maker (`climate`,
  zápisy parametrů, synchronizace času, čtení teplot/menu) po dobu ručního režimu, automatické pozastavení pozadí
  auto-maker, živá synchronizace při ovládání na fyzickém panelu a vypnutí 5s prodlevy tlačítka `zap_vyp` při ručním
  podávání pro okamžité zastavení podavače.
- **Přísná kontrola CRC-8 (`strict_crc: true`) zapnuta ve výchozím nastavení** po ověření 100 % shody na více než 91 000
  reálných rámcích. Při 50 po sobě jdoucích chybách CRC vypíše doplněk do logu varování s odkazem na
  `strict_crc: false`.
- **Světlý a tmavý motiv Ingress Web UI (`web_ui.py`):** Pozadí kolem panelu, stín i čitelnost odkazů `CARD` / `JSON` se
  přizpůsobují aktivnímu motivu Home Assistantu.
- **Automatická instalace a registrace Lovelace karty (`card_installer.py`, `auto_install_card: true`):** Doplněk při
  startu zkopíruje `kovarson-panda-card.js` do `/config/www/kovarson_panda/` (`map: homeassistant_config:rw`) a přes HA
  Supervisor WebSocket API (`ws://supervisor/core/websocket`) sám zaregistruje nebo aktualizuje Lovelace zdroj s
  cache-busting parametrem `?v=<verze>-<hash>` (včetně plynulé migrace staršího ručního zdroje
  `/local/kovarson-panda-card.js`). Bez externích Python závislostí.
- **Vlastní AppArmor profil (`kovarson_panda/apparmor.txt`, hodnocení bezpečnosti HA 8/8):** Omezuje přístup kontejneru
  na úrovni jádra — v rámci `homeassistant_config:rw` povoluje pouze `/homeassistant/www/kovarson_panda/` (blokuje
  `secrets.yaml`, `configuration.yaml` i `.storage/`), omezuje `/data/options.json` a `/ssl/` jen na čtení, povoluje
  sériová zařízení (`rwk`) + `latency_timer` a blokuje `raw`/`packet` sockety, `ptrace` i `mount`.
- Přidána ochrana proti falešným alarmům pro obrazovky `Ruční ovládání` v `alarms.py` (`cs`/`sk`/`pl`/`en`/`de`) a
  aktualizována dokumentace.

## 1.13.3

- **Entity `select` s volbou `VYP` pro všech 7 teplot čerpadel:** Teplotní parametry podporující `VYP` (2 v hlavním
  menu: `teplota_zapnuti_cerpadla_ut`, `teplota_vypnuti_cerpadla_tuv`; 5 v servisním menu pro čerpadla TUV, podlahovky a
  cirkulace) jsou nově vystaveny jako `select` s volbami `[VYP, min °C, …, max °C]` ve všech 10 jazycích. Staré `number`
  discovery topicy se při startu samy mažou, `water_heater` dál používá `teplota_vypnuti_cerpadla_tuv_num` a
  `cmd/set_<param>` přijímá jak `"35 °C"` / `"35"`, tak `"0"` a lokalizované texty `VYP`.
- Aktualizovány `FEATURES.md`, `FEATURES.en.md` a `DOCS.md` na stav verze `1.13.3`.

## 1.13.2

- **Oprava výpočtu předstihu synchronizace času (`TimeSyncController`) pro vícehodinovou odchylku:** Výpočet `lead_s`
  nově odděluje kruhový počet kroků hodin a minut (dříve u odchylky `-61 min` zbytečně přeskakoval nejbližší `:00`), a
  zvýšen timeout čekání na `:00` (`COMMIT_WAIT_TIMEOUT_S`) z `12 s` na `20 s`.
- **Stav čekání na `:00` (`waiting_time_sync`):** Do všech 10 jazyků přidán stav operace **„Čekání na :00“** (*Waiting
  for :00*) s cílovým časem `HH:MM:00` v atributu `detail`.
- **Deduplikace kliknutí na synchronizaci času:** Opakované stisky `synchronizovat_cas` během aktivní/čekající
  synchronizace a do `15 s` po dokončení se ignorují.

## 1.13.1

- **Oprava dvojitého stisku tlačítek (`PRESS_COUNT = 1`):** Po zapnutí nízké latence FTDI (`1 ms`) ve v1.12.4 dorazilo
  100 % paketů a starší 2× stisk způsoboval přeskakování položek o 2 a nechtěný vstup do editace. Nyní se vždy odesílá
  přesně 1× stisk a 2× uvolnění (`btn_idle`).
- **Pojistka proti nechtěnému editačnímu režimu (`edit_mode`):** Sledování `stable_edit_mode` a změn hodnoty na stejné
  stránce ve všech čtecích stavech. Při neočekávaném vstupu do editace doplněk hned stiskne `zpet` a ukončí akci bez
  uložení.
- **Zpevněný `TimeSyncController`:** Ochrana proti přeskakování cíle (`MAX_REVERSALS = 1`) a zrušení přes `zpet` místo
  `ENTER` při limitu kroků nebo timeoutu.
- **Oprava plánování automatické synchronizace času:** `drift_exceeded_since` se resetuje při aktivitě uživatele i mimo
  hlavní obrazovku a ruční příkaz odloží čekající auto-sync.
- Zvýšen limit opakování při nehybné stránce z `2` na `3` kvůli odolnosti na pomalejších převodnících.

## 1.13.0

- **Čtení servisního menu (`ServiceMenuReadController`):** Přidáno ruční tlačítko **Načíst servisní parametry**
  (`nacist_servisni_parametry`, neběží samo po startu), pasivní parsování při ručním procházení a 18 diagnostických
  entit ve všech 10 jazycích, včetně bezpečného přerušení u firmwarů vyžadujících PIN.
- **Volitelný zápis servisních parametrů (`allow_service_write: false`):** Zpřístupní zápis 15 provozních položek
  (původně `14` `number` + `1` `switch` `priorita_tuv_nastaveni`) s LCD ověřením každého kroku a blokací při alarmu.
  Bezpečnostní limity (`teplota_podavace_alarm`, `maximalni_teplota`) a jazyk (`servis_jazyk`) zůstávají vždy jen pro
  čtení.
- Přidáno `service_param_specs` do API Web UI (`web_ui.py`), rozšířena dokumentace a doplněny jednotkové testy.

## 1.12.4

- Upraveny barvy stavových LED na virtuálním panelu (`web_ui.py`) podle skutečného hardwaru: podavač, ventilátor a 4
  čerpadla svítí modře, červeně svítí pokojový termostat a alarm.
- Překresleny ikony čelního panelu podle fotografie skutečné jednotky včetně malých ikon ručního ovládání u tlačítek a
  popisku `Řídící jednotka / Control Unit`.
- Zvýšena spolehlivost RS485 na FTDI převodnících: automatické přepnutí `latency_timer` z `16 ms` na `1 ms`, 2× odeslání
  `btn_idle` při uvolnění tlačítka, jeden automatický opakovaný průchod menu a jemné zpomalení kroků v
  `ParameterWriteController`.
- Přidána vlastní Lovelace karta `kovarson-panda-card.js` (automatické vyhledání entit v 10 jazycích, funguje i v
  mobilní aplikaci a přes Nabu Casa), endpoint `GET /api/card.js` s odkazem **`CARD`** ve Web UI a atribut `edit_mode` v
  `lcd_displej_attributes`.

## 1.12.3

- Opraveno nechtěné proklikávání menu po návratu domů: mazání starého `stable_snapshot` po uvolnění navigačních
  tlačítek, 60s odklad automatických maker po ruční aktivitě a volba kratšího směru hledání v menu
  (`MENU_SEARCH_UP_PARAMS`).
- Synchronizace času (`TimeSyncController`) nyní vyčkává na hlavní obrazovce do okna před celou minutou a ukládá minuty
  přesně na `:00`.
- Ingress Web UI (`web_ui.py`) přepracováno do podoby fyzického čelního panelu jednotky Kovarson Panda (4řádkový LCD s
  barvami podle režimu, 7segmentový teploměr `°C`, 8 stavových LED a 6 klikacích tlačítek).
- Vylepšen zápis cílové teploty entity `climate` (`resolve_climate_target_write`): v režimech `D/N` a `EKO` přednostně
  upravuje noční/ekonomickou korekci se zachováním základní teploty kotle; v ostatních režimech s aktivní korekcí
  (`KAL`) kompenzuje odchylku.
- Zlepšeno přepínání režimu (`PresetModeController`): `0,4 s` pauza mezi kroky, potlačení problikávání mezistavů do MQTT
  během cyklování a navýšení limitu kroků na `10`.

## 1.12.2

- Opravena ztráta RS485 rámců při vstupu kotle do editačního režimu (změna bajtu `frame[3]` při změně podsvícení
  displeje): `classify_incoming_frame(...)` nově přijímá i alternativní `frame[3]`, pokud projdou CRC-8.
- Upřesněn parser `parse_time_field` pro reálné obrazovky firmware `v2.22c` (`Hodina / 23:`, `Minuta / :34`,
  `Den / NE`).
- Omezeno periodické logování `rs485_kvalita_attributes` (Web UI po 5 s, MQTT po 30 s nebo při změně; bez debug režimu
  bez výpisu JSON do stdout).

## 1.12.1

- Opraveno občasné vynechávání tlačítek na sběrnici RS485:
    - Vyjmuty MQTT publikace, `print()` i zámky `WebUIState` z kritického okna vysílání `line_id == tx_line_id`.
    - Přidána ochrana proti pozdnímu vysílání ze zpožděného rámce v RX bufferu (`ser.in_waiting`, čítače
      `tx_packets_sent` a `tx_stale_skips`).
    - Přidána prodleva `0,25 s` po uvolnění samostatného tlačítka (`SINGLE_COOLDOWN`) pro spolehlivé opakované stisky.
    - Throttling vedlejších kontrol v hlavní smyčce, atomická aktualizace operací ve Web UI a kratší serial timeout
      (`0,2 s`).

## 1.12.0

- Přidáno vestavěné **webové rozhraní přes Home Assistant Ingress** (`enable_web_ui: true`, port `8099`) s živým
  displejem, LED kontrolkami, ovládáním a diagnostikou RS485 (přístup omezen na HA Ingress proxy `172.30.32.2` /
  `localhost`).
- Přidána podpora síťových RS485 převodníků přes `serial_url` (`socket://host:port` nebo `rfc2217://host:port`).
- Přidána volitelná entita `water_heater` pro bojler TUV (`enable_water_heater: false`) a volitelné přejmenování senzoru
  `teplota_tuv` (`tuv_sensor_name`).
- Dotažen zápis parametrů: okamžitá publikace potvrzené hodnoty, návrat UI při zamítnutí, podpora zápisu `VYP` pro všech
  5 podporovaných položek hlavního menu, rychlejší čtení stránek a potlačení problikávání `lcd_displej` při
  automatických akcích na pozadí.
- Přidány diagnostické senzory `stav_operace` a `rs485_kvalita` (% platných CRC-8 rámců za posledních 200 rámců).
- Přejmenován *Podavač uhlí* na **Podavač paliva** (pro kotle na pelety i uhlí).
- Přidány Blueprinty v `blueprints/automation/` (`alarm_notification.yaml`, `equithermal_curve.yaml`) a `.gitignore`.

## 1.11.0

- Přidána detekce alarmů a poruch teplotních čidel z LCD (`alarm`, `porucha_cidla`, `alarm_typ`, `porucha_cidla_detail`)
  s ochranou proti falešným hlášením v menu.
- Přidán přímý výběr pracovního režimu (`preset_mode`) v entitě `climate` (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`).
- Přidán živý náhled LCD displeje (`lcd_displej` s atributy `line_1..line_4`, `screen` a `is_main_screen`).
- Doplněna podpora hodnoty `VYP` u 5 parametrů hlavního menu, binární senzor `priorita_tuv` a obnova discovery/stavů po
  restartu HA (`homeassistant/status`).
- Přidán binární senzor `pokojovy_termostat` (`0x40`) a zbývající 4 stavové diody panelu (`cerpadlo_tuv` `0x08`,
  `cerpadlo_podlahovky` `0x10`, `cerpadlo_cirkulace` `0x20`, `alarm_dioda` `0x80`).
- Přidán LCD-ověřený zápis `Tzad` v `climate` a všech 13 parametrů hlavního menu (`allow_parameter_write: false`).
- Přidána volitelná adresa virtuálního panelu (`panel_address`: `1–3`) s výpočtem CRC-8 (`poly=0xD5`, reflected `0xAB`)
  a kontrolou příchozích rámců (`strict_crc`).
- Přidáno jednorázové načtení parametrů kotle cca 35 s po startu (`auto_read_params_on_start: true`).
- Přidáno sledování odchylky času kotle (`odchylka_casu_kotle`), ruční tlačítko `synchronizovat_cas` a automatická
  synchronizace (`auto_time_sync_threshold_minutes`).
- Rozšířen parser displeje kotle o polštinu, angličtinu a němčinu.
- Kód rozdělen do modulů `protocol.py`, `alarms.py`, `boiler_logic.py`, `state_machine.py`, `i18n.py`, `panda_mqtt.py` a
  doplněna sada jednotkových testů v `tests/`.
