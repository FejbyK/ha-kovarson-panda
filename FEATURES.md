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
| **Podavač**                          |  ✅  | `podavac` (`status_byte & 0x01`)    | Binární senzor běhu podavače uhlí                              |
| **Ventilátor**                       |  ✅  | `ventilator` (`status_byte & 0x02`) | Binární senzor běhu ventilátoru                                |
| **Čerpadlo ÚT**                      |  ✅  | `cerpadlo` (`status_byte & 0x04`)   | Binární senzor běhu oběhového čerpadla ÚT                      |
| **Čerpadlo TUV**                     |  ❌  | —                                   | Zbývající bity `status_bajt` zatím nejsou dekódovány           |
| **Čerpadlo podlahového topení**      |  ❌  | —                                   | Zbývající bity `status_bajt` zatím nejsou dekódovány           |
| **Cirkulační čerpadlo**              |  ❌  | —                                   | Zbývající bity `status_bajt` zatím nejsou dekódovány           |
| **Pokojový termostat** (`TERMOSTAT`) |  ❌  | —                                   | Signalizace dosažení teploty v místnosti zatím není dekódována |
| **Výstražná dioda `ALARM`**          |  ❌  | —                                   | Zatím není dekódována jako samostatný `binary_sensor`          |

*(Surová hodnota stavového bajtu je dostupná v diagnostické entitě `status_bajt` pro další analýzu zbývajících bitů.)*

---

## 3. Ovládání a pracovní režimy (kap. 1.4.1, 5, 9)

| Funkce (dle manuálu)                                                 | Stav | Implementace                                                             | Poznámka                                                                                                                 |
|----------------------------------------------------------------------|:----:|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| Emulace 6 fyzických tlačítek panelu                                  |  ✅  | `sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp` | Vysílání v časovém slotu 3. virtuálního displeje (adresa `02`)                                                           |
| Zapnutí / vypnutí kotle (podavač + ventilátor)                       |  ✅  | Tlačítko `zap_vyp` i `climate` (`off` / `heat`)                          | Včetně kontroly aktuálního stavu a 2s ochranné prodlevy                                                                  |
| Přepínání pracovního režimu (`NOR` / `D/N` / `EKO` / `KAL` / `TERM`) |  🟡  | Tlačítko `zmena_rezimu`                                                  | Cyklické přepínání tlačítkem funguje; přímý výběr konkrétního režimu přes `climate` (`preset_mode`) ještě není obsloužen |
| Nastavení požadované teploty kotle (`Tzad`) přímo z HA               |  ❌  | —                                                                        | Entita `climate` zatím nepodporuje změnu cílové teploty (`+/-`) ani samostatná `number` entita                           |
| Úprava parametrů hlavního menu přímo z HA                            |  ❌  | —                                                                        | Aktuálně podporováno pouze hromadné čtení, nikoliv zápis hodnot                                                          |
| Ruční ovládání / podávání (kap. 5.3)                                 |  ❌  | —                                                                        | Chybí dedikované přepínače/makro pro ruční spuštění podavače, ventilátoru (+ otáček) a čerpadla ÚT                       |
| Nastavení týdenního kalendáře (`KAL`, kap. 9.2)                      |  ❌  | —                                                                        | Čtení ani úprava 24hodinového programu na 7 dní (korekce + čerpadla TUV/C/P) není pokryta                                |
| Nastavení hodin a data kotle z HA (kap. 5.7)                         |  ❌  | —                                                                        | Např. automatická synchronizace času po výpadku napájení > 48 h                                                          |
| Priorita TUV (`PRIOR. Ttuv`, kap. 6.2.1)                             |  ❌  | —                                                                        | Indikace aktivní priority TUV na displeji ani její přepínání není samostatně parsováno                                   |
| Obnovení výrobního nastavení (kap. 10.1)                             |  ❌  | —                                                                        | Záměrně bez samostatného tlačítka kvůli riziku nechtěného resetu                                                         |

---

## 4. Parametry hlavního menu (kap. 4.1, 10.1)

Všech **13 konfiguračních parametrů** z hlavního menu jednotky PANDA je pokryto pro **čtení** makrem **Načíst parametry
kotle** (případně pasivně při ručním procházení menu); **zápis z HA** zatím implementován není.

