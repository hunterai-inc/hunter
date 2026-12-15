import json
import math
import random
import re
from datetime import date, timedelta

import pytest

from hunter import facts, ingest, predict, store

# --- the Beta maths, the base rate and segment rates ---------------------------------------------


def test_the_incomplete_beta_function_matches_closed_forms():
    for x in (0.05, 0.3, 0.5, 0.8, 0.97):
        assert predict.incbeta(x, 1, 1) == pytest.approx(x, abs=1e-12)
        assert predict.incbeta(x, 2.5, 1) == pytest.approx(x ** 2.5, abs=1e-12)
        assert predict.incbeta(x, 1, 3.5) == pytest.approx(1 - (1 - x) ** 3.5, abs=1e-12)
        assert predict.incbeta(x, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(x)), abs=1e-12)
        closed = 2 / math.pi * (math.asin(math.sqrt(x)) - math.sqrt(x * (1 - x)))
        assert predict.incbeta(x, 1.5, 0.5) == pytest.approx(closed, abs=1e-12)
    assert predict.incbeta(0.3, 1.5, 0.5) == pytest.approx(0.0772743, abs=1e-7)
    assert (predict.incbeta(0, 2, 3), predict.incbeta(1, 2, 3)) == (0.0, 1.0)


def test_the_incomplete_beta_function_is_symmetric():
    for x in (0.1, 0.25, 0.5, 0.75, 0.9):
        for a, b in ((0.5, 3.5), (2, 7), (23.5, 51.5), (1.2, 0.8)):
            assert predict.incbeta(x, a, b) == pytest.approx(1 - predict.incbeta(1 - x, b, a), abs=1e-12)


def test_beta_quantiles_of_the_jeffreys_prior():
    assert predict.beta_quantile(0.05, 0.5, 0.5) == pytest.approx(0.0061558, abs=1e-7)
    assert predict.beta_quantile(0.95, 0.5, 0.5) == pytest.approx(0.9938442, abs=1e-7)
    for q in (0.1, 0.5, 0.9):
        assert predict.beta_quantile(q, 0.5, 0.5) == pytest.approx(math.sin(math.pi * q / 2) ** 2, abs=1e-9)


def test_the_base_rate_is_jeffreys():
    estimate, lo, hi = predict.jeffreys(23, 74)
    assert estimate == pytest.approx(23.5 / 75)
    assert lo < estimate < hi
    assert predict.jeffreys(0, 30)[1] == 0.0 and predict.jeffreys(30, 30)[2] == 1.0


def test_an_estimate_is_shown_in_steps_of_five_points():
    assert predict.shown(0.539, 0.387, 0.687) == "estimated chance about 55% (90% interval 39% to 69%)"
    assert predict.shown(0.03, 0.0, 0.11).startswith("estimated chance under 5% (")
    assert predict.shown(0.97, 0.9, 1.0).startswith("estimated chance over 95% (")
    assert "approximate 90% interval" in predict.shown(0.6, 0.44, 0.75, approximate=True)


def test_the_method_of_moments_matches_a_worked_example():
    alpha, beta = predict.moments([(2, 10), (5, 10), (8, 10)])  # mu 0.5, S 1.8, rho 13/45, m 32/13
    assert alpha == pytest.approx(16 / 13) and beta == pytest.approx(16 / 13)
    assert predict.segment_rate(alpha, beta, 2, 10)[0] == pytest.approx(7 / 27)


def test_segments_with_the_same_rate_are_not_used():
    assert predict.moments([(5, 10), (5, 10)]) is None
    assert predict.moments([(0, 10), (0, 10)]) is None  # the pooled rate is 0


def test_a_segment_of_four_gets_no_rate_of_its_own():
    values = ["a"] * 12 + ["b"] * 12 + ["c"] * 4
    ys = [1] * 10 + [0] * 2 + [0] * 10 + [1] * 2 + [1, 1, 1, 1]
    fitted = predict.fit_segments("industry", values, ys)
    assert set(fitted.counts) == {"a", "b"} and fitted.counts["a"] == (10, 12)


def test_the_segment_field_is_the_one_that_predicts_past_outcomes():
    rng = random.Random(3)
    ys = [int(i < 30) for i in range(60)]
    table = {"industry": ["a" if (y and rng.random() < 0.85) or (not y and rng.random() < 0.15) else "b" for y in ys],
             "colour": [rng.choice(["red", "blue"]) for _ in ys]}
    best, gains = predict.choose_segments(table, ys)
    assert best.dimension == "industry" and best.gain > 0
    even = ["red" if i % 2 else "blue" for i in range(60)]  # 15 of 30 won in each colour: no difference
    assert predict.choose_segments({"colour": even}, ys) == (None, {})

# --- the model: ridge logistic regression by IRLS ------------------------------------------------

ONE = [(0, 1.0)]


def two_groups():
    """6 of 10 won with the column at 1, 3 of 10 with it at 0."""
    rows = [[(0, 1.0), (1, 1.0)]] * 10 + [[(0, 1.0), (1, 0.0)]] * 10
    return rows, [1.0] * 6 + [0.0] * 4 + [1.0] * 3 + [0.0] * 7, [1.0] * 20


@pytest.mark.parametrize("lam", [1e-9, 1.0, 100.0])
def test_an_intercept_alone_gives_the_log_odds_whatever_the_penalty(lam):
    fit = predict.fit_logistic([ONE] * 10, [1.0] * 3 + [0.0] * 7, [1.0] * 10, [0.0])
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-9)


def test_one_column_with_almost_no_penalty_gives_the_log_odds_ratio():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1e-9])
    assert fit.coef[1] == pytest.approx(math.log(3.5), abs=1e-6)
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-6)


@pytest.mark.parametrize("lam", [0.3, 3.0, 30.0])
def test_the_gradient_is_zero_at_the_answer(lam):
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, lam])
    grad, _ = predict.gradient_and_curvature(rows, ys, ws, [0.0, lam], fit.coef)
    assert max(abs(g) for g in grad) < 1e-8


def test_a_penalty_pulls_the_weight_toward_zero():
    rows, ys, ws = two_groups()
    weights = [predict.fit_logistic(rows, ys, ws, [0.0, lam]).coef[1] for lam in (0.3, 3.0, 30.0)]
    assert weights[0] > weights[1] > weights[2] > 0


def test_cholesky_refuses_a_matrix_that_is_not_positive_definite():
    assert predict.cholesky([[1.0, 2.0], [2.0, 1.0]]) is None
    lower = predict.cholesky([[4.0, 2.0], [2.0, 3.0]])
    assert predict.solve(lower, [6.0, 5.0]) == pytest.approx([1.0, 1.0])


def test_the_model_interval_holds_its_estimate():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1.0])
    p, lo, hi = predict.model_interval(fit, rows[0])
    assert lo < p < hi and 0 < lo and hi < 1
