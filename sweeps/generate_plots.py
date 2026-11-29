#!/usr/bin/env python3
"""Generate publication-quality IEEE figures (PNG 300 DPI + vector PDF) from results/*.csv."""

import os
from pathlib import Path
import numpy as np
import pandas as pd

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_cache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"

# IEEE clean visual styling
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 9,
        "axes.labelsize": 9.5,
        "axes.titlesize": 10,
        "legend.fontsize": 8,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "grid.linestyle": "--",
        "lines.linewidth": 1.8,
        "savefig.bbox": "tight",
    }
)

COLORS = {
    "arch_a": "#1f77b4",
    "arch_b": "#d62728",
    "arch_c": "#2ca02c",
    "arch_d": "#9467bd",
}
MARKERS = {
    "arch_a": "o",
    "arch_b": "s",
    "arch_c": "^",
    "arch_d": "D",
}


def save_fig(fig, stem: str):
    fig.savefig(RESULTS_DIR / f"{stem}.png", dpi=300)
    fig.savefig(RESULTS_DIR / f"{stem}.pdf")
    plt.close(fig)


def plot_fig1_efficiency():
    df = pd.read_csv(RESULTS_DIR / "efficiency_vs_load.csv")
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for aid in ["arch_a", "arch_b", "arch_c", "arch_d"]:
        sub = df[df["arch_id"] == aid]
        ax.plot(
            sub["iout_a"],
            sub["efficiency_pct"],
            label=sub["arch_name"].iloc[0],
            color=COLORS[aid],
            marker=MARKERS[aid],
            markevery=2,
            markersize=4.5,
        )

    # Published literature reference points (48V->1V)
    ax.scatter([500], [86.1], color="#111111", marker="*", s=70, zorder=5, label="Zhu et al. (2024) 500A SBC (FL)")
    ax.scatter([450], [85.8], color="#ff7f0e", marker="P", s=55, zorder=5, label="Wang et al. (2023) 450A MSC-PoL (FL)")

    ax.set_xlabel("Output Load Current, $I_{\\mathrm{out}}$ (A)  [$V_{\\mathrm{in}}=48\\,\\mathrm{V},\\ V_{\\mathrm{out}}=1.0\\,\\mathrm{V}$]")
    ax.set_ylabel("End-to-End Efficiency (%)")
    ax.set_title("Efficiency vs. Load Current (10% to 100% Rated Load)")
    ax.set_xlim(60, 820)
    ax.set_ylim(78, 94)
    ax.legend(loc="lower left", ncol=2, frameon=True)
    save_fig(fig, "fig1_efficiency_vs_load")


