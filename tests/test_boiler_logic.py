import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

from boiler_logic import (
    PresetModeController,
    circular_step_direction,
    compute_clock_drift_minutes,
    detect_dhw_priority,
    format_lcd_preview,
    is_boiler_heating_state,
    is_boiler_off_state,
    is_manual_control_page,
    is_pin_prompt_page,
    is_service_menu_page,
    parse_manual_fan_speed,
    parse_menu_values,
    parse_time_field,
    resolve_climate_target_write,
    resolve_preset_mode_code,
)
from i18n import TRANSLATIONS


class TestBoilerLogic(unittest.TestCase):
    def setUp(self):
        self.tr_cs = TRANSLATIONS["cs"]
        self.tr_en = TRANSLATIONS["en"]

    def test_parse_menu_values_all_15_screens(self):
        cases = [
            (("NASTAVENI CASU", "", "", "21:55 PO"), {"den_v_tydnu": "Pondělí"}),
            (("SERVISNI", "NASTAVENI", "PANDA", "v1.23"), {"verze_fw": "v1.23 (PANDA)"}),
            (("TEPLOTA", "VYPNUTI", "REGULATORU", "30 °C"), {"teplota_vypnuti_regulatoru": 30}),
            (("OTACKY", "VENTILATORU", "V DOZORU", "40 %"), {"otacky_ventilatoru_dozor": 40}),
            (("OTACKY", "VENTILATORU", "", "55 %"), {"otacky_ventilatoru": 55}),
            (("DOBA", "PRESTAVKY", "VENTILATORU", "10 min"), {"doba_prestavky_ventilatoru": 10}),
            (("DOBA", "PROFOUKNUTI", "VENTILATORU", "15 s"), {"doba_profouknuti_ventilatoru": 15}),
            (("NASOBEK", "PODAVANI", "", "4"), {"nasobek_podavani": 4}),
            (("DOBA MEZI", "PODAVANIM", "", "1m:20s"), {"doba_mezi_podavanim": 80}),
            (("DOBA", "PODAVANI", "", "12 s"), {"doba_podavani": 12}),
            (("T.U.V.", "VYP.", "CERPADLA", "55 °C"), {"teplota_vypnuti_cerpadla_tuv": "55 °C"}),
            (("TEPLOTA", "ZAPNUTI", "CERPADLA", "40 °C"), {"teplota_zapnuti_cerpadla_ut": 40}),
            (("EKONOMICKA", "KOREKCE", "", "-5 °C"), {"ekonomicka_korekce": -5}),
            (("NOCNI", "KOREKCE", "", "-3 °C"), {"nocni_korekce": -3}),
            (("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"), {"pozadovana_teplota_kotle_ut": 60}),
        ]
        for snap, expected in cases:
            with self.subTest(snap=snap):
                self.assertEqual(parse_menu_values(snap, self.tr_cs), expected)

    def test_parse_menu_values_diacritics_resilient(self):
        snap = ("POŽADOVANÁ", "TEPLOTA", "KOTLE", "62 °C")
        self.assertEqual(parse_menu_values(snap, self.tr_cs), {"pozadovana_teplota_kotle_ut": 62})

    def test_parse_menu_values_multilingual_pl_en_de(self):
        cases = [
            (("TEMPERATURA", "ZADANA", "KOTLA", "58 °C"), {"pozadovana_teplota_kotle_ut": 58}),
            (("USTAWIENIE", "CZASU", "", "12:30 PN"), {"den_v_tydnu": "Pondělí"}),
            (("OBROTY", "WENTYLATORA", "PODTRZYMANIE", "35 %"), {"otacky_ventilatoru_dozor": 35}),
            (("TARGET", "BOILER", "TEMP", "64 °C"), {"pozadovana_teplota_kotle_ut": 64}),
            (("TIME", "SETTINGS", "", "08:00 MO"), {"den_v_tydnu": "Pondělí"}),
            (("FAN", "SPEED", "", "50 %"), {"otacky_ventilatoru": 50}),
            (("SOLL", "KESSEL", "TEMP", "61 °C"), {"pozadovana_teplota_kotle_ut": 61}),
            (("ZEIT", "EINSTELLUNG", "", "09:15 DI"), {"den_v_tydnu": "Úterý"}),
            (("ECO", "OFFSET", "", "-4 °C"), {"ekonomicka_korekce": -4}),
            (("NACHT", "KORREKTUR", "", "-2 °C"), {"nocni_korekce": -2}),
        ]
        for snap, expected in cases:
            with self.subTest(snap=snap):
                self.assertEqual(parse_menu_values(snap, self.tr_cs), expected)

        self.assertTrue(is_boiler_off_state("WYŁĄCZONY"))
        self.assertTrue(is_boiler_off_state("AUS"))
        self.assertTrue(is_boiler_off_state("Stopped"))
        self.assertTrue(is_boiler_heating_state("PRACA"))
        self.assertTrue(is_boiler_heating_state("HEIZEN"))
        self.assertTrue(is_boiler_heating_state("Heating"))

    def test_parse_menu_values_all_five_off_cases(self):
        for off_word in ("VYP", "OFF", "WYŁ", "AUS", "KI"):
            with self.subTest(off_word=off_word):
                self.assertEqual(
                    parse_menu_values(("DOBA", "PROFOUKNUTI", "VENTILATORU", off_word), self.tr_cs),
                    {"doba_profouknuti_ventilatoru": 0},
                )
                self.assertEqual(
                    parse_menu_values(("NASOBEK", "PODAVANI", "", off_word), self.tr_cs),
                    {"nasobek_podavani": 0},
                )
                self.assertEqual(
                    parse_menu_values(("DOBA", "PODAVANI", "", off_word), self.tr_cs),
                    {"doba_podavani": 0},
                )
                self.assertEqual(
                    parse_menu_values(("TEPLOTA", "ZAPNUTI", "CERPADLA", off_word), self.tr_cs),
                    {"teplota_zapnuti_cerpadla_ut": "None"},
                )
                self.assertEqual(
                    parse_menu_values(("T.U.V.", "VYP.", "CERPADLA", off_word), self.tr_cs),
                    {"teplota_vypnuti_cerpadla_tuv": "VYP"},
                )
                self.assertEqual(
                    parse_menu_values(("T.U.V.", "VYP.", "CERPADLA", off_word), self.tr_en),
                    {"teplota_vypnuti_cerpadla_tuv": "OFF"},
                )

    def test_parse_menu_values_out_of_range_rejected(self):
        cases = [
            ("POZADOVANA", "TEPLOTA", "KOTLE", "150 °C"),
            ("OTACKY", "VENTILATORU", "", "120 %"),
            ("EKONOMICKA", "KOREKCE", "", "-50 °C"),
            ("NASOBEK", "PODAVANI", "", "150"),
            ("DOBA", "PODAVANI", "", "40000 s"),
        ]
        for snap in cases:
            with self.subTest(snap=snap):
                self.assertEqual(parse_menu_values(snap, self.tr_cs), {})

    def test_detect_dhw_priority(self):
        self.assertTrue(detect_dhw_priority(("21:55 NOR", "Tzad=60°C", "PRIOR. Ttuv", "Regulace"), True))
        self.assertFalse(detect_dhw_priority(("21:55 NOR", "Tzad=60°C", "", "Regulace"), True))
        self.assertIsNone(detect_dhw_priority(("21:55 NOR", "Tzad=60°C", "PRIOR. Ttuv", "Regulace"), False))

    def test_format_lcd_preview(self):
        snap = ("21:55 NOR", "Tzad=60°C", "", "Dozor")
        state, attrs = format_lcd_preview(snap, True)
        self.assertEqual(state, "21:55 NOR | Tzad=60°C | Dozor")
        self.assertEqual(
            attrs,
            {
                "line_1": "21:55 NOR",
                "line_2": "Tzad=60°C",
                "line_3": "",
                "line_4": "Dozor",
                "screen": "21:55 NOR\nTzad=60°C\n\nDozor",
                "is_main_screen": True,
                "edit_mode": False,
            },
        )
        _, edit_attrs = format_lcd_preview(snap, False, edit_mode=True)
        self.assertTrue(edit_attrs["edit_mode"])
        blank_state, _ = format_lcd_preview(("", "", "", ""), False)
        self.assertEqual(blank_state, "—")

    def test_format_lcd_preview_clamped_to_255(self):
        snap = ("A" * 100, "B" * 100, "C" * 100, "D" * 100)
        state, _ = format_lcd_preview(snap, False)
        self.assertEqual(len(state), 255)

    def test_resolve_preset_mode_code(self):
        self.assertEqual(resolve_preset_mode_code("Ekonomický", self.tr_cs), "EKO")
        self.assertEqual(resolve_preset_mode_code("Den / Noc", self.tr_cs), "D/N")
        self.assertEqual(resolve_preset_mode_code("Den/Noc", self.tr_cs), "D/N")
        self.assertEqual(resolve_preset_mode_code("Room thermostat", self.tr_en), "TERM")
        self.assertEqual(resolve_preset_mode_code("kal", self.tr_cs), "KAL")
        self.assertIsNone(resolve_preset_mode_code("invalid_mode", self.tr_cs))
        self.assertIsNone(resolve_preset_mode_code("   ", self.tr_cs))

    def test_preset_mode_controller_already_active(self):
        ctrl = PresetModeController()
        self.assertFalse(ctrl.start("NOR", is_main_screen=True, current_code="NOR"))
        self.assertFalse(ctrl.active)

    def test_preset_mode_controller_multistep_happy_path(self):
        ctrl = PresetModeController()
        self.assertTrue(ctrl.start("KAL", is_main_screen=True, current_code="NOR"))
        tx = []
        t = 10.0

        # Step 1: NOR -> EKO
        for dt in (0.0, 0.1, 0.2):
            tx.append(ctrl.next_tx_action(t + dt))
        self.assertIsNone(ctrl.tick(t + 0.8, True, "EKO"))

        # Step 2: EKO -> D/N
        for dt in (0.9, 1.0, 1.1):
            tx.append(ctrl.next_tx_action(t + dt))
        self.assertIsNone(ctrl.tick(t + 1.7, True, "D/N"))

        # Step 3: D/N -> KAL
        for dt in (1.8, 1.9, 2.0):
            tx.append(ctrl.next_tx_action(t + dt))
        self.assertEqual(ctrl.tick(t + 2.2, True, "KAL"), "done")
        self.assertFalse(ctrl.active)
        self.assertEqual(
            tx,
            [("zmena_rezimu", True), ("idle", False), ("idle", False)] * 3,
        )

    def test_preset_mode_controller_starts_from_menu(self):
        ctrl = PresetModeController()
        self.assertTrue(ctrl.start("EKO", is_main_screen=False, current_code="NOR"))
        self.assertEqual(ctrl.next_tx_action(1.0), ("zpet", True))
        self.assertEqual(ctrl.next_tx_action(1.1), ("idle", False))
        self.assertEqual(ctrl.next_tx_action(1.2), ("idle", False))
        self.assertIsNone(ctrl.tick(1.8, True, "NOR"))
        self.assertEqual(ctrl.next_tx_action(1.9), ("zmena_rezimu", True))
        self.assertEqual(ctrl.next_tx_action(2.0), ("idle", False))
        self.assertEqual(ctrl.next_tx_action(2.1), ("idle", False))
        self.assertEqual(ctrl.tick(2.3, True, "EKO"), "done")
        self.assertFalse(ctrl.active)

    def test_preset_mode_controller_detects_unreachable_mode_loop(self):
        ctrl = PresetModeController()
        self.assertTrue(ctrl.start("TERM", is_main_screen=True, current_code="NOR"))
        for next_code in ("EKO", "D/N"):
            ctrl.next_tx_action(0.0)
            ctrl.next_tx_action(0.1)
            ctrl.next_tx_action(0.2)
            self.assertIsNone(ctrl.tick(0.8, True, next_code))

        ctrl.next_tx_action(1.0)
        ctrl.next_tx_action(1.1)
        ctrl.next_tx_action(1.2)
        self.assertEqual(ctrl.tick(1.8, True, "NOR"), "aborted")
        self.assertFalse(ctrl.active)
        self.assertIn("TERM", ctrl.last_message)

    def test_preset_mode_controller_timeout_aborts_after_retries(self):
        ctrl = PresetModeController()
        self.assertTrue(ctrl.start("EKO", is_main_screen=True, current_code="NOR"))
        t = 0.0
        for attempt in range(ctrl.MAX_STALL_RETRIES + 1):
            ctrl.next_tx_action(t)
            ctrl.next_tx_action(t + 0.1)
            ctrl.next_tx_action(t + 0.2)
            outcome = ctrl.tick(t + 3.0, True, "NOR")
            if attempt < ctrl.MAX_STALL_RETRIES:
                self.assertIsNone(outcome)
            else:
                self.assertEqual(outcome, "aborted")
            t += 4.0
        self.assertFalse(ctrl.active)

    def test_preset_mode_controller_release_cooldown_and_stall_budget(self):
        ctrl = PresetModeController()
        self.assertTrue(ctrl.start("NOR", is_main_screen=True, current_code="D/N"))

        # Release cooldown holds intermediate mode in WAIT_CHANGE until >= 0.4 s after 2nd btn_idle
        ctrl.next_tx_action(0.0)
        ctrl.next_tx_action(0.1)
        ctrl.next_tx_action(0.2)  # release_until = 0.6
        self.assertIsNone(ctrl.tick(0.5, True, "KAL"))
        self.assertIsNone(ctrl.next_tx_action(0.55))
        self.assertIsNone(ctrl.tick(0.7, True, "KAL"))
        self.assertEqual(ctrl.next_tx_action(0.75), ("zmena_rezimu", True))

        # Target code finishes immediately even before cooldown expires
        ctrl2 = PresetModeController()
        self.assertTrue(ctrl2.start("KAL", is_main_screen=True, current_code="D/N"))
        ctrl2.next_tx_action(0.0)
        ctrl2.next_tx_action(0.1)
        ctrl2.next_tx_action(0.2)  # release_until = 0.6
        self.assertEqual(ctrl2.tick(0.3, True, "KAL"), "done")

        # 3-step transition (D/N -> KAL -> TERM -> NOR) with 2 stall retries per step (> 6 presses)
        ctrl3 = PresetModeController()
        self.assertTrue(ctrl3.start("NOR", is_main_screen=True, current_code="D/N"))
        t = 0.0
        transitions = [("D/N", "KAL"), ("KAL", "TERM"), ("TERM", "NOR")]
        for prev_mode, next_mode in transitions:
            for retry in range(ctrl3.MAX_STALL_RETRIES):
                ctrl3.next_tx_action(t)
                ctrl3.next_tx_action(t + 0.1)
                ctrl3.next_tx_action(t + 0.2)
                self.assertIsNone(ctrl3.tick(t + 2.5, True, prev_mode))
                t += 3.0
            ctrl3.next_tx_action(t)
            ctrl3.next_tx_action(t + 0.1)
            ctrl3.next_tx_action(t + 0.2)
            outcome = ctrl3.tick(t + 0.8, True, next_mode)
            if next_mode == "NOR":
                self.assertEqual(outcome, "done")
            else:
                self.assertIsNone(outcome)
            t += 1.0
        self.assertFalse(ctrl3.active)

    def test_clock_drift_minutes(self):
        self.assertEqual(compute_clock_drift_minutes("21:55", datetime(2026, 12, 27, 21, 55)), 0)
        self.assertEqual(compute_clock_drift_minutes("21:57", datetime(2026, 12, 27, 21, 55)), 2)
        self.assertEqual(compute_clock_drift_minutes("21:52", datetime(2026, 12, 27, 21, 55)), -3)
        self.assertEqual(compute_clock_drift_minutes("23:59", datetime(2026, 12, 28, 0, 1)), -2)
        self.assertEqual(compute_clock_drift_minutes("00:01", datetime(2026, 12, 27, 23, 59)), 2)
        self.assertIsNone(compute_clock_drift_minutes("99:00", datetime(2026, 12, 27, 21, 55)))
        self.assertIsNone(compute_clock_drift_minutes("bad", datetime(2026, 12, 27, 21, 55)))

    def test_parse_time_field(self):
        self.assertEqual(parse_time_field(("NASTAVENI", "HODIN", "", "23:58"), "hour"), 23)
        self.assertEqual(parse_time_field(("Hodina", "", "", "23:"), "hour"), 23)
        self.assertEqual(parse_time_field(("NASTAVENI", "HODIN", "", "7"), "hour"), 7)
        self.assertEqual(parse_time_field(("NASTAVENI", "MINUT", "", "23:58"), "minute"), 58)
        self.assertEqual(parse_time_field(("Minuta", "", "", ":34"), "minute"), 34)
        self.assertEqual(parse_time_field(("NASTAVENI", "MINUT", "", "05"), "minute"), 5)
        self.assertEqual(parse_time_field(("Den", "", "", "NE"), "day"), 6)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "23:58 PO"), "day"), 0)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "PN"), "day"), 0)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "MO"), "day"), 0)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "DI"), "day"), 1)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "Neděle"), "day"), 6)
        self.assertEqual(parse_time_field(("NASTAVENI", "DNE", "", "Wednesday"), "day"), 2)
        self.assertIsNone(parse_time_field(("NASTAVENI", "HODIN", "", "  "), "hour"))

    def test_circular_step_direction(self):
        self.assertEqual(circular_step_direction(23, 0, 24), "sipka_nahoru")
        self.assertEqual(circular_step_direction(0, 23, 24), "sipka_dolu")
        self.assertEqual(circular_step_direction(58, 1, 60), "sipka_nahoru")
        self.assertEqual(circular_step_direction(1, 58, 60), "sipka_dolu")
        self.assertEqual(circular_step_direction(6, 0, 7), "sipka_nahoru")
        self.assertEqual(circular_step_direction(0, 6, 7), "sipka_dolu")

    def test_resolve_climate_target_write(self):
        # User scenario: D/N night 65/-4/61 -> request 62 adjusts nocni_korekce to -3
        param, val, reason = resolve_climate_target_write(
            62,
            mode_code="D/N",
            effective_tzad=61,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("nocni_korekce", -3))
        self.assertIn("D/N", reason)

        # D/N night out of correction range (50 - 65 = -15) -> compensated base temp 50 - (-4) = 54
        param, val, _ = resolve_climate_target_write(
            50,
            mode_code="D/N",
            effective_tzad=61,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 54))

        # D/N day (effective == base) -> direct base temp write
        param, val, _ = resolve_climate_target_write(
            62,
            mode_code="D/N",
            effective_tzad=65,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 62))

        # EKO in correction range (-10..0): 62 - 65 = -3 -> ekonomicka_korekce = -3
        param, val, _ = resolve_climate_target_write(
            62,
            mode_code="EKO",
            effective_tzad=60,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("ekonomicka_korekce", -3))

        # EKO above base (68 - 65 = +3 > 0) -> compensated base temp 68 - (-5) = 73
        param, val, _ = resolve_climate_target_write(
            68,
            mode_code="EKO",
            effective_tzad=60,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 73))

        # KAL with active offset -3 (62 - 65) -> compensated base temp 64 - (-3) = 67
        param, val, _ = resolve_climate_target_write(
            64,
            mode_code="KAL",
            effective_tzad=62,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 67))

        # DHW priority active -> direct base temp write (clamped to 35..90)
        param, val, _ = resolve_climate_target_write(
            62,
            mode_code="D/N",
            effective_tzad=61,
            base_temp=65,
            night_corr=-4,
            eco_corr=-5,
            dhw_priority=True,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 62))

        # Unknown base_temp fallback -> direct base temp write
        param, val, _ = resolve_climate_target_write(
            62,
            mode_code="D/N",
            effective_tzad=61,
            base_temp=None,
            night_corr=-4,
            eco_corr=-5,
        )
        self.assertEqual((param, val), ("pozadovana_teplota_kotle_ut", 62))

    def test_parse_service_menu_all_18_screens_and_no_main_collision(self):
        cases = [
            (("Jazyk", "", "", "cesky"), {"servis_jazyk": "cesky"}),
            (("Teplota zap-", "nuti t.u.v.", "cerpadla", "VYP"), {"teplota_zapnuti_cerpadla_tuv": "None"}),
            (("Teplota zap-", "nuti t.u.v.", "cerpadla", "45°C"), {"teplota_zapnuti_cerpadla_tuv": 45}),
            (("Teplota zap-", "nuti podl.", "cerpadla", "VYP"), {"teplota_zapnuti_cerpadla_podlahovky": "None"}),
            (("Teplota zap-", "nuti podl.", "cerpadla", "35°C"), {"teplota_zapnuti_cerpadla_podlahovky": 35}),
            (("Teplota zap-", "nuti cirk.", "cerpadla", "VYP"), {"teplota_zapnuti_cerpadla_cirkulace": "None"}),
            (("Teplota zap-", "nuti cirk.", "cerpadla", "40°C"), {"teplota_zapnuti_cerpadla_cirkulace": 40}),
            (("Teplota vyp-", "nuti podl.", "cerpadla", "VYP"), {"teplota_vypnuti_cerpadla_podlahovky": "None"}),
            (("Teplota vyp-", "nuti podl.", "cerpadla", "30°C"), {"teplota_vypnuti_cerpadla_podlahovky": 30}),
            (("Teplota vyp-", "nuti cirk.", "cerpadla", "VYP"), {"teplota_vypnuti_cerpadla_cirkulace": "None"}),
            (("Teplota vyp-", "nuti cirk.", "cerpadla", "32°C"), {"teplota_vypnuti_cerpadla_cirkulace": 32}),
            (("Doba", "uhasinani", "", "2h"), {"doba_uhasinani": 2}),
            (("Doba", "uhasinani", "", "VYP"), {"doba_uhasinani": 0}),
            (("Doba", "topeni", "", "4h"), {"doba_topeni": 4}),
            (("Doba", "topeni", "", "VYP"), {"doba_topeni": 0}),
            (("Doba", "presypavani", "paliva", "5min"), {"doba_presypavani_paliva": 5}),
            (("Doba", "presypavani", "paliva", "VYP"), {"doba_presypavani_paliva": 0}),
            (("Teplota", "podavace", "- alarm", "70°C"), {"teplota_podavace_alarm": 70}),
            (("Priorita", "t.u.v.", "", "NE"), {"priorita_tuv_nastaveni": "OFF"}),
            (("Priorita", "t.u.v.", "", "ANO"), {"priorita_tuv_nastaveni": "ON"}),
            (("Priorita", "t.u.v.", "", "NO"), {"priorita_tuv_nastaveni": "OFF"}),
            (("Priorita", "t.u.v.", "", "YES"), {"priorita_tuv_nastaveni": "ON"}),
            (("Cas", "vypnuti", "cerpadla", "3min"), {"cas_vypnuti_cerpadla": 3}),
            (("Cas", "nedostatku", "paliva", "90min"), {"cas_nedostatku_paliva": 90}),
            (("Maximalni", "vykon", "ventilatoru", "45"), {"maximalni_vykon_ventilatoru": 45}),
            (("Minimalni", "vykon", "ventilatoru", "23"), {"minimalni_vykon_ventilatoru": 23}),
            (("", "Hystereze", "", "2°C"), {"hystereze": 2}),
            (("Maximalni", "teplota", "", "80°C"), {"maximalni_teplota": 80}),
            (("Minimalni", "teplota", "", "40°C"), {"minimalni_teplota": 40}),
            # Main-menu pump screens must not collide with service-menu pump matchers
            (("Teplota", "zapnuti", "cerpadla u.t", "35°C"), {"teplota_zapnuti_cerpadla_ut": 35}),
            (("Teplota vyp-", "nuti cer-", "padla t.u.v.", "VYP"), {"teplota_vypnuti_cerpadla_tuv": "VYP"}),
            (("Temp.", "zalaczenia", "pompy C.W.U.", "42°C"), {"teplota_zapnuti_cerpadla_tuv": 42}),
        ]
        for snap, expected in cases:
            with self.subTest(snap=snap):
                self.assertEqual(parse_menu_values(snap, self.tr_cs), expected)

    def test_is_service_menu_page_and_pin_prompt_page(self):
        self.assertTrue(is_service_menu_page(("Servisni", "nastaveni", "12-11-2015", "v2.22c")))
        self.assertTrue(is_service_menu_page(("Service", "settings", "", "v2.22c")))
        self.assertFalse(is_service_menu_page(("Jazyk", "", "", "cesky")))

        self.assertTrue(is_pin_prompt_page(("Zadejte", "kod", "", "0000")))
        self.assertTrue(is_pin_prompt_page(("Enter", "PIN", "", "****")))
        self.assertTrue(is_pin_prompt_page(("Haslo", "", "", "----")))
        self.assertTrue(is_pin_prompt_page(("", "", "", "0000")))
        self.assertFalse(is_pin_prompt_page(("Jazyk", "", "", "cesky")))
        self.assertFalse(is_pin_prompt_page(("Maximalni", "vykon", "ventilatoru", "45")))

    def test_manual_control_page_and_fan_speed(self):
        for snap in (
                ("Rucni", "ovladani", "50%", ""),
                ("Rucni", "ovladani", "", ""),
                ("Ruční", "podávání", "25%", ""),
                ("Reczne", "sterowanie", "40%", ""),
                ("Manual", "control", "60%", ""),
                ("Handbetrieb", "", "30%", ""),
        ):
            with self.subTest(snap=snap):
                self.assertTrue(is_manual_control_page(snap))
        self.assertFalse(is_manual_control_page(("Servisni", "nastaveni", "12-11-2015", "v2.22c")))
        self.assertFalse(is_manual_control_page(("Otacky", "ventilatoru", "", "45%")))

        self.assertEqual(parse_manual_fan_speed(("Rucni", "ovladani", "50%", "")), 50)
        self.assertEqual(parse_manual_fan_speed(("Rucni", "ovladani", "49%", "")), 49)
        self.assertEqual(parse_manual_fan_speed(("Rucni", "ovladani", "", "35%")), 35)
        self.assertIsNone(parse_manual_fan_speed(("Rucni", "ovladani", "", "")))
        self.assertIsNone(parse_manual_fan_speed(("Otacky", "ventilatoru", "", "45%")))


if __name__ == "__main__":
    unittest.main()
