import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

from i18n import TRANSLATIONS
from state_machine import (
    ManualControlController,
    ParameterWriteController,
    ServiceMenuReadController,
    TimeSyncController,
)


def _press_tx(ctrl, t: float, expected_btn: str):
    a1 = ctrl.next_tx_action(t)
    a2 = ctrl.next_tx_action(t + 0.1)
    a3 = ctrl.next_tx_action(t + 0.2)
    assert a1 == (expected_btn, True), f"Expected ({expected_btn}, True), got {a1}"
    assert a2 == ("idle", False), f"Expected ('idle', False), got {a2}"
    assert a3 == ("idle", False), f"Expected ('idle', False), got {a3}"


class TestParameterWriteController(unittest.TestCase):
    def setUp(self):
        self.tr = TRANSLATIONS["cs"]

    def test_start_rejects_invalid_param_and_out_of_range(self):
        ctrl = ParameterWriteController()
        self.assertFalse(ctrl.start("neexistujici_param", 50, True))
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", 20, True))
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", 95, True))
        self.assertFalse(ctrl.active)

    def test_increase_value_with_steady_and_blinking_lcd(self):
        for blinking in (False, True):
            with self.subTest(blinking=blinking):
                ctrl = ParameterWriteController()
                self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 63, True))

                # Find page (shortest direction: UP for pozadovana_teplota_kotle_ut)
                _press_tx(ctrl, 0.0, "sipka_nahoru")
                page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
                self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))

                # Enter edit mode
                _press_tx(ctrl, 1.0, "enter")
                self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

                # Step 60 -> 61 -> 62 -> 63
                t = 2.0
                for val in (61, 62, 63):
                    _press_tx(ctrl, t, "sipka_nahoru")
                    if blinking:
                        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", ""), self.tr)
                    ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
                    if blinking:
                        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", ""), self.tr)
                    ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
                    self.assertIsNone(ctrl.tick(t + 0.6, False, page, self.tr))
                    t += 1.0

                # Save with ENTER and return HOME
                _press_tx(ctrl, t, "enter")
                self.assertIsNone(ctrl.tick(t + 0.9, False, page, self.tr))
                _press_tx(ctrl, t + 1.0, "zpet")
                self.assertEqual(ctrl.tick(t + 1.4, True, ("21:55 NOR", "Tzad=63°C", "", "Regulace"), self.tr), "done")
                self.assertEqual(ctrl.final_value, 63)
                self.assertFalse(ctrl.active)

    def test_decrease_value_happy_path(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 58, True))

        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

        for idx, val in enumerate((59, 58)):
            t = 2.0 + idx
            _press_tx(ctrl, t, "sipka_dolu")
            ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
            ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
            self.assertIsNone(ctrl.tick(t + 0.6, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.9, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.4, True, ("21:55 NOR", "Tzad=58°C", "", "Regulace"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 58)

    def test_already_at_target_skips_enter(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 60, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        # Must go straight to zpet (never enter)
        _press_tx(ctrl, 1.0, "zpet")
        self.assertEqual(ctrl.tick(1.4, True, ("21:55 NOR", "Tzad=60°C", "", "Regulace"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 60)

    def test_start_from_vyp_steps_up_to_numeric_range(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("teplota_zapnuti_cerpadla_ut", 26, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("TEPLOTA", "ZAPNUTI", "CERPADLA", "VYP")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

        for idx, val in enumerate((25, 26)):
            t = 2.0 + idx
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("TEPLOTA", "ZAPNUTI", "CERPADLA", f"{val} °C"), self.tr)
            ctrl.on_live_snapshot(("TEPLOTA", "ZAPNUTI", "CERPADLA", f"{val} °C"), self.tr)
            self.assertIsNone(ctrl.tick(t + 0.6, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.9, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.4, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 26)

    def test_safety_page_title_lock_aborts_without_enter(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 62, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        other_page = ("NOCNI", "KOREKCE", "", "-3 °C")
        ctrl.on_live_snapshot(other_page, self.tr)
        ctrl.on_live_snapshot(other_page, self.tr)
        self.assertIsNone(ctrl.tick(2.6, False, other_page, self.tr))
        _press_tx(ctrl, 3.0, "zpet")
        self.assertEqual(ctrl.tick(3.4, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "aborted")
        self.assertIn("opustila se stránka", ctrl.last_message)

    def test_boiler_internal_limit_saves_reached_boundary(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 80, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "74 °C")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "75 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "75 °C"), self.tr)
        self.assertIsNone(ctrl.tick(2.6, False, page, self.tr))

        _press_tx(ctrl, 3.0, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(5.0, False, page, self.tr))
        _press_tx(ctrl, 5.5, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(7.5, False, page, self.tr))

        _press_tx(ctrl, 8.0, "enter")
        self.assertIsNone(ctrl.tick(8.9, False, page, self.tr))
        _press_tx(ctrl, 9.0, "zpet")
        self.assertEqual(ctrl.tick(9.4, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 75)

    def test_oscillation_guard_saves_closest_value(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 61, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.8, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.9, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "62 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "62 °C"), self.tr)
        self.assertIsNone(ctrl.tick(2.6, False, page, self.tr))

        _press_tx(ctrl, 3.0, "sipka_dolu")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"), self.tr)
        self.assertIsNone(ctrl.tick(3.6, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.9, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.4, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 60)

    def test_write_vyp_off_on_supported_params_and_persist_final_fields(self):
        cases = [
            ("doba_podavani", ("DOBA", "PODAVANI", "", "2 s"), "1 s", 0, "sipka_nahoru"),
            ("doba_profouknuti_ventilatoru", ("DOBA", "PROFOUKNUTI", "VENTILATORU", "5 s"), None, None, "sipka_dolu"),
            ("teplota_vypnuti_cerpadla_tuv", ("T.U.V.", "VYP.", "CERPADLA", "30 °C"), None, 0, "sipka_nahoru"),
            ("teplota_zapnuti_cerpadla_ut", ("TEPLOTA", "ZAPNUTI", "CERPADLA", "25 °C"), None, None, "sipka_nahoru"),
        ]
        for key, start_page, mid_val, target_arg, find_btn in cases:
            with self.subTest(param=key):
                ctrl = ParameterWriteController()
                self.assertTrue(ctrl.start(key, target_arg, True))
                _press_tx(ctrl, 0.0, find_btn)
                self.assertIsNone(ctrl.tick(0.8, False, start_page, self.tr))
                _press_tx(ctrl, 1.0, "enter")
                self.assertIsNone(ctrl.tick(1.9, False, start_page, self.tr))

                t = 2.0
                title = start_page[:3]
                if mid_val is not None:
                    _press_tx(ctrl, t, "sipka_dolu")
                    ctrl.on_live_snapshot((*title, mid_val), self.tr)
                    ctrl.on_live_snapshot((*title, mid_val), self.tr)
                    self.assertIsNone(ctrl.tick(t + 0.6, False, start_page, self.tr))
                    t += 1.0

                _press_tx(ctrl, t, "sipka_dolu")
                ctrl.on_live_snapshot((*title, "VYP"), self.tr)
                ctrl.on_live_snapshot((*title, "VYP"), self.tr)
                self.assertIsNone(ctrl.tick(t + 0.6, False, start_page, self.tr))

                _press_tx(ctrl, t + 1.0, "enter")
                self.assertIsNone(ctrl.tick(t + 1.9, False, start_page, self.tr))
                _press_tx(ctrl, t + 2.0, "zpet")
                self.assertEqual(ctrl.tick(t + 2.4, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
                self.assertFalse(ctrl.active)
                self.assertEqual(ctrl.last_param_key, key)
                self.assertTrue(ctrl.final_is_off)
                self.assertEqual(ctrl.final_value, 0)

    def test_find_retries_one_extra_pass_if_page_skipped_on_first_pass(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("nocni_korekce", -3, True))
        main_page = ("0:28   D/N", "", "Tzad = 61°C", "Dozor")
        t = 0.0
        # Pass 1 skips Nocni korekce and wraps back to main screen
        for snap, is_main in (
                (("Pozadovana", "teplota", "kotle u.t.", "65°C"), False),
                (("Ekonomicka", "korekce", "", "-5°C"), False),
                (main_page, True),
        ):
            _press_tx(ctrl, t, "sipka_nahoru")
            self.assertIsNone(ctrl.tick(t + 0.8, is_main, snap, self.tr))
            t += 1.0

        self.assertTrue(ctrl.active)
        self.assertEqual(ctrl.find_passes, 1)
        self.assertEqual(ctrl.state, "FIND_SEND_DOWN")

        # Pass 2 finds Nocni korekce, edits -4 -> -3, saves, returns home
        night_page = ("Nocni", "korekce", "", "-4°C")
        _press_tx(ctrl, t, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(t + 0.8, False, night_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, night_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        ctrl.on_live_snapshot(("Nocni", "korekce", "", "-3°C"), self.tr)
        ctrl.on_live_snapshot(("Nocni", "korekce", "", "-3°C"), self.tr)
        self.assertIsNone(ctrl.tick(t + 0.6, False, night_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, night_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertEqual(ctrl.final_value, -3)

        # Second controller: both passes miss -> aborts cleanly
        ctrl2 = ParameterWriteController()
        self.assertTrue(ctrl2.start("nocni_korekce", -3, True))
        t = 0.0
        outcome = None
        for pass_idx in range(2):
            for snap, is_main in (
                    (("Pozadovana", "teplota", "kotle u.t.", "65°C"), False),
                    (("Ekonomicka", "korekce", "", "-5°C"), False),
                    (main_page, True),
            ):
                _press_tx(ctrl2, t, "sipka_nahoru")
                outcome = ctrl2.tick(t + 0.8, is_main, snap, self.tr)
                t += 1.0
            if pass_idx == 0:
                self.assertIsNone(outcome)
        self.assertEqual(outcome, "aborted")
        self.assertFalse(ctrl2.active)

    def test_rejects_off_on_non_allow_off_param(self):
        ctrl = ParameterWriteController()
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", 0, True))
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", None, True))
        self.assertFalse(ctrl.active)

    def test_service_menu_rejects_readonly_safety_and_language_params(self):
        ctrl = ParameterWriteController()
        for ro_key, val in (
                ("servis_jazyk", 1),
                ("teplota_podavace_alarm", 75),
                ("maximalni_teplota", 85),
        ):
            with self.subTest(key=ro_key):
                self.assertFalse(ctrl.start(ro_key, val, True))
                self.assertFalse(ctrl.active)

    def test_service_menu_numeric_write_uses_up_search_and_two_step_exit(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("hystereze", 3, True))
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        t = 0.0

        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("Jazyk", "", "", "cesky"), self.tr))
        t += 1.0
        # hystereze is in SERVICE_MENU_SEARCH_UP_PARAMS -> sipka_nahoru inside submenu
        _press_tx(ctrl, t, "sipka_nahoru")
        hyst_page = ("", "Hystereze", "", "2°C")
        self.assertIsNone(ctrl.tick(t + 0.8, False, hyst_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, hyst_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        ctrl.on_live_snapshot(("", "Hystereze", "", "3°C"), self.tr)
        ctrl.on_live_snapshot(("", "Hystereze", "", "3°C"), self.tr)
        self.assertIsNone(ctrl.tick(t + 0.6, False, hyst_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, ("", "Hystereze", "", "3°C"), self.tr))
        t += 1.0
        # Two-level exit: first zpet lands on Servisni nastaveni, second on main screen
        _press_tx(ctrl, t, "zpet")
        self.assertIsNone(ctrl.tick(t + 0.9, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertEqual(ctrl.final_value, 3)
        self.assertFalse(ctrl.final_is_off)

    def test_service_menu_allow_off_pump_write_both_directions(self):
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        pump_title = ("Teplota zap-", "nuti t.u.v.", "cerpadla")

        # VYP -> 21°C
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("teplota_zapnuti_cerpadla_tuv", 21, True))
        t = 0.0
        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("Jazyk", "", "", "cesky"), self.tr))
        t += 1.0
        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, (*pump_title, "VYP"), self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, (*pump_title, "VYP"), self.tr))
        t += 1.0
        for val in (20, 21):
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot((*pump_title, f"{val}°C"), self.tr)
            ctrl.on_live_snapshot((*pump_title, f"{val}°C"), self.tr)
            self.assertIsNone(ctrl.tick(t + 0.6, False, (*pump_title, "VYP"), self.tr))
            t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, (*pump_title, "21°C"), self.tr))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertEqual(ctrl.final_value, 21)
        self.assertFalse(ctrl.final_is_off)

        # 20°C -> VYP
        ctrl2 = ParameterWriteController()
        self.assertTrue(ctrl2.start("teplota_zapnuti_cerpadla_tuv", 0, True))
        t = 0.0
        _press_tx(ctrl2, t, "sipka_dolu")
        self.assertIsNone(ctrl2.tick(t + 0.8, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.8, False, (*pump_title, "20°C"), self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.9, False, (*pump_title, "20°C"), self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "sipka_dolu")
        ctrl2.on_live_snapshot((*pump_title, "VYP"), self.tr)
        ctrl2.on_live_snapshot((*pump_title, "VYP"), self.tr)
        self.assertIsNone(ctrl2.tick(t + 0.6, False, (*pump_title, "20°C"), self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.9, False, (*pump_title, "VYP"), self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "zpet")
        self.assertEqual(ctrl2.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertTrue(ctrl2.final_is_off)
        self.assertEqual(ctrl2.final_value, 0)

    def test_service_menu_bool_write_direct_and_flipped_direction(self):
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        prio_page = ("Priorita", "t.u.v.", "", "NE")

        # Direct UP toggle NE -> ANO
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("priorita_tuv_nastaveni", 1, True))
        t = 0.0
        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("Jazyk", "", "", "cesky"), self.tr))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(t + 0.8, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        ctrl.on_live_snapshot(("Priorita", "t.u.v.", "", "ANO"), self.tr)
        ctrl.on_live_snapshot(("Priorita", "t.u.v.", "", "ANO"), self.tr)
        self.assertIsNone(ctrl.tick(t + 0.6, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, ("Priorita", "t.u.v.", "", "ANO"), self.tr))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertEqual(ctrl.final_value, 1)

        # Fallback: UP does not toggle -> timeout flips direction to DOWN -> ANO
        ctrl2 = ParameterWriteController()
        self.assertTrue(ctrl2.start("priorita_tuv_nastaveni", True, True))
        t = 0.0
        _press_tx(ctrl2, t, "sipka_dolu")
        self.assertIsNone(ctrl2.tick(t + 0.8, False, svc_entry, self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.8, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.9, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "sipka_nahoru")
        # Wait past EDIT_STEP_WAIT_S with no change -> flips to sipka_dolu
        self.assertIsNone(ctrl2.tick(t + 2.0, False, prio_page, self.tr))
        t += 2.1
        _press_tx(ctrl2, t, "sipka_dolu")
        ctrl2.on_live_snapshot(("Priorita", "t.u.v.", "", "ANO"), self.tr)
        ctrl2.on_live_snapshot(("Priorita", "t.u.v.", "", "ANO"), self.tr)
        self.assertIsNone(ctrl2.tick(t + 0.6, False, prio_page, self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "enter")
        self.assertIsNone(ctrl2.tick(t + 0.9, False, ("Priorita", "t.u.v.", "", "ANO"), self.tr))
        t += 1.0
        _press_tx(ctrl2, t, "zpet")
        self.assertEqual(ctrl2.tick(t + 0.4, True, main_page, self.tr), "done")
        self.assertEqual(ctrl2.final_value, 1)

    def test_service_menu_write_aborts_on_pin_prompt(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("hystereze", 3, True))
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, svc_entry, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, ("Zadejte", "kod", "", "0000"), self.tr))
        self.assertIn("PIN", ctrl.last_message)
        _press_tx(ctrl, 2.0, "zpet")
        self.assertEqual(ctrl.tick(2.4, True, ("0:30   D/N", "", "", "Dozor"), self.tr), "aborted")

    def test_service_menu_write_aborts_on_unexpected_edit_mode(self):
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        # Unexpected edit_mode during SERVICE_ENTER_WAIT
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("hystereze", 3, True))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, svc_entry, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, ("Jazyk", "", "", "cesky"), self.tr, edit_mode=True))
        self.assertIn("editační režim", ctrl.last_message)
        _press_tx(ctrl, 2.0, "zpet")
        self.assertEqual(ctrl.tick(2.4, True, main_page, self.tr), "aborted")

        # Unexpected edit_mode during FIND_WAIT_PAGE
        ctrl2 = ParameterWriteController()
        self.assertTrue(ctrl2.start("hystereze", 3, True))
        _press_tx(ctrl2, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl2.tick(0.8, False, svc_entry, self.tr))
        _press_tx(ctrl2, 1.0, "enter")
        self.assertIsNone(ctrl2.tick(1.8, False, ("Jazyk", "", "", "cesky"), self.tr, edit_mode=False))
        _press_tx(ctrl2, 2.0, "sipka_nahoru")
        self.assertIsNone(ctrl2.tick(2.8, False, ("Minimalni", "teplota", "", "40°C"), self.tr, edit_mode=True))
        self.assertIn("editační režim", ctrl2.last_message)
        _press_tx(ctrl2, 3.0, "zpet")
        self.assertEqual(ctrl2.tick(3.4, True, main_page, self.tr), "aborted")


class TestTimeSyncController(unittest.TestCase):
    def test_full_three_field_happy_path_with_circular_wrap_and_blink(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 0, 1, 10)  # Monday (0)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        # 1. Navigate to NASTAVENI CASU
        _press_tx(ctrl, 0.0, "sipka_dolu")
        time_menu = ("NASTAVENI CASU", "", "", "23:58 NE")
        self.assertIsNone(ctrl.tick(0.8, False, time_menu, target_dt))

        # 2. First ENTER enters submenu (hours)
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "23")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))

        # 3. Second ENTER edits hours: 23 -> 00 (shortest circular path = UP)
        _press_tx(ctrl, 2.0, "enter")
        self.assertIsNone(ctrl.tick(2.9, False, hr_screen, target_dt))
        _press_tx(ctrl, 3.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", ""))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", "00"))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", ""))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", "00"))
        self.assertIsNone(ctrl.tick(3.5, False, hr_screen, target_dt))
        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.9, False, ("NASTAVENI", "HODIN", "", "00"), target_dt))

        # 4. UP arrow moves to minutes
        _press_tx(ctrl, 5.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "58")
        self.assertIsNone(ctrl.tick(5.8, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(5.9, False, min_screen, target_dt))

        # Edit minutes: 58 -> 59 -> 00 -> 01 (UP with blink)
        _press_tx(ctrl, 6.0, "enter")
        self.assertIsNone(ctrl.tick(6.9, False, min_screen, target_dt))
        t = 7.0
        for mv in ("59", "00", "01"):
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", ""))
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", mv))
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.5, False, min_screen, target_dt))
            t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, ("NASTAVENI", "MINUT", "", "01"), target_dt))

        # 5. UP arrow moves to day of week
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        day_screen = ("NASTAVENI", "DNE", "", "NE")
        self.assertIsNone(ctrl.tick(t + 0.8, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(t + 0.9, False, day_screen, target_dt))

        # Edit day: NE (6) -> PO (0) via UP wrap
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "DNE", "", "PO"))
        ctrl.on_live_snapshot(("NASTAVENI", "DNE", "", "PO"))
        self.assertIsNone(ctrl.tick(t + 0.5, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, ("NASTAVENI", "DNE", "", "PO"), target_dt))

        # 6. Return home
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.5, True, ("00:01 NOR", "", "", "Dozor"), target_dt), "done")
        self.assertFalse(ctrl.active)
        self.assertIn("00:01", ctrl.last_message)

    def test_skips_matching_hour_and_day(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 21, 55, 10)  # Monday (0)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("NASTAVENI CASU", "", "", "21:54 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "54")
        self.assertIsNone(ctrl.tick(2.8, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.9, False, min_screen, target_dt))

        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.9, False, min_screen, target_dt))
        _press_tx(ctrl, 4.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        self.assertIsNone(ctrl.tick(4.5, False, min_screen, target_dt))
        _press_tx(ctrl, 5.0, "enter")
        self.assertIsNone(ctrl.tick(5.9, False, ("NASTAVENI", "MINUT", "", "55"), target_dt))

        _press_tx(ctrl, 6.0, "sipka_nahoru")
        day_screen = ("NASTAVENI", "DNE", "", "PO")
        self.assertIsNone(ctrl.tick(6.8, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(6.9, False, day_screen, target_dt))

        _press_tx(ctrl, 7.0, "zpet")
        self.assertEqual(ctrl.tick(7.5, True, ("21:55 NOR", "", "", "Dozor"), target_dt), "done")

    def test_safety_page_title_lock_aborts_without_enter(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 22, 10, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("NASTAVENI CASU", "", "", "21:10 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))
        _press_tx(ctrl, 2.0, "enter")
        self.assertIsNone(ctrl.tick(2.9, False, hr_screen, target_dt))
        _press_tx(ctrl, 3.0, "sipka_nahoru")
        other = ("NOCNI", "KOREKCE", "", "-3 °C")
        ctrl.on_live_snapshot(other)
        ctrl.on_live_snapshot(other)
        self.assertIsNone(ctrl.tick(3.5, False, other, target_dt))
        _press_tx(ctrl, 4.0, "zpet")
        self.assertEqual(ctrl.tick(4.5, True, ("21:10 NOR", "", "", "Dozor"), target_dt), "aborted")
        self.assertIn("opustila se stránka", ctrl.last_message)

    def test_graceful_done_when_day_screen_unrecognized_after_edits(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 21, 55, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("NASTAVENI CASU", "", "", "21:54 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))
        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "54")
        self.assertIsNone(ctrl.tick(2.8, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.9, False, min_screen, target_dt))
        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.9, False, min_screen, target_dt))
        _press_tx(ctrl, 4.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        self.assertIsNone(ctrl.tick(4.5, False, min_screen, target_dt))
        _press_tx(ctrl, 5.0, "enter")
        self.assertIsNone(ctrl.tick(5.9, False, ("NASTAVENI", "MINUT", "", "55"), target_dt))
        _press_tx(ctrl, 6.0, "sipka_nahoru")
        unknown_day = ("NASTAVENI", "DNE", "", "???")
        self.assertIsNone(ctrl.tick(6.8, False, unknown_day, target_dt))
        self.assertIsNone(ctrl.tick(6.9, False, unknown_day, target_dt))
        _press_tx(ctrl, 7.0, "zpet")
        self.assertEqual(ctrl.tick(7.5, True, ("21:55 NOR", "", "", "Dozor"), target_dt), "done")
        self.assertIn("nerozpoznán", ctrl.last_message)

    def test_real_v222c_time_screens(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 27, 23, 36, 10)  # Sunday (6)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("Nastaveni", "casu", "", "23:34 NE"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("Hodina", "", "", "23:")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("Minuta", "", "", ":34")
        self.assertIsNone(ctrl.tick(2.8, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.9, False, min_screen, target_dt))

        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.9, False, min_screen, target_dt))
        t = 4.0
        for mv in (":35", ":36"):
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("Minuta", "", "", ""))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.5, False, min_screen, target_dt))
            t += 1.0

        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.9, False, ("Minuta", "", "", ":36"), target_dt))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        day_screen = ("Den", "", "", "NE")
        self.assertIsNone(ctrl.tick(t + 0.8, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(t + 0.9, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.5, True, ("23:36 D/N", "", "Tzad = 61°C", "Dozor"), target_dt), "done")

    def test_wait_for_minute_boundary_commits_at_zero_seconds_and_midnight_rollover(self):
        ctrl = TimeSyncController()
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=True, initial_drift_minutes=-1))
        self.assertEqual(ctrl.state, "WAIT_SYNC_WINDOW")

        # At 23:59:35 (25 s left > lead_s=10): stay safely waiting on main screen
        self.assertIsNone(ctrl.tick(0.0, True, ("23:58 D/N", "", "", "Dozor"), datetime(2026, 12, 27, 23, 59, 35)))
        self.assertEqual(ctrl.state, "WAIT_SYNC_WINDOW")
        self.assertEqual(ctrl.commit_dt, datetime(2026, 12, 28, 0, 0, 0))

        # At 23:59:51 (9 s left <= 10 s): begin navigating to Nastaveni casu
        self.assertIsNone(ctrl.tick(16.0, True, ("23:58 D/N", "", "", "Dozor"), datetime(2026, 12, 27, 23, 59, 51)))
        self.assertEqual(ctrl.state, "FIND_SEND_DOWN")

        _press_tx(ctrl, 16.0, "sipka_dolu")
        self.assertIsNone(
            ctrl.tick(16.8, False, ("Nastaveni", "casu", "", "23:58 NE"), datetime(2026, 12, 27, 23, 59, 52)))
        _press_tx(ctrl, 17.0, "enter")
        hr_screen = ("Hodina", "", "", "23:")
        self.assertIsNone(ctrl.tick(17.8, False, hr_screen, datetime(2026, 12, 27, 23, 59, 53)))
        self.assertIsNone(ctrl.tick(17.9, False, hr_screen, datetime(2026, 12, 27, 23, 59, 53)))

        # Step hour 23 -> 00 (UP wrap)
        _press_tx(ctrl, 18.0, "enter")
        self.assertIsNone(ctrl.tick(18.9, False, hr_screen, datetime(2026, 12, 27, 23, 59, 54)))
        _press_tx(ctrl, 19.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("Hodina", "", "", "00:"))
        ctrl.on_live_snapshot(("Hodina", "", "", "00:"))
        self.assertIsNone(ctrl.tick(19.5, False, hr_screen, datetime(2026, 12, 27, 23, 59, 54)))
        _press_tx(ctrl, 19.6, "enter")
        self.assertIsNone(ctrl.tick(20.5, False, ("Hodina", "", "", "00:"), datetime(2026, 12, 27, 23, 59, 55)))

        # Move to minute: 58 -> 59 -> 00
        _press_tx(ctrl, 20.6, "sipka_nahoru")
        min_screen = ("Minuta", "", "", ":58")
        self.assertIsNone(ctrl.tick(21.4, False, min_screen, datetime(2026, 12, 27, 23, 59, 55)))
        self.assertIsNone(ctrl.tick(21.5, False, min_screen, datetime(2026, 12, 27, 23, 59, 55)))
        _press_tx(ctrl, 21.6, "enter")
        self.assertIsNone(ctrl.tick(22.5, False, min_screen, datetime(2026, 12, 27, 23, 59, 56)))
        for idx, mv in enumerate((":59", ":00")):
            t = 22.6 + idx * 0.6
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.5, False, min_screen, datetime(2026, 12, 27, 23, 59, 57)))

        # Must hold in FIELD_EDIT_WAIT_COMMIT until 23:59:59.750+
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(24.0, False, min_screen, datetime(2026, 12, 27, 23, 59, 58)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(24.5, False, min_screen, datetime(2026, 12, 27, 23, 59, 59, 800000)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_SAVE_SEND")

        _press_tx(ctrl, 24.6, "enter")
        self.assertIsNone(ctrl.tick(25.5, False, ("Minuta", "", "", ":00"), datetime(2026, 12, 28, 0, 0, 0)))

        # Day updates to Monday (PO) from commit_dt
        _press_tx(ctrl, 25.6, "sipka_nahoru")
        day_screen = ("Den", "", "", "NE")
        self.assertIsNone(ctrl.tick(26.4, False, day_screen, datetime(2026, 12, 28, 0, 0, 1)))
        self.assertIsNone(ctrl.tick(26.5, False, day_screen, datetime(2026, 12, 28, 0, 0, 1)))
        _press_tx(ctrl, 26.6, "enter")
        self.assertIsNone(ctrl.tick(27.5, False, day_screen, datetime(2026, 12, 28, 0, 0, 2)))
        _press_tx(ctrl, 27.6, "sipka_nahoru")
        ctrl.on_live_snapshot(("Den", "", "", "PO"))
        ctrl.on_live_snapshot(("Den", "", "", "PO"))
        self.assertIsNone(ctrl.tick(28.1, False, day_screen, datetime(2026, 12, 28, 0, 0, 2)))
        _press_tx(ctrl, 28.2, "enter")
        self.assertIsNone(ctrl.tick(29.1, False, ("Den", "", "", "PO"), datetime(2026, 12, 28, 0, 0, 3)))
        _press_tx(ctrl, 29.2, "zpet")
        self.assertEqual(ctrl.tick(29.6, True, ("00:00 D/N", "", "", "Dozor"), datetime(2026, 12, 28, 0, 0, 3)), "done")
        self.assertIn("00:00", ctrl.last_message)
        self.assertIn("PO", ctrl.last_message)

    def test_field_edit_wait_commit_safety_timeout(self):
        ctrl = TimeSyncController()
        ctrl.wait_for_minute_boundary = True
        ctrl.commit_dt = datetime(2026, 12, 28, 12, 5, 0)
        ctrl.state = "FIELD_EDIT_WAIT_COMMIT"
        ctrl._commit_wait_started_at = 10.0
        # Still before target and under 20 s timeout -> wait
        self.assertIsNone(ctrl.tick(28.0, False, ("Minuta", "", "", ":05"), datetime(2026, 12, 28, 12, 4, 40)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        # At 20.1 s elapsed -> commit safely before boiler edit timeout
        self.assertIsNone(ctrl.tick(30.1, False, ("Minuta", "", "", ":05"), datetime(2026, 12, 28, 12, 4, 42)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_SAVE_SEND")

    def test_hour_drift_lead_time_targets_next_minute_and_commits_at_zero_seconds(self):
        ctrl = TimeSyncController()
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=True, initial_drift_minutes=-61))
        self.assertEqual(ctrl.state, "WAIT_SYNC_WINDOW")

        # At 10:48:25 (boiler 9:47): must target 10:49:00 (NOT skip to 10:50:00) with short lead time
        self.assertIsNone(ctrl.tick(0.0, True, ("9:47   D/N", "", "", "Regulace"), datetime(2026, 12, 28, 10, 48, 25)))
        self.assertEqual(ctrl.state, "WAIT_SYNC_WINDOW")
        self.assertEqual(ctrl.commit_dt, datetime(2026, 12, 28, 10, 49, 0))
        self.assertLessEqual(ctrl.lead_s, 12.0)
        self.assertIn("10:49:00", ctrl.last_message)

        # At 10:48:50 (10 s left <= lead_s): start navigating
        self.assertIsNone(ctrl.tick(25.0, True, ("9:47   D/N", "", "", "Regulace"), datetime(2026, 12, 28, 10, 48, 50)))
        self.assertEqual(ctrl.state, "FIND_SEND_DOWN")

        _press_tx(ctrl, 25.0, "sipka_dolu")
        self.assertIsNone(
            ctrl.tick(25.8, False, ("Nastaveni", "casu", "", "9:48 PO"), datetime(2026, 12, 28, 10, 48, 51)))
        _press_tx(ctrl, 26.0, "enter")
        hr_screen = ("Hodina", "", "", "9:")
        self.assertIsNone(ctrl.tick(26.8, False, hr_screen, datetime(2026, 12, 28, 10, 48, 52)))
        self.assertIsNone(ctrl.tick(26.9, False, hr_screen, datetime(2026, 12, 28, 10, 48, 52)))

        # Step hour 9 -> 10
        _press_tx(ctrl, 27.0, "enter")
        self.assertIsNone(ctrl.tick(27.9, False, hr_screen, datetime(2026, 12, 28, 10, 48, 53)))
        _press_tx(ctrl, 28.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("Hodina", "", "", "10:"))
        ctrl.on_live_snapshot(("Hodina", "", "", "10:"))
        self.assertIsNone(ctrl.tick(28.5, False, hr_screen, datetime(2026, 12, 28, 10, 48, 53)))
        _press_tx(ctrl, 28.6, "enter")
        self.assertIsNone(ctrl.tick(29.5, False, ("Hodina", "", "", "10:"), datetime(2026, 12, 28, 10, 48, 54)))

        # Move to minute: 48 -> 49
        _press_tx(ctrl, 29.6, "sipka_nahoru")
        min_screen = ("Minuta", "", "", ":48")
        self.assertIsNone(ctrl.tick(30.4, False, min_screen, datetime(2026, 12, 28, 10, 48, 54)))
        self.assertIsNone(ctrl.tick(30.5, False, min_screen, datetime(2026, 12, 28, 10, 48, 54)))
        _press_tx(ctrl, 30.6, "enter")
        self.assertIsNone(ctrl.tick(31.5, False, min_screen, datetime(2026, 12, 28, 10, 48, 55)))
        _press_tx(ctrl, 31.6, "sipka_nahoru")
        ctrl.on_live_snapshot(("Minuta", "", "", ":49"))
        ctrl.on_live_snapshot(("Minuta", "", "", ":49"))
        self.assertIsNone(ctrl.tick(32.1, False, min_screen, datetime(2026, 12, 28, 10, 48, 56)))

        # Hold at 10:48:56, save at 10:48:59.800
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(32.5, False, min_screen, datetime(2026, 12, 28, 10, 48, 56)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(34.8, False, min_screen, datetime(2026, 12, 28, 10, 48, 59, 800000)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_SAVE_SEND")

        _press_tx(ctrl, 34.9, "enter")
        self.assertIsNone(ctrl.tick(35.8, False, ("Minuta", "", "", ":49"), datetime(2026, 12, 28, 10, 49, 0)))
        _press_tx(ctrl, 35.9, "sipka_nahoru")
        day_screen = ("Den", "", "", "PO")
        self.assertIsNone(ctrl.tick(36.7, False, day_screen, datetime(2026, 12, 28, 10, 49, 1)))
        self.assertIsNone(ctrl.tick(36.8, False, day_screen, datetime(2026, 12, 28, 10, 49, 1)))
        _press_tx(ctrl, 36.9, "zpet")
        self.assertEqual(ctrl.tick(37.4, True, ("10:49 D/N", "", "", "Regulace"), datetime(2026, 12, 28, 10, 49, 1)),
                         "done")
        self.assertIn("10:49", ctrl.last_message)

    def test_aborts_immediately_on_unexpected_edit_mode_in_field_inspect(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 1, 7, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("Nastaveni", "casu", "", "1:04 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("Hodina", "", "", "1:")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt, edit_mode=True))
        self.assertIn("editační režim", ctrl.last_message)
        # Must go straight to zpet (never arrows or enter)
        _press_tx(ctrl, 2.0, "zpet")
        self.assertEqual(ctrl.tick(2.4, True, ("1:04 D/N", "", "", "Dozor"), target_dt), "aborted")

    def test_oscillation_guard_aborts_without_saving(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 6, 7, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("Nastaveni", "casu", "", "5:07 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("Hodina", "", "", "5:")
        self.assertIsNone(ctrl.tick(1.8, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.9, False, hr_screen, target_dt))
        _press_tx(ctrl, 2.0, "enter")
        self.assertIsNone(ctrl.tick(2.9, False, hr_screen, target_dt))

        # Step UP: 5 -> 7 (overshoots 6, 1st reversal allowed -> tries DOWN)
        _press_tx(ctrl, 3.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("Hodina", "", "", "7:"))
        ctrl.on_live_snapshot(("Hodina", "", "", "7:"))
        self.assertIsNone(ctrl.tick(3.5, False, hr_screen, target_dt))
        # Step DOWN: 7 -> 5 (overshoots 6 again, 2nd reversal -> abort via zpet, NEVER enter!)
        _press_tx(ctrl, 4.0, "sipka_dolu")
        ctrl.on_live_snapshot(("Hodina", "", "", "5:"))
        ctrl.on_live_snapshot(("Hodina", "", "", "5:"))
        self.assertIsNone(ctrl.tick(4.5, False, hr_screen, target_dt))
        self.assertIn("osciluje", ctrl.last_message)
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.4, True, ("5:07 D/N", "", "", "Dozor"), target_dt), "aborted")


class TestServiceMenuReadController(unittest.TestCase):
    def test_scan_full_circle_and_two_step_exit(self):
        ctrl = ServiceMenuReadController()
        seen = []
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        sub_pages = [
            ("Jazyk", "", "", "cesky"),
            ("Doba", "uhasinani", "", "2h"),
            ("", "Hystereze", "", "2°C"),
        ]
        self.assertTrue(ctrl.start(is_main_screen=True))
        t = 0.0

        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, svc_entry, on_page=seen.append))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, sub_pages[0], on_page=seen.append))
        t += 1.0
        for p in sub_pages[1:]:
            _press_tx(ctrl, t, "sipka_dolu")
            self.assertIsNone(ctrl.tick(t + 0.8, False, p, on_page=seen.append))
            t += 1.0
        # Wrap back to Jazyk -> stops and returns home
        _press_tx(ctrl, t, "sipka_dolu")
        self.assertIsNone(ctrl.tick(t + 0.8, False, sub_pages[0], on_page=seen.append))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertIsNone(ctrl.tick(t + 0.9, False, svc_entry, on_page=seen.append))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, main_page, on_page=seen.append), "done")
        self.assertEqual(seen, [svc_entry, *sub_pages])
        self.assertIn("3 stránek", ctrl.last_message)
        self.assertFalse(ctrl.active)

    def test_aborts_cleanly_on_pin_prompt_and_unchanged_entry_page(self):
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        for after_enter in (("Zadejte", "kod", "", "0000"), svc_entry):
            with self.subTest(after_enter=after_enter):
                ctrl = ServiceMenuReadController()
                seen = []
                self.assertTrue(ctrl.start(is_main_screen=True))
                _press_tx(ctrl, 0.0, "sipka_dolu")
                self.assertIsNone(ctrl.tick(0.8, False, svc_entry, on_page=seen.append))
                _press_tx(ctrl, 1.0, "enter")
                self.assertIsNone(ctrl.tick(2.5, False, after_enter, on_page=seen.append))
                self.assertIn("PIN", ctrl.last_message)
                _press_tx(ctrl, 3.0, "zpet")
                self.assertEqual(ctrl.tick(3.4, True, main_page, on_page=seen.append), "aborted")
                self.assertEqual(seen, [svc_entry])

    def test_starts_from_non_main_screen(self):
        ctrl = ServiceMenuReadController()
        main_page = ("0:30   D/N", "", "Tzad = 61°C", "Dozor")
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        self.assertTrue(ctrl.start(is_main_screen=False))
        _press_tx(ctrl, 0.0, "zpet")
        self.assertIsNone(ctrl.tick(0.4, True, main_page))
        _press_tx(ctrl, 1.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(1.8, False, svc_entry))
        self.assertEqual(ctrl.state, "ENTER_SERVICE_SEND")

    def test_aborts_immediately_on_edit_mode_after_enter(self):
        ctrl = ServiceMenuReadController()
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("1:04   D/N", "", "Tzad = 65°C", "Dozor")
        self.assertTrue(ctrl.start(is_main_screen=True))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, svc_entry))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, ("Jazyk", "", "", "cesky"), edit_mode=True))
        self.assertIn("editační režim", ctrl.last_message)
        # Must go straight to zpet (never sipka_dolu or enter)
        _press_tx(ctrl, 2.0, "zpet")
        self.assertEqual(ctrl.tick(2.4, True, main_page), "aborted")

    def test_aborts_immediately_on_same_title_value_change(self):
        ctrl = ServiceMenuReadController()
        svc_entry = ("Servisni", "nastaveni", "12-11-2015", "v2.22c")
        main_page = ("1:04   D/N", "", "Tzad = 65°C", "Dozor")
        self.assertTrue(ctrl.start(is_main_screen=True))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, svc_entry))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, ("Jazyk", "", "", "cesky"), edit_mode=False))
        _press_tx(ctrl, 2.0, "sipka_dolu")
        # Even without edit_mode bit, Jazyk changing cesky -> polski must abort via zpet
        self.assertIsNone(ctrl.tick(2.8, False, ("Jazyk", "", "", "polski"), edit_mode=False))
        self.assertIn("editační režim", ctrl.last_message)
        _press_tx(ctrl, 3.0, "zpet")
        self.assertEqual(ctrl.tick(3.4, True, main_page), "aborted")


