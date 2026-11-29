"""Sanity, energy-conservation, and limiting-case tests for all 48V->1V architecture models."""

import math
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from models import (
    load_params,
    evaluate_arch_a,
    evaluate_arch_b,
    evaluate_arch_c,
    evaluate_arch_d,
)

ALL_ARCHS = [evaluate_arch_a, evaluate_arch_b, evaluate_arch_c, evaluate_arch_d]


@pytest.fixture(scope="module")
def params():
    return load_params()


@pytest.mark.parametrize("eval_fn", ALL_ARCHS)
@pytest.mark.parametrize("load_a", [80.0, 400.0, 800.0])
def test_energy_conservation(params, eval_fn, load_a):
    """Verify exact power balance: P_in == P_out + sum(loss components) and 0 < eta < 1."""
    r = eval_fn(params, iout_a=load_a)
    loss_sum = (
        r.losses.conduction_w
        + r.losses.switching_w
        + r.losses.gate_drive_w
        + r.losses.inductor_copper_w
        + r.losses.inductor_core_w
        + r.losses.capacitor_esr_w
        + r.losses.dead_time_w
    )
    assert math.isclose(r.losses.total_w, loss_sum, rel_tol=1e-12, abs_tol=1e-12)
    assert math.isclose(r.pin_w, r.pout_w + r.losses.total_w, rel_tol=1e-12, abs_tol=1e-12)
    assert math.isclose(r.efficiency, r.pout_w / r.pin_w, rel_tol=1e-12, abs_tol=1e-12)
    assert 0.50 < r.efficiency < 0.99


@pytest.mark.parametrize("eval_fn", ALL_ARCHS)
def test_non_negative_losses_and_thermal_bounds(params, eval_fn):
    """Every loss component must be >= 0 and Tj must exceed Tamb while staying below 125 C."""
    r = eval_fn(params, iout_a=800.0)
    for k, v in r.losses.to_dict().items():
        assert v >= 0.0, f"{r.arch_id} negative loss {k}={v}"
    assert r.tj_max_c > params["system"]["t_ambient_c"]
    assert r.tj_max_c < params["system"]["t_j_max_c"]
    assert r.board_area_mm2 > 0
    assert r.power_density_w_per_cm2 > 0


@pytest.mark.parametrize("eval_fn", ALL_ARCHS)
def test_zero_load_limiting_case(params, eval_fn):
    """At Iout -> 0, Pout == 0, efficiency == 0, and finite quiescent (switching/gate/core) loss remains."""
    r = eval_fn(params, iout_a=0.0)
    assert r.pout_w == 0.0
    assert r.efficiency == 0.0
    assert r.losses.total_w > 0.0
    assert r.losses.gate_drive_w > 0.0


def test_direct_buck_worst_efficiency(params):
    """Direct 48V->1V hard-switched buck should have lower efficiency than hybrid SC at 800A."""
    rb = evaluate_arch_b(params, iout_a=800.0)
    rc = evaluate_arch_c(params, iout_a=800.0)
    assert rb.efficiency < rc.efficiency - 0.04


def test_tlvr_lc_monotonicity_and_limiting_case(params):
    """As Lc increases: transient inductance Leq_tr increases monotonically and Isec_rms decreases."""
    r_small = evaluate_arch_d(params, iout_a=800.0, lc_h=40e-9)
    r_mid = evaluate_arch_d(params, iout_a=800.0, lc_h=120e-9)
    r_huge = evaluate_arch_d(params, iout_a=800.0, lc_h=10e-3)  # Lc -> inf approaches discrete L

    assert r_small.l_eq_transient_nh < r_mid.l_eq_transient_nh < r_huge.l_eq_transient_nh
    assert r_small.extra["i_sec_rms_a"] > r_mid.extra["i_sec_rms_a"] > r_huge.extra["i_sec_rms_a"]
    # As Lc -> infinity, Leq_tr approaches magnetizing inductance Lm = k * Lpri = 115.2 nH
    assert abs(r_huge.l_eq_transient_nh - 115.2) < 1.0
    assert r_huge.extra["i_sec_rms_a"] < 1e-3
