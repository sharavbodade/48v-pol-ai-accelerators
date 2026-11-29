"""Shared dataclasses, YAML loader, energy-balance helpers, and AI load-swing metric."""

from dataclasses import dataclass, asdict
from pathlib import Path
import math
import yaml


def load_params(path=None):
    if path is None:
        path = Path(__file__).resolve().parent.parent / "params.yaml"
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class LossBreakdown:
    conduction_w: float = 0.0
    switching_w: float = 0.0
    gate_drive_w: float = 0.0
    inductor_copper_w: float = 0.0
    inductor_core_w: float = 0.0
    capacitor_esr_w: float = 0.0
    dead_time_w: float = 0.0

    @property
    def total_w(self) -> float:
        return (
            self.conduction_w
            + self.switching_w
            + self.gate_drive_w
            + self.inductor_copper_w
            + self.inductor_core_w
            + self.capacitor_esr_w
            + self.dead_time_w
        )

    def to_dict(self):
        d = asdict(self)
        d["total_w"] = self.total_w
        return d


@dataclass
class ArchResult:
    arch_id: str
    arch_name: str
    vin_v: float
    vout_v: float
    iout_a: float
    pout_w: float
    pin_w: float
    efficiency: float
    losses: LossBreakdown
    board_area_mm2: float
    power_density_w_per_cm2: float
    tj_max_c: float
    tj_detail: dict
    l_eq_transient_nh: float
    n_cap_out: int
    droop_analytical_mv: float
    extra: dict

    def to_flat_dict(self):
        d = {
            "arch_id": self.arch_id,
            "arch_name": self.arch_name,
            "vin_v": self.vin_v,
            "vout_v": self.vout_v,
            "iout_a": self.iout_a,
            "pout_w": self.pout_w,
            "pin_w": self.pin_w,
            "efficiency_pct": self.efficiency * 100.0,
            "p_loss_total_w": self.losses.total_w,
            "p_cond_w": self.losses.conduction_w,
            "p_sw_w": self.losses.switching_w,
            "p_gate_w": self.losses.gate_drive_w,
            "p_ind_cu_w": self.losses.inductor_copper_w,
            "p_ind_core_w": self.losses.inductor_core_w,
            "p_cap_esr_w": self.losses.capacitor_esr_w,
            "p_deadtime_w": self.losses.dead_time_w,
            "board_area_mm2": self.board_area_mm2,
            "power_density_w_per_cm2": self.power_density_w_per_cm2,
            "tj_max_c": self.tj_max_c,
            "l_eq_transient_nh": self.l_eq_transient_nh,
            "n_cap_out": self.n_cap_out,
            "droop_analytical_mv": self.droop_analytical_mv,
        }
        return d


def analytical_droop_v(delta_i_a, l_eq_per_phase_h, n_phases, v_drive_v, vout_v, c_out_total_f, esr_total_ohm, fsw_hz):
    """
    Estimate worst-case load step-up voltage droop (V) for an N-phase interleaved buck/TLVR.
    Combines capacitive charge deficit during interleaved PWM latency + inductor slew
    and output capacitor bank ESR drop.
    """
    l_total_eff = l_eq_per_phase_h / n_phases
    v_avail = max(v_drive_v - vout_v, 0.5)
    # Time for total inductor current to slew by delta_i_a
    t_slew = l_total_eff * delta_i_a / v_avail
    # Interleaved phase-firing latency (~1/(N*fsw)) + comparator/gate-driver delay (~40 ns)
    t_delay = (1.0 / (n_phases * fsw_hz)) + 40.0e-9
    # Charge drawn from Cout before inductor current catches up
    q_deficit = delta_i_a * (t_delay + 0.5 * t_slew)
    dv_cap = q_deficit / max(c_out_total_f, 1e-9)
    dv_esr = delta_i_a * esr_total_ohm
    return math.sqrt(dv_cap**2 + dv_esr**2) + 0.35 * min(dv_cap, dv_esr)


def compute_ai_swing_efficiency(eval_fn, params, **overrides):
    """
    Compute cycle-averaged efficiency under an AI compute/communication load swing
    (per Josh et al., 2026: energy_out / energy_in over the swing cycle) vs.
    efficiency at the equivalent constant average load.
    """
    sys_p = params["system"]
    i_rated = sys_p["iout_rated_a"]
    i_hi = i_rated * sys_p["ai_swing_high_frac"]
    i_lo = i_rated * sys_p["ai_swing_low_frac"]
    duty = sys_p["ai_swing_duty"]
    i_avg = duty * i_hi + (1.0 - duty) * i_lo

    r_hi = eval_fn(params, iout_a=i_hi, **overrides)
    r_lo = eval_fn(params, iout_a=i_lo, **overrides)
    r_avg = eval_fn(params, iout_a=i_avg, **overrides)

    p_out_cycle = duty * r_hi.pout_w + (1.0 - duty) * r_lo.pout_w
    p_in_cycle = duty * r_hi.pin_w + (1.0 - duty) * r_lo.pin_w
    eta_swing = p_out_cycle / p_in_cycle
    return {
        "eta_const_avg_pct": r_avg.efficiency * 100.0,
        "eta_ai_swing_pct": eta_swing * 100.0,
        "delta_eta_pct": (eta_swing - r_avg.efficiency) * 100.0,
    }