| Parametr v menu kotle                 | Rozsah dle manuálu | Čtení | Zápis z HA | Entita v doplňku               |
|---------------------------------------|--------------------|:-----:|:----------:|--------------------------------|
| Požadovaná teplota kotle ÚT           | `35–90 °C`         |  ✅   |     ❌     | `pozadovana_teplota_kotle_ut`  |
| Noční korekce                         | `-10 až +10 °C`    |  ✅   |     ❌     | `nocni_korekce`                |
| Ekonomická korekce                    | `0 až -10 °C`      |  ✅   |     ❌     | `ekonomicka_korekce`           |
| Teplota zapnutí čerpadla ÚT           | `Vyp / 25–70 °C`   |  ✅   |     ❌     | `teplota_zapnuti_cerpadla_ut`  |
| Teplota vypnutí čerpadla TUV          | `Vyp / °C`         |  ✅   |     ❌     | `teplota_vypnuti_cerpadla_tuv` |
| Doba podávání                         | `Vyp / 1–205 s`    |  ✅   |     ❌     | `doba_podavani`                |
| Doba mezi podáváním                   | `1–150 s`          |  ✅   |     ❌     | `doba_mezi_podavanim`          |
| Násobek podávání (v dozoru)           | `Vyp / 1–20`       |  ✅   |     ❌     | `nasobek_podavani`             |
| Doba profouknutí ventilátoru          | `Vyp / 5–59 s`     |  ✅   |     ❌     | `doba_profouknuti_ventilatoru` |
| Doba přestávky ventilátoru            | `1–99 min`         |  ✅   |     ❌     | `doba_prestavky_ventilatoru`   |
| Otáčky ventilátoru                    | `10–100 %`         |  ✅   |     ❌     | `otacky_ventilatoru`           |
| Otáčky ventilátoru v dozoru           | `10–100 %`         |  ✅   |     ❌     | `otacky_ventilatoru_dozor`     |
| Teplota vypnutí jednotky / regulátoru | `25–35 °C`         |  ✅   |     ❌     | `teplota_vypnuti_regulatoru`   |

> [!NOTE]
> U parametrů, které manuál dovoluje přepnout na `Vyp` (`teplota zapnutí čerpadla ÚT`, `doba podávání`,
`násobek podávání`, `doba profouknutí ventilátoru`), parser aktuálně zpracovává textovou hodnotu `VYP` jen u
`teplota_vypnuti_cerpadla_tuv`; u ostatních očekává číselnou hodnotu.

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

| Alarm / porucha (dle manuálu)                       | Hláška na displeji                               | Stav | Poznámka                                                                                         |
|-----------------------------------------------------|--------------------------------------------------|:----:|--------------------------------------------------------------------------------------------------|
| Přetopení kotle (> 90 °C) / havarijní termostat STB | `PŘETOPENÍ`                                      |  🟡  | Může se propsat jen jako text v `stav_kotle`, chybí samostatný `binary_sensor` / alarmový senzor |
| Přehřátí kotle (80–90 °C)                           | `PŘEHŘÁTÍ`                                       |  🟡  | Viz výše – chybí vyhrazená alarmová entita pro notifikace v HA                                   |
| Přehřátí podavače (zpětné prohoření)                | `TEPLOTA PODAVAČE`                               |  🟡  | Viz výše – lze zatím hlídat jen vlastní automatizací nad `teplota_podavace`                      |
| Pokles teploty / nedostatek paliva                  | `KLESÁ TEPLOTA`                                  |  🟡  | Chybí samostatný alarmový `binary_sensor`                                                        |
| Ochrana proti zamrznutí (< 5 °C)                    | `ZAMRZNUTÍ`                                      |  🟡  | Chybí samostatný alarmový `binary_sensor`                                                        |
| Poruchy teplotních čidel (kap. 8.7)                 | `VADNÉ ú.t.`, `Tpdl.`, `Tcir.`, `Ttuv.`, `Tpod.` |  ❌  | Chybí vyhrazená detekce a diagnostický senzor poruchy konkrétního čidla                          |

---

## 7. Další možnosti rozšíření doplňku (HA / MQTT)

| Oblast                                       | Stav | Popis                                                                                                                                                                                   |
|----------------------------------------------|:----:|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Automatický / ruční jazyk entit (10 jazyků)  |  ✅  | Automatická detekce z Home Assistantu (`language: auto`) nebo ruční volba (`cs`, `sk`, `en`, `pl`, `de`, `hu`, `ru`, `uk`, `it`, `fr`) při zachování stejných `unique_id` i MQTT topiců |
| Živý náhled LCD displeje v HA                |  ❌  | Publikování aktuálních 4 řádků displeje jako textové entity pro snadnou orientaci při dálkovém mačkání tlačítek                                                                         |
| Nastavitelná adresa virtuálního displeje     |  ❌  | Volba adresy panelu (`1`, `2` nebo `3`) v `config.yaml` místo napevno nastavené adresy `02`                                                                                             |
| MQTT Availability (`LWT`)                    |  ✅  | Nastavení `online` / `offline` stavu zařízení v HA přes LWT i při výpadku komunikace na sériovém portu (> 60 s)                                                                         |
| Přímý výběr `preset_mode` v entitě `climate` |  ❌  | Doplnění obsluhy `cmd/preset_mode` automatickým doklikáním na zvolený pracovní režim                                                                                                    |
