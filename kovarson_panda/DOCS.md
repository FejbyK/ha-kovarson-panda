# Kovarson Panda

Doplněk propojuje řídicí jednotku kotle **Kovarson Panda** přes sběrnici **RS485** s **MQTT** brokerem a vytváří entity
v Home Assistantu pomocí MQTT Auto-Discovery.

---

## Základní nastavení

1. Připojte **USB–RS485 převodník** (ideálně galvanicky izolovaný) na datové svorky `INFO+` a `INFO−` kotle nebo
   dálkového panelu (`57600 baud`). Při použití síťového převodníku RS485–ETH/Wi-Fi vyplňte místo sériového portu volbu
   `serial_url` (`socket://host:port` nebo `rfc2217://host:port`).
2. V záložce **Konfigurace** vyberte `serial_port` (nejlépe stabilní cestu `/dev/serial/by-id/...`) nebo vyplňte
   `serial_url`.
3. Pokud používáte vestavěný **Mosquitto broker**, nechte `mqtt_host: "core-mosquitto"` a prázdné `mqtt_user` /
   `mqtt_pass` – doplněk si přihlašovací údaje načte sám přes Supervisor (`mqtt:want`). U externího brokeru zadejte
   adresu, port, přihlašovací údaje a zapněte TLS (`mqtt_tls: true`).
4. Spusťte doplněk. Jakmile dorazí platné rámce z RS485, přejde `<base_topic>/availability` na `online` a v Home
   Assistantu se objeví entity i živý panel v postranním menu (`enable_web_ui: true`).

---

## Ovládání a zápis do kotle

Všechny volby, které umožňují zapisovat parametry nebo posílat surové stisky tlačítek, jsou ve výchozím nastavení
vypnuté (`false`). Základní čtení teplot, parametrů a bezpečné zapínání/vypínání kotle přes entitu `climate` funguje bez
nich.

- **Přímá tlačítka panelu (`allow_raw_buttons`):** Zpřístupní všech 6 fyzických tlačítek (`sipka_nahoru`, `sipka_dolu`,
  `zpet`, `enter`, `zmena_rezimu`, `zap_vyp`) a odemkne klikání na virtuálním panelu. Zapínejte jen tehdy, když
  vzdálenou emulaci klávesnice skutečně potřebujete.
- **Zápis hlavního menu (`allow_parameter_write`):** Povolí měnit cílovou teplotu `Tzad` v entitě `climate` (`35–90 °C`)
  a přidá `11` entit `number` (u 3 časových/násobkových položek platí `0 = VYP`) + `2` entity `select` (`VYP / °C`) pro
  čerpadla ÚT a TUV. Každý krok zápisu doplněk ověřuje na LCD, hlídá opuštění stránky a při aktivním alarmu zápis úplně
  blokuje.
- **Servisní menu (`nacist_servisni_parametry` a `allow_service_write`):** Všech 18 položek podmenu *Servisní nastavení*
  se vystavuje jako diagnostické entity a načítá se pouze ručně tlačítkem **Načíst servisní parametry** (neběží samo po
  startu; pokud jiný firmware chce PIN, makro se přeruší a vrátí domů). Zapnutí `allow_service_write` povolí měnit 15
  provozních položek (`9` `number`, `5` `select` s `VYP / 20–80 °C` a `1` `switch` `priorita_tuv_nastaveni`):
    - *Čerpadla a okruhy:* `teplota_zapnuti_cerpadla_tuv`, `teplota_zapnuti_cerpadla_podlahovky`,
      `teplota_zapnuti_cerpadla_cirkulace`, `teplota_vypnuti_cerpadla_podlahovky`, `teplota_vypnuti_cerpadla_cirkulace`,
      `cas_vypnuti_cerpadla`, `priorita_tuv_nastaveni`.
    - *Spalování a regulace:* `hystereze`, `maximalni_vykon_ventilatoru`, `minimalni_vykon_ventilatoru`,
      `minimalni_teplota`, `doba_topeni`, `doba_uhasinani`, `doba_presypavani_paliva`, `cas_nedostatku_paliva`.
    - *Vždy jen pro čtení:* `teplota_podavace_alarm`, `maximalni_teplota`, `servis_jazyk`.
- **Ruční ovládání (`allow_manual_control`):** Přidá přepínač `rucni_ovladani`, 3 podmíněné přepínače (**Ruční podavač**
  `zap_vyp`, **Ruční ventilátor** `BACK`, **Ruční čerpadlo ÚT** `Režim`) a `number` **Ruční otáčky ventilátoru**
  (`10–100 %`, dostupné jen při běžícím ventilátoru v ručním režimu). Při alarmu je zapínání blokováno, během ručního
  režimu stojí všechna automatická makra a režim se vždy ukončuje přes `OK` (nikdy neposílá `BACK`, které přepíná
  ventilátor).

---

## Další možnosti konfigurace

- **Adresa virtuálního panelu (`panel_address`) a CRC-8 (`strict_crc`):** Výchozí adresa `2` emuluje 3. panel na
  sběrnici; pokud ji už používá fyzický dálkový panel, přepněte na `1` nebo `3`. Volba `strict_crc: true` zahazuje
  poškozené příchozí rámce (při 50 chybách v řadě vypíše do logu upozornění). Vypínejte ji jen tehdy, pokud jiná revize
  firmware používá jiné CRC.
- **Synchronizace hodin (`auto_time_sync_threshold_minutes`):** Senzor `odchylka_casu_kotle` porovnává hodiny kotle s
  časovým pásmem Home Assistantu. Když odchylka dosáhne nastaveného prahu (výchozí `2` min, `0` = vypnuto) a drží se
  aspoň 65 s, doplněk seřídí hodiny přesně na hranici `:00` (cooldown 6 h). Ručně lze čas seřídit kdykoliv tlačítkem
  `synchronizovat_cas`.
