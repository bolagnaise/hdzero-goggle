#!/usr/bin/env python3
"""Summarize pin and marker transitions from published USB capture CSVs."""

import argparse
import csv
import json
from pathlib import Path


def read_capture(path):
    traces = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            traces.setdefault(row["pin"], []).append(
                (float(row["elapsed_seconds"]), int(row["reply_hex"], 16))
            )
    return traces


def summarize(samples, *, start_seconds):
    if not samples:
        raise ValueError("Empty trace")
    times = [time for time, _ in samples]
    if times != sorted(times):
        raise ValueError("Sample times are out of order")
    values = [value for time, value in samples if time >= start_seconds]
    highs = [time for time, value in samples if value == 0x80]
    high_share = values.count(0x80) / len(values) if values else None
    duration = times[-1] - times[0]
    return {
        "samples": len(samples),
        "sample_rate_hz": (len(samples) - 1) / duration if duration else None,
        "first_high_seconds": highs[0] if highs else None,
        "samples_in_analysis_window": len(values),
        "high_fraction_in_analysis_window": high_share,
        "invalid_bytes": sum(value not in (0x00, 0x80) for _, value in samples),
    }


def analyze(path, *, start_seconds):
    traces = read_capture(path)
    marker = traces.pop("marker")
    return {
        "analysis_starts_at_seconds": start_seconds,
        "marker_samples": len(marker),
        "marker_with_d2_high": sum(value == 0x88 for _, value in marker),
        "invalid_marker_bytes": sum(value not in (0x80, 0x88) for _, value in marker),
        "pins": {pin: summarize(trace, start_seconds=start_seconds) for pin, trace in traces.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, nargs="+")
    parser.add_argument("--start-seconds", type=float, default=4.0)
    args = parser.parse_args()
    print(json.dumps({path.stem: analyze(path, start_seconds=args.start_seconds)
                      for path in args.captures}, indent=2))


if __name__ == "__main__":
    main()
