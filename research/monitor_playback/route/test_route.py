"""Offline regressions for the route capture. No USB hardware required."""

import functools
import json
from pathlib import Path
import unittest

from analyze_route_capture import compare, summarize
from capture_usb_video_lanes import capture
from read_monitor_i2c_macos import I2C_100_KHZ, read_packet
from trace_bit1 import BIT, captures, decode_data
from verify_route_replies import SELECTOR, LCD_GATE


class FakePort:
    def __init__(self):
        self.commands = []
        self.opened = False

    def open(self):
        self.opened = True

    def close(self):
        self.opened = False

    def write(self, data):
        assert self.opened
        self.commands.append(data)

    def read(self, length):
        assert length == 1
        register = self.commands[-1][4]
        return bytes([{0xff: 0x2c, 0xfe: 0x88, 0x8d: 0x52}.get(register, 0)])


def fake_boot(sd):
    now = iter(i / 20 for i in range(1000))
    report = capture(FakePort(), 45, include_route_state=True, clock=lambda: next(now))
    report.update(sd_card=sd, usb_session=sd)
    return report


class RouteTest(unittest.TestCase):
    def test_read_only_framing(self):
        port = FakePort()
        data = capture(port, 2, include_route_state=True)
        self.assertFalse(port.opened)
        self.assertTrue(data["valid_capture"])
        self.assertEqual(port.commands[:2], [bytes.fromhex("a1 6a 03 c2 ff 00 00 00 00 00 00"), I2C_100_KHZ])
        settings = [*range(0x22, 0x29), 0xff]
        registers = settings + [*range(0xc0, 0xd2), 0xfe, 0x8d] * 2 + settings
        self.assertEqual(port.commands[2:], [
            bytes.fromhex(f"aa 74 82 ca {r:02x} 74 81 cb c0 75 00") for r in registers
        ])
        self.assertEqual(data["route_state"]["counts"], {"0x52": 2})
        self.assertEqual(data["route_state"]["states"]["lcd_gate"]["high_count"], 2)
        self.assertEqual(data["route_state"]["states"]["source_selector"]["high_count"], 0)
        self.assertEqual(data["route_state"]["states"]["data_override"]["high_count"], 2)
        self.assertEqual(data["route_state"]["other_bits_observed"], ["0x40"])

    def test_opt_in_only(self):
        with self.assertRaises(ValueError):
            read_packet(0x8d)
        port = FakePort()
        self.assertNotIn("route_state", capture(port, 1))
        self.assertNotIn(0x8d, [command[4] for command in port.commands[2:]])

    def test_comparison_masks_other_bits(self):
        first, second = fake_boot("out"), fake_boot("in")
        first["route_state"]["samples"][0][1] = 0x10
        first["route_state"]["counts"] = {"0x10": 1, "0x52": 44}
        result = compare(first, second)["conditions"]["sd_out"]
        self.assertEqual(len(result["route_raw_transitions"]), 2)
        self.assertEqual(len(result["route_latch_transitions"]), 1)
        self.assertEqual(result["route_latch_counts_30_to_45_seconds"], {"0x10": 15})
        self.assertIsNone(result["sustained_live_pin_activity_onset_second"])

    def test_reject_mismatched_runs(self):
        first, second = fake_boot("out"), fake_boot("in")
        with self.assertRaises(ValueError):
            compare(second, first)
        second["usb_session"] = first["usb_session"]
        with self.assertRaises(ValueError):
            compare(first, second)
        first["route_state"]["samples"].pop()
        with self.assertRaises(ValueError):
            summarize(first)
        second["marker"]["fixed_marker_confirmed"] = False
        with self.assertRaises(ValueError):
            summarize(second)

    def test_saved_replay(self):
        path = Path(__file__).resolve().parents[1] / "evidence/native-reply-verification.json"
        reports = json.loads(path.read_text())
        self.assertEqual(set(reports), {"pinned-stock.v", "pinned-multilane-candidate.v"})
        for report in reports.values():
            self.assertEqual((report["selector_net"], report["lcd_gate_net"]), (SELECTOR, LCD_GATE))
            cases = report["receiver_write_cases"]
            self.assertEqual(len(cases), 54)
            for ticks in (6, 8, 16):
                for restart in (True, False):
                    state = 0
                    group = [x for x in cases if (x["clocks"], x["repeated_start"]) == (ticks, restart)]
                    self.assertEqual(len(group), 9)
                    self.assertEqual({x["usb_reply"] & 0x11 for x in group}, {0, 1, 16, 17})
                    for case in group:
                        address, register, value = case["receiver_write"]
                        if (address, register) == (0x64, 0x8d):
                            state = value & 0x11
                        self.assertEqual(case["usb_reply"] & 0x11, state)
                        self.assertEqual(case["selector"] + 16 * case["lcd_gate"], state)

    def test_bit1_bank_and_captures(self):
        report = json.loads((Path(__file__).resolve().parents[1] / "evidence/bit1-trace.json").read_text())
        self.assertEqual(report["captures"], captures())
        self.assertEqual(report["latch"], BIT)
        self.assertEqual(len({row["output"] for row in report["bank"]}), 16)
        for row in report["bank"]:
            inferred = decode_data(int(row["init"], 16), row["inputs"])
            self.assertEqual(inferred, (row["forced"], row["alternate"], row["qualifier"], 1))
        self.assertEqual(report["models"]["diagnostic"]["pad_reads"], 72)
        for model in report["models"].values():
            self.assertEqual(model["write_read_pairs"], 78)

    def test_bad_override_truth_table(self):
        inputs = ["qualifier", BIT, "forced", "alternate"]
        self.assertEqual(decode_data(0xf2d0, inputs), ("forced", "alternate", "qualifier", 1))
        for bit in range(16):
            with self.assertRaises(ValueError):
                decode_data(0xf2d0 ^ (1 << bit), inputs)

    def test_recorder_uart(self):
        evidence = Path(__file__).resolve().parents[1] / "evidence"
        report = json.loads((evidence / "recorder-uart.json").read_text())
        self.assertEqual(report["receiver"]["source_command"], ["3c 02 02 00 00", "3c 02 02 01 01"])
        self.assertEqual(set(report["images"]), {"stock", "observer"})
        for name, image in report["images"].items():
            protocol = image["protocol"]
            self.assertEqual((protocol["uart"], protocol["ack"]), (3, "3e 01 02 03"))
            self.assertEqual(protocol["payloads"], 256)
            self.assertTrue(protocol["bad_xor_rejected"])
            self.assertEqual(protocol["parser_dispatches"], [])
            self.assertEqual([s["reply"] for s in protocol["status"]],
                             ["3e 02 04 01 07", "3e 02 04 03 05", "3e 02 04 02 04"])
            cases = image["cases"]
            for case in cases.values():
                self.assertEqual(case["writes"][0], ["0x2007fad8", case["flag"]])
            self.assertEqual(cases["start"]["requests"], ["0x60"])
            self.assertEqual(cases["stop"]["requests"], ["0x62", "0x0"])
            self.assertEqual(cases["failed_storage_check"]["final_flag"], 0)
            self.assertEqual(cases["zero_during_playback"]["requests"], [])
            self.assertEqual(cases["idle_zero"]["requests"], [])
            self.assertEqual(cases["conflicting_record_state"]["final_ui"], "0x1c")
            observer = name == "observer"
            self.assertEqual(cases["during_playback"]["requests"], [] if observer else ["0x60"])
            for key in ("sd_zero", "sd_one", "idle_one"):
                self.assertEqual(cases[key]["requests"],
                                 ["0x62", "0x0", "0x40"] if observer else ["0x62"])
            for key in ("idle_bad_type", "idle_recording", "idle_index_failure", "sd_index_failure"):
                self.assertNotIn("0x40", cases[key]["requests"])

    def test_uart_replay_against_timing_clip(self):
        evidence = Path(__file__).resolve().parents[1] / "evidence"
        images = json.loads((evidence / "recorder-uart.json").read_text())["images"]
        cases = images["observer"]["cases"]
        records = json.loads((evidence / "timing-20261214/recorder-checks.json").read_text())
        log = records["startup_records"]
        for key, flag in (("sd_zero", 0), ("sd_one", 1)):
            self.assertEqual(cases[key]["final_flag"], flag)
            self.assertEqual(cases[key]["log"], [[70, 0], [71, 64], [7, 1]])
            self.assertEqual(sum(log[i:i+3] == cases[key]["log"] for i in range(len(log))), 2)

    def test_output_trace(self):
        from trace_output import EVIDENCE, captures as output_captures

        report = json.loads((EVIDENCE / "output-trace.json").read_text())
        self.assertEqual(report["usb"], output_captures())
        self.assertEqual(report["fpga"]["stock"], report["fpga"]["diagnostic"])
        fpga = report["fpga"]["stock"]
        self.assertEqual(fpga["clock_input"], ["IOB27A", ["GCLKT_5"]])
        self.assertEqual(len(set(fpga["data_flops"].values())), 16)
        self.assertEqual(fpga["clock_lut"], "0x55aa")
        state = 0
        for addr, reg, value, got in fpga["write_tests"]:
            if (addr, reg) == (0x64, 0x8c):
                state = value & 1
            self.assertEqual(got, state)
        rec = report["recorder"]
        for addr, values in {"0x1f2c4490": [470, 1280], "0x1f2c4494": [1280, 720],
                             "0x1f34422c": [1280], "0x1f2c4458": [1024, 1049, 1064, 1320]}.items():
            self.assertEqual([v for _, a, _, v in rec["writes"] if a == addr], values)
        self.assertEqual(rec["line_total"] * rec["frame_total"] * 60, rec["pixel_clock_request_hz"])
        self.assertEqual(rec["nominal_line_hz"], 45000)
        self.assertEqual(rec["nominal_frame_hz"], 60)

    def test_sync_sampling_limits(self):
        from trace_output import phase, summarize as sync_summary

        self.assertIsNone(phase([], 90))
        self.assertEqual(phase([i/360 for i in range(4)], 90), 0)
        # The same sparse samples can fit harmonics of the observed rate.
        highs = [4 + i/90 for i in range(6)]
        self.assertEqual(phase(highs, 90), 1)
        self.assertEqual(phase(highs, 180), 1)
        samples = [(3.999, 128)] + [(t, 128) for t in highs] + [(5.5, 128), (45, 128)]
        result = sync_summary([], samples)
        self.assertEqual(result["d3_high"], 7)
        self.assertEqual(result["gaps_under_1s"], 5)
        self.assertEqual(result["90"]["short_gap_matches"], 5)
        self.assertEqual(result["60"]["short_gap_matches"], 0)
        for bad in ([(4, 1)], [(4, 0), (4, 128)], [(5, 0), (4, 0)]):
            with self.assertRaises(ValueError):
                sync_summary([], bad)


