<div align="center">

<img height="72" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Pokrytí funkcí řídicí jednotky Kovarson Panda

**Porovnání aktuální verze doplňku oproti kompletní specifikaci z oficiálního manuálu řídicí jednotky PANDA.**

[![Zpět na README](https://img.shields.io/badge/Zp%C4%9Bt-README.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.md)
[![Verze doplňku](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

**Čeština** | [English](FEATURES.en.md)

</div>

---

**Legenda:** ✅ Plně pokryto &nbsp;|&nbsp; 🟡 Částečně pokryto &nbsp;|&nbsp; ❌ Zatím nepokryto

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
| **Čerpadlo TUV**                     |  ✅  | `cerpadlo_tuv` (`status_byte & 0x08`)        | Čeká na finální potvrzení bitu na reálném kotli (dle pořadí v manuálu kap. 1.4.2) |
| **Čerpadlo podlahového topení**      |  ✅  | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Čeká na finální potvrzení bitu na reálném kotli (dle pořadí v manuálu kap. 1.4.2) |
| **Cirkulační čerpadlo**              |  ✅  | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Čeká na finální potvrzení bitu na reálném kotli (dle pořadí v manuálu kap. 1.4.2) |
| **Pokojový termostat** (`TERMOSTAT`) |  ✅  | `pokojovy_termostat` (`status_byte & 0x40`)  | Hardwarově ověřená signalizace dosažení teploty v místnosti                       |
| **Výstražná dioda `ALARM`**          |  ✅  | `alarm_dioda` (`status_byte & 0x80`)         | Kombinováno s LCD alarmy do entity `alarm` (čeká na finální potvrzení na reálném kotli) |

*(Surová hodnota stavového bajtu je dostupná v diagnostické entitě `status_bajt` pro další analýzu zbývajících bitů.)*

---

## 3. Ovládání a pracovní režimy (kap. 1.4.1, 5, 9)

| Funkce (dle manuálu)                                                 | Stav | Implementace                                                             | Poznámka                                                                                                                 |
|----------------------------------------------------------------------|:----:|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| Emulace 6 fyzických tlačítek panelu                                  |  ✅  | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Vysílání v časovém slotu 3. virtuálního displeje (adresa `02`)                                                           |
| Zapnutí / vypnutí kotle (podavač + ventilátor)                       |  ✅  | Tlačítko `zap_vyp` i `climate` (`off` / `heat`)                          | Včetně kontroly aktuálního stavu a 2s ochranné prodlevy                                                                  |
| Přepínání pracovního režimu (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |  ✅  | Tlačítko `zmena_rezimu` i `climate` (`preset_mode`)                    | Přímý výběr režimu (`cmd/preset_mode`) automaticky dokliká na požadovaný režim včetně detekce nedostupného režimu        |
| Nastavení požadované teploty kotle (`Tzad`) přímo z HA               |  ✅  | `climate` (`+/-`, `35–90 °C`) i `number` (`pozadovana_teplota_kotle_ut`) | Gated volbou `allow_parameter_write: true`; LCD-ověřený zápis po krocích, blokován při aktivním alarmu                |
| Úprava parametrů hlavního menu přímo z HA                            |  ✅  | 13 konfiguračních `number` entit (`cmd/set_<param>`)                    | Gated volbou `allow_parameter_write: true`; kontrola mezí, titulku stránky i blikající editace                        |
| Ruční ovládání / podávání (kap. 5.3)                                 |  ❌  | —                                                                        | Chybí dedikované přepínače/makro pro ruční spuštění podavače, ventilátoru (+ otáček) a čerpadla ÚT                       |
| Nastavení týdenního kalendáře (`KAL`, kap. 9.2)                      |  ❌  | —                                                                        | Čtení ani úprava 24hodinového programu na 7 dní (korekce + čerpadla TUV/C/P) není pokryta                                |
| Nastavení hodin a data kotle z HA (kap. 5.7)                         |  ✅  | `odchylka_casu_kotle`, tlačítko `synchronizovat_cas`                     | Ruční i automatická synchronizace (hodiny → minuty → den, `auto_time_sync_threshold_minutes`, cooldown 6 h, bez alarmu) |
| Priorita TUV (`PRIOR. Ttuv`, kap. 6.2.1)                             |  🟡  | `priorita_tuv`                                                           | Indikace aktivní priority TUV na displeji je parsována; přepínání priority z HA zatím není implementováno                |
| Obnovení výrobního nastavení (kap. 10.1)                             |  ❌  | —                                                                        | Záměrně bez samostatného tlačítka kvůli riziku nechtěného resetu                                                         |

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
> U všech 5 parametrů, které manuál dovoluje přepnout na `Vyp` (`teplota zapnutí čerpadla ÚT`, `teplota vypnutí čerpadla TUV`,
`doba podávání`, `násobek podávání`, `doba profouknutí ventilátoru`), parser korektně zpracovává vypnutý stav (`VYP` / `OFF` / `WYŁ` / `AUS` / `KI`):
pro doby a násobek vrací `0`, pro `teplota_zapnuti_cerpadla_ut` vrací `"None"` (v HA `unknown`) a pro `teplota_vypnuti_cerpadla_tuv` lokalizovaný štítek `VYP`.

---

## 5. Servisní menu (kap. 4.2, 10.2)

Ze sekce **Servisní nastavení** doplněk aktuálně vyčítá pouze **verzi firmware** (`verze_fw`). Samotné položky uvnitř
servisního menu zatím nejsou čteny ani upravovány:

| Skupina servisních parametrů | Čtení | Zápis z HA | Položky dle manuálu                                                                                                             |
|------------------------------|:-----:|:----------:|---------------------------------------------------------------------------------------------------------------------------------|
| Limity a regulace kotle      |  ❌   |     ❌     | `jazyk`, `minimální teplota` (35–55 °C), `maximální teplota` (60–90 °C), `hystereze` (1–5 °C)                                   |
| Ventilátor (atypické typy)   |  ❌   |     ❌     | `min. výkon ventilátoru` (20–70 %), `max. výkon ventilátoru` (20–70 %)                                                          |
| Bezpečnost a dohořívání      |  ❌   |     ❌     | `čas zjištění nedostatku paliva`, `teplota podavače – ALARM`, `přesypání paliva`, `doba topení`, `doba uhasínání`               |
| Čerpadla a termostat         |  ❌   |     ❌     | `čas vypnutí čerpadla` (režim `TERM`), `priorita TUV`, zapínací/vypínací teploty čerpadla `TUV`, `cirkulačního` a `podlahového` |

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
| Živý náhled LCD displeje v HA                |  ✅  | Publikuje aktuální 4 řádky displeje do entity `lcd_displej` (JSON atributy `line_1..line_4`, `screen`, `is_main_screen`); na pozadí během auto-refresh se nepřepisuje |
| Nastavitelná adresa virtuálního displeje     |  ✅  | Volba adresy panelu (`panel_address`: `1`, `2` nebo `3`) v `config.yaml` s výpočtem paketů přes CRC-8 (`poly=0xD5`, reflected `0xAB`) |
| Kontrola CRC-8 příchozích RS485 rámců        |  ✅  | Pasivní diagnostika `[DEBUG][CRC]` i volitelné přísné zahazování poškozených rámců (`strict_crc: true`)                              |
| Automatické načtení parametrů po startu      |  ✅  | Jednorázové spuštění cca 35 s po startu (`auto_read_params_on_start: true`)                                                           |
| Vícejazyčný parser displeje kotle            |  ✅  | Podpora menu, dnů, stavů, priority TUV a alarmů v `cs`, `sk`, `pl`, `en` a `de`                                                       |
| MQTT Availability (`LWT`)                    |  ✅  | Nastavení `online` / `offline` stavu zařízení v HA přes LWT i při výpadku komunikace na sériovém portu (> 60 s)                                                     |
| Přímý výběr `preset_mode` v entitě `climate` |  ✅  | Obsluha `cmd/preset_mode` s automatickým návratem domů, doklikáním na zvolený režim a detekcí cyklu                                                                 |
| Re-sync po restartu Home Assistantu          |  ✅  | Odběr `homeassistant/status` (`online`) obnoví Auto-Discovery i poslední publikované stavy a dostupnost                                                             |
| Web UI přes HA Ingress                       |  ✅  | Vestavěný živý virtuální panel kotle (LCD, 8 LED, akce, parametry) a záložka Diagnostika RS485 (`enable_web_ui: true`) s kopírováním LCD logu a JSON exportem       |
| Síťový RS485 převodník (`serial_url`)        |  ✅  | Podpora `socket://host:port` a `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, ser2net) bez dalších závislostí                                           |
| Diagnostika operací a CRC-8                  |  ✅  | Senzory `stav_operace` a `rs485_kvalita` (%) s JSON atributy; zápis stavu `VYP` (`0` / `OFF`) pro všech 5 podporovaných parametrů menu                              |
| Volitelný `water_heater` a vlastní název TUV |  ✅  | Opt-in `enable_water_heater` (výchozí `false`) a `tuv_sensor_name` (např. *Teplota radiátorů*) pro uživatele se vstupem TUV využitým k jinému účelu                |
| Blueprinty automatizací                      |  ✅  | Připravené šablony v `blueprints/automation/`: notifikace alarmů (`alarm_notification.yaml`) a ekvitermní regulace `Tzad` (`equithermal_curve.yaml`)                |
