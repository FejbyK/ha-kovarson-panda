import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "kovarson_panda")))

from protocol import (
    Rs485Diagnostics,
    StableFilter,
    build_button_packets,
    build_panel_packet,
    classify_incoming_frame,
    crc8_panda,
    decode_lcd_payload,
    validate_serial_url,
    verify_incoming_frame_crc,
)


class TestProtocol(unittest.TestCase):
    def test_build_button_packets_addr_2_matches_original_bytes(self):
        expected_idle = bytes.fromhex("55 02 00 30 54 3c 00")
        expected_buttons = {
            "sipka_nahoru": bytes.fromhex("55 02 04 30 54 70 00"),
            "sipka_dolu":   bytes.fromhex("55 02 06 30 54 56 00"),
            "zpet":         bytes.fromhex("55 02 02 30 54 1a 00"),
            "enter":        bytes.fromhex("55 02 05 30 54 63 00"),
            "zmena_rezimu": bytes.fromhex("55 02 01 30 54 2f 00"),
            "zap_vyp":      bytes.fromhex("55 02 03 30 54 09 00"),
        }
        idle, buttons = build_button_packets(2)
        self.assertEqual(idle, expected_idle)
        for key, exp_pkt in expected_buttons.items():
            with self.subTest(button=key):
                self.assertEqual(buttons[key][1], exp_pkt)

    def test_build_panel_packet_addresses_1_and_3(self):
        for addr in (1, 3):
            idle, buttons = build_button_packets(addr)
            self.assertEqual(len(idle), 7)
            self.assertEqual(idle[0], 0x55)
            self.assertEqual(idle[1], addr)
            self.assertEqual(idle[5], crc8_panda(idle[:5]))
            self.assertEqual(idle[6], 0x00)
            for _, pkt in buttons.values():
                self.assertEqual(len(pkt), 7)
                self.assertEqual(pkt[1], addr)
                self.assertEqual(pkt[5], crc8_panda(pkt[:5]))
                self.assertEqual(pkt[6], 0x00)

        for bad_addr in (0, 4, -1):
            with self.assertRaises(ValueError):
                build_panel_packet(bad_addr, 0)

    def test_verify_incoming_frame_crc(self):
        body = bytes([0xAA, 0x00, 0x04, 0x90, 0x00]) + b"21:55 NOR   "
        self.assertEqual(len(body), 17)

        frame_full = body + bytes([crc8_panda(body), 0x00])
        ok, calc_full, calc_no_sync = verify_incoming_frame_crc(frame_full)
        self.assertTrue(ok)
        self.assertEqual(calc_full, frame_full[17])

        frame_no_sync = body + bytes([crc8_panda(body[1:]), 0x00])
        ok2, _, calc_no_sync2 = verify_incoming_frame_crc(frame_no_sync)
        self.assertTrue(ok2)
        self.assertEqual(calc_no_sync2, frame_no_sync[17])

        bad_frame = bytearray(frame_full)
        bad_frame[6] ^= 0x01
        ok3, _, _ = verify_incoming_frame_crc(bytes(bad_frame))
        self.assertFalse(ok3)

    def test_classify_incoming_frame_accepts_crc_verified_alt_mode(self):
        # Standard frame (line 3, frame[3] == 0x93)
        std_body = bytes([0xAA, 0x03, 0x06, 0x93, 0x49]) + b"Minuta      "
        std_frame = std_body + bytes([crc8_panda(std_body), 0x00])
        self.assertEqual(
            classify_incoming_frame(std_frame, strict_crc=False)[:3],
            (True, False, True),
        )
        self.assertEqual(
            classify_incoming_frame(std_frame, strict_crc=True)[:3],
            (True, False, True),
        )

        # Alternate edit-mode / backlight frame (line 3, frame[3] == 0xA3) with valid CRC-8
        alt_body = bytes([0xAA, 0x03, 0x06, 0xA3, 0x49]) + b" :34        "
        alt_frame = alt_body + bytes([crc8_panda(alt_body), 0x00])
        self.assertEqual(
            classify_incoming_frame(alt_frame, strict_crc=False)[:3],
            (True, True, True),
        )

        # Alternate frame with invalid CRC-8 must be rejected
        bad_alt = bytearray(alt_frame)
        bad_alt[10] ^= 0xFF
        self.assertEqual(
            classify_incoming_frame(bytes(bad_alt), strict_crc=False)[:3],
            (False, False, False),
        )

        # Invalid line_id or sync bytes rejected
        bad_line = bytearray(std_frame)
        bad_line[1] = 0x09
        self.assertEqual(classify_incoming_frame(bytes(bad_line))[:3], (False, False, False))
        bad_sync = bytearray(std_frame)
        bad_sync[0] = 0x55
        self.assertEqual(classify_incoming_frame(bytes(bad_sync))[:3], (False, False, False))

    def test_decode_lcd_payload(self):
        self.assertEqual(decode_lcd_payload(b"Tzad=60\x03C\x00\x00 "), "Tzad=60°C")

    def test_stable_filter(self):
        flt = StableFilter(required_matches=2)
        self.assertFalse(flt.confirm("temp", 60.0))
        self.assertTrue(flt.confirm("temp", 60.0))
        self.assertFalse(flt.confirm("temp", 61.0))
        self.assertTrue(flt.confirm("temp", 61.0))
        flt.reset()
        self.assertFalse(flt.confirm("temp", 61.0))

    def test_validate_serial_url(self):
        self.assertEqual(validate_serial_url(""), "")
        self.assertEqual(validate_serial_url("   "), "")
        self.assertEqual(validate_serial_url("socket://192.168.1.50:502"), "socket://192.168.1.50:502")
        self.assertEqual(validate_serial_url("rfc2217://rs485.local:4001/"), "rfc2217://rs485.local:4001")
        self.assertEqual(validate_serial_url("socket://[::1]:4001"), "socket://[::1]:4001")

        bad_urls = (
            "http://192.168.1.50:80",
            "socket://192.168.1.50",
            "socket://192.168.1.50:70000",
            "socket://user:pass@192.168.1.50:4001",
            "socket://192.168.1.50:4001/extra",
            "socket://192.168.1.50:4001?foo=bar",
            "socket://192.168.1.50:4001#frag",
            "socket://192.168.1.50: 4001",
        )
        for bad in bad_urls:
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    validate_serial_url(bad)

    def test_rs485_diagnostics(self):
        diag = Rs485Diagnostics(window_size=4)
        self.assertEqual(diag.quality_pct(), 0.0)
        for ok in (True, True, False, True, True):
            diag.record_frame(ok)
        diag.record_reconnect()
        diag.record_tx()
        diag.record_tx()
        diag.record_tx_stale_skip()
        # Rolling window of last 4: [True, False, True, True] -> 75.0%
        self.assertEqual(diag.quality_pct(), 75.0)
        attrs = diag.to_attributes(strict_crc=False, connection="/dev/ttyUSB0")
        self.assertEqual(attrs["frames_total"], 5)
        self.assertEqual(attrs["frames_crc_ok"], 4)
        self.assertEqual(attrs["frames_crc_err"], 1)
        self.assertEqual(attrs["serial_reconnects"], 1)
        self.assertEqual(attrs["tx_packets_sent"], 2)
        self.assertEqual(attrs["tx_stale_skips"], 1)
        self.assertEqual(attrs["window_size"], 4)
        self.assertFalse(attrs["strict_crc"])
        self.assertEqual(attrs["connection"], "/dev/ttyUSB0")


if __name__ == "__main__":
    unittest.main()