def plot_fig2_loss_breakdown():
    df = pd.read_csv(RESULTS_DIR / "loss_breakdown.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.6), sharey=True)

    comp_cols = [
        ("p_cond_w", "Conduction", "#1f77b4"),
        ("p_sw_w", "Switching ($V$-$I$, $C_{\\mathrm{oss}}$, $Q_{rr}$)", "#d62728"),
        ("p_gate_w", "Gate Drive", "#ff7f0e"),
        ("p_ind_cu_w", "Inductor Copper", "#2ca02c"),
        ("p_ind_core_w", "Inductor Core", "#8c564b"),
        ("p_cap_esr_w", "Capacitor ESR", "#e377c2"),
        ("p_deadtime_w", "Dead-Time", "#7f7f7f"),
    ]

    for ax, load_pct, title in zip(axes, [50.0, 100.0], ["50% Load (400 A, 400 W)", "100% Load (800 A, 800 W)"]):
        sub = df[df["load_pct"] == load_pct].set_index("arch_id").loc[["arch_a", "arch_b", "arch_c", "arch_d"]]
        x = np.arange(len(sub))
        bottom = np.zeros(len(sub))
        for col, label, color in comp_cols:
            vals = sub[col].values
            ax.bar(x, vals, bottom=bottom, label=label, color=color, width=0.58)
            bottom += vals
        for idx, tot in enumerate(bottom):
            ax.text(idx, tot + 2.5, f"{tot:.1f} W", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(["A: Two-\nStage", "B: Direct\nBuck", "C: Hybrid\nSC-Buck", "D: Hybrid\nSC+TLVR"])
        ax.set_title(title)
    axes[0].set_ylabel("Total Power Loss (W)")
    axes[1].legend(loc="upper right", fontsize=7.2, frameon=True)
    fig.suptitle("Component-Level Power Loss Breakdown", y=1.02, fontsize=10.5)
    save_fig(fig, "fig2_loss_breakdown")


def plot_fig3_gap2_pareto():
    df = pd.read_csv(RESULTS_DIR / "gap2_tlvr_lc_sweep.csv")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.5))

    fsw_styles = [(300, "#1f77b4", "o"), (500, "#9467bd", "D"), (750, "#d62728", "s")]
    for fsw, col, mk in fsw_styles:
        sub = df[df["fsw_khz"] == fsw]
        ax1.plot(sub["lc_nh"], sub["eff_100pct"], color=col, marker=mk, markersize=4, label=f"$f_{{sw}}={fsw}$ kHz")
        ax2.plot(sub["lc_nh"], sub["cout_savings_pct_vs_c"], color=col, marker=mk, markersize=4, label=f"$f_{{sw}}={fsw}$ kHz")

    ax1.axvline(100, color="#333333", linestyle=":", linewidth=1.2)
    ax1.annotate("Knee ($L_c \\approx 80\\text{--}120\\,\\mathrm{nH}$)", xy=(100, 88.3), xytext=(135, 87.3),
                 arrowprops=dict(arrowstyle="->", color="#333333"), fontsize=7.5)
    ax1.set_xlabel("TLVR Compensation Inductance, $L_c$ (nH)")
    ax1.set_ylabel("Full-Load Efficiency @ 800 A (%)")
    ax1.set_title("(a) Steady-State Efficiency vs. $L_c$")
    ax1.legend(loc="lower right", frameon=True)

    ax2.set_xlabel("TLVR Compensation Inductance, $L_c$ (nH)")
    ax2.set_ylabel("Output MLCC Reduction vs. Discrete Buck (%)")
    ax2.set_title("(b) $C_{\\mathrm{out}}$ Savings for $\\Delta V \\leq 50\\,\\mathrm{mV}$")
    ax2.legend(loc="upper right", frameon=True)

    fig.suptitle("Gap 2 Analysis: Hybrid SC+TLVR Efficiency vs. Output-Capacitance Trade-Off", y=1.02, fontsize=10)
    save_fig(fig, "fig3_gap2_tlvr_pareto")


def plot_fig4_spice_transients():
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.8, 4.6), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.1]})

    wf_specs = [
        ("arch_a", "A: Two-Stage (140 MLCCs)", COLORS["arch_a"], "-"),
        ("arch_b", "B: Direct Buck (180 MLCCs)", COLORS["arch_b"], "--"),
        ("arch_c", "C: Hybrid SC-Buck (140 MLCCs)", COLORS["arch_c"], "-."),
        ("arch_d_lc120", "D: Hybrid SC+TLVR, $L_c=120$ nH (80 MLCCs)", COLORS["arch_d"], "-"),
    ]
    for key, label, col, ls in wf_specs:
        df = pd.read_csv(RESULTS_DIR / f"spice_wf_{key}.csv")
        sub = df[(df["time_s"] >= 18e-6) & (df["time_s"] <= 52e-6)]
        ax1.plot(sub["time_s"] * 1e6, sub["vout_v"], label=label, color=col, linestyle=ls, linewidth=1.5)

    ax1.axhline(1.05, color="black", linestyle=":", linewidth=0.9, label="$\\pm 5\\%$ Limit ($\\pm 50$ mV)")
    ax1.axhline(0.95, color="black", linestyle=":", linewidth=0.9)
    ax1.set_ylabel("Output Voltage, $V_{\\mathrm{out}}$ (V)")
    ax1.set_title("ngspice Transient Response: $0\\to 70\\%\\to 0\\%$ Load Step (560 A eq. @ 1000 A/$\\mu$s)")
    ax1.set_ylim(0.94, 1.06)
    ax1.legend(loc="upper right", ncol=2, fontsize=7.3, frameon=True)

    # Bottom panel: TLVR secondary loop current I(Lc) for Lc = 40, 120, 200 nH
    for lc, col, ls in [(40, "#d62728", "--"), (120, "#9467bd", "-"), (200, "#1f77b4", "-.")]:
        df = pd.read_csv(RESULTS_DIR / f"spice_wf_arch_d_lc{lc}.csv")
        sub = df[(df["time_s"] >= 18e-6) & (df["time_s"] <= 52e-6)]
        ax2.plot(sub["time_s"] * 1e6, sub["il_sec_a"], label=f"$I_{{L_c}}$ ($L_c={lc}$ nH)", color=col, linestyle=ls, linewidth=1.3)

    ax2.set_xlabel("Time ($\\mu$s)")
    ax2.set_ylabel("TLVR Loop $I_{L_c}$ (A)")
    ax2.legend(loc="lower right", ncol=3, fontsize=7.5, frameon=True)
    save_fig(fig, "fig4_spice_transients")


