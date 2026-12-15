"""How the next batch is split between a plan's live arms, and when an arm should pause or retire.

Pure arithmetic on counts and a seed: no database, no clock, no network. The same counts and seed
give the same numbers on any machine, so every logged allocation can be run again and compared.
"""

from __future__ import annotations

import math
import random

FLOOR = 0.20
ROUNDS = 10_000
RETIRE_AFTER = 100      # counted first emails before Hunter suggests retiring an arm
RETIRE_BELOW = 0.05     # ... and only when its chance of being best is under this
OPT_OUT_RATE, OPT_OUT_AFTER = 0.02, 50
BOUNCE_RATE, BOUNCE_AFTER = 0.05, 10


def chance_best(arms: list[tuple[str, int, int]], seed: int, rounds: int = ROUNDS) -> dict[str, float]:
    """Each arm's share of rounds in which its Beta(alpha, beta) draw was the highest. arms: (id, alpha, beta)."""
    ordered = sorted(arms)
    if not ordered:
        return {}
    if len(ordered) == 1:
        return {ordered[0][0]: 1.0}
    rng = random.Random(seed)
    wins = dict.fromkeys((arm for arm, _, _ in ordered), 0)
    for _ in range(rounds):
        draws = [(rng.betavariate(alpha, beta), arm) for arm, alpha, beta in ordered]
        best = max(draws, key=lambda d: d[0])  # a tie goes to the first, the lower id
        wins[best[1]] += 1
    return {arm: n / rounds for arm, n in wins.items()}


def shares(chances: dict[str, float], floor: float = FLOOR) -> dict[str, float]:
    """floor + (1 - k*floor) x chance of being best. They sum to 1 and none is under the floor."""
    k = len(chances)
    if k == 1:
        return {arm: 1.0 for arm in chances}
    return {arm: floor + (1 - k * floor) * chance for arm, chance in sorted(chances.items())}


def slots(share: dict[str, float], batch_size: int) -> dict[str, int]:
    """Batch size x share, rounded down; the slots left go to the largest remainders, ties to the lower id."""
    exact = {arm: batch_size * s for arm, s in sorted(share.items())}
    out = {arm: math.floor(x + 1e-9) for arm, x in exact.items()}
    left = batch_size - sum(out.values())
    for arm in sorted(exact, key=lambda a: (-(exact[a] - out[a]), a))[:left]:
        out[arm] += 1
    return out


def allocate(arms: list[tuple[str, int, int]], seed: int, batch_size: int, floor: float = FLOOR) -> dict:
    """Chance of being best, shares and slots for the live arms. arms: (id, alpha, beta), alpha and beta >= 1."""
    if not arms:
        raise ValueError("There is no live arm to give the batch to.")
    if any(alpha < 1 or beta < 1 for _, alpha, beta in arms):
        raise ValueError("Alpha and beta are each at least 1.")
    if len(arms) * floor > 1:
        raise ValueError("There are too many live arms for the floor to give each one its share.")
    if batch_size < math.ceil(1 / floor):
        raise ValueError(f"The batch is too small for the floor: at least {math.ceil(1 / floor)} first emails.")
    chance = chance_best(arms, seed)
    share = shares(chance, floor)
    return {"chance": {a: round(c, 4) for a, c in chance.items()}, "shares": {a: round(s, 4) for a, s in share.items()},
            "slots": slots(share, batch_size)}


def retire_suggested(counted: int, chance: float) -> bool:
    """Hunter suggests retiring an arm only after 100 counted first emails and a chance of being best under 5%."""
    return counted >= RETIRE_AFTER and chance < RETIRE_BELOW


def guardrail(sent: int, opted_out: int, bounced: int) -> str | None:
    """The rule an arm breaks, or None: opt-outs over 2% of 50 or more sent, bounces over 5% of 10 or more."""
    if sent >= OPT_OUT_AFTER and opted_out / sent > OPT_OUT_RATE:
        return f"opt-outs: {opted_out} of {sent} first emails, more than {OPT_OUT_RATE:.0%}"
    if sent >= BOUNCE_AFTER and bounced / sent > BOUNCE_RATE:
        return f"bounces: {bounced} of {sent} first emails, more than {BOUNCE_RATE:.0%}"
    return None
