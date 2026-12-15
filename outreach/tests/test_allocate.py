import math
import random

import pytest

from hunter_outreach import allocate

TWO = [("arm-b", 1, 1), ("arm-a", 3, 9)]
THREE = [("arm-a", 3, 9), ("arm-b", 1, 11), ("arm-c", 2, 6)]


def test_fixed_counts_and_a_seed_give_the_stored_shares_and_slots():
    assert allocate.allocate(TWO, 42, 20) == {
        "chance": {"arm-a": 0.254, "arm-b": 0.746}, "shares": {"arm-a": 0.3524, "arm-b": 0.6476},
        "slots": {"arm-a": 7, "arm-b": 13}}
    assert allocate.allocate(THREE, 7, 30) == {
        "chance": {"arm-a": 0.4937, "arm-b": 0.0449, "arm-c": 0.4614},
        "shares": {"arm-a": 0.3975, "arm-b": 0.218, "arm-c": 0.3846}, "slots": {"arm-a": 12, "arm-b": 7, "arm-c": 11}}


def test_the_same_inputs_give_the_same_output_and_another_seed_can_differ():
    assert allocate.allocate(THREE, 7, 30) == allocate.allocate(list(reversed(THREE)), 7, 30)
    assert allocate.allocate(THREE, 8, 30)["chance"] != allocate.allocate(THREE, 7, 30)["chance"]


def test_one_live_arm_takes_the_whole_batch():
    assert allocate.allocate([("arm-a", 1, 40)], 1, 12) == {"chance": {"arm-a": 1.0}, "shares": {"arm-a": 1.0},
                                                            "slots": {"arm-a": 12}}


@pytest.mark.parametrize("k", [1, 2, 3])
def test_the_floor_holds_for_any_counts_and_every_batch_size(k):
    rng = random.Random(k)
    for trial in range(60):
        arms = [(f"arm-{i}", 1 + rng.randrange(30), 1 + rng.randrange(300)) for i in range(k)]
        share = allocate.shares(allocate.chance_best(arms, trial, rounds=500))
        assert min(share.values()) >= allocate.FLOOR - 1e-12 and math.isclose(sum(share.values()), 1.0)
        for size in range(5, 51):
            got = allocate.slots(share, size)
            assert sum(got.values()) == size and min(got.values()) >= 1


def _exact(a1, b1, a2, b2):
    """P(X2 > X1) for X1 ~ Beta(a1, b1), X2 ~ Beta(a2, b2), whole-number a2 (Evan Miller's closed form)."""
    lbeta = lambda a, b: math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    return sum(math.exp(lbeta(a1 + i, b1 + b2) - math.log(b2 + i) - lbeta(1 + i, b2) - lbeta(a1, b1))
               for i in range(a2))


@pytest.mark.parametrize("a1, b1, a2, b2", [(3, 9, 1, 1), (2, 40, 5, 38), (1, 11, 1, 11)])
def test_the_chance_of_being_best_is_close_to_the_closed_form_for_two_arms(a1, b1, a2, b2):
    got = allocate.chance_best([("arm-1", a1, b1), ("arm-2", a2, b2)], seed=3)
    assert abs(got["arm-2"] - _exact(a1, b1, a2, b2)) < 0.02


@pytest.mark.parametrize("counted, chance, suggested", [(100, 0.049, True), (99, 0.049, False), (100, 0.05, False)])
def test_retiring_is_suggested_only_at_100_counted_and_under_5_percent(counted, chance, suggested):
    assert allocate.retire_suggested(counted, chance) is suggested


@pytest.mark.parametrize("sent, opted, bounced, paused", [
    (50, 1, 0, False), (50, 2, 0, True), (49, 2, 0, False),
    (20, 0, 1, False), (10, 0, 1, True), (9, 0, 1, False),
])
def test_the_guardrails_fire_only_over_their_rate_and_count(sent, opted, bounced, paused):
    assert (allocate.guardrail(sent, opted, bounced) is not None) is paused


def test_bad_inputs_are_refused():
    with pytest.raises(ValueError, match="no live arm"):
        allocate.allocate([], 1, 10)
    with pytest.raises(ValueError, match="at least 1"):
        allocate.allocate([("arm-a", 0, 1)], 1, 10)
    with pytest.raises(ValueError, match="too small"):
        allocate.allocate(THREE, 1, 2)



@pytest.mark.parametrize("k", [1, 2, 3])
def test_every_batch_from_5_to_50_gives_every_live_arm_a_slot(k):
    arms = [("a", 1, 1), ("b", 1, 50), ("c", 30, 2)][:k]
    for size in range(5, 51):
        got = allocate.allocate(arms, 1, size)["slots"]
        assert sum(got.values()) == size and min(got.values()) >= 1


@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_a_batch_under_5_is_refused(size):
    with pytest.raises(ValueError, match="too small for the floor: at least 5 first emails"):
        allocate.allocate([("a", 1, 1), ("b", 1, 50)], 1, size)


def test_too_many_live_arms_for_the_floor_is_refused_on_its_own():
    arms = [(f"arm-{i}", 1, 1) for i in range(6)]
    with pytest.raises(ValueError, match="too many live arms for the floor"):
        allocate.allocate(arms, 1, 50)
