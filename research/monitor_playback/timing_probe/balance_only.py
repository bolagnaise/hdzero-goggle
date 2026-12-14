"""Bisection image: only the histogram-balancing fuses of a plan, no new logic.

Takes the balancing changes the build made for a plan (variant D), and offsets
their net effect on the frame-data histogram with further changes from the
same pool of spare LUT rows (unreachable rows of stock LUTs, or LUTs whose
output nothing uses), so the result is histogram-neutral like every other image.
"""
import argparse
import hashlib
import json
import pickle
from collections import defaultdict
from pathlib import Path

import design
import imagepatch
from build import SOURCE_SHA256, logic_scope
from fuses import Fuses


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", type=Path)
    ap.add_argument("plan", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--fabric-cache", type=Path, required=True)
    ap.add_argument("--record", type=Path, required=True)
    a = ap.parse_args()
    raw = a.image.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Source differs from the installed 18-input image")
    fab = pickle.loads(a.fabric_cache.read_bytes())
    fab.restrict(logic_scope(fab, raw)["ok"])
    plan = json.loads(a.plan.read_text())
    fz = Fuses(fab, design.build(), plan)
    fz.build()
    before = {k: dict(v) for k, v in fz.changes.items()}
    fz.balance()
    kept = defaultdict(dict)
    for key, bits in fz.changes.items():
        for bit, value in bits.items():
            if bit not in before.get(key, {}):
                kept[key][bit] = value
    n_kept = sum(len(v) for v in kept.values())
    if n_kept != len(plan["balance_rows"]):
        raise ValueError(f"Recovered {n_kept} balancing fuses, plan has {len(plan['balance_rows'])}")
    # Offset with spare rows of the opposite direction, never reusing a bit.
    net = fz.imbalance(kept)
    pool = defaultdict(list)
    for key, bit, value, name, row in fz.spare_rows():
        if bit not in kept.get(key, {}):
            pool[(fz.classify(*key, *bit), value)].append((key, bit, name, row))
    extra = 0
    rows = list(fz.balance_rows)
    for cls, delta in sorted(net.items()):
        want = 1 if delta > 0 else 0  # delta > 0: clear bits that are now 1
        options = pool[(cls, want)]
        if len(options) < abs(delta):
            raise ValueError(f"Not enough spare rows to offset {cls}")
        for key, bit, name, row in options[:abs(delta)]:
            kept[key][bit] = 1 - want
            rows.append([name, row, want, 1 - want])
            extra += 1
    if any(fz.imbalance(kept).values()):
        raise ValueError("Not histogram-neutral")
    out, records = imagepatch.apply(raw, kept)
    native = imagepatch.native
    for nrows in (1342, native.validate_geometry(raw)):
        for order in ("big", "little"):
            if native.fabric_histogram(out, nrows, order) != native.fabric_histogram(raw, nrows, order):
                raise ValueError("Frame-data histogram changed")
    a.output.write_bytes(out)
    rec = {"source_sha256": SOURCE_SHA256, "candidate_sha256": hashlib.sha256(out).hexdigest(),
           "plan_balancing_fuses": n_kept, "offset_fuses": extra, "fuses_changed": len(records),
           "place": {}, "pins": {}, "routes": [], "balance_rows": rows,
           "tiles": sorted(f"R{r + 1}C{c + 1}" for r, c in kept)}
    a.record.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("tiles", "balance_rows")}, indent=1),
          len(rec["tiles"]), "tiles")


if __name__ == "__main__":
    main()
