#!/usr/bin/env python3
"""
Generate clean IEEE-style circuit schematic diagrams for all four 48V->1V architectures:
  A) Two-Stage (48V->12V GaN Buck IBC + 12V->1V 16-Phase Buck)
  B) Direct 48V->1V 16-Phase GaN Buck
  C) Hybrid 4:1 Soft-Charging Dickson SC + 16-Phase Buck
  D) Hybrid 4:1 SC + 16-Phase Coupled-Inductor TLVR Output Stage

Outputs:
  results/fig0_circuit_schematics.{png,pdf}  (4-panel IEEE figure)
  results/schematic_arch_{a,b,c,d}.png       (individual high-res schematics)
"""

import os
from pathlib import Path
import numpy as np

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_cache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Arc, Rectangle

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"


def draw_wire(ax, pts, color="#1a1a1a", lw=1.4, ls="-"):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, linewidth=lw, linestyle=ls, solid_capstyle="round")


def draw_dot(ax, x, y, r=0.07, color="#1a1a1a"):
    ax.add_patch(Circle((x, y), r, facecolor=color, edgecolor="none", zorder=6))


def draw_gnd(ax, x, y, scale=1.0):
    draw_wire(ax, [(x, y), (x, y - 0.25 * scale)])
    for i, w in enumerate([0.32, 0.20, 0.09]):
        yy = y - (0.25 + i * 0.11) * scale
        draw_wire(ax, [(x - w * scale, yy), (x + w * scale, yy)], lw=1.3)


def draw_inductor_h(ax, x1, x2, y, n_loops=4, amp=0.22, color="#1a1a1a", lw=1.4):
    """Horizontal inductor between x1 and x2 at height y."""
    length = x2 - x1
    step = length / n_loops
    for i in range(n_loops):
        cx = x1 + (i + 0.5) * step
        ax.add_patch(
            Arc((cx, y), step, 2 * amp, angle=0, theta1=0, theta2=180, color=color, linewidth=lw)
        )


def draw_cap_v(ax, x, y1, y2, gap=0.14, w=0.34, color="#1a1a1a", lw=1.4):
    """Vertical capacitor between y1 (bottom) and y2 (top) at x."""
    ym = 0.5 * (y1 + y2)
    draw_wire(ax, [(x, y2), (x, ym + gap / 2)], color=color, lw=lw)
    draw_wire(ax, [(x, y1), (x, ym - gap / 2)], color=color, lw=lw)
    draw_wire(ax, [(x - w / 2, ym + gap / 2), (x + w / 2, ym + gap / 2)], color=color, lw=lw + 0.3)
    draw_wire(ax, [(x - w / 2, ym - gap / 2), (x + w / 2, ym - gap / 2)], color=color, lw=lw + 0.3)


def draw_cap_h(ax, x1, x2, y, gap=0.14, h=0.34, color="#1a1a1a", lw=1.4):
    """Horizontal capacitor between x1 and x2 at y."""
    xm = 0.5 * (x1 + x2)
    draw_wire(ax, [(x1, y), (xm - gap / 2, y)], color=color, lw=lw)
    draw_wire(ax, [(xm + gap / 2, y), (x2, y)], color=color, lw=lw)
    draw_wire(ax, [(xm - gap / 2, y - h / 2), (xm - gap / 2, y + h / 2)], color=color, lw=lw + 0.3)
    draw_wire(ax, [(xm + gap / 2, y - h / 2), (xm + gap / 2, y + h / 2)], color=color, lw=lw + 0.3)


def draw_switch_v(ax, x, y_bot, y_top, label="", color="#1f77b4"):
    """Compact vertical FET switch box between y_bot and y_top."""
    h = y_top - y_bot
    ym = 0.5 * (y_bot + y_top)
    bh = min(0.58, h * 0.65)
    bw = 0.42
    draw_wire(ax, [(x, y_top), (x, ym + bh / 2)])
    draw_wire(ax, [(x, y_bot), (x, ym - bh / 2)])
    rect = FancyBboxPatch(
        (x - bw / 2, ym - bh / 2), bw, bh,
        boxstyle="round,pad=0.04", facecolor="#eef5fc", edgecolor=color, linewidth=1.3, zorder=4
    )
    ax.add_patch(rect)
    # Gate pin stub
    draw_wire(ax, [(x - bw / 2 - 0.16, ym), (x - bw / 2, ym)], color=color, lw=1.2)
    if label:
        ax.text(x, ym, label, ha="center", va="center", fontsize=6.5, fontweight="bold", color="#111111", zorder=5)


