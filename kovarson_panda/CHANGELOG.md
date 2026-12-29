## 1.11.1

- **Rychlé opakované stisky vypínače (`zap_vyp`):** Odstraněna 5s ochranná prodleva, která tiše zahazovala následný
  stisk vypínače (např. při okamžitém opětovném zapnutí po nechtěném vypnutí kotle). Místo zahazování nyní doplněk
  po uvolnění `zap_vyp` krátce počká `1 s` na ustálení stavu na LCD (`SINGLE_COOLDOWN`) a další příkaz z fronty vždy
  provede; v ručním režimu zůstává `0,25 s` pro okamžité zastavení podavače.

## 1.11.0

- **Virtuální čelní panel (Ingress Web UI):** Vestavěné webové rozhraní přes Home Assistant Ingress
  (`enable_web_ui: true`,
  port `8099`, `panel_admin: true`) ve vzhledu fyzické jednotky Kovarson Panda — 4řádkový LCD displej s barvami podle
  režimu, červený 7segmentový teploměr `°C`, 8 stavových diod (modré pro podavač, ventilátor a 4 čerpadla; červené pro
  pokojový termostat a alarm), 6 klikacích tlačítek, diagnostika RS485 a automatické přizpůsobení světlému a tmavému
  motivu Home Assistantu.
- **Automatická Lovelace karta (`kovarson-panda-card.js`, `card_installer.py`, `auto_install_card: true`):** Doplněk při
  startu zkopíruje kartu do `/config/www/kovarson_panda/` (`map: homeassistant_config:rw`) a přes HA Supervisor
  WebSocket
  API (`ws://supervisor/core/websocket`) sám zaregistruje nebo aktualizuje Lovelace zdroj s cache-busting parametrem
  `?v=<verze>-<hash>`, včetně plynulé migrace staršího ručního zdroje `/local/kovarson-panda-card.js`. Karta automaticky
  vyhledá entity v 10 jazycích, funguje i v mobilní aplikaci a přes Nabu Casa a je dostupná i přes `GET /api/card.js`.
- **Ruční ovládání kotle (`ManualControlController`, kap. 5.3, `allow_manual_control: false`):** Nová opt-in volba
  přidává
  5 entit pro roztápění a servis podle reálného chování firmware `v2.22c` — `switch` **Ruční ovládání**
  (`rucni_ovladani`,
  `cmd/manual_mode`), `switch` **Ruční podavač** (`rucni_podavac`, `zap_vyp` / bit `0x01`), **Ruční ventilátor**
  (`rucni_ventilator`, `BACK` / bit `0x02`), **Ruční čerpadlo ÚT** (`rucni_cerpadlo`, `Režim` / bit `0x04`) a `number`
  **Ruční otáčky ventilátoru** (`rucni_otacky_ventilatoru`, `10–100 %`, dostupné jen při zapnutém ventilátoru v ručním
  režimu). Zahrnuje pojistky: blokaci při alarmu, zákaz běžných navigačních maker a automatických úloh po dobu ručního
  režimu, živou synchronizaci z fyzického panelu, okamžité zastavení podavače bez 5s prodlevy, nikdy neposílá `BACK` v
  aktivním ručním režimu a bezpečně ukončí ruční režim při vypnutí doplňku.
- **Zápis parametrů hlavního i servisního menu a entity `select` s `VYP`:**
    - LCD-ověřený zápis `Tzad` v `climate` (v režimech `D/N` a `EKO` přednostně upravuje noční/ekonomickou korekci se
      zachováním základní teploty kotle, v režimu `KAL` kompenzuje odchylku) a všech 13 parametrů hlavního menu
      (`allow_parameter_write: false`) včetně podpory hodnoty `VYP` u 5 podporovaných položek.
    - Čtení servisního menu (`ServiceMenuReadController`) přes ruční tlačítko **Načíst servisní parametry**
      (`nacist_servisni_parametry`, 18 diagnostických entit v 10 jazycích, bezpečné přerušení u firmwarů s PINem) a
      volitelný zápis 15 provozních položek (`allow_service_write: false`). Bezpečnostní limity
      (`teplota_podavace_alarm`, `maximalni_teplota`) a jazyk (`servis_jazyk`) zůstávají vždy jen pro čtení.
    - Všech 7 teplot čerpadel podporujících `VYP` (2 v hlavním menu: `teplota_zapnuti_cerpadla_ut`,
      `teplota_vypnuti_cerpadla_tuv`; 5 v servisním menu pro TUV, podlahovku a cirkulaci) je vystaveno jako `select` s
      volbami `[VYP, min °C, …, max °C]`. `water_heater` dál používá `teplota_vypnuti_cerpadla_tuv_num` a
      `cmd/set_<param>` přijímá čísla, `"35 °C"`, `"0"` i lokalizované texty `VYP`.
