## 1.14.0

- **Plné ruční ovládání kotle (`ManualControlController`, kap. 5.3)**: pod novou opt-in volbou **`allow_manual_control: false`** (ve všech 10 jazycích) zpřístupní 5 entit pro roztápění a servis přímo z Home Assistantu podle skutečného chování firmwaru `v2.22c`:
  - `switch` **Ruční ovládání** (`rucni_ovladani`, `cmd/manual_mode`): najde stránku `Rucni ovladani`, aktivuje zelený režim přes `OK` a po dokončení jej ukončí opět přes **`OK`** (nikdy neposílá `BACK` v aktivním zeleném režimu, protože `BACK` přepíná ventilátor!).
  - `switch` **Ruční podavač** (`rucni_podavac`, `zap_vyp` / bit `0x01`), **Ruční ventilátor** (`rucni_ventilator`, `zpet` / bit `0x02`), **Ruční čerpadlo ÚT** (`rucni_cerpadlo`, `zmena_rezimu` / bit `0x04`): stav čtený přímo ze skutečných LED bitů kotle, v HA automaticky znepřístupněny (`availability_mode: all`), pokud není aktivní ruční režim.
  - `number` **Ruční otáčky ventilátoru** (`rucni_otacky_ventilatoru`, `10–100 %`, `sipka_nahoru` / `sipka_dolu`): dostupné jen při zapnutém ventilátoru v ručním režimu, s ověřením každého kroku na LCD a bezpečným zastavením při dosažení hardwarového limitu kotle.
- **Bezpečnostní pojistky ručního režimu**: blokace aktivace a zapínání zařízení při aktivním alarmu kotle, zákaz ne-manuálních navigačních maker (`climate`, zápisy parametrů, synchronizace času, čtení teplot/parametrů/servisu) během ručního režimu, automatické pozastavení všech 3 pozadí auto-maker, živá synchronizace při ovládání na fyzickém/virtuálním panelu a přeskočení `5 s` ochranné prodlevy tlačítka `zap_vyp` během ručního podávání (okamžité zastavení podavače).
- Přidána ochrana proti falešným alarmům pro obrazovky `Rucni ovladani` v `alarms.py` (`cs`/`sk`/`pl`/`en`/`de`) a aktualizovány `FEATURES.md`, `FEATURES.en.md` i `DOCS.md`.
- **Přísná kontrola CRC-8 (`strict_crc: true`) zapnuta ve výchozím nastavení** (po ověření 100 % shody na >91 000 reálných rámcích); při 50 po sobě jdoucích selháních CRC doplněk vypíše jednorázové varování s odkazem na zálohu `strict_crc: false` pro případ jiné revize firmware.
- **Automatické světlé/tmavé pozadí Ingress Web UI** (`web_ui.py`): pozadí kolem jednotky, síla stínu i čitelnost odkazů `CARD` / `JSON` se živě přizpůsobují aktivnímu motivu Home Assistantu (čtením `--primary-background-color` a `darkMode` z rodičovského okna HA s fallbackem na `prefers-color-scheme: light`).

## 1.13.3

- **Výběr `VYP` i teploty (`select`) u všech 7 teplotních parametrů čerpadel**: parametry s podporou `VYP` v jednotkách `°C` (2 v hlavním menu: `teplota_zapnuti_cerpadla_ut`, `teplota_vypnuti_cerpadla_tuv`; 5 v servisním menu: zapínací/vypínací teploty čerpadel TUV, podlahovky a cirkulace) jsou nyní v Home Assistantu vystaveny jako konfigurační entity typu **`select`** s volbami `[VYP, min °C, …, max °C]` (lokalizovaný štítek `VYP` ve všech 10 jazycích). Staré `number` discovery topicy se automaticky mažou při startu, `water_heater` nadále používá `teplota_vypnuti_cerpadla_tuv_num`, a příkaz `cmd/set_<param>` přijímá jak `"35 °C"`, `"35°C"`, `"35"`, tak `"0"` i všechny lokalizované `VYP` tokeny.
- Aktualizována matice pokrytí funkcí v `FEATURES.md` a `FEATURES.en.md` (i `DOCS.md`) na skutečný stav verze `1.13.3` včetně kompletní tabulky všech 18 položek servisního menu, nativní Lovelace karty, diagnostiky USB-RS485 a synchronizace času na `:00`.

