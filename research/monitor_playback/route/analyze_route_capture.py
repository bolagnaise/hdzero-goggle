"""Compare the USB-visible route latches and live RF pin activity across two boots."""

import argparse
from collections import Counter
import json
from pathlib import Path


# These inputs were quiet without RF and active with visible video in the
# previous on/off control. E4, H4 and the two control inputs are reported too.
LIVE_DATA_PINS = ("C1", "D2", "D1", "E1", "F2", "F1", "G1", "E3",
                  "F4", "F3", "G3", "H3", "H5", "H6")
LATCH_MASK = 0x11


def high_fraction(samples):
    return sum(value == 0x80 for _, value in samples) / len(samples) if samples else None


def route_transitions(samples):
    previous = None
    changes = []
    for seconds, value in samples:
        if value != previous:
            changes.append({"seconds": seconds, "raw": f"{value:#04x}",
                            "selector": value & 1, "lcd_gate": (value >> 4) & 1})
            previous = value
    return changes


def activity_by_second(lanes):
    bins = [{} for _ in range(45)]
    for pin in LIVE_DATA_PINS:
        samples = [[] for _ in bins]
        for elapsed, value in lanes[pin]["samples"]:
            second = int(elapsed)
            if 0 <= second < len(bins):
                samples[second].append((elapsed, value))
        for second, window in enumerate(samples):
            bins[second][pin] = high_fraction(window)
    return [sum(fraction is not None and fraction >= 0.1 for fraction in rates.values())
            for rates in bins]


def summarize(capture):
    if not (capture["marker"]["fixed_marker_confirmed"]
            and capture["fpga_version_confirmed"] and capture["valid_reply_bytes"]):
        raise ValueError("Invalid USB marker, FPGA version, or reply bytes")
    route = capture["route_state"]
    rows = route["samples"]
    if len(rows) != capture["rounds"] or route["register"] != "0x8d":
        raise ValueError("Incomplete or unexpected route-state capture")
    # Ignore the last incomplete one-second bin starting at 45 seconds.
    steady = [(time, raw) for time, raw in rows if 30.0 <= time < 45.0]
    if not steady:
        raise ValueError("Capture has no samples in the predeclared 30–45 second window")
    active = activity_by_second(capture["lanes"])
    onset = next((second for second, hits in enumerate(active[:-1])
                  if hits >= 10 and active[second+1] >= 10), None)
    return {
        "rounds": capture["rounds"],
        "first_sample_seconds": rows[0][0],
        "last_sample_seconds": rows[-1][0],
        "settings_before": capture["settings_before"],
        "settings_after": capture["settings_after"],
        "marker_counts": capture["marker"]["counts"],
        "route_raw_counts": route["counts"],
        "route_raw_transitions": route_transitions(rows),
        "route_latch_transitions": route_transitions((seconds, value & LATCH_MASK) for seconds, value in rows),
        "route_latch_counts_30_to_45_seconds": {
            f"{byte:#04x}": count for byte, count in sorted(
                Counter(raw & LATCH_MASK for _, raw in steady).items())
        },
        "lane_high_fractions_30_to_45_seconds": {
            name: high_fraction([(time,value) for time,value in lane["samples"] if 30.0 <= time < 45.0])
            for name,lane in capture["lanes"].items()
        },
        "live_data_pins_active_by_second": active,
        "sustained_live_pin_activity_onset_second": onset,
    }


def compare(sd_out, sd_in):
    if sd_out["sd_card"] != "out" or sd_in["sd_card"] != "in":
        raise ValueError("Expected one card-out and one card-in boot")
    if sd_out["usb_session"] == sd_in["usb_session"]:
        raise ValueError("Both runs share the same USB session")
    if sd_out["lane_order"] != sd_in["lane_order"]:
        raise ValueError("Pin order differs between captures")
    return {
        "conditions": {"sd_out": summarize(sd_out), "sd_in": summarize(sd_in)},
        "post_boot_settings_match": sd_out["settings_after"] == sd_in["settings_after"],
        "live_data_activity_criterion": "At least 10 of 14 previously validated data pins "
                                       "sample high at least 10% in two consecutive one-second bins.",
        "steady_interval_seconds": [30, 45],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sd_out", type=Path)
    parser.add_argument("sd_in", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.sd_out.read_text()),
                             json.loads(args.sd_in.read_text())), indent=2))


if __name__ == "__main__":
    main()