@functools.lru_cache(maxsize=None)
def _counter_state(width, count):
    """State of a probe counter after ``count`` steps from zero."""
    from timing_probe_bank import TAPS
    state = 0
    for _ in range(count):
        fb = 1
        for tap in TAPS[width]:
            fb ^= (state >> (tap - 1)) & 1
        state = ((state << 1) | fb) & ((1 << width) - 1)
    return state


class FakeProbePort(FakePort):
    """Version 0x2D (or reduced 0x2E) image whose bank advances whenever 0xFE is read."""

    def __init__(self, frozen=True, version=0x2D):
        super().__init__()
        self.frozen = frozen
        self.version = version
        self.snapshot = 0
        self.bank_reads = 0

    def bank(self):
        values = {"frame_sequence": (8, 7 + self.snapshot, 0, False),
                  "l5_per_window": (24, 4094, 1, True),
                  "window_sequence": (24, 1000 + 25 * self.snapshot, 0, False),
                  "d3_period": (24, 1_237_499, 1, True),
                  "c2_active": (16, 1279, 1, True),
                  "c2_runs": (12, 720, 0, True)}
        raw = []
        for name, (width, count, _, inverted) in values.items():
            state = _counter_state(width, count)
            if inverted:
                state ^= (1 << width) - 1
            data = list(state.to_bytes((width + 7) // 8, "little"))
            if self.version in (0x2E, 0x2F, 0x3C) and name in ("l5_per_window", "c2_active", "c2_runs"):
                data = [0] * len(data)
            raw += data
        return raw + list((0xBEEF ^ 0xFFFF).to_bytes(2, "little"))

    def read(self, length):
        register = self.commands[-1][4]
        if 0xE0 <= register <= 0xEF:
            self.bank_reads += 1
            if not self.frozen and self.bank_reads % 16 == 0:
                self.snapshot += 1
            return bytes([self.bank()[register - 0xE0]])
        self.snapshot += 1 if register == 0xFE else 0
        return bytes([{0xff: self.version, 0xfe: 0x88, 0x8d: 0x52}.get(register, 0)])


class TimingProbeTest(unittest.TestCase):
    def test_bank_framing_and_decode(self):
        port = FakeProbePort()
        now = iter(i * 0.01 for i in range(1000))
        data = capture(port, 3, timing_probe=True, clock=lambda: next(now))
        self.assertTrue(data["valid_capture"])
        self.assertEqual(data["fpga_version_expected"], 0x2D)
        registers = [command[4] for command in port.commands[2:]]
        round_regs = [*range(0xc0, 0xd2), 0xfe, *range(0xe0, 0xf0), *range(0xe0, 0xf0)]
        self.assertEqual(registers[8:8 + len(round_regs)], round_regs)
        probe = data["timing_probe"]
        self.assertTrue(probe["coherent_snapshots"])
        decoded = probe["rounds"][0]["decoded"]
        self.assertEqual(decoded, {"frame_sequence": 8, "l5_per_window": 4095,
                                   "window_sequence": 1025, "d3_period": 1_237_500,
                                   "c2_active": 1280, "c2_runs": 720, "signature": 0xBEEF})
        self.assertEqual(probe["summary"]["d3_period"]["counts"], {"1237500": 3})
        self.assertGreater(probe["windows_per_host_second"], 0)

    def test_reduced_variant(self):
        port = FakeProbePort(version=0x2E)
        now = iter(i * 0.01 for i in range(1000))
        data = capture(port, 4, timing_probe=True, clock=lambda: next(now))
        self.assertTrue(data["valid_capture"])
        self.assertEqual(data["fpga_version_expected"], 0x2E)
        probe = data["timing_probe"]
        decoded = probe["rounds"][0]["decoded"]
        self.assertEqual(decoded, {"frame_sequence": 8, "l5_per_window": None,
                                   "window_sequence": 1025, "d3_period": 1_237_500,
                                   "c2_active": None, "c2_runs": None, "signature": 0xBEEF})
        self.assertNotIn("c2_active", probe["summary"])
        self.assertIsNone(probe["l5_hz_estimate"])
        self.assertGreater(probe["frames_per_host_second"], 0)
        self.assertAlmostEqual(probe["l5_hz_from_frames"],
                               probe["frames_per_host_second"] * 1_237_500)

    def test_later_second_snapshot_is_accepted(self):
        # The hardware releases the freeze when reading 0xEF moves the pointer to
        # 0xF0, so the second burst is a later snapshot of the same counters.
        data = capture(FakeProbePort(frozen=False), 2, timing_probe=True)
        self.assertTrue(data["timing_probe"]["coherent_snapshots"])

    def test_inconsistent_snapshot_is_rejected(self):
        port = FakeProbePort(frozen=False)
        port.read_orig = port.read

        def backwards(length, port=port):
            register = port.commands[-1][4]
            if 0xE0 <= register <= 0xEF and port.bank_reads % 32 >= 16:
                port.snapshot -= 3
                out = port.read_orig(length)
                port.snapshot += 3
                return out
            return port.read_orig(length)
        port.read = backwards
        data = capture(port, 2, timing_probe=True)
        self.assertFalse(data["timing_probe"]["coherent_snapshots"])
        self.assertFalse(data["valid_capture"])

    def test_probe_is_opt_in_and_version_checked(self):
        port = FakePort()
        capture(port, 1)
        self.assertFalse([c for c in port.commands[2:] if 0xE0 <= c[4] <= 0xEF])
        with self.assertRaises(ValueError):
            capture(FakePort(), 1, timing_probe=True)
        with self.assertRaises(ValueError):
            capture(FakeProbePort(), 1)

    def test_decoder_round_trip(self):
        from timing_probe_bank import Decoder
        for width in (8, 12, 16, 24):
            decoder = Decoder(width)
            for count in (0, 1, 2, 777, 70_001 if width > 16 else (1 << width) - 2):
                self.assertEqual(decoder(_counter_state(width, count)), count % ((1 << width) - 1))
            self.assertIsNone(decoder((1 << width) - 1))
