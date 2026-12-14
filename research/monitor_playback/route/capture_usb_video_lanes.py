#!/usr/bin/env python3
"""Capture the HDZ3581 FPGA's 18 video-input lanes over the CH341 bridge.

The capture is deliberately read-only.  It selects the released flash target,
sets the supported 100-kHz I2C stream mode, reads the published settings before
and after the probe, and then samples all known lanes in a tight round-robin
loop.  No setting or flash write packet is emitted.

Each lane's ``samples`` value is a list of ``[host_monotonic_seconds, byte]``
pairs.  The optional per-round delay is intentionally separate from a read;
there is no fixed delay between lane reads, so the host can collect enough
samples to compare against a timing clip.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import random
import sys
from time import monotonic, sleep
from typing import Callable

from ch341_readback import LibusbPort, RELEASE, selector_packet, usb_lock
from read_monitor_i2c_macos import (
    I2C_100_KHZ,
    KNOWN_REGISTERS,
    ROUTE_STATE_BITS,
    ROUTE_STATE_REGISTER,
    VIDEO_LANE_NAMES,
    VIDEO_LANE_REGISTERS,
    VIDEO_LANE_REPLY_BYTES,
    read_register,
    read_route_state,
    read_timing_probe_bank,
    read_video_lane,
    read_video_sample,
)
from timing_probe_bank import TIMING_PROBE_VERSIONS, decode_bank


MARKER_REGISTER = 0xFE
FPGA_VERSION_REGISTER = 0xFF
EXPECTED_FPGA_VERSION = 0x2C
MARKER_REPLY_BYTES = frozenset((0x80, 0x88))
MAX_ROUNDS = 1_000_000
MAX_ROUND_DELAY = 10.0
MAX_RANDOM_DELAY = 10.0


def _validate_capture_options(rounds: int, round_delay: float,
                              random_delay: float) -> None:
    if not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError(f"rounds must be between 1 and {MAX_ROUNDS}")
    if not 0 <= round_delay <= MAX_ROUND_DELAY:
        raise ValueError(f"round delay must be 0 to {MAX_ROUND_DELAY:g} seconds")
    if not 0 <= random_delay <= MAX_RANDOM_DELAY:
        raise ValueError(f"random delay must be 0 to {MAX_RANDOM_DELAY:g} seconds")


def _read_settings(port) -> dict[str, int]:
    """Read only the published settings and version pointers."""
    return {name: read_register(port, address)
            for name, address in KNOWN_REGISTERS.items()}


def _counts(values: list[int]) -> dict[str, int]:
    return {f"{value:#04x}": count
            for value, count in sorted(Counter(values).items())}


def _lane_report(name: str, values: list[tuple[float, int]]) -> dict:
    bytes_seen = [value for _, value in values]
    return {
        "register": f"0x{VIDEO_LANE_REGISTERS[name]:02x}",
        "samples": [[seconds, value] for seconds, value in values],
        "counts": _counts(bytes_seen),
        "valid_reply_bytes": set(bytes_seen) <= VIDEO_LANE_REPLY_BYTES,
        "observed_low": 0x00 in bytes_seen,
        "observed_high": 0x80 in bytes_seen,
        "observed_both_levels": set(bytes_seen) == {0x00, 0x80},
    }


def _marker_report(values: list[tuple[float, int]]) -> dict:
    bytes_seen = [value for _, value in values]
    valid = set(bytes_seen) <= MARKER_REPLY_BYTES
    return {
        "register": f"0x{MARKER_REGISTER:02x}",
        "samples": [[seconds, value] for seconds, value in values],
        "counts": _counts(bytes_seen),
        "valid_reply_bytes": valid,
        # FE historically returns 0x80 for a positive marker.  0x88 is also
        # positive when the D2 bit is present, and remains an accepted fallback.
        "positive_fallback": valid and bool(bytes_seen),
        "fixed_marker_confirmed": valid and bool(bytes_seen),
        "d2_high_marker_confirmed": 0x88 in bytes_seen,
    }


def _route_state_report(values: list[tuple[float, int]]) -> dict:
    bytes_seen = [value for _, value in values]
    route_mask = sum(1 << bit for bit in ROUTE_STATE_BITS.values())
    return {
        "register": f"{ROUTE_STATE_REGISTER:#04x}",
        "samples": [[seconds, value] for seconds, value in values],
        "counts": _counts(bytes_seen),
        "rounds": len(values),
        "valid_reply_bytes": bool(bytes_seen) and all(0 <= value <= 0xFF for value in bytes_seen),
        "other_bits_observed": [f"{value:#04x}" for value in sorted({v & ~route_mask for v in bytes_seen})],
        "states": {
            name: {"bit": bit, "high_count": sum((value >> bit) & 1 for value in bytes_seen)}
            for name, bit in ROUTE_STATE_BITS.items()
        },
    }


def _later_snapshot(a: dict, b: dict) -> bool:
    w = (b["window_sequence"] or 0) - (a["window_sequence"] or 0)
    f = ((b["frame_sequence"] or 0) - (a["frame_sequence"] or 0)) % 255
    return 0 <= w < 2000 and f < 16


def _timing_probe_report(snapshots: list[tuple[float, list[int], list[int]]],
                         version: int = 0x2D) -> dict:
    """Decode each frozen 0xE0-0xEF snapshot and check that it was coherent."""
    filled = TIMING_PROBE_VERSIONS[version]
    rounds = []
    for seconds, first, second in snapshots:
        rounds.append({
            "seconds": seconds,
            "raw": [f"{value:#04x}" for value in first],
            # Each read advances the slave's pointer, so reading 0xEF leaves it at
            # 0xF0 and releases the freeze: each burst is one snapshot, and the
            # second burst is a later one. Coherent: identical, or a plausible
            # later state (counters moved forward by a small amount).
            "coherent": first == second or _later_snapshot(decode_bank(first), decode_bank(second)),
            "decoded": decode_bank(first),
        })
    coherent = all(item["coherent"] for item in rounds)

    def series(name):
        return [item["decoded"][name] for item in rounds if item["decoded"][name] is not None]

    summary = {}
    for name in ("l5_per_window", "d3_period", "c2_active", "c2_runs", "signature"):
        if name not in filled:
            continue
        values = series(name)
        summary[name] = {"counts": {str(v): c for v, c in sorted(Counter(values).items())},
                         "missing": len(rounds) - len(values)}
    windows = [(item["seconds"], item["decoded"]["window_sequence"]) for item in rounds
               if item["decoded"]["window_sequence"] is not None]
    window_rate = None
    if len(windows) >= 2 and windows[-1][0] > windows[0][0]:
        # Windows of 4,095 reference cycles per host second; the 24-bit count
        # wraps after 16.7 million windows, far beyond one capture.
        window_rate = (windows[-1][1] - windows[0][1]) / (windows[-1][0] - windows[0][0])
    # Frames per host second from the 8-bit frame counter (period 255). Reads
    # come many times a frame apart at most, so steps are unwrapped modulo 255.
    frames = [(item["seconds"], item["decoded"]["frame_sequence"]) for item in rounds
              if item["decoded"]["frame_sequence"] is not None]
    frame_rate = None
    if len(frames) >= 2 and frames[-1][0] > frames[0][0]:
        total = sum((b[1] - a[1]) % 255 for a, b in zip(frames, frames[1:]))
        frame_rate = total / (frames[-1][0] - frames[0][0])
    periods = sorted(series("d3_period"))
    return {
        "registers": "0xe0-0xef",
        "fpga_version": version,
        "registers_filled": list(filled),
        "rounds": rounds,
        "coherent_snapshots": coherent,
        "summary": summary,
        "windows_per_host_second": window_rate,
        "reference_hz_estimate": None if window_rate is None else window_rate * 4095,
        "l5_hz_estimate": None if window_rate is None or not series("l5_per_window") else
            window_rate * sorted(series("l5_per_window"))[len(series("l5_per_window")) // 2],
        "frames_per_host_second": frame_rate,
        "l5_hz_from_frames": None if frame_rate is None or not periods else
            frame_rate * periods[len(periods) // 2],
    }


def capture(
    port,
    rounds: int,
    *,
    duration: float | None = None,
    round_delay: float = 0.0,
    random_delay: float = 0.0,
    include_route_state: bool = False,
    timing_probe: bool = False,
    clock: Callable[[], float] | None = None,
    sleeper: Callable[[float], None] | None = None,
    random_source=None,
) -> dict:
    """Capture all lanes and the FE marker on one open CH341 session.

    ``clock``, ``sleeper`` and ``random_source`` are injectable for offline
    transport/timing simulations.  ``random_delay`` adds a uniformly random
    delay from zero to the configured bound between complete rounds only; it
    never inserts a per-read delay.  ``include_route_state`` opt-in samples
    the native selector, data override and LCD gate byte once per round.
    ``timing_probe`` requires FPGA version 0x2D or 0x2E and reads its 0xE0-0xEF bank
    twice in a row each round; both reads fall in one frozen snapshot.
    """
    expected_version = EXPECTED_FPGA_VERSION
    _validate_capture_options(rounds, round_delay, random_delay)
    if duration is not None and not 0 < duration < float("inf"):
        raise ValueError("duration must be a positive finite number of seconds")
    limit = MAX_ROUNDS if duration is not None else rounds
    clock = clock or monotonic
    sleeper = sleeper or sleep
    random_source = random_source or random

    port.open()
    try:
        # The selector and stream setup are the same supported CH341 framing as
        # read_monitor_i2c_macos.py.  RELEASE changes only the board's output
        # latch; all FPGA interactions below are one-byte I2C reads.
        port.write(selector_packet(RELEASE))
        port.write(I2C_100_KHZ)
        settings_before = _read_settings(port)
        if timing_probe:
            if settings_before["fpga_version"] not in TIMING_PROBE_VERSIONS:
                raise ValueError(
                    f"Unexpected FPGA version {settings_before['fpga_version']:#04x}; the timing "
                    f"probe needs one of {', '.join(f'{v:#04x}' for v in TIMING_PROBE_VERSIONS)}"
                )
            expected_version = settings_before["fpga_version"]
        if settings_before["fpga_version"] != expected_version:
            raise ValueError(
                f"Unexpected FPGA version {settings_before['fpga_version']:#04x}; "
                f"expected {expected_version:#04x}"
            )

        origin = clock()
        lane_values = {name: [] for name in VIDEO_LANE_NAMES}
        marker_values = []
        route_state_values = []
        probe_values = []
        for round_index in range(limit):
            if round_index and duration is not None and clock() - origin >= duration:
                break
            # Keep this order stable: it is the published 0xC0..0xD1 map and
            # makes each round directly comparable across captures.
            for name in VIDEO_LANE_NAMES:
                value = read_video_lane(port, name)
                lane_values[name].append((round(clock() - origin, 6), value))
            marker = read_video_sample(port)
            marker_values.append((round(clock() - origin, 6), marker))
            if include_route_state:
                route = read_route_state(port)
                route_state_values.append((round(clock() - origin, 6), route))
            if timing_probe:
                seconds = round(clock() - origin, 6)
                first = read_timing_probe_bank(port)
                probe_values.append((seconds, first, read_timing_probe_bank(port)))
            if round_index + 1 < limit:
                delay = round_delay
                if random_delay:
                    delay += random_source.uniform(0.0, random_delay)
                if delay:
                    sleeper(delay)

        settings_after = _read_settings(port)
    finally:
        port.close()

    lanes = {name: _lane_report(name, lane_values[name])
             for name in VIDEO_LANE_NAMES}
    marker = _marker_report(marker_values)
    lane_bytes_valid = all(item["valid_reply_bytes"] for item in lanes.values())
    route_state = _route_state_report(route_state_values) if include_route_state else None
    route_state_valid = route_state is None or route_state["valid_reply_bytes"]
    probe = _timing_probe_report(probe_values, expected_version) if timing_probe else None
    probe_valid = probe is None or probe["coherent_snapshots"]
    version_stable = (
        settings_before["fpga_version"] == expected_version
        and settings_after["fpga_version"] == expected_version
    )
    settings_unchanged = settings_before == settings_after
    report = {
        "lane_order": list(VIDEO_LANE_NAMES),
        "lanes": lanes,
        "marker": marker,
        "rounds": len(marker_values),
        "settings_before": settings_before,
        "settings_after": settings_after,
        "settings_unchanged": settings_unchanged,
        "fpga_version_expected": expected_version,
        "fpga_version_confirmed": version_stable,
        "valid_reply_bytes": lane_bytes_valid and marker["valid_reply_bytes"],
        "valid_capture": (
            lane_bytes_valid and marker["valid_reply_bytes"]
            and route_state_valid and probe_valid and version_stable and settings_unchanged
        ),
        "read_only": True,
        "write_policy": "settings and flash writes are not permitted",
        "transport": {
            "i2c_clock": "100 kHz",
            "round_robin": True,
            "per_read_delay_seconds": 0.0,
            "round_delay_seconds": round_delay,
            "random_delay_max_seconds": random_delay,
        },
    }
    if probe is not None:
        report["timing_probe"] = probe
    if route_state is not None:
        report["route_state"] = route_state
        report["valid_reply_bytes"] = (
            report["valid_reply_bytes"] and route_state_valid
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    span = parser.add_mutually_exclusive_group()
    span.add_argument("--rounds", "--samples", dest="rounds", type=int, default=128,
                      help="complete lane rounds to capture (default: 128)")
    span.add_argument("--duration", type=float,
                      help="capture complete lane rounds over this many seconds")
    parser.add_argument("--round-delay", type=float, default=0.0,
                        help="optional fixed delay between rounds")
    parser.add_argument("--random-delay", type=float, default=0.0,
                        help="optional random 0..N second delay between rounds")
    parser.add_argument("--include-route-state", action="store_true",
                        help="sample the native FPGA selector, data override and LCD gate byte at 0x8D")
    parser.add_argument("--timing-probe", action="store_true",
                        help="FPGA version 0x2D or 0x2E only: also read the 0xE0-0xEF timing/signature bank")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("the CH341 transport requires macOS")
    try:
        with usb_lock():
            report = capture(LibusbPort(), args.rounds,
                             duration=args.duration,
                             round_delay=args.round_delay,
                             random_delay=args.random_delay,
                             include_route_state=args.include_route_state,
                             timing_probe=args.timing_probe)
    except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return 0 if report["valid_capture"] else 1


if __name__ == "__main__":
    sys.exit(main())