def draw_switch_h(ax, x1, x2, y, label="", color="#2ca02c"):
    """Compact horizontal FET switch box between x1 and x2."""
    xm = 0.5 * (x1 + x2)
    bw = min(0.55, (x2 - x1) * 0.65)
    bh = 0.36
    draw_wire(ax, [(x1, y), (xm - bw / 2, y)])
    draw_wire(ax, [(xm + bw / 2, y), (x2, y)])
    rect = FancyBboxPatch(
        (xm - bw / 2, y - bh / 2), bw, bh,
        boxstyle="round,pad=0.04", facecolor="#eefaf0", edgecolor=color, linewidth=1.3, zorder=4
    )
    ax.add_patch(rect)
    if label:
        ax.text(xm, y, label, ha="center", va="center", fontsize=6.2, fontweight="bold", color="#111111", zorder=5)


def draw_block(ax, x, y, w, h, title, subtitle="", fc="#f7f7f7", ec="#333333"):
    rect = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.08", facecolor=fc, edgecolor=ec, linewidth=1.3, zorder=3
    )
    ax.add_patch(rect)
    if subtitle:
        ax.text(x + w / 2, y + h * 0.63, title, ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=4)
        ax.text(x + w / 2, y + h * 0.30, subtitle, ha="center", va="center", fontsize=6.2, color="#333333", zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=4)


def draw_load_box(ax, x, y_bot, y_top, label="AI GPU\n1.0 V\n800 A"):
    rect = FancyBboxPatch(
        (x, y_bot), 1.15, y_top - y_bot, boxstyle="round,pad=0.06",
        facecolor="#fff3e6", edgecolor="#d95f02", linewidth=1.4, zorder=4
    )
    ax.add_patch(rect)
    ax.text(x + 0.575, 0.5 * (y_bot + y_top), label, ha="center", va="center",
            fontsize=6.8, fontweight="bold", color="#8c2d04", zorder=5)


def setup_ax(ax, title):
    ax.set_xlim(0, 12.2)
    ax.set_ylim(0, 5.4)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=9.5, fontweight="bold", pad=4, loc="left")