## 1.13.2

- **Oprava předstihu synchronizace času (`TimeSyncController`) pro vícehodinovou odchylku**: výpočet `lead_s` nově odděluje kruhový počet kroků pro hodiny a minuty místo `min(30, abs(odchylka))` (např. při odchylce `-61 min` dříve počítal `38 s`, přeskočil nejbližší `:00` a po překročení limitu uložil čas o `21 s` dříve s odchylkou `+1 min`), a zvýšen bezpečnostní timeout čekání na `:00` (`COMMIT_WAIT_TIMEOUT_S`) z `12 s` na `20 s`.
- **Viditelný stav čekání na `:00` (`waiting_time_sync`)**: do všech 10 jazyků přidán stav operace **„Čekání na :00“** (*Waiting for :00*) včetně cílového času `HH:MM:00` v atributu `detail`, aby uživatel hned viděl, že synchronizace záměrně čeká na celou minutu.
- **Deduplikace opakovaných kliknutí na synchronizaci času**: opakované stisky `synchronizovat_cas` během aktivní/čekající synchronizace (i do `15 s` po dokončení) se ignorují, aby se nezařazovaly duplicitní synchronizace za sebe.

## 1.13.1

- **Kritická oprava dvojitého stisku tlačítek (`PRESS_COUNT = 1`)**: po zapnutí nízké latence FTDI převodníku (`1 ms`) ve v1.12.4 dorazilo 100 % RS485 paketů a starší pojistka `2×` stisku se projevila jako **2 skutečné stisky** (přeskakování položek o 2 / ±2, dvojitý `ENTER` okamžitě otevíral editaci na `Hodina` a `Jazyk`). Nyní se u všech 4 stavových automatů i přímých tlačítek/maker odesílá přesně **`1×` stisk a `2×` uvolnění (`btn_idle`)**.
- **Bezpečnostní pojistka proti nechtěnému editačnímu režimu (`edit_mode`)**: sledování `stable_edit_mode` (`frame[3]` alt mode i `L3[0] == 0x01`) + kontrola změny hodnoty při stejném titulku stránky ve všech čtecích/procházecích stavech (`ServiceMenuReadController`, `ParameterWriteController`, `TimeSyncController`, `PARAMS_WAIT_PAGE`). Při neočekávaném vstupu do editace doplněk okamžitě stiskne `zpet` a ukončí akci bez uložení.
- **Zpevněný `TimeSyncController`**: přidána ochrana proti oscilaci kolem cíle (`MAX_REVERSALS = 1`) a bezpečné zrušení bez uložení (`zpet` místo `ENTER`) při dosažení limitu kroků nebo timeoutu.
- **Oprava plánování automatické synchronizace času**: `drift_exceeded_since` se nyní resetuje vždy při aktivitě uživatele nebo mimo hlavní obrazovku (skutečných 65 s souvislé odchylky), a ruční příkaz uživatele odloží čekající automatickou synchronizaci v `WAIT_SYNC_WINDOW` (před odesláním prvního paketu).
- Zvýšen limit opakování při nehybné stránce z `2` na `3` (`find_same_count`, `sub_same_count`, `params_same_count`) pro odolnost vůči ojedinělému ztracenému paketu na pomalejších převodnících.

## 1.13.0

- Přidána podpora **čtení servisního menu** (*Servisní nastavení*, `ServiceMenuReadController`): ruční tlačítko **Načíst servisní parametry** (`nacist_servisni_parametry`, neběží automaticky po startu ani v intervalu), pasivní parsování při ručním procházení a **18 diagnostických entit** (`17` senzorů + binární senzor `priorita_tuv_nastaveni`) ve všech 10 jazycích, včetně ochrany proti falešným alarmům na servisních obrazovkách a bezpečného zrušení u firmwarů vyžadujících PIN.
- Přidán **volitelný zápis servisních parametrů** přes samostatnou opt-in volbu `allow_service_write: false` (oddělenou od `allow_parameter_write`): zpřístupní `14` konfiguračních `number` entit a `1` `switch` entitu (`priorita_tuv_nastaveni`) s LCD ověřením každého kroku, podporou `VYP` a `ANO`/`NE` (vč. automatického otočení směru šipky) a blokací při aktivním alarmu.
- Bezpečnostní limity **`Teplota podavače – alarm`** (`teplota_podavace_alarm`), **`Maximální teplota`** (`maximalni_teplota`) a **`Jazyk`** (`servis_jazyk`) zůstávají natvrdo **pouze pro čtení** i při zapnutém `allow_service_write`.
- Doplněno `service_param_specs` do Ingress Web UI snapshot API (`web_ui.py`), rozšířena dokumentace v `DOCS.md` a přidány jednotkové testy pro všechny servisní obrazovky, detekci PINu, čtení i zápis.