- **Režimy `climate` a bojler TUV (`water_heater`):** Přímý výběr pracovního režimu (`preset_mode`) v entitě `climate`
  (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`) s potlačením problikávání mezistavů během přepínání. Volitelná entita
  `water_heater` pro bojler TUV (`enable_water_heater: false`) a volitelné přejmenování senzoru `teplota_tuv`
  (`tuv_sensor_name`).
- **Alarmy, stavové LED, živý LCD a synchronizace hodin kotle:**
    - Detekce alarmů a poruch teplotních čidel z LCD (`alarm`, `porucha_cidla`, `alarm_typ`, `porucha_cidla_detail`) s
      ochranou proti falešným hlášením v menu i na obrazovkách `Ruční ovládání` (`cs`/`sk`/`pl`/`en`/`de`).
    - Doplněn binární senzor `pokojovy_termostat` (`0x40`), zbývající stavové diody panelu (`cerpadlo_tuv` `0x08`,
      `cerpadlo_podlahovky` `0x10`, `cerpadlo_cirkulace` `0x20`, `alarm_dioda` `0x80`) a binární senzor `priorita_tuv`.
    - Živý náhled LCD displeje (`lcd_displej` s atributy `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`) a
      diagnostické senzory `stav_operace` a `rs485_kvalita` (% platných CRC-8 rámců za posledních 200 rámců).
    - Sledování odchylky času kotle (`odchylka_casu_kotle`), ruční tlačítko `synchronizovat_cas` a automatická
      synchronizace (`auto_time_sync_threshold_minutes`) s přesným uložením minut na `:00`, přesným výpočtem předstihu
      i pro vícehodinovou odchylku, stavem **„Čekání na :00“** (`waiting_time_sync`), deduplikací kliknutí a bezpečným
      zrušením přes `zpet` při timeoutu.
    - Jednorázové načtení parametrů kotle cca 35 s po startu (`auto_read_params_on_start: true`), obnova
      discovery/stavů po restartu HA (`homeassistant/status` s ochranou proti záplavě birth zpráv) a přejmenování
      *Podavač uhlí* na **Podavač paliva**.
- **RS485 protokol, síťové převodníky a spolehlivost:**
    - Podpora síťových RS485 převodníků přes `serial_url` (`socket://host:port` nebo `rfc2217://host:port`) a volitelná
      adresa virtuálního panelu (`panel_address`: `1–3`).
    - Přísná kontrola CRC-8 (`poly=0xD5`, reflected `0xAB`, `strict_crc: true` ve výchozím nastavení po ověření na více
      než 91 000 reálných rámcích; při 50 po sobě jdoucích chybách vypíše varování) a akceptace CRC-ověřených
      alternativních rámců `frame[3]` při editaci a změně podsvícení displeje.
    - Spolehlivější RS485 vysílání: automatické přepnutí FTDI `latency_timer` na `1 ms`, odstranění latence v TX slotu,
      ochrana proti zpožděným rámcům (`tx_stale_skips`), přesně 1× stisk + 2× uvolnění (`PRESS_COUNT = 1`), pojistka
      proti
      nechtěnému vstupu do `edit_mode`, mazání zastaralého `stable_snapshot`, kratší směr hledání v menu, 60s odklad
      automatických maker po ruční aktivitě a omezení periodického logování `rs485_kvalita_attributes`.
    - Rozšířen parser displeje kotle o polštinu, angličtinu a němčinu (včetně formátů `Hodina / Minuta / Den`).
- **Bezpečnost, AppArmor, Blueprinty a architektura:**
    - Vlastní AppArmor profil (`kovarson_panda/apparmor.txt`, hodnocení bezpečnosti HA 8/8): omezuje zápis v rámci
      `homeassistant_config:rw` pouze na `/homeassistant/www/kovarson_panda/`, blokuje čtení soukromých TLS klíčů v
      `/ssl/`, omezuje `/data/options.json` jen na čtení, omezuje `/tmp/` na vlastní soubory, povoluje sériová zařízení
      (`rwk`) + `latency_timer` a blokuje `raw`/`packet` sockety, `ptrace` i `mount`.
    - Zabezpečení Web UI a runtime: `panel_admin: true`, omezení přístupu na HA Ingress proxy (`172.30.32.2` /
      `localhost`), bezpečnostní hlavičky (`Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`,
      `Referrer-Policy`, `Cache-Control: no-store`), sanitizace logů proti injekci, validace cest (`serial_port`,
      `mqtt_ca_cert`), přednačtení CA certifikátu, fail-closed snížení oprávnění a prioritní průchod stop příkazů při
      plné frontě.
    - Přidány Home Assistant Blueprinty v `blueprints/automation/` (`alarm_notification.yaml`,
      `equithermal_curve.yaml`),
      nový `kovarson_panda/README.md`, aktualizovaná dokumentace a rozdělení kódu do modulů `protocol.py`, `alarms.py`,
      `boiler_logic.py`, `state_machine.py`, `i18n.py`, `web_ui.py`, `card_installer.py` a `panda_mqtt.py` pokrytých 116
      jednotkovými testy v `tests/`.

## 1.10.0

- První veřejné vydání doplňku Kovarson Panda.