def draw_arch_a(ax):
    setup_ax(ax, "(a) Architecture A: Two-Stage (48V->12V GaN IBC + 12V->1V 16-Ph Buck)")
    # 48V input
    ax.text(0.45, 4.15, "48 V\nORv3", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0b5394")
    draw_dot(ax, 0.9, 4.15)
    draw_wire(ax, [(0.9, 4.15), (2.2, 4.15)])
    draw_cap_v(ax, 1.35, 1.0, 4.15)
    draw_dot(ax, 1.35, 4.15)
    draw_gnd(ax, 1.35, 1.0)
    ax.text(1.35, 0.35, "$C_{in}$", ha="center", fontsize=6.5)

    # Stage 1 half-bridge (2-phase GaN Buck IBC)
    draw_switch_v(ax, 2.2, 2.65, 4.15, "Q1", "#1f77b4")
    draw_switch_v(ax, 2.2, 1.0, 2.65, "Q2", "#1f77b4")
    draw_gnd(ax, 2.2, 1.0)
    draw_dot(ax, 2.2, 2.65)
    draw_wire(ax, [(2.2, 2.65), (2.75, 2.65)])
    draw_inductor_h(ax, 2.75, 4.15, 2.65)
    ax.text(3.45, 3.05, "$L_{IBC}=2.2\\,\\mu$H\n(2-ph, 300kHz)", ha="center", fontsize=6.2)
    draw_wire(ax, [(4.15, 2.65), (5.3, 2.65)])

    # 12V intermediate bus
    draw_cap_v(ax, 4.75, 1.0, 2.65)
    draw_dot(ax, 4.75, 2.65)
    draw_gnd(ax, 4.75, 1.0)
    ax.text(4.75, 3.1, "12 V Bus\n$C_{bus}$", ha="center", fontsize=6.8, fontweight="bold", color="#1f77b4")

    # Stage 2: 16-phase 12V->1V Buck
    draw_wire(ax, [(5.3, 2.65), (5.3, 4.25), (6.3, 4.25)])
    draw_wire(ax, [(5.3, 2.65), (6.3, 2.65)])
    draw_dot(ax, 5.3, 2.65)

    # Phase 1 (top)
    draw_switch_v(ax, 6.3, 3.35, 4.25, "HS1", "#1f77b4")
    draw_switch_v(ax, 6.3, 2.45, 3.35, "LS1", "#1f77b4")
    draw_dot(ax, 6.3, 3.35)
    draw_wire(ax, [(6.3, 3.35), (6.85, 3.35)])
    draw_inductor_h(ax, 6.85, 8.25, 3.35)
    ax.text(7.55, 3.72, "$L_1=120$ nH", ha="center", fontsize=6.2)
    draw_wire(ax, [(8.25, 3.35), (9.0, 3.35), (9.0, 2.65)])

    # Phase 16 (bottom)
    ax.text(7.3, 2.65, "⋮  (16 interleaved phases, 500 kHz)  ⋮", ha="center", va="center", fontsize=6.3, color="#555555")
    draw_wire(ax, [(5.3, 2.65), (5.3, 2.05), (6.3, 2.05)])
    draw_switch_v(ax, 6.3, 1.45, 2.05, "HS16", "#1f77b4")
    draw_switch_v(ax, 6.3, 0.75, 1.45, "LS16", "#1f77b4")
    draw_gnd(ax, 6.3, 0.75)
    draw_dot(ax, 6.3, 1.45)
    draw_wire(ax, [(6.3, 1.45), (6.85, 1.45)])
    draw_inductor_h(ax, 6.85, 8.25, 1.45)
    ax.text(7.55, 1.82, "$L_{16}=120$ nH", ha="center", fontsize=6.2)
    draw_wire(ax, [(8.25, 1.45), (9.0, 1.45), (9.0, 2.65)])

    # Output cap & load
    draw_dot(ax, 9.0, 2.65)
    draw_wire(ax, [(9.0, 2.65), (10.5, 2.65)])
    draw_cap_v(ax, 9.75, 0.9, 2.65)
    draw_dot(ax, 9.75, 2.65)
    draw_gnd(ax, 9.75, 0.9)
    ax.text(9.75, 3.15, "$C_{out}$\n140 MLCCs", ha="center", fontsize=6.2)
    draw_load_box(ax, 10.5, 1.35, 3.35)
    draw_wire(ax, [(11.07, 1.35), (11.07, 0.9)])
    draw_gnd(ax, 11.07, 0.9)

    ax.text(3.0, 0.25, "Stage 1: LMG3100R017 (100V GaN)", ha="center", fontsize=6.2, color="#1f77b4")
    ax.text(7.8, 0.25, "Stage 2: CSD95490Q5MC + SLR1075-121", ha="center", fontsize=6.2, color="#1f77b4")


def draw_arch_b(ax):
    setup_ax(ax, "(b) Architecture B: Direct 48V->1V Multiphase GaN Buck (D = 2.08%)")
    ax.text(0.55, 4.35, "48 V\nORv3", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#b2182b")
    draw_dot(ax, 1.05, 4.35)
    draw_wire(ax, [(1.05, 4.35), (3.4, 4.35)])
    draw_cap_v(ax, 1.85, 0.9, 4.35)
    draw_dot(ax, 1.85, 4.35)
    draw_gnd(ax, 1.85, 0.9)
    ax.text(1.85, 0.25, "$C_{in}$ (32x 100V)", ha="center", fontsize=6.2)

    # Phase 1
    draw_dot(ax, 3.4, 4.35)
    draw_switch_v(ax, 3.4, 3.45, 4.35, "HS1", "#d62728")
    draw_switch_v(ax, 3.4, 2.55, 3.45, "LS1", "#d62728")
    draw_dot(ax, 3.4, 3.45)
    draw_wire(ax, [(3.4, 3.45), (4.2, 3.45)])
    draw_inductor_h(ax, 4.2, 6.2, 3.45)
    ax.text(5.2, 3.85, "$L_1 = 150$ nH (SLR1075-151)", ha="center", fontsize=6.4)
    draw_wire(ax, [(6.2, 3.45), (8.6, 3.45), (8.6, 2.65)])

    # Phase 16
    ax.text(5.2, 2.65, "⋮  16 Interleaved 100V GaN Phases (LMG3100R017, 300 kHz)  ⋮", ha="center", va="center", fontsize=6.6, color="#7f0000")
    draw_wire(ax, [(2.6, 4.35), (2.6, 2.15), (3.4, 2.15)])
    draw_dot(ax, 2.6, 4.35)
    draw_switch_v(ax, 3.4, 1.45, 2.15, "HS16", "#d62728")
    draw_switch_v(ax, 3.4, 0.75, 1.45, "LS16", "#d62728")
    draw_gnd(ax, 3.4, 0.75)
    draw_dot(ax, 3.4, 1.45)
    draw_wire(ax, [(3.4, 1.45), (4.2, 1.45)])
    draw_inductor_h(ax, 4.2, 6.2, 1.45)
    ax.text(5.2, 1.85, "$L_{16} = 150$ nH", ha="center", fontsize=6.4)
    draw_wire(ax, [(6.2, 1.45), (8.6, 1.45), (8.6, 2.65)])

    # Output cap & load
    draw_dot(ax, 8.6, 2.65)
    draw_wire(ax, [(8.6, 2.65), (10.5, 2.65)])
    draw_cap_v(ax, 9.6, 0.9, 2.65)
    draw_dot(ax, 9.6, 2.65)
    draw_gnd(ax, 9.6, 0.9)
    ax.text(9.6, 3.2, "$C_{out}$\n180 MLCCs", ha="center", fontsize=6.3)
    draw_load_box(ax, 10.5, 1.35, 3.35)
    draw_wire(ax, [(11.07, 1.35), (11.07, 0.9)])
    draw_gnd(ax, 11.07, 0.9)

    ax.text(5.6, 0.25, "High 48V hard-switching ($C_{oss} V_{in}^2 f_{sw}$) & short $t_{on}=69$ ns limit efficiency", ha="center", fontsize=6.4, color="#b2182b")


def draw_arch_c(ax):
    setup_ax(ax, "(c) Architecture C: Hybrid 4:1 Soft-Charging Dickson SC + 16-Ph Buck")
    ax.text(0.45, 4.25, "48 V\nORv3", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#1b7837")
    draw_dot(ax, 0.9, 4.25)

    # 4:1 Dickson SC Front-End (4 switches top string + 3 flying caps + 4 bottom switches)
    draw_switch_h(ax, 0.9, 1.9, 4.25, "S1", "#2ca02c")
    draw_switch_h(ax, 1.9, 2.9, 4.25, "S2", "#2ca02c")
    draw_switch_h(ax, 2.9, 3.9, 4.25, "S3", "#2ca02c")
    draw_switch_h(ax, 3.9, 4.9, 4.25, "S4", "#2ca02c")

    # 3 Flying capacitors dropping from nodes 1.9, 2.9, 3.9 to switching bus nodes
    for idx, (nx, clab) in enumerate([(1.9, "$C_{f1}$\n36V"), (2.9, "$C_{f2}$\n24V"), (3.9, "$C_{f3}$\n12V")]):
        draw_dot(ax, nx, 4.25)
        draw_cap_v(ax, nx, 2.55, 4.25, w=0.28)
        ax.text(nx - 0.36, 3.35, clab, ha="center", va="center", fontsize=5.6, color="#1b7837")
        draw_switch_v(ax, nx, 1.05, 2.55, f"S{idx+5}", "#2ca02c")
        draw_gnd(ax, nx, 1.05, scale=0.8)

    # Effective 12V soft-charged bus into 16-phase regulated buck
    draw_wire(ax, [(4.9, 4.25), (5.5, 4.25), (5.5, 2.65), (6.2, 2.65)])
    draw_wire(ax, [(5.5, 4.25), (6.2, 4.25)])
    draw_dot(ax, 5.5, 4.25)
    ax.text(5.15, 4.68, "$V_{mid}=V_{in}/4=12$ V\n(Soft-Charged)", ha="center", fontsize=6.1, fontweight="bold", color="#1b7837")

    # 16-phase buck stage
    draw_switch_v(ax, 6.2, 3.35, 4.25, "HS1", "#1f77b4")
    draw_switch_v(ax, 6.2, 2.45, 3.35, "LS1", "#1f77b4")
    draw_dot(ax, 6.2, 3.35)
    draw_wire(ax, [(6.2, 3.35), (6.8, 3.35)])
    draw_inductor_h(ax, 6.8, 8.2, 3.35)
    ax.text(7.5, 3.72, "$L_1=120$ nH", ha="center", fontsize=6.2)
    draw_wire(ax, [(8.2, 3.35), (9.0, 3.35), (9.0, 2.65)])

    ax.text(7.5, 2.65, "⋮  16-Phase Buck (500 kHz)  ⋮", ha="center", va="center", fontsize=6.2, color="#444444")
    draw_wire(ax, [(5.5, 2.65), (5.5, 2.05), (6.2, 2.05)])
    draw_switch_v(ax, 6.2, 1.45, 2.05, "HS16", "#1f77b4")
    draw_switch_v(ax, 6.2, 0.75, 1.45, "LS16", "#1f77b4")
    draw_gnd(ax, 6.2, 0.75)
    draw_dot(ax, 6.2, 1.45)
    draw_wire(ax, [(6.2, 1.45), (6.8, 1.45)])
    draw_inductor_h(ax, 6.8, 8.2, 1.45)
    ax.text(7.5, 1.82, "$L_{16}=120$ nH", ha="center", fontsize=6.2)
    draw_wire(ax, [(8.2, 1.45), (9.0, 1.45), (9.0, 2.65)])

    draw_dot(ax, 9.0, 2.65)
    draw_wire(ax, [(9.0, 2.65), (10.5, 2.65)])
    draw_cap_v(ax, 9.75, 0.9, 2.65)
    draw_dot(ax, 9.75, 2.65)
    draw_gnd(ax, 9.75, 0.9)
    ax.text(9.75, 3.18, "$C_{out}$\n140 MLCCs", ha="center", fontsize=6.2)
    draw_load_box(ax, 10.5, 1.35, 3.35)
    draw_wire(ax, [(11.07, 1.35), (11.07, 0.9)])
    draw_gnd(ax, 11.07, 0.9)

    ax.text(2.9, 0.25, "4x 4:1 Dickson SC Cells (150kHz ZCS, Murata 22uF)", ha="center", fontsize=6.1, color="#1b7837")
    ax.text(8.0, 0.25, "CSD95490Q5MC + SLR1075-121", ha="center", fontsize=6.1, color="#1f77b4")


def draw_arch_d(ax):
    setup_ax(ax, "(d) Architecture D (Gap 2 Focus): Hybrid 4:1 SC + 16-Ph Coupled TLVR")
    ax.text(0.45, 3.25, "48 V\nORv3", ha="center", va="center", fontsize=7.5, fontweight="bold", color="#6a3d9a")
    draw_dot(ax, 0.9, 3.25)
    draw_wire(ax, [(0.9, 3.25), (1.35, 3.25)])

    # Compact 4:1 Dickson SC front-end block
    draw_block(ax, 1.35, 2.25, 2.15, 2.0, "4:1 Dickson SC", "4x Soft-Charging\nCells (150 kHz)\n$C_{fly}$: 22$\\mu$F MLCCs", fc="#f3eef9", ec="#6a3d9a")
    draw_wire(ax, [(3.5, 3.25), (4.25, 3.25)])
    ax.text(3.88, 3.65, "$V_{mid}$\n12 V", ha="center", fontsize=6.4, fontweight="bold", color="#6a3d9a")

    # 4-phase TLVR group (Ph1 & Ph4 shown with coupled secondaries + Lc loop!)
    draw_wire(ax, [(4.25, 3.25), (4.25, 4.45), (4.85, 4.45)])
    draw_wire(ax, [(4.25, 3.25), (4.25, 2.60), (4.85, 2.60)])
    draw_dot(ax, 4.25, 3.25)

    # Phase 1 primary + secondary
    draw_switch_v(ax, 4.85, 3.80, 4.45, "HS1", "#6a3d9a")
    draw_switch_v(ax, 4.85, 3.15, 3.80, "LS1", "#6a3d9a")
    draw_dot(ax, 4.85, 3.80)
    draw_wire(ax, [(4.85, 3.80), (5.55, 3.80)])
    draw_inductor_h(ax, 5.55, 6.95, 3.80, color="#1a1a1a")
    draw_dot(ax, 5.60, 3.98, r=0.055, color="#d62728")
    draw_wire(ax, [(6.95, 3.80), (9.0, 3.80), (9.0, 2.90)])
    # Core bar + Secondary 1
    draw_wire(ax, [(5.6, 3.60), (6.9, 3.60)], color="#666666", lw=1.0)
    draw_wire(ax, [(5.6, 3.52), (6.9, 3.52)], color="#666666", lw=1.0)
    draw_inductor_h(ax, 5.55, 6.95, 3.25, amp=-0.18, color="#d62728")
    draw_dot(ax, 5.60, 3.35, r=0.055, color="#d62728")
    ax.text(6.25, 4.22, "$L_{pri1}=120$ nH ($k=0.96$)", ha="center", fontsize=6.0)

    # Phase 4 primary + secondary
    draw_switch_v(ax, 4.85, 1.95, 2.60, "HS4", "#6a3d9a")
    draw_switch_v(ax, 4.85, 1.30, 1.95, "LS4", "#6a3d9a")
    draw_gnd(ax, 4.85, 1.30, scale=0.8)
    draw_dot(ax, 4.85, 1.95)
    draw_wire(ax, [(4.85, 1.95), (5.55, 1.95)])
    draw_inductor_h(ax, 5.55, 6.95, 1.95, color="#1a1a1a")
    draw_dot(ax, 5.60, 2.13, r=0.055, color="#d62728")
    draw_wire(ax, [(6.95, 1.95), (9.0, 1.95), (9.0, 2.90)])
    # Core bar + Secondary 4
    draw_wire(ax, [(5.6, 1.75), (6.9, 1.75)], color="#666666", lw=1.0)
    draw_wire(ax, [(5.6, 1.67), (6.9, 1.67)], color="#666666", lw=1.0)
    draw_inductor_h(ax, 5.55, 6.95, 1.40, amp=-0.18, color="#d62728")
    draw_dot(ax, 5.60, 1.50, r=0.055, color="#d62728")
    ax.text(6.25, 2.38, "⋮ (4 phases / TLVR loop × 4 groups) ⋮", ha="center", fontsize=5.8, color="#555555")

    # Series TLVR secondary compensation loop with Lc!
    draw_wire(ax, [(6.95, 3.25), (7.35, 3.25), (7.35, 1.40), (6.95, 1.40)], color="#d62728", lw=1.4, ls="--")
    draw_wire(ax, [(5.55, 3.25), (5.35, 3.25), (5.35, 0.72), (5.75, 0.72)], color="#d62728", lw=1.4)
    draw_inductor_h(ax, 5.75, 7.15, 0.72, color="#d62728", lw=1.5)
    draw_wire(ax, [(7.15, 0.72), (7.70, 0.72), (7.70, 1.40), (7.35, 1.40)], color="#d62728", lw=1.4)
    ax.text(6.45, 0.28, "TLVR Loop: $L_c$ (40–300 nH), $I_{Lc}$", ha="center", fontsize=6.4, fontweight="bold", color="#d62728")

    # Reduced Output Capacitor Bank & Load
    draw_dot(ax, 9.0, 2.90)
    draw_wire(ax, [(9.0, 2.90), (10.5, 2.90)])
    draw_cap_v(ax, 9.75, 1.0, 2.90)
    draw_dot(ax, 9.75, 2.90)
    draw_gnd(ax, 9.75, 1.0)
    ax.text(9.75, 3.48, "$C_{out}$\n80 MLCCs\n(-43% area)", ha="center", fontsize=6.2, fontweight="bold", color="#6a3d9a")
    draw_load_box(ax, 10.5, 1.5, 3.5)
    draw_wire(ax, [(11.07, 1.5), (11.07, 1.0)])
    draw_gnd(ax, 11.07, 1.0)

    ax.text(2.4, 0.28, "Eaton TL1212V2-R120 + CSD95490", ha="center", fontsize=6.0, color="#6a3d9a")


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Combined 2x2 IEEE figure
    fig, axes = plt.subplots(2, 2, figsize=(13.0, 6.2))
    draw_arch_a(axes[0, 0])
    draw_arch_b(axes[0, 1])
    draw_arch_c(axes[1, 0])
    draw_arch_d(axes[1, 1])
    plt.tight_layout(pad=0.6)
    fig.savefig(RESULTS_DIR / "fig0_circuit_schematics.png", dpi=300, bbox_inches="tight")
    fig.savefig(RESULTS_DIR / "fig0_circuit_schematics.pdf", bbox_inches="tight")
    plt.close(fig)

    # 2. Individual high-res schematics
    for name, fn in [
        ("schematic_arch_a", draw_arch_a),
        ("schematic_arch_b", draw_arch_b),
        ("schematic_arch_c", draw_arch_c),
        ("schematic_arch_d", draw_arch_d),
    ]:
        f, ax = plt.subplots(figsize=(7.6, 3.6))
        fn(ax)
        plt.tight_layout(pad=0.3)
        f.savefig(RESULTS_DIR / f"{name}.png", dpi=300, bbox_inches="tight")
        plt.close(f)

    print("Generated fig0_circuit_schematics.{png,pdf} and individual schematic_arch_{a..d}.png in results/.")


if __name__ == "__main__":
    main()