## 1.12.4

- Upraveny barvy stavových LED kontrolek na virtuálním panelu ve webovém rozhraní Ingress (`web_ui.py`) podle skutečného hardwaru: podavač, ventilátor a všechna 4 čerpadla svítí modře, červeně svítí pouze pokojový termostat a alarm.
- Překresleny ikony čelního panelu podle detailní fotografie (`web_ui.py`): šnekový podavač, lopatkový ventilátor, průtokové čerpadlo, radiátor, podlahové topení, kohoutek TUV s kapkou, cirkulační smyčka, teploměr, alarm v kroužku, tmavě ohraničené červené proužky LED, plná ozubená kola a výrazná šipka `BACK`, doplněny 3 malé ikony ručního ovládání u tlačítek Zap/Vyp, Režim a `BACK` a český popisek `Řídící jednotka / Control Unit`.
- Zvýšena spolehlivost RS485 ovládání na FTDI převodnících: automatické zapnutí nízké latence USB-serial (`latency_timer` `16 ms → 1 ms` přes sysfs nebo `set_low_latency_mode(True)`), zdvojené odesílání uvolňovacího paketu `btn_idle` (`2×`) u všech stavových automatů i přímých tlačítek/maker proti přeskakování položek a dvojstiskům, plus 1 automatický opakovaný průchod menu a jemné zpomalení (`FIND_MIN_WAIT_S = 0.4`, `EDIT_STEP_MIN_WAIT_S = 0.2`) v `ParameterWriteController`.
- Přidána nativní Lovelace karta `kovarson-panda-card.js` se stejným fotorealistickým čelním panelem jako Ingress Web UI (automatické vyhledání entit napříč všemi 10 jazyky, nulové závislosti, funguje i v mobilní aplikaci a vzdáleně), endpoint `GET /api/card.js` s odkazem **`CARD`** v rohu Web UI, atribut `edit_mode` v `lcd_displej_attributes` a návod v `DOCS.md`.

## 1.12.3

- Opraveno nechtěné proklikávání celého menu po návratu na hlavní obrazovku: doplněk nyní maže starý `stable_snapshot` při uvolnění navigačních tlačítek (včetně `PARAM_WRITE`, `TIME_SYNC` a návratu domů), odkládá automatická pozadí makra o 60 s po ruční aktivitě uživatele a v `ParameterWriteController` volí kratší směr vyhledávání v menu (`MENU_SEARCH_UP_PARAMS` dle reálného pořadí v `v2.22c`).
- Synchronizace času (`TimeSyncController`) nyní vyčká bezpečně na hlavní obrazovce do krátkého okna před celou minutou (`:00`) a finální uložení minut odešle přesně na hranici `:00` (s pojistkou proti vypršení editačního režimu i přechodu přes půlnoc `23:59 → 00:00`).
- Webové rozhraní Ingress (`web_ui.py`) přepracováno na čistý realistický čelní panel fyzické řídicí jednotky Kovarson Panda (bez rušivých tabulek/lišt): podsvícený 4řádkový STN LCD displej (mění barvu podle normálního / editačního / alarmového stavu), 3místný červený 7segmentový LED teploměr `°C`, všech 8 stavových LED s ikonami a 6 klikacích fyzických tlačítek.
- Chytrá korekce cílové teploty entity `climate` (`resolve_climate_target_write`): v režimu `D/N` (noční pokles) a `EKO` při požadavku v rozsahu korekce upraví přednostně `nocni_korekce` / `ekonomicka_korekce` se zachováním základní teploty kotle; mimo rozsah nebo v jiných režimech s aktivní korekcí (např. `KAL`) kompenzuje aktivní odchylku zápisem `requested_temp - active_offset`. Zároveň odstraněno přepisování efektivní `zadana_teplota` nekompenzovanou základní hodnotou po dokončení zápisu parametru `pozadovana_teplota_kotle_ut`.
- Vylepšeno přepínání pracovního režimu (`PresetModeController` + `panda_mqtt.py`): přidána prodleva `0,4 s` po uvolnění tlačítka mezi kroky, potlačeno problikávání mezistavů `rezim`/`rezim_kod`/`zadana_teplota` do MQTT během cyklování (živý stav se sleduje interně a publikuje až finální režim) a navýšen limit stisků (`MAX_STEPS = 10` při samostatném limitu unikátních režimů `MAX_UNIQUE_MODES = 6`), aby opakování po neodpovědi nezpůsobilo předčasné zrušení přepnutí.

