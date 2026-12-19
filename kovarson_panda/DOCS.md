# Home Assistant Add-on: Kovarson Panda

RS485 → MQTT most pro kotel **Kovarson Panda** s automatickým objevováním entit (MQTT Auto-Discovery) a entitou
`climate`.

---

## Nastavení

1. Připojte **USB–RS485 převodník** (ideálně galvanicky izolovaný) k datovým svorkám `INFO+` / `INFO−` kotle nebo
   dálkového panelu (57600 baud).
2. V záložce **Konfigurace** vyberte sériový port (`serial_port`, ideálně `/dev/serial/by-id/...`).
3. Pro vestavěný doplněk **Mosquitto broker** ponechte `mqtt_host: "core-mosquitto"` a prázdné `mqtt_user` /
   `mqtt_pass` – doplněk automaticky načte přihlašovací údaje ze služby Home Assistant Supervisor (`mqtt:want`). Pro
   externí broker zadejte adresu, port, přihlašovací údaje a doporučujeme zapnout TLS (`mqtt_tls: true`).
4. Spusťte doplněk – po zachycení platných rámců ze sběrnice RS485 přejde stav `<base_topic>/availability` na `online` a
   entity v Home Assistantu budou dostupné.

---

## Bezpečnostní doporučení

Protože doplněk komunikuje přímo s řídicí jednotkou fyzického kotle na tuhá paliva, dodržujte prosím následující zásady:

- **Přímá tlačítka panelu (`allow_raw_buttons`)**: Ve výchozím nastavení (`false`) jsou skryta a zakázána všechna 6
  přímých tlačítek panelu (`sipka_nahoru`, `sipka_dolu`, `zpet`, `enter`, `zmena_rezimu`, `zap_vyp`), aby žádný klient
  na MQTT brokeru nemohl nechtěně proklikat menu či servisní nastavení kotle. Běžné čtení teplot, parametrů a bezpečné
  zapínání/vypínání kotle přes entitu `climate` funguje i při `allow_raw_buttons: false`. Volbu zapínejte pouze tehdy,
  pokud vzdálenou emulaci klávesnice skutečně potřebujete.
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
  vyžaduje přesný payload (`PRESS`, resp. `heat`/`off`), aplikuje ochrannou prodlevu vypínače a publikuje hodnoty z
  RS485 až po shodném potvrzení ve dvou po sobě jdoucích rámcích a kontrole fyzikálních mezí.
- **Dostupnost (LWT)**: Pokud doplněk spadne, odpojí se převodník nebo po dobu 60 s nepřijde žádný platný rámec z kotle,
  přepne se `<base_topic>/availability` na `offline`, takže v Home Assistantu nezůstanou zastaralé teploty prezentovány
  jako aktuální.
