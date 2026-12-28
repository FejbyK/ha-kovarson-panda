import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

from alarms import (
    AlarmResult,
    STATUS_BIT_CH_PUMP,
    STATUS_BIT_THERMOSTAT,
    detect_alarm,
    format_status_byte_diff,
)


class TestAlarmsDetection(unittest.TestCase):
    def test_normal_main_screen_states(self):
        for state_text in ("Dozor", "Regulace", "Vypnut", "Topeni"):
            snap = ("21:55 NOR", "Tzad=60°C", "", state_text)
            res = detect_alarm(snap, is_main_screen=True)
            self.assertEqual(
                res,
                AlarmResult(
                    active=False,
                    code="none",
                    sensor_fault=False,
                    sensor_code="none",
                    raw_text="",
                ),
            )

    def test_main_screen_blank_l3_returns_none(self):
        snap = ("21:55 NOR", "Tzad=60°C", "", "   ")
        self.assertIsNone(detect_alarm(snap, is_main_screen=True))

    def test_main_screen_dhw_priority_no_alarm(self):
        snap = ("21:55 NOR", "Tzad=60°C", "PRIOR. Ttuv", "Regulace")
        res = detect_alarm(snap, is_main_screen=True)
        self.assertIsNotNone(res)
        self.assertFalse(res.active)
        self.assertEqual(res.code, "none")

    def test_alarm_types_on_main_screen_and_fullscreen(self):
        cases = [
            ("PRETOPENI", "overheat"),
            ("PŘETOPENÍ", "overheat"),
            ("P ETOPEN ", "overheat"),
            ("STB", "overheat"),
            ("PREHRATI", "overheating"),
            ("PŘEHŘÁTÍ", "overheating"),
            ("TEPLOTA PODAVACE", "feeder_overheat"),
            ("KLESA TEPLOTA", "temp_drop"),
            ("ZAMRZNUTI", "frost_protection"),
            ("ZAVLACKA", "shear_pin"),
            ("ALARM", "generic_alarm"),
        ]
        for text, expected_code in cases:
            with self.subTest(screen="main", text=text):
                snap = ("21:55 NOR", "Tzad=60°C", "", text)
                res = detect_alarm(snap, is_main_screen=True)
                self.assertIsNotNone(res)
                self.assertTrue(res.active)
                self.assertEqual(res.code, expected_code)
                self.assertFalse(res.sensor_fault)
                self.assertEqual(res.sensor_code, "none")

            with self.subTest(screen="fullscreen", text=text):
                snap = ("!!!", text, "KOTEL", "OCHRANA")
                res = detect_alarm(snap, is_main_screen=False)
                self.assertIsNotNone(res)
                self.assertTrue(res.active)
                self.assertEqual(res.code, expected_code)
                self.assertFalse(res.sensor_fault)
                self.assertEqual(res.sensor_code, "none")

    def test_sensor_faults_all_sensors(self):
        cases = [
            (("VADNÉ", "ú.t.", "", "VYMĚNIT"), "boiler"),
            (("VADNE", "Ttuv", "", "VYMENIT"), "dhw"),
            (("VADNE", "Tpod", "", "VYMENIT"), "feeder"),
            (("VADNE", "Tcir", "", "VYMENIT"), "circulation"),
            (("VADNE", "Tpdl", "", "VYMENIT"), "underfloor"),
            (("VADNE", "CIDLO", "", "VYMENIT"), "unknown"),
        ]
        for snap, expected_sensor in cases:
            with self.subTest(sensor=expected_sensor):
                res = detect_alarm(snap, is_main_screen=False)
                self.assertIsNotNone(res)
                self.assertTrue(res.active)
                self.assertEqual(res.code, "sensor_fault")
                self.assertTrue(res.sensor_fault)
                self.assertEqual(res.sensor_code, expected_sensor)

    def test_menu_and_aux_temp_screens_no_false_positives(self):
        menu_snaps = [
            ("Ttuv=50.0°C", "Tpod=25.0°C", "Tcir=30.0°C", "Tpdl=28.0°C"),
            ("NASTAVENI CASU", "", "", "21:55 PO"),
            ("SERVISNI", "NASTAVENI", "PANDA", "v1.23"),
            ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"),
            ("TEPLOTA", "VYPNUTI", "REGULATORU", "30 °C"),
            ("TEPLOTA", "ZAPNUTI", "CERPADLA", "40 °C"),
            ("T.U.V.", "VYP.", "CERPADLA", "VYP"),
            ("EKONOMICKA", "KOREKCE", "", "-5 °C"),
            ("NOCNI", "KOREKCE", "", "-3 °C"),
            ("OTACKY", "VENTILATORU", "", "55 %"),
            ("OTACKY", "VENTILATORU", "V DOZORU", "40 %"),
            ("DOBA", "PRESTAVKY", "VENTILATORU", "10 min"),
            ("DOBA", "PROFOUKNUTI", "VENTILATORU", "15 s"),
            ("DOBA", "PODAVANI", "", "12 s"),
            ("DOBA MEZI", "PODAVANIM", "", "1m:20s"),
            ("NASOBEK", "PODAVANI", "", "4"),
            ("TEPLOTA", "PODAVACE", "", "70 °C"),
            ("TEPLOTA", "PODAVACE", "- ALARM", "70 °C"),
            # Real v2.22c Service Menu screens (steady and blinking blank L3)
            ("Jazyk", "", "", "cesky"),
            ("Teplota zap-", "nuti t.u.v.", "cerpadla", "VYP"),
            ("Teplota zap-", "nuti podl.", "cerpadla", "VYP"),
            ("Teplota zap-", "nuti cirk.", "cerpadla", "VYP"),
            ("Teplota vyp-", "nuti podl.", "cerpadla", "VYP"),
            ("Teplota vyp-", "nuti cirk.", "cerpadla", "VYP"),
            ("Doba", "uhasinani", "", "2h"),
            ("Doba", "topeni", "", "4h"),
            ("Doba", "presypavani", "paliva", "5min"),
            ("Teplota", "podavace", "- alarm", "70°C"),
            ("Teplota", "podavace", "- alarm", ""),
            ("Priorita", "t.u.v.", "", "NE"),
            ("Priorita", "t.u.v.", "", ""),
            ("Cas", "vypnuti", "cerpadla", "3min"),
            ("Cas", "nedostatku", "paliva", "90min"),
            ("Cas", "nedostatku", "paliva", ""),
            ("Maximalni", "vykon", "ventilatoru", "45"),
            ("Minimalni", "vykon", "ventilatoru", "23"),
            ("", "Hystereze", "", "2°C"),
            ("Maximalni", "teplota", "", "80°C"),
            ("Minimalni", "teplota", "", "40°C"),
        ]
        for snap in menu_snaps:
            with self.subTest(snap=snap):
                self.assertIsNone(detect_alarm(snap, is_main_screen=False))

    def test_non_main_unrecognized_screen_preserves_state(self):
        snap = ("INFORMACE", "MODE", "TEST", "OK")
        self.assertIsNone(detect_alarm(snap, is_main_screen=False))

    def test_multilingual_alarms_pl_en_de(self):
        cases = [
            (("ALARM", "BRAK OPALU", "", "SPRAWDZ"), "temp_drop", False, "none"),
            (("AWARIA", "CZUJNIK CWU", "", "WYMIENIC"), "sensor_fault", True, "dhw"),
            (("FAULT", "FEEDER OVERHEAT", "", "CHECK"), "feeder_overheat", False, "none"),
            (("FEHLER", "FROSTSCHUTZ", "", "AKTIV"), "frost_protection", False, "none"),
            (("ERROR", "SENSOR FAULT", "BOILER", "CHECK"), "sensor_fault", True, "boiler"),
        ]
        for snap, exp_code, exp_sf, exp_sensor in cases:
            with self.subTest(snap=snap):
                res = detect_alarm(snap, is_main_screen=False)
                self.assertIsNotNone(res)
                self.assertTrue(res.active)
                self.assertEqual(res.code, exp_code)
                self.assertEqual(res.sensor_fault, exp_sf)
                self.assertEqual(res.sensor_code, exp_sensor)

    def test_format_status_byte_diff(self):
        self.assertEqual(format_status_byte_diff(None, STATUS_BIT_CH_PUMP), "init 0x04: +0x04(cerpadlo)")
        self.assertEqual(
            format_status_byte_diff(STATUS_BIT_CH_PUMP, STATUS_BIT_THERMOSTAT),
            "0x04 -> 0x40: -0x04(cerpadlo), +0x40(pokojovy_termostat)",
        )
        self.assertEqual(
            format_status_byte_diff(STATUS_BIT_CH_PUMP, 0x84),
            "0x04 -> 0x84: +0x80(alarm_dioda)",
        )

    def test_manual_control_screens_no_false_alarm(self):
        for snap in (
                ("Rucni", "ovladani", "50%", ""),
                ("Rucni", "ovladani", "", ""),
                ("Manual", "control", "48%", ""),
                ("Handbetrieb", "", "20%", ""),
        ):
            with self.subTest(snap=snap):
                self.assertIsNone(detect_alarm(snap, is_main_screen=False))


if __name__ == "__main__":
    unittest.main()