## 1.12.2

- Opravena ztráta příchozích RS485 rámců při vstupu kotle do editačního režimu (např. při synchronizaci času nebo úpravě parametrů, kdy kotel mění podsvícení displeje a bajt `frame[3]`): doplněk nyní přes `classify_incoming_frame(...)` přijímá i rámce s alternativním `frame[3]`, pokud projdou ověřením CRC-8 (`frame[:17]`), a diagnosticky je zaznamenává (`[DEBUG][FRAME-ALT]`, případně `[DEBUG][RAW-UNRECOGNIZED]`).
- Upřesněn parser `parse_time_field` pro reálné obrazovky firmwaru `v2.22c` (`Hodina / 23:`, `Minuta / :34`, `Den / NE`).
- Ztišeno a omezeno periodické logování `rs485_kvalita_attributes` (Web UI aktualizace po 5 s, MQTT publikace po 30 s nebo při změně kvality/chyb/reconnectů; bez debug režimu bez výpisu JSON řádku do stdout).

## 1.12.1

- Opraveno občasné vynechávání tlačítek na sběrnici RS485:
  - Vyjmuto zpracování fronty příkazů, MQTT publikace, `print()` i zámky `WebUIState` z kritického vysílacího okna `line_id == tx_line_id` (odeslání stisku i uvolnění nyní proběhne okamžitě po příchozím paketu bez zbytečného zpoždění).
  - Přidána ochrana proti pozdnímu vysílání ze zpožděného rámce v RX bufferu (`ser.in_waiting` + čítače `tx_packets_sent` a `tx_stale_skips` v diagnostice `rs485_kvalita`).
  - Přidána krátká prodleva `0,25 s` po uvolnění samostatného tlačítka (`SINGLE_COOLDOWN`) pro spolehlivé rozpoznání opakovaných stisků kotlem.
  - Přidán throttling vedlejších kontrol v hlavní smyčce (neprovádějí se uprostřed přijímání bajtů rámce), atomická aktualizace operací ve Web UI (`set_operation_update`), vynechání interních `*_attributes` klíčů z `WebUIState.values` a kratší serial timeout (`0,2 s`).

## 1.12.0

- Přidáno vestavěné **webové rozhraní přes Home Assistant Ingress** (`enable_web_ui: true`, port `8099`): živý 4řádkový LCD displej, 8 LED kontrolek, rychlé bezpečné ovládání, parametry kotle i záložka **Diagnostika RS485** s tlačítky **Kopírovat LCD log** a **Stáhnout diagnostiku (JSON)** (nulové nové závislosti, omezení přístupu jen na HA Ingress proxy `172.30.32.2` / `localhost`).
- Přidána podpora síťových RS485 převodníků (TCP/Ethernet/Wi-Fi) přes volitelnou konfiguraci `serial_url` (`socket://host:port` nebo `rfc2217://host:port`).
- Přidána volitelná nativní entita `water_heater` pro bojler TUV (`enable_water_heater: false` – ve výchozím nastavení vypnuta) a volitelné vlastní pojmenování senzoru `teplota_tuv` (`tuv_sensor_name`, např. *Teplota radiátorů*) při zachování stejného `unique_id` i MQTT topicu.
- Opravena a dotažena správa zápisu parametrů: okamžitá publikace potvrzené nové hodnoty po dokončení `PARAM_WRITE`, návrat UI na skutečnou hodnotu (`republish`) při selhání či zamítnutí, podpora zápisu stavu **`VYP`** (`0` / `OFF`) pro všech 5 podporovaných parametrů hlavního menu, reset `time_sync_ctrl` při chybě zápisu na RS485, rychlejší čtení stránek menu (`early_ready`) a potlačení problikávání `lcd_displej` během všech automatických akcí na pozadí.
- Přidány diagnostické senzory `stav_operace` (vč. JSON atributů posledního výsledku) a `rs485_kvalita` (`%` úspěšných CRC-8 rámců v klouzavém okně 200 rámců + počítadla a reconnecty).
- Univerzální pojmenování podavače v češtině změněno z *Podavač uhlí* na **Podavač paliva** (pro kotle na pelety i uhlí).
- Přidány šablony automatizací (HA Blueprinty) v `blueprints/automation/` (`alarm_notification.yaml`, `equithermal_curve.yaml`) a `.gitignore`.