class TestManualControlController(unittest.TestCase):
    def test_enter_manual_mode_from_main_with_settle(self):
        ctrl = ManualControlController()
        main_page = ("11:16   D/N", "", "Tzad = 65°C", "Regulace")
        manual_idle = ("Rucni", "ovladani", "50%", "")
        self.assertTrue(ctrl.start_mode(True, is_main_screen=True, stable_snapshot=main_page, edit_mode=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.8, False, ("", "Kalendar", "", ""), False, 0x06))
        _press_tx(ctrl, 1.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(1.8, False, manual_idle, False, 0x06))
        self.assertEqual(ctrl.state, "ENTER_SEND")
        _press_tx(ctrl, 2.0, "enter")
        # Wait for edit_mode=True and 0.25 s settle so status_byte drops to 0x00
        self.assertIsNone(ctrl.tick(2.4, False, manual_idle, True, 0x06))
        self.assertIsNone(ctrl.tick(2.5, False, ("Rucni", "ovladani", "", ""), True, 0x00))
        self.assertEqual(ctrl.tick(2.7, False, ("Rucni", "ovladani", "", ""), True, 0x00), "done")
        self.assertFalse(ctrl.active)

    def test_exit_never_sends_zpet_while_edit_mode_true(self):
        ctrl = ManualControlController()
        manual_active = ("Rucni", "ovladani", "50%", "")
        main_page = ("11:16   D/N", "", "Tzad = 65°C", "Regulace")
        self.assertTrue(ctrl.start_mode(False, is_main_screen=False, stable_snapshot=manual_active, edit_mode=True))
        _press_tx(ctrl, 0.0, "enter")
        # Still in edit mode past timeout -> retries 'enter', NEVER 'zpet'
        self.assertIsNone(ctrl.tick(1.8, False, manual_active, True, 0x03))
        self.assertEqual(ctrl.state, "EXIT_SEND_ENTER")
        _press_tx(ctrl, 2.0, "enter")
        # Exits green mode -> now safe to send 'zpet' back to main screen
        self.assertIsNone(ctrl.tick(2.4, False, manual_active, False, 0x06))
        self.assertEqual(ctrl.state, "RETURN_SEND_HOME")
        _press_tx(ctrl, 2.5, "zpet")
        self.assertEqual(ctrl.tick(2.9, True, main_page, False, 0x06), "done")

    def test_toggle_all_three_devices_and_guards(self):
        ctrl = ManualControlController()
        # Reject when manual mode is inactive
        self.assertFalse(ctrl.start_toggle("feeder", True, in_manual_mode=False, status_byte=0x00))
        # No-op when already ON
        self.assertFalse(ctrl.start_toggle("feeder", True, in_manual_mode=True, status_byte=0x01))

        for dev, btn, bit in (
                ("feeder", "zap_vyp", 0x01),
                ("fan", "zpet", 0x02),
                ("pump", "zmena_rezimu", 0x04),
        ):
            with self.subTest(dev=dev):
                self.assertTrue(ctrl.start_toggle(dev, True, in_manual_mode=True, status_byte=0x00))
                _press_tx(ctrl, 0.0, btn)
                self.assertIsNone(ctrl.tick(0.3, False, ("Rucni", "ovladani", "", ""), True, 0x00))
                self.assertEqual(ctrl.tick(0.4, False, ("Rucni", "ovladani", "", ""), True, bit), "done")

                self.assertTrue(ctrl.start_toggle(dev, False, in_manual_mode=True, status_byte=bit))
                _press_tx(ctrl, 1.0, btn)
                self.assertEqual(ctrl.tick(1.3, False, ("Rucni", "ovladani", "", ""), True, 0x00), "done")

    def test_fan_speed_stepping_cap_and_safety_abort(self):
        ctrl = ManualControlController()
        snap_50 = ("Rucni", "ovladani", "50%", "")
        # Step down 50 -> 48
        self.assertTrue(ctrl.start_fan_speed(48, in_manual_mode=True, status_byte=0x02, snapshot=snap_50))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        ctrl.on_live_snapshot(("Rucni", "ovladani", "49%", ""), edit_mode=True)
        ctrl.on_live_snapshot(("Rucni", "ovladani", "49%", ""), edit_mode=True)
        self.assertIsNone(ctrl.tick(0.4, False, snap_50, True, 0x02))
        _press_tx(ctrl, 0.5, "sipka_dolu")
        ctrl.on_live_snapshot(("Rucni", "ovladani", "48%", ""), edit_mode=True)
        ctrl.on_live_snapshot(("Rucni", "ovladani", "48%", ""), edit_mode=True)
        self.assertEqual(ctrl.tick(0.9, False, ("Rucni", "ovladani", "49%", ""), True, 0x02), "done")
        self.assertEqual(ctrl.final_fan_pct, 48)

        # Hardware cap at 50% (requesting 60%) stops cleanly with final_fan_pct == 50
        self.assertTrue(ctrl.start_fan_speed(60, in_manual_mode=True, status_byte=0x02, snapshot=snap_50))
        _press_tx(ctrl, 1.0, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(2.3, False, snap_50, True, 0x02))
        _press_tx(ctrl, 2.4, "sipka_nahoru")
        self.assertEqual(ctrl.tick(3.7, False, snap_50, True, 0x02), "done")
        self.assertEqual(ctrl.final_fan_pct, 50)
        self.assertIn("limit", ctrl.last_message)

        # Abort immediately if fan turns off mid-step
        self.assertTrue(ctrl.start_fan_speed(45, in_manual_mode=True, status_byte=0x02, snapshot=snap_50))
        _press_tx(ctrl, 4.0, "sipka_dolu")
        self.assertEqual(ctrl.tick(4.4, False, ("Rucni", "ovladani", "", ""), True, 0x00), "aborted")


if __name__ == "__main__":
    unittest.main()
