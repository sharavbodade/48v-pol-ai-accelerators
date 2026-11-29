"""Analytical loss, area, thermal, and transient-sizing models for 48V->1V AI accelerator PoL architectures."""

from .common import load_params, LossBreakdown, ArchResult, compute_ai_swing_efficiency
from .arch_a_two_stage import evaluate_arch_a
from .arch_b_direct_buck import evaluate_arch_b
from .arch_c_hybrid_sc_buck import evaluate_arch_c
from .arch_d_hybrid_sc_tlvr import evaluate_arch_d

__all__ = [
    "load_params",
    "LossBreakdown",
    "ArchResult",
    "compute_ai_swing_efficiency",
    "evaluate_arch_a",
    "evaluate_arch_b",
    "evaluate_arch_c",
    "evaluate_arch_d",
]
