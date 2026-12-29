<div align="center">

# Kovarson Panda pro Home Assistant

Doplněk pro Home Assistant, který přes sběrnici **RS485** a **MQTT** napojí automatický kotel **Kovarson Panda**.
Čte teploty, stavy čerpadel, alarmy i parametry z menu kotle a po povolení umožňuje kotel z Home Assistantu také
ovládat.

[![Home Assistant Add-on](https://img.shields.io/badge/Home%20Assistant-Add--on-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://www.home-assistant.io/addons/)
[![Verze](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2FFejbyK%2Fha-kovarson-panda%2Fmain%2Fkovarson_panda%2Fconfig.yaml&query=%24.version&prefix=v&label=Verze&style=for-the-badge&labelColor=1F1F1F&color=DF0023)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/kovarson_panda/config.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/kovarson_panda/Dockerfile)
[![RS485 MQTT](https://img.shields.io/badge/RS485-MQTT-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/kovarson_panda/protocol.py)
[![Ingress Lovelace](https://img.shields.io/badge/Ingress-Lovelace-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/kovarson_panda/kovarson-panda-card.js)
[![Docker Multi-Arch](https://img.shields.io/badge/Docker-Multi--Arch-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/kovarson_panda/config.yaml)
[![Licence GPL-3.0](https://img.shields.io/badge/Licence-GPL--3.0-DF0023?style=for-the-badge&labelColor=1F1F1F)](https://github.com/FejbyK/ha-kovarson-panda/blob/main/LICENSE)

**Čeština** | [English](https://github.com/FejbyK/ha-kovarson-panda/blob/main/README.en.md)

</div>

---

## Co doplněk umí

- **Živé teploty a stav kotle:** Nepřetržitě čte ze sběrnice RS485 aktuální i zadanou teplotu kotle, provozní stav,
  pracovní režim, alarmy a všech 8 stavových diod na panelu.
- **Další teplotní čidla:** Automaticky nebo na vyžádání načte TUV, podavač, cirkulaci a podlahové topení. Pokud někdo
  zrovna prochází menu na fyzickém panelu, načítání se samo odloží.
- **Hlavní i servisní menu:** Načte všech 13 položek hlavního a na vyžádání 18 položek servisního menu. Zápis je ve
  výchozím nastavení vypnutý a bezpečnostní limity i jazyk kotle zůstávají vždy jen pro čtení.
- **Ovládání kotle a ruční režim:** Přidává entitu `climate` (volitelně i `water_heater` pro TUV), ruční ovládání
  podavače, ventilátoru a čerpadla ÚT i přímou emulaci 6 tlačítek panelu.
- **Synchronizace hodin kotle:** Sleduje odchylku hodin kotle oproti Home Assistantu a umí je automaticky seřídit přesně
  na celou minutu.
- **Připojení a jazyky:** Funguje s USB–RS485 převodníkem i se síťovým RS485 převodníkem přes TCP/RFC2217. Entity se
  vytvářejí přes MQTT Auto-Discovery v 10 jazycích.

---

## Virtuální panel a Lovelace karta

<p align="center">
  <img alt="Virtuální čelní panel kotle Kovarson Panda" src="https://raw.githubusercontent.com/FejbyK/ha-kovarson-panda/main/docs/panel-preview.png" width="720" />
</p>

Virtuální panel kopíruje vzhled fyzické jednotky PANDA – 4řádkový podsvícený LCD displej, červený 7segmentový teploměr,
všech 8 stavových diod i 6 tlačítek. Je dostupný v postranním menu Home Assistantu (**Ingress**) i jako automaticky
instalovaná Lovelace karta (`type: custom:kovarson-panda-card`).

---

## Základní nastavení

1. Připojte převodník **RS485** (ideálně galvanicky izolovaný) pouze na datové vodiče `INFO+` a `INFO−` kotle nebo
   dálkového panelu (`57600 baud`). Před zapojením odpojte kotel ze zásuvky `230 V` a nikdy nepřipojujte `12V+` na
   datové svorky.
2. V záložce **Nastavení** vyberte `serial_port` (doporučeno `/dev/serial/by-id/...`), případně zadejte `serial_url` u
   síťového převodníku. Pro vestavěný **Mosquitto broker** není potřeba měnit nastavení MQTT.
3. Spusťte doplněk. Jakmile začnou chodit data ze sběrnice, zařízení **Kovarson Panda** se samo objeví v **Nastavení →
   Zařízení a služby → MQTT**.
4. Podrobný popis konfigurace, ručního režimu, Lovelace karty a zabezpečení najdete v záložce **Dokumentace**.

---

## O projektu

Neoficiální doplněk pro Home Assistant pro kotle **Kovarson Panda** připojené přes **RS485**.

- **Správce:** Fejby ([@FejbyK](https://github.com/FejbyK))
- **Pokrytí funkcí kotle:** [FEATURES.md](https://github.com/FejbyK/ha-kovarson-panda/blob/main/FEATURES.md)
- **Licence:** [GNU GPL v3.0](https://github.com/FejbyK/ha-kovarson-panda/blob/main/LICENSE) — Copyright © 2026 Fejby
  (FejbyK)
