import json
import os
import queue
import re
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

try:
    import serial  # noqa: F401
except ModuleNotFoundError:
    sys.modules["serial"] = MagicMock()

try:
    import paho.mqtt.client  # noqa: F401
except ModuleNotFoundError:
    mock_paho = MagicMock()
    mock_mqtt = MagicMock()
    mock_client = MagicMock()
    mock_paho.mqtt = mock_mqtt
    mock_mqtt.client = mock_client
    sys.modules.setdefault("paho", mock_paho)
    sys.modules.setdefault("paho.mqtt", mock_mqtt)
    sys.modules.setdefault("paho.mqtt.client", mock_client)

import i18n
import panda_mqtt


class FakeMqttClient:
    def __init__(self):
        self.published = {}

    def publish(self, topic, payload, qos=0, retain=False):
        self.published[topic] = payload


class TestI18nAndDiscovery(unittest.TestCase):
    EXPECTED_LANGS = ("cs", "sk", "en", "pl", "de", "hu", "ru", "uk", "it", "fr")
    EXPECTED_SECTIONS = (
        "sensors",
        "binary_sensors",
        "buttons",
        "mode_names",
        "day_names",
        "alarm_types",
        "sensor_faults",
        "operation_states",
        "manual_controls",
    )

    def test_all_10_languages_have_consistent_non_empty_keys(self):
        self.assertEqual(set(i18n.TRANSLATIONS.keys()), set(self.EXPECTED_LANGS))
        ref = i18n.TRANSLATIONS["cs"]
        self.assertEqual(ref["binary_sensors"]["podavac"], "Podavač paliva")
        for lang in self.EXPECTED_LANGS:
            tr = i18n.TRANSLATIONS[lang]
            self.assertTrue(tr.get("water_heater_name", "").strip(), f"Missing water_heater_name in {lang}")
            for section in self.EXPECTED_SECTIONS:
                with self.subTest(lang=lang, section=section):
                    self.assertIn(section, tr)
                    self.assertEqual(set(tr[section].keys()), set(ref[section].keys()))
                    for key, val in tr[section].items():
                        self.assertIsInstance(val, str)
                        self.assertTrue(val.strip(), f"Empty translation for {lang}.{section}.{key}")

    def test_all_entities_present_in_cs_translations(self):
        cs = i18n.TRANSLATIONS["cs"]
        for key in panda_mqtt.SENSORS:
            self.assertIn(key, cs["sensors"])
        for key in panda_mqtt.BINARY_SENSORS:
            self.assertIn(key, cs["binary_sensors"])
        for key in panda_mqtt.BUTTONS:
            self.assertIn(key, cs["buttons"])

    def test_publish_discovery_new_entities(self):
        fake = FakeMqttClient()
        cfg = {"base_topic": "kovarson_panda", "allow_raw_buttons": False}
        panda_mqtt.publish_discovery(fake, cfg, "cs", "kovarson_panda/availability")

        def load_cfg(domain, key):
            topic = f"homeassistant/{domain}/kovarson_panda/{key}/config"
            self.assertIn(topic, fake.published)
            return json.loads(fake.published[topic])

        termostat_cfg = load_cfg("binary_sensor", "pokojovy_termostat")
        self.assertEqual(termostat_cfg["icon"], "mdi:thermostat")
        self.assertNotIn("device_class", termostat_cfg)

        alarm_cfg = load_cfg("binary_sensor", "alarm")
        self.assertEqual(alarm_cfg["device_class"], "problem")
        self.assertEqual(alarm_cfg["icon"], "mdi:alert")

        sensor_fault_cfg = load_cfg("binary_sensor", "porucha_cidla")
        self.assertEqual(sensor_fault_cfg["device_class"], "problem")
        self.assertEqual(sensor_fault_cfg["entity_category"], "diagnostic")

        alarm_typ_cfg = load_cfg("sensor", "alarm_typ")
        self.assertEqual(alarm_typ_cfg["json_attributes_topic"], "kovarson_panda/alarm_attributes")
        self.assertEqual(alarm_typ_cfg["icon"], "mdi:alert-circle-outline")

        sensor_fault_detail_cfg = load_cfg("sensor", "porucha_cidla_detail")
        self.assertEqual(sensor_fault_detail_cfg["entity_category"], "diagnostic")
        self.assertEqual(sensor_fault_detail_cfg["icon"], "mdi:thermometer-alert")

        lcd_cfg = load_cfg("sensor", "lcd_displej")
        self.assertEqual(lcd_cfg["icon"], "mdi:monitor")
        self.assertEqual(lcd_cfg["json_attributes_topic"], "kovarson_panda/lcd_displej_attributes")

        prio_cfg = load_cfg("binary_sensor", "priorita_tuv")
        self.assertEqual(prio_cfg["icon"], "mdi:water-boiler")
        self.assertNotIn("device_class", prio_cfg)

        op_cfg = load_cfg("sensor", "stav_operace")
        self.assertEqual(op_cfg["entity_category"], "diagnostic")
        self.assertEqual(op_cfg["json_attributes_topic"], "kovarson_panda/stav_operace_attributes")

        qual_cfg = load_cfg("sensor", "rs485_kvalita")
        self.assertEqual(qual_cfg["entity_category"], "diagnostic")
        self.assertEqual(qual_cfg["unit_of_measurement"], "%")
        self.assertEqual(qual_cfg["json_attributes_topic"], "kovarson_panda/rs485_kvalita_attributes")

    def test_command_handler_preset_mode_and_ha_birth(self):
        cmd_queue = queue.Queue(maxsize=8)
        birth_calls = []
        cfg = {"base_topic": "kovarson_panda", "allow_raw_buttons": False}
        handler = panda_mqtt.build_command_handler(
            cfg,
            cmd_queue,
            lang="cs",
            on_ha_birth=lambda c: birth_calls.append(c),
        )
        fake_client = FakeMqttClient()

        handler(
            fake_client,
            None,
            SimpleNamespace(topic="kovarson_panda/cmd/preset_mode", payload="Ekonomický".encode("utf-8"), retain=False),
        )
        handler(
            fake_client,
            None,
            SimpleNamespace(topic="kovarson_panda/cmd/preset_mode", payload=b"KAL", retain=False),
        )
        handler(
            fake_client,
            None,
            SimpleNamespace(topic="kovarson_panda/cmd/preset_mode", payload=b"NOR", retain=True),
        )
        handler(
            fake_client,
            None,
            SimpleNamespace(topic="kovarson_panda/cmd/preset_mode", payload=b"UNKNOWN", retain=False),
        )

        self.assertEqual(cmd_queue.get_nowait(), ("preset_mode", "EKO"))
        self.assertEqual(cmd_queue.get_nowait(), ("preset_mode", "KAL"))
        self.assertTrue(cmd_queue.empty())

        handler(
            fake_client,
            None,
            SimpleNamespace(topic="homeassistant/status", payload=b"online", retain=True),
        )
        handler(
            fake_client,
            None,
            SimpleNamespace(topic="homeassistant/status", payload=b"offline", retain=False),
        )
        self.assertEqual(birth_calls, [])

        handler(
            fake_client,
            None,
            SimpleNamespace(topic="homeassistant/status", payload=b"online", retain=False),
        )
        self.assertEqual(birth_calls, [fake_client])

    def test_all_10_translation_yamls_cover_all_config_options(self):
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        config_path = os.path.join(repo_root, "kovarson_panda", "config.yaml")
        with open(config_path, "r", encoding="utf-8") as f:
            config_text = f.read()

        opts_block = config_text.split("options:", 1)[1].split("schema:", 1)[0]
        option_keys = {
            m.group(1)
            for line in opts_block.splitlines()
            if (m := re.match(r"^\s{2}([a-zA-Z0-9_]+):", line))
        }
        self.assertGreaterEqual(len(option_keys), 18)

        trans_dir = os.path.join(repo_root, "kovarson_panda", "translations")
        for lang in self.EXPECTED_LANGS:
            yaml_path = os.path.join(trans_dir, f"{lang}.yaml")
            with open(yaml_path, "r", encoding="utf-8") as f:
                text = f.read()
            yaml_keys = {
                m.group(1)
                for line in text.splitlines()
                if (m := re.match(r"^\s{2}([a-zA-Z0-9_]+):", line))
            }
            with self.subTest(lang=lang):
                self.assertEqual(yaml_keys, option_keys)

    def test_publish_discovery_parameter_write_toggle(self):
        fake_off = FakeMqttClient()
        cfg_off = {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_parameter_write": False}
        panda_mqtt.publish_discovery(fake_off, cfg_off, "cs", "kovarson_panda/availability")

        clim_off = json.loads(fake_off.published["homeassistant/climate/kovarson_panda/kotel/config"])
        self.assertNotIn("temperature_command_topic", clim_off)
        for key, spec in panda_mqtt.WRITABLE_PARAMETERS.items():
            self.assertEqual(fake_off.published[f"homeassistant/number/kovarson_panda/{key}/config"], "")
            if panda_mqtt.is_temp_off_select_param(spec):
                self.assertEqual(fake_off.published[f"homeassistant/select/kovarson_panda/{key}/config"], "")

        fake_on = FakeMqttClient()
        cfg_on = {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_parameter_write": True}
        panda_mqtt.publish_discovery(fake_on, cfg_on, "cs", "kovarson_panda/availability")

        clim_on = json.loads(fake_on.published["homeassistant/climate/kovarson_panda/kotel/config"])
        self.assertEqual(clim_on["temperature_command_topic"], "kovarson_panda/cmd/target_temperature")
        for key, spec in panda_mqtt.WRITABLE_PARAMETERS.items():
            if panda_mqtt.is_temp_off_select_param(spec):
                self.assertEqual(fake_on.published[f"homeassistant/number/kovarson_panda/{key}/config"], "")
                sel_cfg = json.loads(fake_on.published[f"homeassistant/select/kovarson_panda/{key}/config"])
                self.assertEqual(sel_cfg["state_topic"], f"kovarson_panda/{key}_select")
                self.assertEqual(sel_cfg["command_topic"], f"kovarson_panda/cmd/set_{key}")
                self.assertEqual(sel_cfg["options"][0], "VYP")
                self.assertEqual(sel_cfg["options"][1], f"{spec.min_val} °C")
                self.assertEqual(sel_cfg["options"][-1], f"{spec.max_val} °C")
            else:
                num_cfg = json.loads(fake_on.published[f"homeassistant/number/kovarson_panda/{key}/config"])
                self.assertEqual(num_cfg["command_topic"], f"kovarson_panda/cmd/set_{key}")

    def test_command_handler_parameter_writes_and_security(self):
        q_off = queue.Queue(maxsize=8)
        h_off = panda_mqtt.build_command_handler(
            {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_parameter_write": False},
            q_off,
        )
        h_off(None, None, SimpleNamespace(topic="kovarson_panda/cmd/target_temperature", payload=b"62", retain=False))
        h_off(None, None, SimpleNamespace(topic="kovarson_panda/cmd/set_doba_podavani", payload=b"15", retain=False))
        self.assertTrue(q_off.empty())

        q_on = queue.Queue(maxsize=8)
        h_on = panda_mqtt.build_command_handler(
            {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_parameter_write": True},
            q_on,
        )
        h_on(None, None, SimpleNamespace(topic="kovarson_panda/cmd/target_temperature", payload=b"62.0", retain=False))
        h_on(None, None, SimpleNamespace(topic="kovarson_panda/cmd/set_doba_podavani", payload=b"15", retain=False))
        h_on(None, None, SimpleNamespace(topic="kovarson_panda/cmd/target_temperature", payload=b"120", retain=False))
        h_on(None, None, SimpleNamespace(topic="kovarson_panda/cmd/set_doba_podavani", payload=b"15", retain=True))
        h_on(None, None, SimpleNamespace(topic="kovarson_panda/cmd/target_temperature", payload=b"nan", retain=False))
        self.assertEqual(q_on.get_nowait(), ("climate_target_temp", 62))
        self.assertEqual(q_on.get_nowait(), ("set_param", ("doba_podavani", 15)))
        self.assertTrue(q_on.empty())

    def test_load_config_new_options_validation(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(
                {
                    "panel_address": 3,
                    "allow_parameter_write": True,
                    "auto_read_params_on_start": False,
                },
                tf,
            )
            ok_path = tf.name
        try:
            cfg = panda_mqtt.load_config(ok_path)
            self.assertEqual(cfg["panel_address"], 3)
            self.assertTrue(cfg["strict_crc"])
            self.assertTrue(cfg["allow_parameter_write"])
            self.assertFalse(cfg["auto_read_params_on_start"])
        finally:
            os.unlink(ok_path)

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"strict_crc": False}, tf)
            off_path = tf.name
        try:
            self.assertFalse(panda_mqtt.load_config(off_path)["strict_crc"])
        finally:
            os.unlink(off_path)

        for bad_addr in (0, 4):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
                json.dump({"panel_address": bad_addr}, tf)
                bad_path = tf.name
            try:
                with self.assertRaises(ValueError):
                    panda_mqtt.load_config(bad_path)
            finally:
                os.unlink(bad_path)

    def test_time_sync_discovery_command_and_config(self):
        fake = FakeMqttClient()
        cfg = {"base_topic": "kovarson_panda", "allow_raw_buttons": False}
        panda_mqtt.publish_discovery(fake, cfg, "cs", "kovarson_panda/availability")

        drift_cfg = json.loads(fake.published["homeassistant/sensor/kovarson_panda/odchylka_casu_kotle/config"])
        self.assertEqual(drift_cfg["entity_category"], "diagnostic")
        self.assertEqual(drift_cfg["unit_of_measurement"], "min")
        self.assertEqual(drift_cfg["icon"], "mdi:clock-alert-outline")

        btn_cfg = json.loads(fake.published["homeassistant/button/kovarson_panda/synchronizovat_cas/config"])
        self.assertEqual(btn_cfg["command_topic"], "kovarson_panda/cmd/synchronizovat_cas")
        self.assertEqual(btn_cfg["icon"], "mdi:clock-sync")

        now_val = [10.0]
        cmd_q = queue.Queue(maxsize=8)
        handler = panda_mqtt.build_command_handler(cfg, cmd_q, clock=lambda: now_val[0], lang="cs")
        handler(None, None,
                SimpleNamespace(topic="kovarson_panda/cmd/synchronizovat_cas", payload=b"PRESS", retain=False))
        # Immediate duplicate debounced
        now_val[0] = 10.5
        handler(None, None,
                SimpleNamespace(topic="kovarson_panda/cmd/synchronizovat_cas", payload=b"PRESS", retain=False))
        # Retained ignored
        now_val[0] = 20.0
        handler(None, None,
                SimpleNamespace(topic="kovarson_panda/cmd/synchronizovat_cas", payload=b"PRESS", retain=True))
        self.assertEqual(cmd_q.get_nowait(), ("synchronizovat_cas", None))
        self.assertTrue(cmd_q.empty())

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"auto_time_sync_threshold_minutes": 5}, tf)
            ok_path = tf.name
        try:
            self.assertEqual(panda_mqtt.load_config(ok_path)["auto_time_sync_threshold_minutes"], 5)
        finally:
            os.unlink(ok_path)

        for bad_thr in (-1, 61):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
                json.dump({"auto_time_sync_threshold_minutes": bad_thr}, tf)
                bad_path = tf.name
            try:
                with self.assertRaises(ValueError):
                    panda_mqtt.load_config(bad_path)
            finally:
                os.unlink(bad_path)

    def test_water_heater_custom_tuv_name_and_vyp_commands(self):
        wh_topic = "homeassistant/water_heater/kovarson_panda/tuv/config"
        fake_off = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_off,
            {
                "base_topic": "kovarson_panda",
                "allow_raw_buttons": False,
                "allow_parameter_write": False,
                "enable_water_heater": False,
                "tuv_sensor_name": "Teplota radiátorů",
            },
            "cs",
            "kovarson_panda/availability",
        )
        self.assertEqual(fake_off.published[wh_topic], "")
        tuv_cfg = json.loads(fake_off.published["homeassistant/sensor/kovarson_panda/teplota_tuv/config"])
        self.assertEqual(tuv_cfg["name"], "Teplota radiátorů")
        self.assertEqual(tuv_cfg["unique_id"], "kovarson_panda_teplota_tuv")

        fake_on = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_on,
            {
                "base_topic": "kovarson_panda",
                "allow_raw_buttons": False,
                "allow_parameter_write": True,
                "enable_water_heater": True,
                "tuv_sensor_name": "",
            },
            "cs",
            "kovarson_panda/availability",
        )
        wh_cfg = json.loads(fake_on.published[wh_topic])
        self.assertEqual(wh_cfg["name"], "Bojler TUV")
        self.assertEqual(wh_cfg["temperature_command_topic"], "kovarson_panda/cmd/water_heater_temperature")
        self.assertEqual(wh_cfg["mode_command_topic"], "kovarson_panda/cmd/water_heater_mode")
        # Duration/multiplier allow_off params expose min=0; pump temps expose select with VYP + °C
        feed_num = json.loads(fake_on.published["homeassistant/number/kovarson_panda/doba_podavani/config"])
        self.assertEqual(feed_num["min"], 0)
        self.assertEqual(fake_on.published["homeassistant/number/kovarson_panda/teplota_vypnuti_cerpadla_tuv/config"],
                         "")
        tuv_sel = json.loads(
            fake_on.published["homeassistant/select/kovarson_panda/teplota_vypnuti_cerpadla_tuv/config"])
        self.assertEqual(tuv_sel["options"][0], "VYP")
        self.assertEqual(tuv_sel["options"][1], "30 °C")
        self.assertEqual(tuv_sel["options"][-1], "80 °C")
        self.assertEqual(wh_cfg["temperature_state_topic"], "kovarson_panda/teplota_vypnuti_cerpadla_tuv_num")

        # Commands
        rejected = []
        q_wh = queue.Queue(maxsize=8)
        h_wh = panda_mqtt.build_command_handler(
            {
                "base_topic": "kovarson_panda",
                "allow_raw_buttons": False,
                "allow_parameter_write": True,
                "enable_water_heater": True,
            },
            q_wh,
            on_rejected_param=lambda k: rejected.append(k),
        )
        h_wh(None, None,
             SimpleNamespace(topic="kovarson_panda/cmd/water_heater_temperature", payload=b"55", retain=False))
        h_wh(None, None, SimpleNamespace(topic="kovarson_panda/cmd/water_heater_mode", payload=b"off", retain=False))
        h_wh(None, None, SimpleNamespace(topic="kovarson_panda/cmd/water_heater_mode", payload=b"eco", retain=False))
        h_wh(None, None, SimpleNamespace(topic="kovarson_panda/cmd/set_doba_podavani", payload=b"0", retain=False))
        h_wh(None, None,
             SimpleNamespace(topic="kovarson_panda/cmd/set_teplota_vypnuti_cerpadla_tuv", payload=b"VYP", retain=False))
        # Invalid gap value 3 for fan purge (allow_off, min=5) must reject & trigger callback
        h_wh(None, None,
             SimpleNamespace(topic="kovarson_panda/cmd/set_doba_profouknuti_ventilatoru", payload=b"3", retain=False))

        self.assertEqual(q_wh.get_nowait(), ("set_param", ("teplota_vypnuti_cerpadla_tuv", 55)))
        self.assertEqual(q_wh.get_nowait(), ("set_param", ("teplota_vypnuti_cerpadla_tuv", 0)))
        self.assertEqual(q_wh.get_nowait(), ("water_heater_on", None))
        self.assertEqual(q_wh.get_nowait(), ("set_param", ("doba_podavani", 0)))
        self.assertEqual(q_wh.get_nowait(), ("set_param", ("teplota_vypnuti_cerpadla_tuv", 0)))
        self.assertTrue(q_wh.empty())
        self.assertEqual(rejected, ["doba_profouknuti_ventilatoru"])

    def test_load_config_v112_options(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(
                {
                    "serial_url": "socket://192.168.1.20:4001",
                    "serial_port": "",
                    "enable_water_heater": True,
                    "tuv_sensor_name": "Teplota radiátorů",
                    "enable_web_ui": False,
                },
                tf,
            )
            ok_path = tf.name
        try:
            cfg = panda_mqtt.load_config(ok_path)
            self.assertEqual(cfg["serial_url"], "socket://192.168.1.20:4001")
            self.assertTrue(cfg["enable_water_heater"])
            self.assertEqual(cfg["tuv_sensor_name"], "Teplota radiátorů")
            self.assertFalse(cfg["enable_web_ui"])
        finally:
            os.unlink(ok_path)

    def test_configure_serial_low_latency(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as tf:
            tf.write("16\n")
            fake_sysfs = tf.name
        try:
            res = panda_mqtt.configure_serial_low_latency("/dev/ttyUSB0", sysfs_paths=(fake_sysfs,))
            self.assertEqual(res, "sysfs:ttyUSB0 (16ms->1ms)")
            with open(fake_sysfs, "r", encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), "1")

            res_already = panda_mqtt.configure_serial_low_latency("/dev/ttyUSB0", sysfs_paths=(fake_sysfs,))
            self.assertEqual(res_already, "sysfs:ttyUSB0=1ms")
        finally:
            os.unlink(fake_sysfs)

        mock_ser = MagicMock()
        res_ioctl = panda_mqtt.configure_serial_low_latency(
            "/dev/nonexistent_panda_tty",
            ser=mock_ser,
            sysfs_paths=("/nonexistent/latency_timer",),
        )
        self.assertEqual(res_ioctl, "ioctl:nonexistent_panda_tty=low_latency")
        mock_ser.set_low_latency_mode.assert_called_once_with(True)

        res_none = panda_mqtt.configure_serial_low_latency(
            "/dev/nonexistent_panda_tty",
            sysfs_paths=("/nonexistent/latency_timer",),
        )
        self.assertIsNone(res_none)

    def test_service_menu_discovery_and_allow_service_write_separation(self):
        fake_off = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_off,
            {
                "base_topic": "kovarson_panda",
                "allow_raw_buttons": False,
                "allow_parameter_write": True,
                "allow_service_write": False,
            },
            "cs",
            "kovarson_panda/availability",
        )
        btn_cfg = json.loads(fake_off.published["homeassistant/button/kovarson_panda/nacist_servisni_parametry/config"])
        self.assertEqual(btn_cfg["command_topic"], "kovarson_panda/cmd/nacist_servisni_parametry")
        self.assertEqual(btn_cfg["icon"], "mdi:wrench-cog")

        for ro_key in ("servis_jazyk", "teplota_podavace_alarm", "maximalni_teplota"):
            sens = json.loads(fake_off.published[f"homeassistant/sensor/kovarson_panda/{ro_key}/config"])
            self.assertEqual(sens["entity_category"], "diagnostic")

        prio_bs = json.loads(
            fake_off.published["homeassistant/binary_sensor/kovarson_panda/priorita_tuv_nastaveni/config"])
        self.assertEqual(prio_bs["entity_category"], "diagnostic")

        for key, spec in panda_mqtt.SERVICE_WRITABLE_PARAMETERS.items():
            if spec.is_bool:
                self.assertEqual(fake_off.published[f"homeassistant/switch/kovarson_panda/{key}/config"], "")
            elif panda_mqtt.is_temp_off_select_param(spec):
                self.assertEqual(fake_off.published[f"homeassistant/number/kovarson_panda/{key}/config"], "")
                self.assertEqual(fake_off.published[f"homeassistant/select/kovarson_panda/{key}/config"], "")
            else:
                self.assertEqual(fake_off.published[f"homeassistant/number/kovarson_panda/{key}/config"], "")

        fake_on = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_on,
            {
                "base_topic": "kovarson_panda",
                "allow_raw_buttons": False,
                "allow_parameter_write": False,
                "allow_service_write": True,
            },
            "cs",
            "kovarson_panda/availability",
        )
        # Main menu number entities remain hidden while service entities appear
        self.assertEqual(fake_on.published["homeassistant/number/kovarson_panda/doba_podavani/config"], "")
        self.assertEqual(len(panda_mqtt.SERVICE_WRITABLE_PARAMETERS), 15)
        for key, spec in panda_mqtt.SERVICE_WRITABLE_PARAMETERS.items():
            if spec.is_bool:
                domain = "switch"
            elif panda_mqtt.is_temp_off_select_param(spec):
                domain = "select"
                self.assertEqual(fake_on.published[f"homeassistant/number/kovarson_panda/{key}/config"], "")
            else:
                domain = "number"
            ent = json.loads(fake_on.published[f"homeassistant/{domain}/kovarson_panda/{key}/config"])
            self.assertEqual(ent["command_topic"], f"kovarson_panda/cmd/set_{key}")
            self.assertEqual(ent["entity_category"], "config")
            if domain == "select":
                self.assertEqual(ent["options"][0], "VYP")
                self.assertEqual(ent["options"][1], "20 °C")
                self.assertEqual(ent["options"][-1], "80 °C")
        for ro_key in ("servis_jazyk", "teplota_podavace_alarm", "maximalni_teplota"):
            self.assertNotIn(f"homeassistant/number/kovarson_panda/{ro_key}/config", fake_on.published)
            self.assertNotIn(f"homeassistant/select/kovarson_panda/{ro_key}/config", fake_on.published)
            self.assertNotIn(f"homeassistant/switch/kovarson_panda/{ro_key}/config", fake_on.published)

    def test_service_menu_commands_security_and_config(self):
        # allow_service_write=False blocks writes even if allow_parameter_write=True
        q_off = queue.Queue(maxsize=8)
        now_val = [10.0]
        d_off = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_parameter_write": True, "allow_service_write": False},
            q_off,
            clock=lambda: now_val[0],
        )
        self.assertEqual(d_off("set_hystereze", "3")[0], 403)
        self.assertEqual(d_off("set_priorita_tuv_nastaveni", "ON")[0], 403)
        self.assertEqual(d_off("nacist_servisni_parametry", "PRESS")[0], 200)
        now_val[0] = 10.5
        self.assertEqual(d_off("nacist_servisni_parametry", "PRESS")[0], 429)
        self.assertEqual(q_off.get_nowait(), ("nacist_servisni_parametry", None))
        self.assertTrue(q_off.empty())

        # allow_service_write=True allows the 15 service items, but ALWAYS rejects safety/language keys
        q_on = queue.Queue(maxsize=16)
        d_on = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_parameter_write": False, "allow_service_write": True},
            q_on,
        )
        self.assertEqual(d_on("set_hystereze", "3")[0], 200)
        self.assertEqual(d_on("set_priorita_tuv_nastaveni", "ON")[0], 200)
        self.assertEqual(d_on("set_priorita_tuv_nastaveni", "NE")[0], 200)
        self.assertEqual(d_on("set_priorita_tuv_nastaveni", "ANO")[0], 200)
        self.assertEqual(d_on("set_priorita_tuv_nastaveni", "OFF")[0], 200)
        self.assertEqual(d_on("set_doba_uhasinani", "VYP")[0], 200)
        self.assertEqual(d_on("set_teplota_zapnuti_cerpadla_tuv", "0")[0], 200)
        self.assertEqual(d_on("set_servis_jazyk", "english")[0], 400)
        self.assertEqual(d_on("set_teplota_podavace_alarm", "75")[0], 400)
        self.assertEqual(d_on("set_maximalni_teplota", "90")[0], 400)
        self.assertEqual(d_on("set_doba_podavani", "15")[0], 403)
        self.assertEqual(
            [q_on.get_nowait() for _ in range(7)],
            [
                ("set_param", ("hystereze", 3)),
                ("set_param", ("priorita_tuv_nastaveni", 1)),
                ("set_param", ("priorita_tuv_nastaveni", 0)),
                ("set_param", ("priorita_tuv_nastaveni", 1)),
                ("set_param", ("priorita_tuv_nastaveni", 0)),
                ("set_param", ("doba_uhasinani", 0)),
                ("set_param", ("teplota_zapnuti_cerpadla_tuv", 0)),
            ],
        )
        self.assertTrue(q_on.empty())

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"allow_service_write": True}, tf)
            ok_path = tf.name
        try:
            self.assertTrue(panda_mqtt.load_config(ok_path)["allow_service_write"])
        finally:
            os.unlink(ok_path)

    def test_duplicate_time_sync_ignored_while_active(self):
        now_val = [100.0]
        cmd_q = queue.Queue(maxsize=8)
        active_ev = threading.Event()
        active_ev.set()
        dispatch = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda"},
            cmd_q,
            clock=lambda: now_val[0],
            lang="cs",
            time_sync_active=active_ev,
        )
        code, msg = dispatch("synchronizovat_cas", "PRESS", source="mqtt")
        self.assertEqual(code, 200)
        self.assertIn("již probíhá", msg)
        self.assertTrue(cmd_q.empty())

        # Clearing event allows immediate enqueue (debounce was not consumed)
        active_ev.clear()
        code, _ = dispatch("synchronizovat_cas", "PRESS", source="mqtt")
        self.assertEqual(code, 200)
        self.assertEqual(cmd_q.get_nowait(), ("synchronizovat_cas", None))
        self.assertTrue(cmd_q.empty())

    def test_temp_select_commands_all_formats_and_languages(self):
        rejected = []
        q = queue.Queue(maxsize=16)
        dispatch = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_parameter_write": False, "allow_service_write": True},
            q,
            lang="cs",
            on_rejected_param=lambda k: rejected.append(k),
        )
        valid_cases = [
            ("35 °C", 35),
            ("35°C", 35),
            ("35", 35),
            ("VYP", 0),
            ("OFF", 0),
            ("ВЫКЛ", 0),
            ("ВИМК", 0),
            ("ARRÊT", 0),
            ("0", 0),
        ]
        for raw, expected in valid_cases:
            with self.subTest(raw=raw):
                self.assertEqual(dispatch("set_teplota_zapnuti_cerpadla_podlahovky", raw)[0], 200)
                self.assertEqual(q.get_nowait(), ("set_param", ("teplota_zapnuti_cerpadla_podlahovky", expected)))
        self.assertTrue(q.empty())

        for invalid in ("15 °C", "15", "abc °C"):
            with self.subTest(invalid=invalid):
                self.assertEqual(dispatch("set_teplota_zapnuti_cerpadla_podlahovky", invalid)[0], 400)
        self.assertEqual(rejected, ["teplota_zapnuti_cerpadla_podlahovky"] * 3)

        for lang_code, off_tok in (("ru", "ВЫКЛ"), ("fr", "ARRÊT")):
            fake = FakeMqttClient()
            panda_mqtt.publish_discovery(
                fake,
                {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_parameter_write": False,
                 "allow_service_write": True},
                lang_code,
                "kovarson_panda/availability",
            )
            sel = json.loads(
                fake.published["homeassistant/select/kovarson_panda/teplota_zapnuti_cerpadla_podlahovky/config"])
            self.assertEqual(sel["options"][0], off_tok)

    def test_manual_control_discovery_commands_and_config(self):
        topics = (
            "homeassistant/switch/kovarson_panda/rucni_ovladani/config",
            "homeassistant/switch/kovarson_panda/rucni_podavac/config",
            "homeassistant/switch/kovarson_panda/rucni_ventilator/config",
            "homeassistant/switch/kovarson_panda/rucni_cerpadlo/config",
            "homeassistant/number/kovarson_panda/rucni_otacky_ventilatoru/config",
        )
        fake_off = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_off,
            {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_manual_control": False},
            "cs",
            "kovarson_panda/availability",
        )
        for t in topics:
            self.assertEqual(fake_off.published[t], "")

        fake_on = FakeMqttClient()
        panda_mqtt.publish_discovery(
            fake_on,
            {"base_topic": "kovarson_panda", "allow_raw_buttons": False, "allow_manual_control": True},
            "cs",
            "kovarson_panda/availability",
        )
        mode_cfg = json.loads(fake_on.published[topics[0]])
        self.assertEqual(mode_cfg["command_topic"], "kovarson_panda/cmd/manual_mode")
        self.assertEqual(mode_cfg["availability_topic"], "kovarson_panda/availability")

        for sub_topic in topics[1:4]:
            sub_cfg = json.loads(fake_on.published[sub_topic])
            self.assertNotIn("availability_topic", sub_cfg)
            self.assertEqual(sub_cfg["availability_mode"], "all")
            self.assertEqual(
                [a["topic"] for a in sub_cfg["availability"]],
                ["kovarson_panda/availability", "kovarson_panda/rucni_ovladani"],
            )

        fan_num = json.loads(fake_on.published[topics[4]])
        self.assertNotIn("availability_topic", fan_num)
        self.assertEqual(fan_num["availability_mode"], "all")
        self.assertEqual(
            [a["topic"] for a in fan_num["availability"]],
            ["kovarson_panda/availability", "kovarson_panda/rucni_ventilator"],
        )
        self.assertEqual(fan_num["min"], 10)
        self.assertEqual(fan_num["max"], 100)

        # Permissions & validation
        q_off = queue.Queue(maxsize=8)
        d_off = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_manual_control": False},
            q_off,
        )
        for act, val in (
                ("manual_mode", "ON"),
                ("manual_feeder", "ON"),
                ("manual_fan", "ON"),
                ("manual_pump", "ON"),
                ("manual_fan_speed", "30"),
        ):
            self.assertEqual(d_off(act, val)[0], 403)
        self.assertTrue(q_off.empty())

        rejected = []
        q_on = queue.Queue(maxsize=16)
        d_on = panda_mqtt.build_command_dispatcher(
            {"base_topic": "kovarson_panda", "allow_manual_control": True},
            q_on,
            on_rejected_param=lambda k: rejected.append(k),
        )
        self.assertEqual(d_on("manual_mode", "ON")[0], 200)
        self.assertEqual(d_on("manual_feeder", "ON")[0], 200)
        self.assertEqual(d_on("manual_fan", "OFF")[0], 200)
        self.assertEqual(d_on("manual_pump", "ANO")[0], 200)
        self.assertEqual(d_on("manual_fan_speed", "25%")[0], 200)
        self.assertEqual(d_on("manual_fan_speed", "5")[0], 400)
        self.assertEqual(d_on("manual_fan_speed", "120")[0], 400)
        self.assertEqual(
            [q_on.get_nowait() for _ in range(5)],
            [
                ("manual_mode", True),
                ("manual_toggle", ("feeder", True)),
                ("manual_toggle", ("fan", False)),
                ("manual_toggle", ("pump", True)),
                ("manual_fan_speed", 25),
            ],
        )
        self.assertTrue(q_on.empty())
        self.assertEqual(rejected, ["rucni_otacky_ventilatoru", "rucni_otacky_ventilatoru"])

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"allow_manual_control": True}, tf)
            ok_path = tf.name
        try:
            self.assertTrue(panda_mqtt.load_config(ok_path)["allow_manual_control"])
        finally:
            os.unlink(ok_path)


if __name__ == "__main__":
    unittest.main()
