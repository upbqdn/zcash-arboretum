#!/usr/bin/env python3
"""Recompute the guides' examples at the values that NU7 sets.

Standard library only. Sources: the protocol specification ("Constants",
"Difficulty adjustment", "Calculating Block Subsidy ...", "Chain Value Pool
Balances") and ZIPs 207, 214, 218, 235, 237 and 259, at zips 20c811e6. NU7
activated at height 3543405 on Mainnet and 4465026 on Testnet.
"""

from decimal import Decimal, localcontext
from fractions import Fraction as F
from math import comb
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text().replace("{,}", "")


consensus = source("consensus-guide.tex")
wallet = source("wallet-guide.tex")
compact = re.sub(r"\s+", "", consensus)


def ceildiv(n, d):
    return -(-n // d)


def risk(q, n):
    return 2 * sum(comb(m + n - 1, m) * q**n * (1 - q)**m
                   for m in range(n))


# Time and risk: counts buy the same modelled security, not equal money.
assert 30 * 60 // 25 == 72
assert 3 * 25 == 75 and 10 * 25 == 250
assert 120 * 25 == 3000 and 3000 // 60 == 50
assert 600 * 25 == 15000 and 15000 // 60 == 250
assert 100 * 25 == 2500 and 18 * 25 == 6 * 75 == 450
assert abs(F(539 * 25, 3600) - F("3.74")) < F("0.005")
assert abs(F(600 * 25, 3600) - F("4.17")) < F("0.005")
assert abs(F(100 * 25, 60) - F("41.7")) < F("0.05")
r72 = risk(F(1, 10), 72)
assert abs(r72 - F("9.35e-34")) < F("0.005e-34")
assert r"$9.35\times10^{-34}$" in consensus
assert risk(F(1, 10), 3) * 100 == F("1.712")
for equation in (r"600\cdot25=15000", r"100\cdot25=2500",
                 r"120\cdot25=3000", r"18\cdot25=6\cdot75=450"):
    assert equation in compact, equation
print("NU7 timing and confirmation probabilities: exact checks pass")


# Target damping uses truncation towards zero; the floor precedes scaling.
timespan = 102 * 25
low, high = timespan * 84 // 100, timespan * 132 // 100
assert (timespan, low, high) == (2550, 2142, 3366)
assert r"T=N\cdot25=2550" in compact
assert "$2142$ and $3366$" in consensus
assert int(F(-1, 4)) == 0  # Not Python's negative integer floor division.
assert int(F(-5, 4)) == -1
assert 3000 // timespan * timespan == 2550
assert 3000 * timespan // timespan == 3000
assert r"\left\lfloor\frac{\overline{t}(h)}{T}\right\rfloorc(h)" in compact
assert 17 * 150 == timespan and 17 * 75 * 2 == timespan
print("NU7 difficulty window, clamps, and rounding order: checks pass")


def transition(window, spacing, old_spacing, blocks):
    """Expected spacings after a change at constant hashrate, unrounded.

    Every block takes its expected time, inversely proportional to its target;
    targets are in units of the steady-state target before the change.
    """
    nominal = window * spacing
    targets = [1.0] * (window + 11)
    times = [float(old_spacing * i) for i in range(window + 11)]
    start, spacings, clamped = len(targets), [], 0
    for h in range(start, start + blocks):
        # the median of the eleven preceding timestamps is the sixth back
        actual = times[h - 6] - times[h - window - 6]
        damped = nominal + (actual - nominal) / 4
        clamped += damped > 1.32 * nominal
        bounded = min(max(damped, 0.84 * nominal), 1.32 * nominal)
        targets.append(sum(targets[h - window:h]) / window * bounded / nominal)
        spacings.append(old_spacing / targets[-1])
        times.append(times[-1] + spacings[-1])
    return spacings, clamped, [(x - times[start - 1]) / 3600 for x in times[start:]]


spacings, clamped, hours = transition(102, 25, 75, 4000)
assert abs(spacings[0] - 75 / 1.32) < 1e-9 and round(spacings[0], 1) == 56.8
assert clamped == 78
below_30 = next(i for i, x in enumerate(spacings) if x <= 30)
within_5 = next(i for i, x in enumerate(spacings) if x <= 26.25)
assert (below_30, within_5) == (224, 449) and 4 < hours[within_5] < 4.25
assert max(spacings[within_5:]) <= 26.25 and min(spacings) > 23.75
assert abs(spacings[-1] - 25) < 1e-6
for text in (r"75/1.32\approx56.8", "first $78$ blocks", "about $225$ blocks",
             "after about $450$"):
    assert text in consensus, text
print("Absorption of a change of spacing: deterministic run passes")


def within_budget(orchard, ironwood, sapling, sprout=0):
    return (0 <= orchard <= 330 and 0 <= ironwood <= 330
            and 0 <= sapling <= 300 and 0 <= sprout <= 0
            and orchard + ironwood + sapling + 2 * sprout <= 330)


assert within_budget(100, 200, 30)
assert not within_budget(100, 201, 30)
assert within_budget(0, 330, 0)
assert not within_budget(330, 330, 0)
assert not within_budget(0, 0, 301)
assert not within_budget(0, 0, 0, 1)
assert 330 // 2 == 165 and F(165, 25) == F("6.6")
assert r"O+I+S+2J\leq330" in compact and r"J\leq0" in compact
blocks_per_day = 86400 // 25
actions_per_day = 330 * blocks_per_day
field_bytes = 3 * 32 + 52
assert (blocks_per_day, actions_per_day, field_bytes) == (3456, 1140480, 148)
assert actions_per_day * field_bytes == 168791040
for value in (3456, actions_per_day, field_bytes, 168791040):
    assert str(value) in wallet, value
print("NU7 shared Action budget and compact scanning payloads: checks pass")


def halving(height, activation, blossom):
    return int(F(blossom - 10000, 840000)
               + F(activation - blossom, 1680000)
               + F(height - activation, 5040000))


def scheduled(height, activation, blossom):
    return 1250000000 // (6 * 2**halving(height, activation, blossom))


assert 1680000 * 3 == 5040000
for blossom, old_third in ((653600, 4406400), (584000, 4476000)):
    for activation in (3000000, 3543000, 4400000):
        third = activation + 3 * (old_third - activation)
        assert halving(third - 1, activation, blossom) == 2
        assert halving(third, activation, blossom) == 3
        assert halving(third + 5040000, activation, blossom) == 4
        assert scheduled(third - 1, activation, blossom) == 52083333
        assert scheduled(third, activation, blossom) == 26041666
assert 3 * 4406400 == 13219200
assert "s_h=52083333" in compact and "$26041666$" in consensus
assert "$0.52083333$" in consensus
assert 3 * 52083333 == 156250000 - 1  # Integer rounding is not exact issuance.
print("NU7 activation-aware halving schedule and subsidies: checks pass")


def convert(height, activation, ratio):
    """Height after a change of spacing that preserves nominal elapsed time."""
    return activation + ratio * (height - activation)


# Halvings move with each change of spacing that takes effect before them.
mainnet_a, blossom_a = 3543405, 653600
original = [10000 + 840000 * k for k in range(5)]
after_blossom = [convert(h, blossom_a, 2) for h in original]
assert after_blossom[1:4] == [1046400, 2726400, 4406400]
third_halving = convert(after_blossom[3], mainnet_a, 3)
assert original[3] == 2530000 and third_halving == 6132390
assert third_halving == 13219200 - 2 * mainnet_a
assert halving(third_halving - 1, mainnet_a, blossom_a) == 2
assert halving(third_halving, mainnet_a, blossom_a) == 3
assert halving(mainnet_a, mainnet_a, blossom_a) == 2
assert halving(convert(after_blossom[4], mainnet_a, 3), mainnet_a,
               blossom_a) == 4
assert convert(F(35000), 0, 3) == 105000 and 1680000 // 48 == 35000
for value in (643600, 653600, 3543405, 2530000, 4406400, 13219200, 6132390,
              35000, 105000):
    assert str(value) in consensus, value
print("Conversion of halving heights across two changes of spacing: pass")

# ZIP 214 Revision 3 and ZIP 259: Testnet activation, rescaled third halving,
# funding-stream values and the miner's remainder.
testnet_a = 4465026
assert testnet_a % 3 == 0 and 2796000 < testnet_a < 4476000
assert testnet_a + 3 * (4476000 - testnet_a) == 4497948
assert halving(4497947, testnet_a, 584000) == 2
assert halving(4497948, testnet_a, 584000) == 3
streams = (52083333 * 8 // 100, 52083333 * 12 // 100)
assert streams == (4166666, 6249999) and 52083333 - sum(streams) == 41666668
for value in (4166666, 6249999, 41666668):
    assert str(value) in consensus, value
print("NU7 Testnet activation, funding-stream end and miner subsidy: pass")


def subsidy_any(h, activation, blossom):
    """Scheduled subsidy at any height (specification 7.8, ZIP 218)."""
    if h < 20000:
        return 62500 * (h + (h >= 10000))
    if h < blossom:
        return 1250000000 >> ((h - 10000) // 840000)
    if h < activation:
        k = int(F(blossom - 10000, 840000) + F(h - blossom, 1680000))
        return 1250000000 // (2 * 2**k)
    return scheduled(h, activation, blossom)


def cumulative(h, activation, blossom):
    """Scheduled issuance at heights 0..h, summed over constant runs."""
    edges = {20000, blossom, activation, h + 1}
    edges |= {first_height(k, activation, blossom) for k in range(1, 8)}
    total = sum(subsidy_any(i, activation, blossom) for i in range(20000))
    cuts = sorted(e for e in edges if 20000 <= e <= h + 1)
    for start, end in zip(cuts, cuts[1:]):
        total += subsidy_any(start, activation, blossom) * (end - start)
    return total


def first_height(k, activation, blossom):
    lo, hi = 0, 10**9
    while lo < hi:
        mid = (lo + hi) // 2
        if mid >= activation:
            done = halving(mid, activation, blossom) >= k
        else:
            done = mid >= blossom and int(F(blossom - 10000, 840000)
                                          + F(mid - blossom, 1680000)) >= k
        lo, hi = (lo, mid) if done else (mid + 1, hi)
    return lo


def reissuance(activation, blossom):
    """ZIP 237: first h in [max(A, H3 + 1), H4) with ceil(f R) < s_h."""
    third = first_height(3, activation, blossom)
    start = max(activation, third + 1)
    rate = scheduled(start, activation, blossom)
    remainder = 21_000_000 * 10**8 - cumulative(start - 1, activation, blossom)
    largest = (rate - 1) * denominator // numerator
    height = start + ceildiv(max(0, remainder - largest), rate)
    for h, below in ((height, True), (height - 1, False)):
        left = 21_000_000 * 10**8 - cumulative(h - 1, activation, blossom)
        assert (ceildiv(numerator * left, denominator) < rate) == below
    assert height < first_height(4, activation, blossom)
    return height, third, remainder, largest


denominator, numerator = 10**10, 6931680000 // 5040000
d, third, remainder, largest = reissuance(testnet_a, 584000)
assert largest == 189393927272727
assert remainder == 262499975638334 - (testnet_a - 2796000)
assert d == third + 2807274 == 16235274 - 2 * testnet_a == 7305222
for activation in (2726403, mainnet_a, 4406397):
    d, *_ = reissuance(activation, 653600)
    assert d == 16026474 - 2 * activation, activation
d, third, remainder, largest = reissuance(mainnet_a, blossom_a)
assert (d, third) == (8939664, third_halving)
assert remainder == 262499975638334 - (mainnet_a - 2726400) == 262499974821329
assert abs(F(2807274 * 25, 86400) / F("365.25") - F("2.2")) < F("0.05")
# Unrounded crossing of the reference payout: x = 2 L - 1 / f.
crossing = 2 * 5040000 - F(denominator, numerator)
assert abs(crossing - F("2807272.7")) < F("0.05")
assert abs(2 - 1 / Decimal(2).ln() - Decimal("0.557")) < Decimal("0.0005")
assert r"2807272.7" in consensus and r"0.557\,L" in consensus
assert ceildiv(1375 * 36858445520, 10**10) == 5069
assert ceildiv(1375 * 55768414957, 10**10) == 7669
assert (6 * 2 // 10, 6 * 1 // 10) == (1, 0)  # ZIP 235 rounds the block total once
for value in (189393927272727, 262499975638334, 262499974821329, 2807274,
              16026474, 8939664, 36858445520, 5069):
    assert str(value) in consensus, value
print("NU7 reissuance height, seed payouts and fee-removal rounding: pass")


# Delayed reserve payout: current-block removals cannot fund this payout.
denominator = 10**10
numerator = 6931680000 // 5040000
assert numerator == 1375


def reserve_step(balance, removed, active=True):
    additional = ceildiv(numerator * balance, denominator) if active else 0
    return additional, balance - additional + removed


assert reserve_step(100000000, 0) == (14, 99999986)
assert reserve_step(100000000, 100000000) == (14, 199999986)
assert reserve_step(0, 100000000) == (0, 100000000)
assert reserve_step(100000000, 100000000, False) == (0, 200000000)
for balance in (0, 1, 2, 7272727, 7272728, 100000000, 21_000_000 * 10**8):
    for removed in (0, 1, 100000000):
        additional, after = reserve_step(balance, removed)
        assert 0 <= additional <= balance
        assert (additional > 0) == (balance > 0)
        issued_delta = 52083333 + additional - removed
        assert issued_delta + after - balance == 52083333
for number in (1375, 99999986, 199999986):
    assert str(number) in consensus, number
with localcontext() as context:
    context.prec = 50
    remaining = (1 - Decimal(numerator) / denominator)**5040000
    assert abs(remaining - Decimal("0.50007")) < Decimal("0.000005")
assert r"\approx0.50007" in consensus
print("NU7 reserve delay, integer payouts, conservation, and half-life: pass")


def varint(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return result.hex()


assert varint(0xD884B698) == "98ed92c40d"
assert varint(0x77190AD9) == "d995e4b807"
wallet_hex = re.sub(r"\s+", "", wallet)
assert "98ed92c40d" in wallet_hex and "d995e4b807" in wallet_hex
print("NU7 PCZT v6 group and branch identifier varints: pass")

# The three workshop decks share the probability-to-time illustrations.
for name in ("zcash-private-transactions", "zcash-workshop-screen",
             "zcash-workshop-whiteboard"):
    deck = re.sub(r"\s+", "", source(f"talks/{name}.tex"))
    for value in (r"9.35\times10^{-34}", "3.74", "4.17", "41.7"):
        assert value in deck, (name, value)
print("NU7 talk risk and elapsed-time values match the checked calculations")

for name in ("zcash-private-transactions", "zcash-workshop-screen"):
    deck = re.sub(r"\s+", "", source(f"talks/{name}.tex"))
    for percent in (5, 10, 20, 30, 40):
        values = []
        for n in (1, 2, 4, 6, 8, 10):
            probability = risk(F(percent, 100), n)
            values.append(int(4 * (1 - probability) / probability))
        row = f"${percent}\\%$&" + "&".join(f"${v}$" for v in values)
        assert row in deck, (name, percent)
print("Both full talk reward-normalised tables: 60 exact floors pass")
