"""Step and decode the diagnostic's XNOR Fibonacci LFSR counters.

Bit i of a state is s[i]. Each clock s[i] <= s[i-1] and s[0] <= XNOR of the
tap bits. Every counter starts at zero, so a state decodes to the number of
counted clocks since its last clear, modulo the 2**width - 1 period.
"""
import sys as _sys
from pathlib import Path as _Path

# The decoder lives beside the USB capture tool in ../route.
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "route"))
from timing_probe_bank import TAPS, Decoder  # noqa: F401  (Decoder re-exported)


def step(state, width):
    fb = 1
    for t in TAPS[width]:
        fb ^= (state >> (t - 1)) & 1
    return ((state << 1) | fb) & ((1 << width) - 1)


def advance(state, width, count):
    for _ in range(count):
        state = step(state, width)
    return state


def _matrix_power_is_identity(width, exponent):
    """Check A**exponent == I for the linear (complemented) recurrence."""
    def mul(a, b):  # column lists: (a*b) col j = a applied to b col j
        out = []
        for col in b:
            v = 0
            for bit in range(width):
                if (col >> bit) & 1:
                    v ^= a[bit]
            out.append(v)
        return out
    mask = (1 << width) - 1
    base = []
    for bit in range(width):
        t = 1 << bit
        fb = 0
        for tap in TAPS[width]:
            fb ^= (t >> (tap - 1)) & 1
        base.append(((t << 1) | fb) & mask)
    result = [1 << bit for bit in range(width)]
    while exponent:
        if exponent & 1:
            result = mul(base, result)
        base = mul(base, base)
        exponent >>= 1
    return result == [1 << bit for bit in range(width)]


def _prime_factors(n):
    out, p = set(), 2
    while p * p <= n:
        while n % p == 0:
            out.add(p)
            n //= p
        p += 1
    if n > 1:
        out.add(n)
    return out


def check_periods():
    """Every tap set has the maximal period 2**width - 1."""
    for width in TAPS:
        period = (1 << width) - 1
        if not _matrix_power_is_identity(width, period) or any(
                _matrix_power_is_identity(width, period // p) for p in _prime_factors(period)):
            raise ValueError(f"{width}-bit taps are not maximal")
    return True
