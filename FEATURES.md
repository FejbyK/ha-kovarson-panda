<div align="center">

<img height="72" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Pokrytí funkcí řídicí jednotky Kovarson Panda

**Porovnání aktuální verze doplňku oproti kompletní specifikaci z oficiálního manuálu řídicí jednotky PANDA.**

[![Zpět na README](https://img.shields.io/badge/Zp%C4%9Bt-README.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.md)
[![Verze doplňku](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

**Čeština** | [English](FEATURES.en.md)

</div>

---

**Legenda:** ✅ Plně pokryto &nbsp;|&nbsp; 🟡 Částečně pokryto &nbsp;|&nbsp; ❌ Zatím nepokryto &nbsp;|&nbsp; 🔒 Záměrně zakázáno / pouze pro čtení (bezpečnost)

---

## 1. Teplotní čidla a základní hodnoty

| Funkce (dle manuálu)                                                           | Stav | Entita / implementace v doplňku        | Poznámka                                                 |
|--------------------------------------------------------------------------------|:----:|----------------------------------------|----------------------------------------------------------|
| Teplota kotle ÚT                                                               |  ✅  | `teplota_kotle`                        | Čteno nepřetržitě z řádku `04` na všech obrazovkách      |
| Požadovaná teplota kotle (`Tzad`)                                              |  ✅  | `zadana_teplota`                       | Čteno přímo z textu na displeji                          |
| Teplota bojleru TUV (`Ttuv`)                                                   |  ✅  | `teplota_tuv`                          | Načítáno makrem **Načíst ostatní teploty** i automaticky |
| Teplota podavače (`Tpod`)                                                      |  ✅  | `teplota_podavace`                     | Načítáno makrem **Načíst ostatní teploty** i automaticky |
| Teplota cirkulace (`Tcir`)                                                     |  ✅  | `teplota_cirkulace`                    | Načítáno makrem **Načíst ostatní teploty** i automaticky |
| Teplota podlahového topení (`Tpdl`)                                            |  ✅  | `teplota_podlahovky`                   | Načítáno makrem **Načíst ostatní teploty** i automaticky |
| Provozní stav kotle (`VYPNUTÝ`, `TOPENÍ`, `REGULACE`, `DOZOR`, `UHASÍNÁNÍ`, …) |  ✅  | `stav_kotle`, `kotel_zapnuty`          | Čteno z hlavní obrazovky, promítá se i do `climate`      |
| Pracovní režim (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`)                            |  ✅  | `rezim`, `rezim_kod`                   | Překlad zkratek na plný název režimu                     |
| Hodiny, den v týdnu a verze firmware                                           |  ✅  | `cas_kotle`, `den_v_tydnu`, `verze_fw` | `cas_kotle` z hlavní obrazovky; den a FW z menu          |

---

## 2. Stavové diody a výstupy panelu (kap. 1.4.2)

| Indikátor na panelu                  | Stav | Entita / bit                        | Poznámka                                                       |
|--------------------------------------|:----:|-------------------------------------|----------------------------------------------------------------|
| **Podavač paliva**                   |  ✅  | `podavac` (`status_byte & 0x01`)    | Binární senzor běhu podavače paliva (uhlí / pelety)            |
| **Ventilátor**                       |  ✅  | `ventilator` (`status_byte & 0x02`) | Binární senzor běhu ventilátoru                                |
| **Čerpadlo ÚT**                      |  ✅  | `cerpadlo` (`status_byte & 0x04`)   | Binární senzor běhu oběhového čerpadla ÚT                      |
| **Čerpadlo TUV**                     |  ✅  | `cerpadlo_tuv` (`status_byte & 0x08`)        | Bit pozorován při půlnočním protočení čerpadel (`0:00`, `0x24 → 0x2c → 0x3c`); čeká na finální potvrzení zátěží |
| **Čerpadlo podlahového topení**      |  ✅  | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Bit pozorován při půlnočním protočení čerpadel (`0:00`, `0x2c → 0x3c`); čeká na finální potvrzení zátěží |
| **Cirkulační čerpadlo**              |  ✅  | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Bit pozorován při půlnočním protočení čerpadel (`0:00`, `0x04 → 0x24`); čeká na finální potvrzení zátěží |
| **Pokojový termostat** (`TERMOSTAT`) |  ✅  | `pokojovy_termostat` (`status_byte & 0x40`)  | Hardwarově ověřená signalizace dosažení teploty v místnosti                       |
| **Výstražná dioda `ALARM`**          |  ✅  | `alarm_dioda` (`status_byte & 0x80`)         | Kombinováno s LCD alarmy do entity `alarm` (čeká na finální potvrzení na reálném alarmu) |

*(Surová hodnota stavového bajtu je dostupná v diagnostické entitě `status_bajt` pro další analýzu zbývajících bitů.)*

---

## 3. Ovládání a pracovní režimy (kap. 1.4.1, 5, 9)

| Funkce (dle manuálu)                                                 | Stav | Implementace                                                             | Poznámka                                                                                                                 |
|----------------------------------------------------------------------|:----:|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| Emulace 6 fyzických tlačítek panelu                                  |  ✅  | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Vysílání v časovém slotu 3. virtuálního displeje (adresa `02`)                                                           |
| Zapnutí / vypnutí kotle (podavač + ventilátor)                       |  ✅  | Tlačítko `zap_vyp` i `climate` (`off` / `heat`)                          | Včetně kontroly aktuálního stavu a 2s ochranné prodlevy                                                                  |
| Přepínání pracovního režimu (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |  ✅  | Tlačítko `zmena_rezimu` i `climate` (`preset_mode`)                    | Přímý výběr režimu (`cmd/preset_mode`) automaticky dokliká na požadovaný režim včetně detekce nedostupného režimu        |
| Nastavení požadované teploty kotle (`Tzad`) přímo z HA               |  ✅  | `climate` (`+/-`, `35–90 °C`) i `number` (`pozadovana_teplota_kotle_ut`) | Gated volbou `allow_parameter_write: true`; chytrá práce s korekcemi v režimech `D/N`, `EKO` a `KAL`, blokace při alarmu |
| Úprava parametrů hlavního menu přímo z HA                            |  ✅  | `11` `number` + `2` `select` (`VYP / °C`) entit (`cmd/set_<param>`)      | Gated volbou `allow_parameter_write: true`; kontrola mezí, titulku stránky i blikající editace                        |
| Ruční ovládání / podávání (kap. 5.3)                                 |  ✅  | `rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru` | Opt-in `allow_manual_control: true`; reálné bity LED, `availability` zámky, blokace při alarmu a ukončení přes `OK` |
| Nastavení týdenního kalendáře (`KAL`, kap. 9.2)                      |  ❌  | —                                                                        | Čtení ani úprava 24hodinového programu na 7 dní (korekce + čerpadla TUV/C/P) není pokryta                                |
| Nastavení hodin a data kotle z HA (kap. 5.7)                         |  ✅  | `odchylka_casu_kotle`, tlačítko `synchronizovat_cas`                     | Ruční i auto sync s přesným uložením na `:00`, stav **Čekání na :00** (`waiting_time_sync`), kruhový odhad předstihu i deduplikace kliknutí |
| Priorita TUV (`PRIOR. Ttuv`, kap. 6.2.1)                             |  ✅  | `priorita_tuv` + `priorita_tuv_nastaveni` (`switch`)                     | Živá indikace aktivní priority TUV na displeji i čtení/zápis nastavení v servisním menu (`allow_service_write: true`)    |
| Obnovení výrobního nastavení (kap. 10.1)                             |  🔒  | —                                                                        | Záměrně bez samostatného tlačítka kvůli riziku nechtěného resetu                                                         |

---

## 4. Parametry hlavního menu (kap. 4.1, 10.1)

Všech **13 konfiguračních parametrů** z hlavního menu jednotky PANDA je pokryto pro **čtení** (jednorázově po startu při `auto_read_params_on_start: true`, makrem **Načíst parametry kotle** nebo pasivně při ručním procházení menu) i pro **zápis z HA** (`allow_parameter_write: true`, s ověřením každého kroku na LCD).

| Parametr v menu kotle                 | Rozsah dle manuálu | Čtení | Zápis z HA | Entita v doplňku               |
|---------------------------------------|--------------------|:-----:|:----------:|--------------------------------|
| Požadovaná teplota kotle ÚT           | `35–90 °C`         |  ✅   |     ✅     | `pozadovana_teplota_kotle_ut`  |
| Noční korekce                         | `-10 až +10 °C`    |  ✅   |     ✅     | `nocni_korekce`                |
| Ekonomická korekce                    | `0 až -10 °C`      |  ✅   |     ✅     | `ekonomicka_korekce`           |
| Teplota zapnutí čerpadla ÚT           | `Vyp / 25–70 °C`   |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_ut`  |
| Teplota vypnutí čerpadla TUV          | `Vyp / 30–80 °C`   |  ✅   |     ✅     | `teplota_vypnuti_cerpadla_tuv` |
| Doba podávání                         | `Vyp / 1–205 s`    |  ✅   |     ✅     | `doba_podavani`                |
| Doba mezi podáváním                   | `1–150 s`          |  ✅   |     ✅     | `doba_mezi_podavanim`          |
| Násobek podávání (v dozoru)           | `Vyp / 1–20`       |  ✅   |     ✅     | `nasobek_podavani`             |
| Doba profouknutí ventilátoru          | `Vyp / 5–59 s`     |  ✅   |     ✅     | `doba_profouknuti_ventilatoru` |
| Doba přestávky ventilátoru            | `1–99 min`         |  ✅   |     ✅     | `doba_prestavky_ventilatoru`   |
| Otáčky ventilátoru                    | `10–100 %`         |  ✅   |     ✅     | `otacky_ventilatoru`           |
| Otáčky ventilátoru v dozoru           | `10–100 %`         |  ✅   |     ✅     | `otacky_ventilatoru_dozor`     |
| Teplota vypnutí jednotky / regulátoru | `25–35 °C`         |  ✅   |     ✅     | `teplota_vypnuti_regulatoru`   |

> [!NOTE]
> U všech 5 parametrů hlavního menu, které manuál dovoluje přepnout na `Vyp`, jsou **2 teplotní parametry**
(`teplota_zapnuti_cerpadla_ut` `25–70 °C` a `teplota_vypnuti_cerpadla_tuv` `30–80 °C`) vystaveny jako konfigurační
entity **`select`** s volbami `[VYP, min °C, …, max °C]` (lokalizovaný štítek `VYP` ve všech 10 jazycích; volitelný
`water_heater` nadále využívá číselný topic `teplota_vypnuti_cerpadla_tuv_num`). Zbylé **3 časové/násobkové parametry**
(`doba_podavani`, `nasobek_podavani`, `doba_profouknuti_ventilatoru`) používají entitu **`number`**, kde **`0 = VYP`**.

---

## 5. Servisní menu (kap. 4.2, 10.2)

Všech **18 ověřených položek** podmenu **Servisní nastavení** (firmware `v2.22c`) je pokryto pro **čtení** (výhradně
ručním tlačítkem **Načíst servisní parametry** / `nacist_servisni_parametry` nebo pasivně při ručním procházení;
u firmwarů vyžadujících PIN se makro bezpečně přeruší a vrátí domů). **Volitelný zápis** pro 15 provozních položek se
zapíná samostatnou opt-in volbou **`allow_service_write: true`** (výchozí `false`): **`5` `select` entit** (`VYP / 20–80 °C`),
**`9` `number` entit** (5 z nich s `0 = VYP`) a **`1` `switch` entita** (`priorita_tuv_nastaveni`). Bezpečnostní limity a jazyk
(`🔒`) zůstávají natvrdo **pouze pro čtení**.

| Parametr v servisním menu              | Rozsah / typ            | Čtení | Zápis z HA | Entita v doplňku                     | Poznámka                                    |
|----------------------------------------|-------------------------|:-----:|:----------:|--------------------------------------|---------------------------------------------|
| Jazyk kotle                            | výběr jazyka            |  ✅   |     🔒     | `servis_jazyk`                       | Záměrně jen pro čtení                       |
| Teplota zapnutí čerpadla TUV           | `VYP / 20–80 °C`        |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_tuv`       | `select` (`VYP`, `20 °C` … `80 °C`)         |
| Teplota zapnutí čerpadla podlahovky    | `VYP / 20–80 °C`        |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_podlahovky`| `select` (`VYP`, `20 °C` … `80 °C`)         |
| Teplota zapnutí cirkulačního čerpadla  | `VYP / 20–80 °C`        |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_cirkulace` | `select` (`VYP`, `20 °C` … `80 °C`)         |
| Teplota vypnutí čerpadla podlahovky    | `VYP / 20–80 °C`        |  ✅   |     ✅     | `teplota_vypnuti_cerpadla_podlahovky`| `select` (`VYP`, `20 °C` … `80 °C`)         |
| Teplota vypnutí cirkulačního čerpadla  | `VYP / 20–80 °C`        |  ✅   |     ✅     | `teplota_vypnuti_cerpadla_cirkulace` | `select` (`VYP`, `20 °C` … `80 °C`)         |
| Doba uhasínání                         | `VYP / 1–24 h`          |  ✅   |     ✅     | `doba_uhasinani`                     | `number` (`0 = VYP`)                        |
| Doba topení                            | `VYP / 1–24 h`          |  ✅   |     ✅     | `doba_topeni`                        | `number` (`0 = VYP`)                        |
| Doba přesypávání paliva                | `VYP / 1–60 min`        |  ✅   |     ✅     | `doba_presypavani_paliva`            | `number` (`0 = VYP`)                        |
| Teplota podavače – alarm               | teplota (`°C`)          |  ✅   |     🔒     | `teplota_podavace_alarm`             | Bezpečnostní limit — záměrně jen pro čtení  |
| Priorita TUV (nastavení)               | `ANO / NE`              |  ✅   |     ✅     | `priorita_tuv_nastaveni`             | `switch` (vč. otočení směru šipky)          |
| Čas vypnutí čerpadla (režim `TERM`)    | `VYP / 1–60 min`        |  ✅   |     ✅     | `cas_vypnuti_cerpadla`               | `number` (`0 = VYP`)                        |
| Čas nedostatku paliva                  | `VYP / 1–240 min`       |  ✅   |     ✅     | `cas_nedostatku_paliva`              | `number` (`0 = VYP`)                        |
| Maximální výkon ventilátoru            | `1–100`                 |  ✅   |     ✅     | `maximalni_vykon_ventilatoru`        | `number`                                    |
| Minimální výkon ventilátoru            | `1–100`                 |  ✅   |     ✅     | `minimalni_vykon_ventilatoru`        | `number`                                    |
| Hystereze                              | `1–15 °C`               |  ✅   |     ✅     | `hystereze`                          | `number`                                    |
| Maximální teplota                      | teplota (`°C`)          |  ✅   |     🔒     | `maximalni_teplota`                  | Bezpečnostní limit — záměrně jen pro čtení  |
| Minimální teplota                      | `20–65 °C`              |  ✅   |     ✅     | `minimalni_teplota`                  | `number`                                    |

---

## 6. Alarmy a ochrany (kap. 8)

Alarmy a poruchy čidel se detekují z textu LCD displeje napříč všemi obrazovkami (s ochranou proti falešným hlášením v uživatelském i servisním menu) a publikují do entit `alarm`, `alarm_typ` (s JSON atributy `kovarson_panda/alarm_attributes`), `porucha_cidla` a `porucha_cidla_detail`. Hardwarový bit diody `ALARM` ve `status_bajt` zatím čeká na zachycení reálného alarmu.

| Alarm / porucha (dle manuálu)                       | Hláška na displeji                               | Stav | Poznámka                                                                                  |
|-----------------------------------------------------|--------------------------------------------------|:----:|-------------------------------------------------------------------------------------------|
| Přetopení kotle (> 90 °C) / havarijní termostat STB | `PŘETOPENÍ`                                      |  ✅  | `alarm` (`ON`), `alarm_typ` = Přetopení kotle (`overheat`)                                |
| Přehřátí kotle (80–90 °C)                           | `PŘEHŘÁTÍ`                                       |  ✅  | `alarm` (`ON`), `alarm_typ` = Přehřátí kotle (`overheating`)                              |
| Přehřátí podavače (zpětné prohoření)                | `TEPLOTA PODAVAČE`                               |  ✅  | `alarm` (`ON`), `alarm_typ` = Přehřátí podavače (`feeder_overheat`)                       |
| Pokles teploty / nedostatek paliva                  | `KLESÁ TEPLOTA`                                  |  ✅  | `alarm` (`ON`), `alarm_typ` = Pokles teploty / nedostatek paliva (`temp_drop`)            |
| Ochrana proti zamrznutí (< 5 °C)                    | `ZAMRZNUTÍ`                                      |  ✅  | `alarm` (`ON`), `alarm_typ` = Ochrana proti zamrznutí (`frost_protection`)                |
| Zablokovaný podavač / elektronická závlačka         | `ZÁVLAČKA` / blokace podavače                    |  ✅  | `alarm` (`ON`), `alarm_typ` = Zablokovaný podavač (závlačka) (`shear_pin`)                |
| Poruchy teplotních čidel (kap. 8.7)                 | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |  ✅  | `alarm` (`ON`), `porucha_cidla` (`ON`) a detail čidla v `porucha_cidla_detail`            |

---

## 7. Další možnosti rozšíření doplňku (HA / MQTT)

| Oblast                                       | Stav | Popis                                                                                                                                                                                   |
|----------------------------------------------|:----:|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Automatický / ruční jazyk entit (10 jazyků)  |  ✅  | Automatická detekce z Home Assistantu (`language: auto`) nebo ruční volba (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`) při zachování stejných `unique_id` i MQTT topiců |
| Živý náhled LCD displeje v HA                |  ✅  | Publikuje aktuální 4 řádky displeje do entity `lcd_displej` (JSON atributy `line_1..line_4`, `screen`, `is_main_screen`, `edit_mode`); na pozadí během auto-refresh se nepřepisuje |
| Nastavitelná adresa virtuálního displeje     |  ✅  | Volba adresy panelu (`panel_address`: `1`, `2` nebo `3`) v `config.yaml` s výpočtem paketů přes CRC-8 (`poly=0xD5`, reflected `0xAB`) |
| Kontrola CRC-8 příchozích RS485 rámců        |  ✅  | Přísné zahazování poškozených rámců zapnuto ve výchozím nastavení (`strict_crc: true`) + diagnostika `[DEBUG][CRC]` a záloha `strict_crc: false` |
| Nízká latence USB-RS485 (`1 ms`) a pojistky editace | ✅ | Automatické nastavení FTDI `latency_timer=1ms`, přesný `1×` stisk + `2× btn_idle` uvolnění a bezpečnostní `edit_mode` pojistky (okamžité zrušení přes `zpet` bez uložení) |
| Automatické načtení parametrů po startu      |  ✅  | Jednorázové spuštění cca 35 s po startu (`auto_read_params_on_start: true`)                                                           |
| Vícejazyčný parser displeje kotle            |  ✅  | Podpora menu, dnů, stavů, priority TUV a alarmů v `cs`, `sk`, `pl`, `en` a `de`                                                       |
| MQTT Availability (`LWT`)                    |  ✅  | Nastavení `online` / `offline` stavu zařízení v HA přes LWT i při výpadku komunikace na sériovém portu (> 60 s)                                                     |
| Přímý výběr `preset_mode` v entitě `climate` |  ✅  | Obsluha `cmd/preset_mode` s automatickým návratem domů, doklikáním na zvolený režim a detekcí cyklu                                                                 |
| Re-sync po restartu Home Assistantu          |  ✅  | Odběr `homeassistant/status` (`online`) obnoví Auto-Discovery i poslední publikované stavy a dostupnost                                                             |
| Web UI přes HA Ingress                       |  ✅  | Fotorealistický živý čelní panel jednotky Kovarson Panda (podsvícený 4řádkový LCD s barvami normální/edit/alarm, červený 7segmentový teploměr `°C`, 6 modrých + 2 červené LED s ikonami, 6 klikacích tlačítek vč. ikon ručního ovládání) (`enable_web_ui: true`) |
| Fotorealistická Lovelace karta (`kovarson-panda-card.js`) | ✅ | Stejný fotorealistický čelní panel pro libovolný HA dashboard (i mobilní aplikace a Nabu Casa, automatické vyhledání entit ve všech 10 jazycích, ke stažení z `/api/card.js`) |
| Síťový RS485 převodník (`serial_url`)        |  ✅  | Podpora `socket://host:port` a `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, ser2net) bez dalších závislostí                                           |
| Diagnostika operací a CRC-8                  |  ✅  | Senzory `stav_operace` (vč. **Čekání na :00**) a `rs485_kvalita` (%) s JSON atributy (`tx_packets_sent`, `tx_stale_skips`); zápis `VYP` přes `select` (`°C`) i `0 = VYP` (`number`) |
| Volitelný `water_heater` a vlastní název TUV |  ✅  | Opt-in `enable_water_heater` (výchozí `false`) a `tuv_sensor_name` (např. *Teplota radiátorů*) pro uživatele se vstupem TUV využitým k jinému účelu                |
| Blueprinty automatizací                      |  ✅  | Připravené šablony v `blueprints/automation/`: notifikace alarmů (`alarm_notification.yaml`) a ekvitermní regulace `Tzad` (`equithermal_curve.yaml`)                |

---

> [!TIP]
> **Shrnutí (co zbývá z manuálu):** V podstatě už jsou pokryty všechny senzory, alarmy, hlavní menu (13/13 čtení i zápis), servisní menu (18/18 čtení, 15/18 zápis; 3 bezpečnostní/jazykové položky záměrně jen pro čtení), ruční ovládání (kap. 5.3), synchronizace času na `:00`, živý panel i Lovelace karta. Ze zásadních funkcí zbývají pouze:
> - **Týdenní kalendář `KAL`** (kap. 9.2),
> - živé potvrzení hardwarového bitu **`ALARM` LED (`0x80`)** při skutečném alarmu.