## 1.11.0

- Přidána detekce alarmů a poruch teplotních čidel z LCD displeje kotle napříč všemi obrazovkami (`binary_sensor`: `alarm`, `porucha_cidla`; `sensor`: `alarm_typ` s JSON atributy `kovarson_panda/alarm_attributes`, `porucha_cidla_detail`), včetně ochrany proti falešným alarmům v menu a odkládání automatického načítání teplot při aktivním alarmu.
- Přidán přímý výběr pracovního režimu (`preset_mode`) v entitě `climate` (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`) s automatickým návratem na hlavní obrazovku, detekcí cyklu a návratem UI na skutečný režim při selhání.
- Přidán živý náhled LCD displeje (`sensor.kovarson_panda_lcd_displej` s JSON atributy `line_1..line_4`, `screen` a `is_main_screen` na `<base_topic>/lcd_displej_attributes`) a vzorová Lovelace karta virtuálního panelu kotle v `DOCS.md` a `README.md`.
- Doplněno korektní zpracování hodnoty `VYP` u všech 5 podporovaných parametrů hlavního menu, binární senzor priority TUV (`priorita_tuv`) a automatický re-sync Auto-Discovery i posledních stavů při birth zprávě `homeassistant/status` (`online`).
- Přidán hardwarově ověřený binární senzor `pokojovy_termostat` (`status_byte & 0x40`) a zbývající 4 stavové diody panelu podle pořadí z manuálu kap. 1.4.2 (`cerpadlo_tuv` `0x08`, `cerpadlo_podlahovky` `0x10`, `cerpadlo_cirkulace` `0x20`, `alarm_dioda` `0x80` kombinovaná s LCD alarmem do entity `alarm`).
- Přidán bezpečný LCD-ověřený zápis `Tzad` v entitě `climate` a všech 13 parametrů hlavního menu jako `number` entit (volba `allow_parameter_write`, výchozí `false`; blokováno při aktivním alarmu).
- Přidána volitelná adresa virtuálního panelu (`panel_address`: `1`–`3`, výchozí `2`) s generováním paketů přes ověřené CRC-8 (`poly=0xD5`, reflected `0xAB`) a volitelnou pasivní/přísnou kontrolou CRC-8 příchozích rámců (`strict_crc`, výchozí `false`, diagnostický výpis `[DEBUG][CRC]`).
- Přidáno jednorázové automatické načtení parametrů kotle cca 35 s po startu (`auto_read_params_on_start`, výchozí `true`).
- Přidáno sledování odchylky času kotle (`odchylka_casu_kotle` s automatickým časovým pásmem z Home Assistantu a balíčkem `tzdata`), ruční tlačítko **Synchronizovat čas kotle** (`synchronizovat_cas`) a šetrná automatická synchronizace (`auto_time_sync_threshold_minutes`, výchozí `2` min, potvrzení 65 s a cooldown 6 h).
- Rozšířen parser displeje kotle o polštinu, angličtinu a němčinu (menu, zkratky dnů, stavy topení/vypnuto, priorita TUV i alarmy/poruchy čidel).
- Refaktorizace do modulů `protocol.py`, `alarms.py`, `boiler_logic.py`, `state_machine.py`, `i18n.py` a `panda_mqtt.py`.
- Rozšířeno `debug` logování o výpis změn bitů stavového bajtu (`[DEBUG][STATUS]`), nových 4řádkových snímků displeje (`[DEBUG][LCD]`), hexadecimálních bajtů nestandardních znaků (`[DEBUG][LCD-HEX]`) a výsledků kontroly CRC-8 (`[DEBUG][CRC]`).
- Aktualizovány překlady všech 10 podporovaných jazyků a přidána sada jednotkových testů v `tests/`.