def plot_fig5_sensitivities():
    fsw_df = pd.read_csv(RESULTS_DIR / "sensitivity_fsw.csv")
    ph_df = pd.read_csv(RESULTS_DIR / "sensitivity_phases.csv")
    vin_df = pd.read_csv(RESULTS_DIR / "sensitivity_vin_ripple.csv")

    fig, axes = plt.subplots(1, 3, figsize=(9.2, 3.1), sharey=True)

    for aid in ["arch_a", "arch_b", "arch_c", "arch_d"]:
        s1 = fsw_df[fsw_df["arch_id"] == aid]
        axes[0].plot(s1["fsw_khz"], s1["eff_100pct"], color=COLORS[aid], marker=MARKERS[aid], markersize=4, label=s1["arch_name"].iloc[0])

        s2 = ph_df[ph_df["arch_id"] == aid]
        axes[1].plot(s2["n_phases"], s2["eff_100pct"], color=COLORS[aid], marker=MARKERS[aid], markersize=4)

        s3 = vin_df[(vin_df["sweep"] == "vin_v") & (vin_df["arch_id"] == aid)]
        axes[2].plot(s3["param_val"], s3["eff_100pct"], color=COLORS[aid], marker=MARKERS[aid], markersize=4)

    axes[0].set_xlabel("Switching Frequency, $f_{sw}$ (kHz)")
    axes[0].set_ylabel("Full-Load Efficiency @ 800 A (%)")
    axes[0].set_title("(a) $f_{sw}$ Sensitivity")
    axes[0].legend(loc="lower left", fontsize=7.0, frameon=True)

    axes[1].set_xlabel("Number of Output Phases, $N$")
    axes[1].set_title("(b) Phase Count Sensitivity")

    axes[2].set_xlabel("Input Bus Voltage, $V_{\\mathrm{in}}$ (V)")
    axes[2].set_title("(c) OCP ORv3 $V_{\\mathrm{in}}$ Window")

    fig.suptitle("Sensitivity Analysis at Rated Load (800 A, 1.0 V)", y=1.03, fontsize=10)
    save_fig(fig, "fig5_sensitivities")


def plot_fig6_thermal_density():
    sum_df = pd.read_csv(RESULTS_DIR / "architecture_summary.csv").set_index("arch_id").loc[["arch_a", "arch_b", "arch_c", "arch_d"]]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.3))

    labels = ["A: Two-\nStage", "B: Direct\nBuck", "C: Hybrid\nSC-Buck", "D: Hybrid\nSC+TLVR"]
    colors = [COLORS[k] for k in ["arch_a", "arch_b", "arch_c", "arch_d"]]
    x = np.arange(4)

    bars1 = ax1.bar(x, sum_df["tj_max_800a_c"], color=colors, width=0.55)
    ax1.axhline(125.0, color="red", linestyle="--", linewidth=1.2, label="$T_{j,\\max} = 125^\\circ\\mathrm{C}$ Limit")
    for b in bars1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}°C", ha="center", fontsize=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylabel("Peak Junction Temperature, $T_j$ (°C)")
    ax1.set_ylim(0, 140)
    ax1.set_title("(a) Peak $T_j$ at 800 A ($T_{\\mathrm{amb}}=45^\\circ\\mathrm{C}$)")
    ax1.legend(loc="upper left", fontsize=7.5)

    bars2 = ax2.bar(x, sum_df["board_area_mm2"] / 100.0, color=colors, width=0.55)
    for b, pdens in zip(bars2, sum_df["power_density_w_per_cm2"]):
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, f"{b.get_height():.1f} cm²\n({pdens:.1f} W/cm²)", ha="center", fontsize=7.3)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylabel("Estimated Total Board Area (cm²)")
    ax2.set_ylim(0, 82)
    ax2.set_title("(b) Board Area & Areal Power Density")

    save_fig(fig, "fig6_thermal_density")


def main():
    plot_fig1_efficiency()
    plot_fig2_loss_breakdown()
    plot_fig3_gap2_pareto()
    plot_fig4_spice_transients()
    plot_fig5_sensitivities()
    plot_fig6_thermal_density()
    print("Generated all 6 figures (PNG + PDF) in results/.")


if __name__ == "__main__":
    main()
