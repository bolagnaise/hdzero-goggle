"""Collect the build and verification results into build-summary.json."""
import argparse
import hashlib
import json
import design
from pathlib import Path

SECTOR = 0x10000  # the FPGA image starts at offset 0 of its 16 MiB flash chip


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source_image", type=Path)
    ap.add_argument("candidate_image", type=Path)
    ap.add_argument("plan", type=Path)
    ap.add_argument("fabric", type=Path)
    ap.add_argument("logic", type=Path)
    ap.add_argument("replies", type=Path)
    ap.add_argument("output", type=Path)
    a = ap.parse_args()
    src, cand = a.source_image.read_bytes(), a.candidate_image.read_bytes()
    if len(src) != len(cand):
        raise ValueError("image sizes differ")
    plan = json.loads(a.plan.read_text())
    sha = hashlib.sha256(cand).hexdigest()
    if plan["candidate_sha256"] != sha:
        raise ValueError("plan and candidate image disagree")
    changed = sorted({i // SECTOR * SECTOR for i in range(len(src)) if src[i] != cand[i]})
    summary = {
        "source_image_sha256": hashlib.sha256(src).hexdigest(),
        "candidate_image_sha256": sha,
        "candidate_image_bytes": len(cand),
        "fpga_version": f"{design.VERSION:#04x}", "variant": design.VARIANT,
        "changed_bytes": sum(x != y for x, y in zip(src, cand)),
        "changed_fpga_flash_sectors_vs_installed_image": [f"{s:#08x}" for s in changed],
        "fuses_changed": plan["fuses_changed"],
        "fuses_changed_for_histogram_neutrality": len(plan["balance_rows"]),
        "placed_cells": len(plan["place"]),
        "routed_connections": len(plan["routes"]),
        "routing_pips": sum(len(p) for _, _, p in plan["routes"]),
        "longest_route_hops": max(len(p) for _, _, p in plan["routes"]),
        "reply_injections": plan["inject"],
        "fabric_verification": json.loads(a.fabric.read_text()),
        "logic_verification": json.loads(a.logic.read_text()),
        "reply_verification": json.loads(a.replies.read_text()),
        "flashed": False,
    }
    a.output.write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in list(summary)[:12]}, indent=1))


if __name__ == "__main__":
    main()
