<div align="center">

<img height="72" alt="Logo Kovarson" src="kovarson_panda/logo.png" />

# Pokrytí funkcí řídicí jednotky Kovarson Panda

Porovnání toho, co doplněk aktuálně podporuje, oproti oficiálnímu manuálu řídicí jednotky PANDA.

[![Zpět na README](https://img.shields.io/badge/Zp%C4%9Bt-README.md-DF0023?style=for-the-badge&labelColor=1F1F1F)](README.md)
[![Verze doplňku](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](kovarson_panda/config.yaml)

**Čeština** | [English](FEATURES.en.md)

</div>

---

**Legenda:** ✅ Pokryto &nbsp;|&nbsp; 🟡 Částečně &nbsp;|&nbsp; ❌ Nepokryto &nbsp;|&nbsp; 🔒 Záměrně jen pro čtení /
zakázáno (bezpečnost)

---

## 1. Teplotní čidla a základní hodnoty

| Funkce (dle manuálu)                                                           | Stav | Entita v doplňku                       | Poznámka                                                 |
|--------------------------------------------------------------------------------|:----:|----------------------------------------|----------------------------------------------------------|
| Teplota kotle ÚT                                                               |  ✅  | `teplota_kotle`                        | Čte se nepřetržitě z řádku `04` na všech obrazovkách     |
| Požadovaná teplota kotle (`Tzad`)                                              |  ✅  | `zadana_teplota`                       | Čteno z hlavní obrazovky                                 |
| Teplota bojleru TUV (`Ttuv`)                                                   |  ✅  | `teplota_tuv`                          | Přes makro **Načíst ostatní teploty** i automaticky      |
| Teplota podavače (`Tpod`)                                                      |  ✅  | `teplota_podavace`                     | Přes makro **Načíst ostatní teploty** i automaticky      |
| Teplota cirkulace (`Tcir`)                                                     |  ✅  | `teplota_cirkulace`                    | Přes makro **Načíst ostatní teploty** i automaticky      |
| Teplota podlahového topení (`Tpdl`)                                            |  ✅  | `teplota_podlahovky`                   | Přes makro **Načíst ostatní teploty** i automaticky      |
| Provozní stav kotle (`VYPNUTÝ`, `TOPENÍ`, `REGULACE`, `DOZOR`, `UHASÍNÁNÍ`, …) |  ✅  | `stav_kotle`, `kotel_zapnuty`          | Promítá se i do stavu entity `climate`                   |
| Pracovní režim (`NOR`, `D/N`, `EKO`, `KAL`, `TERM`)                            |  ✅  | `rezim`, `rezim_kod`                   | Přeložený název režimu i surový kód                      |
| Hodiny, den v týdnu a verze firmware                                           |  ✅  | `cas_kotle`, `den_v_tydnu`, `verze_fw` | Čas z hlavní obrazovky, den a verze FW při průchodu menu |

---

## 2. Stavové diody panelu (kap. 1.4.2)

| Kontrolka na panelu                  | Stav | Entita / bit                                 | Poznámka                                                                           |
|--------------------------------------|:----:|----------------------------------------------|------------------------------------------------------------------------------------|
| **Podavač paliva**                   |  ✅  | `podavac` (`status_byte & 0x01`)             | Ověřeno na kotli                                                                   |
| **Ventilátor**                       |  ✅  | `ventilator` (`status_byte & 0x02`)          | Ověřeno na kotli                                                                   |
| **Čerpadlo ÚT**                      |  ✅  | `cerpadlo` (`status_byte & 0x04`)            | Ověřeno na kotli                                                                   |
| **Čerpadlo TUV**                     |  ✅  | `cerpadlo_tuv` (`status_byte & 0x08`)        | Pozorováno při půlnočním protočení čerpadel (`0:00`, `0x24 → 0x2c → 0x3c`)         |
| **Čerpadlo podlahového topení**      |  ✅  | `cerpadlo_podlahovky` (`status_byte & 0x10`) | Pozorováno při půlnočním protočení čerpadel (`0:00`, `0x2c → 0x3c`)                |
| **Cirkulační čerpadlo**              |  ✅  | `cerpadlo_cirkulace` (`status_byte & 0x20`)  | Pozorováno při půlnočním protočení čerpadel (`0:00`, `0x04 → 0x24`)                |
| **Pokojový termostat** (`TERMOSTAT`) |  ✅  | `pokojovy_termostat` (`status_byte & 0x40`)  | Ověřeno na kotli (dosažena teplota v místnosti)                                    |
| **Výstražná dioda `ALARM`**          |  ✅  | `alarm_dioda` (`status_byte & 0x80`)         | Kombinováno s LCD alarmy do entity `alarm`; čeká na potvrzení při skutečném alarmu |

Surový stavový bajt je pro diagnostiku dostupný také v senzoru `status_bajt`.

---

## 3. Ovládání a pracovní režimy (kap. 1.4.1, 5, 9)

| Funkce (dle manuálu)                                                 | Stav | Implementace                                                                                        | Poznámka                                                                                                         |
|----------------------------------------------------------------------|:----:|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------|
| Emulace 6 tlačítek panelu                                            |  ✅  | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp`                            | Zapíná se přes `allow_raw_buttons: true`; adresa panelu `1–3` (výchozí `2`)                                      |
| Zapnutí / vypnutí kotle (podavač + ventilátor)                       |  ✅  | `zap_vyp` i `climate` (`off` / `heat`)                                                              | Kontroluje aktuální stav a má 5s ochrannou prodlevu vypínače                                                     |
| Přepínání pracovního režimu (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |  ✅  | `zmena_rezimu` i `climate` (`preset_mode`)                                                          | Přímá volba režimu sama dokliká na cíl a pozná, když režim není povolený                                         |
| Nastavení požadované teploty kotle (`Tzad`)                          |  ✅  | `climate` (`35–90 °C`) i `pozadovana_teplota_kotle_ut`                                              | Vyžaduje `allow_parameter_write: true`; v režimech `D/N`, `EKO` a `KAL` počítá s korekcemi; blokováno při alarmu |
| Úprava parametrů hlavního menu                                       |  ✅  | `11` `number` + `2` `select` (`VYP / °C`) entit                                                     | Vyžaduje `allow_parameter_write: true`; každý krok se ověřuje přímo z LCD                                        |
| Ruční ovládání / podávání (kap. 5.3)                                 |  ✅  | `rucni_ovladani`, `rucni_podavac`, `rucni_ventilator`, `rucni_cerpadlo`, `rucni_otacky_ventilatoru` | Zapíná se přes `allow_manual_control: true`; stavy z reálných LED bitů, blokováno při alarmu, ukončení přes `OK` |
| Týdenní kalendář (`KAL`, kap. 9.2)                                   |  ❌  | —                                                                                                   | Čtení ani editace 24hodinového programu na 7 dní zatím není implementovaná                                       |
| Nastavení hodin a dne kotle (kap. 5.7)                               |  ✅  | `odchylka_casu_kotle`, tlačítko `synchronizovat_cas`                                                | Ruční i automatická synchronizace s uložením přesně na `:00` (stav *Čekání na :00*)                              |
| Priorita TUV (`PRIOR. Ttuv`, kap. 6.2.1)                             |  ✅  | `priorita_tuv` + `priorita_tuv_nastaveni` (`switch`)                                                | Živá indikace z hlavní obrazovky + čtení a zápis nastavení v servisním menu                                      |
| Obnovení výrobního nastavení (kap. 10.1)                             |  🔒  | —                                                                                                   | Záměrně bez samostatného tlačítka kvůli riziku nechtěného resetu                                                 |

---

## 4. Parametry hlavního menu (kap. 4.1, 10.1)

Všech 13 položek hlavního menu se čte po startu (`auto_read_params_on_start: true`), makrem **Načíst parametry kotle**
nebo pasivně při ručním procházení. Po zapnutí `allow_parameter_write: true` lze všechny i měnit s ověřením na displeji.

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
> Z pěti položek, které jdou nastavit na `Vyp`, jsou oba teplotní parametry čerpadel (`teplota_zapnuti_cerpadla_ut` a
`teplota_vypnuti_cerpadla_tuv`) vystavené jako `select` s volbami `VYP` a konkrétními stupni `°C`. Zbylé tři
(`doba_podavani`, `nasobek_podavani`, `doba_profouknuti_ventilatoru`) používají `number`, kde `0 = VYP`.

---

## 5. Servisní menu (kap. 4.2, 10.2)

Všech 18 položek podmenu **Servisní nastavení** (ověřeno na firmware `v2.22c`) se čte ručním tlačítkem **Načíst servisní
parametry** nebo pasivně při procházení. Pokud by jiná verze firmware chtěla PIN, makro to pozná a vrátí se domů. Zápis
15 provozních položek se povoluje zvlášť volbou `allow_service_write: true`; bezpečnostní limity a jazyk zůstávají vždy
jen pro čtení.

| Parametr v servisním menu             | Rozsah / typ      | Čtení | Zápis z HA | Entita v doplňku                      | Poznámka                            |
|---------------------------------------|-------------------|:-----:|:----------:|---------------------------------------|-------------------------------------|
| Jazyk kotle                           | výběr jazyka      |  ✅   |     🔒     | `servis_jazyk`                        | Záměrně jen pro čtení               |
| Teplota zapnutí čerpadla TUV          | `VYP / 20–80 °C`  |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_tuv`        | `select` (`VYP`, `20 °C` … `80 °C`) |
| Teplota zapnutí čerpadla podlahovky   | `VYP / 20–80 °C`  |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_podlahovky` | `select` (`VYP`, `20 °C` … `80 °C`) |
| Teplota zapnutí cirkulačního čerpadla | `VYP / 20–80 °C`  |  ✅   |     ✅     | `teplota_zapnuti_cerpadla_cirkulace`  | `select` (`VYP`, `20 °C` … `80 °C`) |
| Teplota vypnutí čerpadla podlahovky   | `VYP / 20–80 °C`  |  ✅   |     ✅     | `teplota_vypnuti_cerpadla_podlahovky` | `select` (`VYP`, `20 °C` … `80 °C`) |
| Teplota vypnutí cirkulačního čerpadla | `VYP / 20–80 °C`  |  ✅   |     ✅     | `teplota_vypnuti_cerpadla_cirkulace`  | `select` (`VYP`, `20 °C` … `80 °C`) |
| Doba uhasínání                        | `VYP / 1–24 h`    |  ✅   |     ✅     | `doba_uhasinani`                      | `number` (`0 = VYP`)                |
| Doba topení                           | `VYP / 1–24 h`    |  ✅   |     ✅     | `doba_topeni`                         | `number` (`0 = VYP`)                |
| Doba přesypávání paliva               | `VYP / 1–60 min`  |  ✅   |     ✅     | `doba_presypavani_paliva`             | `number` (`0 = VYP`)                |
| Teplota podavače – alarm              | teplota (`°C`)    |  ✅   |     🔒     | `teplota_podavace_alarm`              | Bezpečnostní limit – jen pro čtení  |
| Priorita TUV (nastavení)              | `ANO / NE`        |  ✅   |     ✅     | `priorita_tuv_nastaveni`              | `switch`                            |
| Čas vypnutí čerpadla (režim `TERM`)   | `VYP / 1–60 min`  |  ✅   |     ✅     | `cas_vypnuti_cerpadla`                | `number` (`0 = VYP`)                |
| Čas nedostatku paliva                 | `VYP / 1–240 min` |  ✅   |     ✅     | `cas_nedostatku_paliva`               | `number` (`0 = VYP`)                |
| Maximální výkon ventilátoru           | `1–100`           |  ✅   |     ✅     | `maximalni_vykon_ventilatoru`         | `number`                            |
| Minimální výkon ventilátoru           | `1–100`           |  ✅   |     ✅     | `minimalni_vykon_ventilatoru`         | `number`                            |
| Hystereze                             | `1–15 °C`         |  ✅   |     ✅     | `hystereze`                           | `number`                            |
| Maximální teplota                     | teplota (`°C`)    |  ✅   |     🔒     | `maximalni_teplota`                   | Bezpečnostní limit – jen pro čtení  |
| Minimální teplota                     | `20–65 °C`        |  ✅   |     ✅     | `minimalni_teplota`                   | `number`                            |

---

## 6. Alarmy a ochrany (kap. 8)

Alarmy a poruchy čidel se čtou z textu LCD napříč obrazovkami (s filtrováním položek uživatelského, servisního i ručního
menu, aby nevznikaly falešné poplachy) a publikují se do `alarm`, `alarm_typ`, `porucha_cidla` a `porucha_cidla_detail`.
Hardwarový bit diody `ALARM` (`0x80`) zatím čeká na ověření na reálném alarmu.

| Alarm / porucha (dle manuálu)                       | Hláška na displeji                               | Stav | Entita / hodnota                                                           |
|-----------------------------------------------------|--------------------------------------------------|:----:|----------------------------------------------------------------------------|
| Přetopení kotle (> 90 °C) / havarijní termostat STB | `PŘETOPENÍ`                                      |  ✅  | `alarm` (`ON`), `alarm_typ` = Přetopení kotle (`overheat`)                 |
| Přehřátí kotle (80–90 °C)                           | `PŘEHŘÁTÍ`                                       |  ✅  | `alarm` (`ON`), `alarm_typ` = Přehřátí kotle (`overheating`)               |
| Přehřátí podavače (zpětné prohoření)                | `TEPLOTA PODAVAČE`                               |  ✅  | `alarm` (`ON`), `alarm_typ` = Přehřátí podavače (`feeder_overheat`)        |
| Pokles teploty / nedostatek paliva                  | `KLESÁ TEPLOTA`                                  |  ✅  | `alarm` (`ON`), `alarm_typ` = Pokles teploty (`temp_drop`)                 |
| Ochrana proti zamrznutí (< 5 °C)                    | `ZAMRZNUTÍ`                                      |  ✅  | `alarm` (`ON`), `alarm_typ` = Ochrana proti zamrznutí (`frost_protection`) |
| Zablokovaný podavač / elektronická závlačka         | `ZÁVLAČKA` / blokace podavače                    |  ✅  | `alarm` (`ON`), `alarm_typ` = Zablokovaný podavač (`shear_pin`)            |
| Poruchy teplotních čidel (kap. 8.7)                 | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |  ✅  | `alarm` (`ON`), `porucha_cidla` (`ON`), detail v `porucha_cidla_detail`    |

---

## 7. Integrace s Home Assistantem a MQTT

| Funkce                                    | Stav | Popis                                                                                                                                                                       |
|-------------------------------------------|:----:|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Jazyk entit (10 jazyků)                   |  ✅  | `language: auto` přebírá jazyk z HA (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`), `unique_id` a MQTT topicy zůstávají stejné                                |
| Vícejazyčný parser displeje kotle         |  ✅  | Rozumí textům menu, dnům, stavům, prioritě TUV i alarmům v `cs`, `sk`, `pl`, `en` a `de`                                                                                    |
| Živý náhled LCD v HA                      |  ✅  | Senzor `lcd_displej` s atributy `line_1..line_4`, `screen`, `is_main_screen` a `edit_mode`; během automatických maker na pozadí neproblikává                                |
| Virtuální panel (Ingress Web UI)          |  ✅  | Čelní panel kotle přímo v postranním menu HA (`enable_web_ui: true`) se světlým/tmavým pozadím podle motivu HA                                                              |
| Lovelace karta (`kovarson-panda-card.js`) |  ✅  | Stejný čelní panel na libovolný dashboard (funguje i v mobilní aplikaci a přes Nabu Casa); automatická instalace a registrace zdroje při startu (`auto_install_card: true`) |
| Nastavitelná adresa panelu a CRC-8        |  ✅  | Volba `panel_address` (`1–3`) a kontrola příchozích rámců `strict_crc: true` (s možností vypnout pro jiné revize firmware)                                                  |
| Nízká latence USB a pojistky editace      |  ✅  | Automatické nastavení FTDI `latency_timer=1ms`, 1× stisk + 2× uvolnění a okamžité zrušení přes `BACK` při nechtěném vstupu do editace                                       |
| Síťový RS485 převodník (`serial_url`)     |  ✅  | Podpora `socket://host:port` a `rfc2217://host:port` (Waveshare RS485 TO ETH, Elfin EW11, `ser2net`)                                                                        |
| Dostupnost (LWT) a obnova po restartu HA  |  ✅  | Přepne na `offline` po 60 s bez rámců z RS485; po `homeassistant/status` (`online`) znovu odešle discovery a poslední stavy                                                 |
| Diagnostika operací a kvality linky       |  ✅  | Senzory `stav_operace` a `rs485_kvalita` (% CRC-8 za posledních 200 rámců + počítadla TX)                                                                                   |
| Volitelný `water_heater` a vlastní TUV    |  ✅  | Opt-in `enable_water_heater` a `tuv_sensor_name` pro případy, kdy se čidlo TUV používá pro jiný okruh                                                                       |
| Blueprinty automatizací                   |  ✅  | Šablony v `blueprints/automation/` pro notifikaci alarmů a ekvitermní regulaci `Tzad`                                                                                       |

---

### Co zbývá z manuálu

- **Týdenní kalendář `KAL`** (kap. 9.2) – čtení a úprava 7denního časového programu.
- **Živé ověření bitu `ALARM` LED (`0x80`)** při skutečném alarmu na kotli.