- **Bojler TUV (`enable_water_heater` a `tuv_sensor_name`):** Nativní entita `water_heater` je ve výchozím nastavení
  vypnutá, aby nepřekážela uživatelům, kteří vstup TUV využívají jinak (např. pro teplotu vody do radiátorů). V
  `tuv_sensor_name` si navíc můžete přejmenovat senzor `teplota_tuv` beze změny `unique_id`.

---

## Virtuální panel a Lovelace karta

Vestavěné webové rozhraní (**Ingress**, `enable_web_ui: true`) vykresluje živý čelní panel jednotky PANDA (4řádkový LCD
s barvami podle režimu/editace/alarmu, 7segmentový teploměr, 8 kontrolek a 6 tlačítek) a přizpůsobuje pozadí světlému
nebo tmavému motivu HA. Po najetí do pravého dolního rohu se objeví odkazy **`CARD`** (`/api/card.js`) ke stažení
Lovelace karty a **`JSON`** (`/api/diagnostics`) pro export diagnostiky; aktuální stav vrací také `/api/state`. Pod HA
Supervisor přijímá server spojení pouze z Ingress proxy (`172.30.32.2` / `localhost`).

### Přidání karty na dashboard

Karta `kovarson-panda-card.js` zobrazuje stejný panel na libovolném dashboardu (funguje i v mobilní aplikaci a přes Nabu
Casa) a entity si najde sama ve všech 10 jazycích.

- **Automatická instalace (výchozí, `auto_install_card: true`):** Při spuštění pod HA Supervisor doplněk kartu sám
  zkopíruje do `/config/www/kovarson_panda/kovarson-panda-card.js` a přes WebSocket API
  (`ws://supervisor/core/websocket`) zaregistruje nebo aktualizuje Lovelace zdroj
  `/local/kovarson_panda/kovarson-panda-card.js?v=...` (případný starší ruční zdroj `/local/kovarson-panda-card.js` sám
  přemigruje). Pak stačí obnovit prohlížeč a přidat kartu **Kovarson Panda**:

```yaml
type: custom:kovarson-panda-card
```

*(Pokud složka `/config/www` dříve neexistovala, jednou restartujte Home Assistant Core, aby se aktivovala cesta
`/local`.)*

- **Ruční instalace (YAML režim zdrojů nebo standalone Docker):** Stáhněte `kovarson-panda-card.js` přes odkaz
  **`CARD`** ve webovém rozhraní doplňku (nebo přímo z repozitáře `kovarson_panda/kovarson-panda-card.js`), uložte jej
  do `/config/www/kovarson_panda/kovarson-panda-card.js` a přidejte zdroj `/local/kovarson_panda/kovarson-panda-card.js`
  (typ **JavaScript modul**).

Pro ovládání přes 6 tlačítek zapněte `allow_raw_buttons: true`. Volitelně můžete v YAML karty nastavit `entity_prefix`,
`disable_buttons: true` nebo konkrétní entity `lcd_entity`, `temperature_entity`, `status_entity`, `alarm_entity`,
`climate_entity` a `buttons`.

---

## Zabezpečení a spolehlivost

- **MQTT ACL a TLS:** Vyplatí se vytvořit vyhrazeného MQTT uživatele a v Mosquitto omezit ostatním zařízením zápis do
  `<base_topic>/cmd/#`. Při připojení k brokeru mimo lokální `core-mosquitto` zapněte `mqtt_tls: true` (případně port
  `8883`) a nechte ověřování certifikátu zapnuté (`mqtt_tls_insecure: false`). Vlastní CA certifikát dejte do `/ssl/` a
  cestu uveďte v `mqtt_ca_cert`.
- **Oprávnění doplňku (`homeassistant_api: true`, `homeassistant_config:rw`, vlastní AppArmor profil `apparmor.txt`):**
  Používají se jednorázově při startu pro zjištění jazyka a časového pásma HA, případné načtení MQTT služby ze
  Supervisoru a (při `auto_install_card: true`) zkopírování `kovarson-panda-card.js` do `/config/www/kovarson_panda/` s
  registrací Lovelace zdroje. Vlastní profil `apparmor.txt` na úrovni jádra omezuje přístup do `/homeassistant` výhradně
  na složku `/homeassistant/www/kovarson_panda/` (čtení i zápis `configuration.yaml`, `secrets.yaml` a `.storage/` je
  blokováno), zakazuje raw síťové sockety a povoluje jen sériová zařízení a potřebné systémové cesty. Hned po startu
  doplněk navíc smaže `SUPERVISOR_TOKEN` z prostředí a shodí oprávnění na neprivilegovaného uživatele `appuser`.
- **Ochrana proti chybným příkazům a rušení:** Retainované zprávy v `<base_topic>/cmd/+` se ignorují, příkazy vyžadují
  přesný payload (`PRESS`, `heat`/`off`), po stisku vypínače doplněk krátce počká (`1 s`, v ručním režimu jen `0,25 s`)
  na ustálení stavu na LCD, ale následné stisky nezahazuje a hodnoty z RS485 se publikují až po shodě dvou po sobě
  jdoucích rámců a kontrole fyzikálních mezí.
- **Dostupnost (LWT):** Při pádu doplňku, odpojení převodníku nebo výpadku RS485 delším než 60 s přejde
  `<base_topic>/availability` na `offline`, takže v HA nezůstanou staré teploty tvářící se jako aktuální.
