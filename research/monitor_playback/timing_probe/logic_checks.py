"""Behavioural checks shared by the design model and the unpacked-image model."""
import design
import model
import sim

FULL = design.VARIANT == "A"


def frames(video, n0, n1):
    """Return {frame index: words} for C2-qualified words between D3 starts."""
    out, f = {}, -1
    for n in range(n0, n1):
        c2, d3, w = video(n)
        if d3 and not video(n - 1)[1]:
            f += 1
        if c2 and f >= 0:
            out.setdefault(f, []).append(w)
    return out


def check_all(cells, *, pointer_bits=design.POINTER, inject=None, l5=13.468):
    """Run the scenarios and return a report; raise AssertionError on any mismatch.

    ``inject(logic, pointer)`` returns the reply byte the reply logic would add
    for a pointer, using the reply injection nets of the model.
    """
    inject = inject or (lambda logic, p: model.read_bank(logic, pointer_bits)[p])
    report = {}
    for label, (ht, ha, hs, vt, va, vs, ratio) in {
        "raster_a": (40, 24, 10, 12, 8, 3, 1.37),
        "raster_b": (33, 17, 5, 9, 6, 2, 2.9),
    }.items():
        word = lambda f, line, x: (f * 7919 + line * 131 + x * 17 + (x * line) % 5) & 0xFFFF
        video = model.video_720p_scaled(ht, ha, hs, vt, va, vs, 2, word)
        logic = sim.Logic(cells)
        ref = l5 * ratio
        window = 4095 * ref
        cycles = int(3.2 * window / l5)
        sim.run(logic, l5_period=l5, ref_period=ref, cycles=cycles, video=video,
                stock_names=model.STOCK)
        bank = [inject(logic, p) for p in range(256)]
        version_bits = design.VERSION ^ design.STOCK_VERSION
        assert all(b == (version_bits if p == 0xFF else 0) for p, b in enumerate(bank)
                   if not 0xE0 <= p <= 0xEF), label
        got = model.decode_bank(bank[0xE0:0xF0])
        frame = ht * vt
        expected_l5 = window / l5
        if FULL:
            assert abs(got["l5_per_window"] - expected_l5) <= 1.5, (label, got, expected_l5)
            assert got["c2_active"] == ha, (label, got)
            assert got["c2_runs"] == va, (label, got)
        else:
            # Variant B leaves these registers out; they read zero.
            assert all(bank[p] == 0 for p in (0xE1, 0xE2, 0xE3, 0xEA, 0xEB, 0xEC, 0xED)), (label, bank)
            assert got["l5_per_window"] is None and got["c2_active"] is None, (label, got)
        assert got["d3_period"] == frame, (label, got)
        last_complete = cycles // frame - 1
        # The latched signature covers the last frame that ended before the run stopped.
        fr = frames(video, 0, cycles)
        complete = max(k for k in fr if (k + 1) * frame + 2 < cycles)
        assert got["signature"] == model.misr(fr[complete]), (label, got, model.misr(fr[complete]))
        assert got["frame_sequence"] == (cycles - 2) // frame + 1, (label, got)
        assert got["window_sequence"] >= 2, (label, got)

        # Freeze: with the pointer in the bank, latches keep their values.
        sim.run(logic, l5_period=l5, ref_period=ref, cycles=4, video=video, pointer=0xE3,
                stock_names=model.STOCK, start=logic.position)
        before = [inject(logic, p) for p in range(0xE0, 0xF0)]
        sim.run(logic, l5_period=l5, ref_period=ref, cycles=int(1.5 * window / l5), video=video,
                pointer=0xE3, stock_names=model.STOCK, start=logic.position)
        frozen = [inject(logic, p) for p in range(0xE0, 0xF0)]
        assert frozen == before, (label, "freeze")
        # Release: values move on again.
        sim.run(logic, l5_period=l5, ref_period=ref, cycles=int(1.5 * window / l5), video=video,
                pointer=0x8D, stock_names=model.STOCK, start=logic.position)
        after = model.decode_bank([inject(logic, p) for p in range(0xE0, 0xF0)])
        assert after["window_sequence"] > got["window_sequence"], (label, after)
        assert after["frame_sequence"] != got["frame_sequence"], (label, after)
        report[label] = {"decoded": got, "expected_l5_per_window": round(expected_l5, 1),
                         "after_release": after}

    # No video: L5 still runs, so the window counter advances. The frame latches
    # keep their power-up zeros, which decode as "no value" (complemented lockup state).
    logic = sim.Logic(cells)
    ref = l5 * 1.37
    sim.run(logic, l5_period=l5, ref_period=ref, cycles=int(2.5 * 4095 * ref / l5),
            video=lambda n: (0, 0, 0), stock_names=model.STOCK)
    got = model.decode_bank([inject(logic, p) for p in range(0xE0, 0xF0)])
    assert got["frame_sequence"] == 0 and got["d3_period"] is None and got["c2_active"] is None, got
    if FULL:
        assert abs(got["l5_per_window"] - 4095 * 1.37) <= 1.5, got
    else:
        assert got["window_sequence"] >= 2, got
    report["l5_without_video"] = got
    return report
