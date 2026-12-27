from datetime import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

from i18n import TRANSLATIONS
from state_machine import ParameterWriteController, TimeSyncController


def _press_tx(ctrl, t: float, expected_btn: str):
    a1 = ctrl.next_tx_action(t)
    a2 = ctrl.next_tx_action(t + 0.1)
    a3 = ctrl.next_tx_action(t + 0.2)
    assert a1 == (expected_btn, True), f"Expected ({expected_btn}, True), got {a1}"
    assert a2 == (expected_btn, True), f"Expected ({expected_btn}, True), got {a2}"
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
                self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))

                # Enter edit mode
                _press_tx(ctrl, 1.0, "enter")
                self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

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
                    self.assertIsNone(ctrl.tick(t + 0.5, False, page, self.tr))
                    t += 1.0

                # Save with ENTER and return HOME
                _press_tx(ctrl, t, "enter")
                self.assertIsNone(ctrl.tick(t + 0.8, False, page, self.tr))
                _press_tx(ctrl, t + 1.0, "zpet")
                self.assertEqual(ctrl.tick(t + 1.3, True, ("21:55 NOR", "Tzad=63°C", "", "Regulace"), self.tr), "done")
                self.assertEqual(ctrl.final_value, 63)
                self.assertFalse(ctrl.active)

    def test_decrease_value_happy_path(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 58, True))

        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

        for idx, val in enumerate((59, 58)):
            t = 2.0 + idx
            _press_tx(ctrl, t, "sipka_dolu")
            ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
            ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", f"{val} °C"), self.tr)
            self.assertIsNone(ctrl.tick(t + 0.5, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.8, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.3, True, ("21:55 NOR", "Tzad=58°C", "", "Regulace"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 58)

    def test_already_at_target_skips_enter(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 60, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        # Must go straight to zpet (never enter)
        _press_tx(ctrl, 1.0, "zpet")
        self.assertEqual(ctrl.tick(1.3, True, ("21:55 NOR", "Tzad=60°C", "", "Regulace"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 60)

    def test_start_from_vyp_steps_up_to_numeric_range(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("teplota_zapnuti_cerpadla_ut", 26, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("TEPLOTA", "ZAPNUTI", "CERPADLA", "VYP")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

        for idx, val in enumerate((25, 26)):
            t = 2.0 + idx
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("TEPLOTA", "ZAPNUTI", "CERPADLA", f"{val} °C"), self.tr)
            ctrl.on_live_snapshot(("TEPLOTA", "ZAPNUTI", "CERPADLA", f"{val} °C"), self.tr)
            self.assertIsNone(ctrl.tick(t + 0.5, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.8, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.3, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 26)

    def test_safety_page_title_lock_aborts_without_enter(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 62, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        other_page = ("NOCNI", "KOREKCE", "", "-3 °C")
        ctrl.on_live_snapshot(other_page, self.tr)
        ctrl.on_live_snapshot(other_page, self.tr)
        self.assertIsNone(ctrl.tick(2.4, False, other_page, self.tr))
        _press_tx(ctrl, 3.0, "zpet")
        self.assertEqual(ctrl.tick(3.3, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "aborted")
        self.assertIn("opustila se stránka", ctrl.last_message)

    def test_boiler_internal_limit_saves_reached_boundary(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 80, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "74 °C")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "75 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "75 °C"), self.tr)
        self.assertIsNone(ctrl.tick(2.4, False, page, self.tr))

        _press_tx(ctrl, 3.0, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(5.0, False, page, self.tr))
        _press_tx(ctrl, 5.5, "sipka_nahoru")
        self.assertIsNone(ctrl.tick(7.5, False, page, self.tr))

        _press_tx(ctrl, 8.0, "enter")
        self.assertIsNone(ctrl.tick(8.8, False, page, self.tr))
        _press_tx(ctrl, 9.0, "zpet")
        self.assertEqual(ctrl.tick(9.3, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
        self.assertEqual(ctrl.final_value, 75)

    def test_oscillation_guard_saves_closest_value(self):
        ctrl = ParameterWriteController()
        self.assertTrue(ctrl.start("pozadovana_teplota_kotle_ut", 61, True))
        _press_tx(ctrl, 0.0, "sipka_nahoru")
        page = ("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C")
        self.assertIsNone(ctrl.tick(0.6, False, page, self.tr))
        _press_tx(ctrl, 1.0, "enter")
        self.assertIsNone(ctrl.tick(1.8, False, page, self.tr))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "62 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "62 °C"), self.tr)
        self.assertIsNone(ctrl.tick(2.4, False, page, self.tr))

        _press_tx(ctrl, 3.0, "sipka_dolu")
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"), self.tr)
        ctrl.on_live_snapshot(("POZADOVANA", "TEPLOTA", "KOTLE", "60 °C"), self.tr)
        self.assertIsNone(ctrl.tick(3.4, False, page, self.tr))

        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.8, False, page, self.tr))
        _press_tx(ctrl, 5.0, "zpet")
        self.assertEqual(ctrl.tick(5.3, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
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
                self.assertIsNone(ctrl.tick(0.6, False, start_page, self.tr))
                _press_tx(ctrl, 1.0, "enter")
                self.assertIsNone(ctrl.tick(1.8, False, start_page, self.tr))

                t = 2.0
                title = start_page[:3]
                if mid_val is not None:
                    _press_tx(ctrl, t, "sipka_dolu")
                    ctrl.on_live_snapshot((*title, mid_val), self.tr)
                    ctrl.on_live_snapshot((*title, mid_val), self.tr)
                    self.assertIsNone(ctrl.tick(t + 0.5, False, start_page, self.tr))
                    t += 1.0

                _press_tx(ctrl, t, "sipka_dolu")
                ctrl.on_live_snapshot((*title, "VYP"), self.tr)
                ctrl.on_live_snapshot((*title, "VYP"), self.tr)
                self.assertIsNone(ctrl.tick(t + 0.5, False, start_page, self.tr))

                _press_tx(ctrl, t + 1.0, "enter")
                self.assertIsNone(ctrl.tick(t + 1.8, False, start_page, self.tr))
                _press_tx(ctrl, t + 2.0, "zpet")
                self.assertEqual(ctrl.tick(t + 2.3, True, ("21:55 NOR", "", "", "Dozor"), self.tr), "done")
                self.assertFalse(ctrl.active)
                self.assertEqual(ctrl.last_param_key, key)
                self.assertTrue(ctrl.final_is_off)
                self.assertEqual(ctrl.final_value, 0)

    def test_rejects_off_on_non_allow_off_param(self):
        ctrl = ParameterWriteController()
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", 0, True))
        self.assertFalse(ctrl.start("pozadovana_teplota_kotle_ut", None, True))
        self.assertFalse(ctrl.active)


class TestTimeSyncController(unittest.TestCase):
    def test_full_three_field_happy_path_with_circular_wrap_and_blink(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 0, 1, 10)  # Monday (0)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        # 1. Navigate to NASTAVENI CASU
        _press_tx(ctrl, 0.0, "sipka_dolu")
        time_menu = ("NASTAVENI CASU", "", "", "23:58 NE")
        self.assertIsNone(ctrl.tick(0.6, False, time_menu, target_dt))

        # 2. First ENTER enters submenu (hours)
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "23")
        self.assertIsNone(ctrl.tick(1.6, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.7, False, hr_screen, target_dt))

        # 3. Second ENTER edits hours: 23 -> 00 (shortest circular path = UP)
        _press_tx(ctrl, 2.0, "enter")
        self.assertIsNone(ctrl.tick(2.8, False, hr_screen, target_dt))
        _press_tx(ctrl, 3.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", ""))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", "00"))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", ""))
        ctrl.on_live_snapshot(("NASTAVENI", "HODIN", "", "00"))
        self.assertIsNone(ctrl.tick(3.4, False, hr_screen, target_dt))
        _press_tx(ctrl, 4.0, "enter")
        self.assertIsNone(ctrl.tick(4.8, False, ("NASTAVENI", "HODIN", "", "00"), target_dt))

        # 4. UP arrow moves to minutes
        _press_tx(ctrl, 5.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "58")
        self.assertIsNone(ctrl.tick(5.6, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(5.7, False, min_screen, target_dt))

        # Edit minutes: 58 -> 59 -> 00 -> 01 (UP with blink)
        _press_tx(ctrl, 6.0, "enter")
        self.assertIsNone(ctrl.tick(6.8, False, min_screen, target_dt))
        t = 7.0
        for mv in ("59", "00", "01"):
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", ""))
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", mv))
            ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.4, False, min_screen, target_dt))
            t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("NASTAVENI", "MINUT", "", "01"), target_dt))

        # 5. UP arrow moves to day of week
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        day_screen = ("NASTAVENI", "DNE", "", "NE")
        self.assertIsNone(ctrl.tick(t + 0.6, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(t + 0.7, False, day_screen, target_dt))

        # Edit day: NE (6) -> PO (0) via UP wrap
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "DNE", "", "PO"))
        ctrl.on_live_snapshot(("NASTAVENI", "DNE", "", "PO"))
        self.assertIsNone(ctrl.tick(t + 0.4, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("NASTAVENI", "DNE", "", "PO"), target_dt))

        # 6. Return home
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, ("00:01 NOR", "", "", "Dozor"), target_dt), "done")
        self.assertFalse(ctrl.active)
        self.assertIn("00:01", ctrl.last_message)

    def test_skips_matching_hour_and_day(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 21, 55, 10)  # Monday (0)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.6, False, ("NASTAVENI CASU", "", "", "21:54 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.6, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.7, False, hr_screen, target_dt))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "54")
        self.assertIsNone(ctrl.tick(2.6, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.7, False, min_screen, target_dt))

        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.8, False, min_screen, target_dt))
        _press_tx(ctrl, 4.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        self.assertIsNone(ctrl.tick(4.4, False, min_screen, target_dt))
        _press_tx(ctrl, 5.0, "enter")
        self.assertIsNone(ctrl.tick(5.8, False, ("NASTAVENI", "MINUT", "", "55"), target_dt))

        _press_tx(ctrl, 6.0, "sipka_nahoru")
        day_screen = ("NASTAVENI", "DNE", "", "PO")
        self.assertIsNone(ctrl.tick(6.6, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(6.7, False, day_screen, target_dt))

        _press_tx(ctrl, 7.0, "zpet")
        self.assertEqual(ctrl.tick(7.4, True, ("21:55 NOR", "", "", "Dozor"), target_dt), "done")

    def test_safety_page_title_lock_aborts_without_enter(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 22, 10, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.6, False, ("NASTAVENI CASU", "", "", "21:10 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.6, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.7, False, hr_screen, target_dt))
        _press_tx(ctrl, 2.0, "enter")
        self.assertIsNone(ctrl.tick(2.8, False, hr_screen, target_dt))
        _press_tx(ctrl, 3.0, "sipka_nahoru")
        other = ("NOCNI", "KOREKCE", "", "-3 °C")
        ctrl.on_live_snapshot(other)
        ctrl.on_live_snapshot(other)
        self.assertIsNone(ctrl.tick(3.4, False, other, target_dt))
        _press_tx(ctrl, 4.0, "zpet")
        self.assertEqual(ctrl.tick(4.4, True, ("21:10 NOR", "", "", "Dozor"), target_dt), "aborted")
        self.assertIn("opustila se stránka", ctrl.last_message)

    def test_graceful_done_when_day_screen_unrecognized_after_edits(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 28, 21, 55, 10)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))
        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.6, False, ("NASTAVENI CASU", "", "", "21:54 PO"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("NASTAVENI", "HODIN", "", "21")
        self.assertIsNone(ctrl.tick(1.6, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.7, False, hr_screen, target_dt))
        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("NASTAVENI", "MINUT", "", "54")
        self.assertIsNone(ctrl.tick(2.6, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.7, False, min_screen, target_dt))
        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.8, False, min_screen, target_dt))
        _press_tx(ctrl, 4.0, "sipka_nahoru")
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        ctrl.on_live_snapshot(("NASTAVENI", "MINUT", "", "55"))
        self.assertIsNone(ctrl.tick(4.4, False, min_screen, target_dt))
        _press_tx(ctrl, 5.0, "enter")
        self.assertIsNone(ctrl.tick(5.8, False, ("NASTAVENI", "MINUT", "", "55"), target_dt))
        _press_tx(ctrl, 6.0, "sipka_nahoru")
        unknown_day = ("NASTAVENI", "DNE", "", "???")
        self.assertIsNone(ctrl.tick(6.6, False, unknown_day, target_dt))
        self.assertIsNone(ctrl.tick(6.7, False, unknown_day, target_dt))
        _press_tx(ctrl, 7.0, "zpet")
        self.assertEqual(ctrl.tick(7.4, True, ("21:55 NOR", "", "", "Dozor"), target_dt), "done")
        self.assertIn("nerozpoznán", ctrl.last_message)

    def test_real_v222c_time_screens(self):
        ctrl = TimeSyncController()
        target_dt = datetime(2026, 12, 27, 23, 36, 10)  # Sunday (6)
        self.assertTrue(ctrl.start(is_main_screen=True, wait_for_minute_boundary=False))

        _press_tx(ctrl, 0.0, "sipka_dolu")
        self.assertIsNone(ctrl.tick(0.6, False, ("Nastaveni", "casu", "", "23:34 NE"), target_dt))
        _press_tx(ctrl, 1.0, "enter")
        hr_screen = ("Hodina", "", "", "23:")
        self.assertIsNone(ctrl.tick(1.6, False, hr_screen, target_dt))
        self.assertIsNone(ctrl.tick(1.7, False, hr_screen, target_dt))

        _press_tx(ctrl, 2.0, "sipka_nahoru")
        min_screen = ("Minuta", "", "", ":34")
        self.assertIsNone(ctrl.tick(2.6, False, min_screen, target_dt))
        self.assertIsNone(ctrl.tick(2.7, False, min_screen, target_dt))

        _press_tx(ctrl, 3.0, "enter")
        self.assertIsNone(ctrl.tick(3.8, False, min_screen, target_dt))
        t = 4.0
        for mv in (":35", ":36"):
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("Minuta", "", "", ""))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.4, False, min_screen, target_dt))
            t += 1.0

        _press_tx(ctrl, t, "enter")
        self.assertIsNone(ctrl.tick(t + 0.8, False, ("Minuta", "", "", ":36"), target_dt))
        t += 1.0
        _press_tx(ctrl, t, "sipka_nahoru")
        day_screen = ("Den", "", "", "NE")
        self.assertIsNone(ctrl.tick(t + 0.6, False, day_screen, target_dt))
        self.assertIsNone(ctrl.tick(t + 0.7, False, day_screen, target_dt))
        t += 1.0
        _press_tx(ctrl, t, "zpet")
        self.assertEqual(ctrl.tick(t + 0.4, True, ("23:36 D/N", "", "Tzad = 61°C", "Dozor"), target_dt), "done")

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
        self.assertIsNone(ctrl.tick(16.6, False, ("Nastaveni", "casu", "", "23:58 NE"), datetime(2026, 12, 27, 23, 59, 52)))
        _press_tx(ctrl, 17.0, "enter")
        hr_screen = ("Hodina", "", "", "23:")
        self.assertIsNone(ctrl.tick(17.6, False, hr_screen, datetime(2026, 12, 27, 23, 59, 53)))
        self.assertIsNone(ctrl.tick(17.7, False, hr_screen, datetime(2026, 12, 27, 23, 59, 53)))

        # Step hour 23 -> 00 (UP wrap)
        _press_tx(ctrl, 18.0, "enter")
        self.assertIsNone(ctrl.tick(18.8, False, hr_screen, datetime(2026, 12, 27, 23, 59, 54)))
        _press_tx(ctrl, 18.9, "sipka_nahoru")
        ctrl.on_live_snapshot(("Hodina", "", "", "00:"))
        ctrl.on_live_snapshot(("Hodina", "", "", "00:"))
        self.assertIsNone(ctrl.tick(19.2, False, hr_screen, datetime(2026, 12, 27, 23, 59, 54)))
        _press_tx(ctrl, 19.3, "enter")
        self.assertIsNone(ctrl.tick(20.1, False, ("Hodina", "", "", "00:"), datetime(2026, 12, 27, 23, 59, 55)))

        # Move to minute: 58 -> 59 -> 00
        _press_tx(ctrl, 20.2, "sipka_nahoru")
        min_screen = ("Minuta", "", "", ":58")
        self.assertIsNone(ctrl.tick(20.8, False, min_screen, datetime(2026, 12, 27, 23, 59, 55)))
        self.assertIsNone(ctrl.tick(20.9, False, min_screen, datetime(2026, 12, 27, 23, 59, 55)))
        _press_tx(ctrl, 21.0, "enter")
        self.assertIsNone(ctrl.tick(21.8, False, min_screen, datetime(2026, 12, 27, 23, 59, 56)))
        for idx, mv in enumerate((":59", ":00")):
            t = 21.9 + idx * 0.6
            _press_tx(ctrl, t, "sipka_nahoru")
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            ctrl.on_live_snapshot(("Minuta", "", "", mv))
            self.assertIsNone(ctrl.tick(t + 0.4, False, min_screen, datetime(2026, 12, 27, 23, 59, 57)))

        # Must hold in FIELD_EDIT_WAIT_COMMIT until 23:59:59.750+
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(23.5, False, min_screen, datetime(2026, 12, 27, 23, 59, 58)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        self.assertIsNone(ctrl.tick(24.0, False, min_screen, datetime(2026, 12, 27, 23, 59, 59, 800000)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_SAVE_SEND")

        _press_tx(ctrl, 24.1, "enter")
        self.assertIsNone(ctrl.tick(24.9, False, ("Minuta", "", "", ":00"), datetime(2026, 12, 28, 0, 0, 0)))

        # Day updates to Monday (PO) from commit_dt
        _press_tx(ctrl, 25.0, "sipka_nahoru")
        day_screen = ("Den", "", "", "NE")
        self.assertIsNone(ctrl.tick(25.6, False, day_screen, datetime(2026, 12, 28, 0, 0, 1)))
        self.assertIsNone(ctrl.tick(25.7, False, day_screen, datetime(2026, 12, 28, 0, 0, 1)))
        _press_tx(ctrl, 25.8, "enter")
        self.assertIsNone(ctrl.tick(26.6, False, day_screen, datetime(2026, 12, 28, 0, 0, 2)))
        _press_tx(ctrl, 26.7, "sipka_nahoru")
        ctrl.on_live_snapshot(("Den", "", "", "PO"))
        ctrl.on_live_snapshot(("Den", "", "", "PO"))
        self.assertIsNone(ctrl.tick(27.0, False, day_screen, datetime(2026, 12, 28, 0, 0, 2)))
        _press_tx(ctrl, 27.1, "enter")
        self.assertIsNone(ctrl.tick(27.9, False, ("Den", "", "", "PO"), datetime(2026, 12, 28, 0, 0, 3)))
        _press_tx(ctrl, 28.0, "zpet")
        self.assertEqual(ctrl.tick(28.4, True, ("00:00 D/N", "", "", "Dozor"), datetime(2026, 12, 28, 0, 0, 3)), "done")
        self.assertIn("00:00", ctrl.last_message)
        self.assertIn("PO", ctrl.last_message)

    def test_field_edit_wait_commit_safety_timeout(self):
        ctrl = TimeSyncController()
        ctrl.wait_for_minute_boundary = True
        ctrl.commit_dt = datetime(2026, 12, 28, 12, 5, 0)
        ctrl.state = "FIELD_EDIT_WAIT_COMMIT"
        ctrl._commit_wait_started_at = 10.0
        # Still before target and under 12 s timeout -> wait
        self.assertIsNone(ctrl.tick(20.0, False, ("Minuta", "", "", ":05"), datetime(2026, 12, 28, 12, 4, 45)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_WAIT_COMMIT")
        # At 12 s elapsed -> commit safely before boiler edit timeout
        self.assertIsNone(ctrl.tick(22.1, False, ("Minuta", "", "", ":05"), datetime(2026, 12, 28, 12, 4, 47)))
        self.assertEqual(ctrl.state, "FIELD_EDIT_SAVE_SEND")


if __name__ == "__main__":
    unittest.main()
