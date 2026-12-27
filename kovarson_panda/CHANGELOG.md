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
