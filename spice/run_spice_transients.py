#!/usr/bin/env python3
"""
Generate and run ngspice switching & load-transient netlists for Architectures A, B, C, and D
(including a 4-phase coupled-inductor TLVR loop with swept Lc).

Each netlist simulates a 1/4-scale (4-phase, 200 A rated) slice of the 16-phase 800 A system
with identical per-phase electrical stress and scaled Cout/load (0 A -> 140 A -> 0 A at 250 A/us,
equivalent to 0 -> 560 A -> 0 A at 1000 A/us for the full 16-phase converter).
"""

import subprocess
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SPICE_DIR = ROOT / "spice"
RESULTS_DIR = ROOT / "results"


def build_multiphase_netlist(
    title: str,
    vin_stage2: float,
    l_ph_nh: float,
    dcr_mohm: float,
    fsw_khz: float,
    c_out_mf: float,
    esr_out_mohm: float,
    out_csv: Path,
    tlvr: bool = False,
    lc_nh: float = 120.0,
    k_couple: float = 0.96,
    dcr_sec_mohm: float = 0.125,
    r_source_mohm: float = 1.5,
) -> str:
    """
    Build a 4-phase interleaved behavioral-PWM closed-loop buck (or TLVR) ngspice netlist.
    Uses continuous-time ramp comparators + smooth voltage-controlled switches for fast,
    convergence-safe switching transient simulation in ngspice 47.
    """
    t_per_us = 1000.0 / fsw_khz
    vref = 1.0
    # Proportional + integral compensator gains tuned for fast multiphase loop
    # Duty command v_ctrl in [0, 1] compared against 4 interleaved 0..1V sawtooth carriers
    lines = [
        f"* {title}",
        ".option method=gear reltol=1e-3 abstol=1e-6 vntol=1e-4 maxord=2",
        f".param VIN={vin_stage2} VREF={vref} LPH={l_ph_nh}n DCR={dcr_mohm}m",
        f".param COUT={c_out_mf}m ESROUT={esr_out_mohm}m",
        "",
        "* Upstream rail (IBC / 4:1 SC effective rail / 48V bus with source impedance)",
        f"Vbus bus_ideal 0 DC {vin_stage2}",
        f"Rbus bus_ideal vbus {r_source_mohm}m",
        "Cbus vbus 0 200u IC=" + str(vin_stage2),
        "",
        "* Outer voltage loop + inner average current-mode control (damps LC resonance cleanly)",
        "Vref vref 0 DC 1.0",
        "Berr verr 0 V = (V(vref) - V(vout))",
        f".param DFF={vref / vin_stage2:.5f}",
        "* Integral current command (A total across 4 phases): G/C = 320/1u = 3.2e8 A/(s*V)",
        "Gint 0 vint value = { 320.0 * V(verr) }",
        "Cint vint 0 1u IC=20",
        "Rint vint 0 1Meg",
        "* Total inductor current sense via 0V voltage source Visum (guaranteed valid in B-sources)",
        "Bil iltot 0 V = i(Visum)",
        "* Proportional + integral current demand (clamped 0..320A for 4-phase slice)",
        "Bicmd icmd 0 V = max(0.0, min(320.0, 4500.0*V(verr) + V(vint)))",
        "* Inner current loop drives PWM duty cycle",
        f"Bctrl vctrl 0 V = max(0.0, min(0.95, DFF + {(0.012 * 12.0 / vin_stage2):.5f} * (V(icmd) - V(iltot))))",
        "",
        "* 4-phase interleaved sawtooth carriers (0 to 1V, glitch-free from t=0)",
    ]

    fsw_hz = fsw_khz * 1e3
    for ph in range(1, 5):
        shift = (ph - 1) / 4.0
        lines.append(
            f"Bramp{ph} ramp{ph} 0 V = (time*{fsw_hz:.1f} + {shift:.2f}) - floor(time*{fsw_hz:.1f} + {shift:.2f})"
        )

    lines.append("")
    lines.append("* 4-phase half-bridge power stages (smooth tanh switching for clean convergence)")
    lines.append(".model SWMOD SW(Vt=0.0 Vh=0.01 Ron=2.0m Roff=10k)")
    lines.append(".model SWLS  SW(Vt=0.0 Vh=0.01 Ron=1.0m Roff=10k)")

    for ph in range(1, 5):
        lines.append(f"Bpwm{ph} pwm{ph} 0 V = V(vctrl) - V(ramp{ph})")
        lines.append(f"Bpwmb{ph} pwmb{ph} 0 V = V(ramp{ph}) - V(vctrl)")
        lines.append(f"Shs{ph} vbus sw{ph} pwm{ph} 0 SWMOD")
        lines.append(f"Sls{ph} sw{ph} 0 pwmb{ph} 0 SWLS")
        lines.append(f"Rind{ph} sw{ph} ind{ph} {{DCR}}")
        lines.append(f"Lpri{ph} ind{ph} vsum {{LPH}} IC=5")
    lines.append("Visum vsum vout DC 0")

    if tlvr:
        lines.append("")
        lines.append(f"* TLVR Secondary Coupled Loop (k={k_couple}, Lc={lc_nh}nH)")
        for ph in range(1, 5):
            n_a = f"sec{ph}"
            n_b = f"sec{ph}r"
            n_next = f"sec{ph+1}" if ph < 4 else "sec_lc"
            lines.append(f"Lsec{ph} {n_a} {n_b} {{LPH}} IC=0")
            lines.append(f"Rsec{ph} {n_b} {n_next} {dcr_sec_mohm}m")
            lines.append(f"Ktlvr{ph} Lpri{ph} Lsec{ph} {k_couple}")
        lines.append(f"Lcomp sec_lc sec_lcr {lc_nh}n IC=0")
        lines.append("Rcomp sec_lcr sec1 0.36m")
        lines.append("* High-ohm DC reference on floating secondary loop")
        lines.append("Rsecgnd sec1 0 1Meg")

    lines += [
        "",
        "* Output capacitor bank (effective C + ESR + ESL)",
        "Resr vout vcap {ESROUT}",
        "Cout vcap 0 {COUT} IC=1.0",
        "Rbleed vout 0 0.2",
        "",
        "* Load transient: 20 A steady -> 160 A (+140 A = +70% of 200 A slice at 250 A/us) -> back to 20 A",
        "* Equivalent to 0/10% -> 80% -> 10% (560 A step at 1000 A/us on 16-phase 800 A system)",
        "Vlsense vout vload_n DC 0",
        "Iload vload_n 0 PWL(0 20 20u 20 20.56u 160 40u 160 40.56u 20 65u 20)",
        "",
        ".tran 20n 65u uic",
        ".control",
        "run",
        "set wr_vecnames",
        "set wr_singlescale",
    ]

    if tlvr:
        lines.append(f"wrdata {out_csv} v(vout) i(Vlsense) i(Lpri1) i(Lcomp)")
    else:
        lines.append(f"wrdata {out_csv} v(vout) i(Vlsense) i(Lpri1)")

    lines += [
        "quit",
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def run_netlist(cir_path: Path):
    res = subprocess.run(
        ["ngspice", "-b", str(cir_path)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ngspice failed on {cir_path.name}:\n{res.stderr}\n{res.stdout[-500:]}")


def parse_wrdata(csv_path: Path, has_tlvr: bool) -> pd.DataFrame:
    # ngspice wrdata outputs whitespace-separated columns with header line
    df = pd.read_csv(csv_path, sep=r"\s+")
    cols = ["time_s", "vout_v", "iload_a", "il_pri1_a"]
    if has_tlvr:
        cols.append("il_sec_a")
    df.columns = cols[: len(df.columns)]
    return df


def analyze_waveform(df: pd.DataFrame, has_tlvr: bool):
    # Pre-step steady state: 12 us to 19.5 us
    pre = df[(df["time_s"] >= 12e-6) & (df["time_s"] <= 19.5e-6)]
    v_nom = pre["vout_v"].mean()

    # Step-up window: 20 us to 35 us
    up = df[(df["time_s"] >= 20e-6) & (df["time_s"] <= 35e-6)]
    v_min = up["vout_v"].min()
    droop_mv = (v_nom - v_min) * 1e3

    # Step-down (load release) window: 40 us to 60 us
    dn = df[(df["time_s"] >= 40e-6) & (df["time_s"] <= 60e-6)]
    v_max = dn["vout_v"].max()
    overshoot_mv = (v_max - v_nom) * 1e3

    # Steady-state high-load ripple: 34 us to 39.5 us
    hi = df[(df["time_s"] >= 34e-6) & (df["time_s"] <= 39.5e-6)]
    il_pp = hi["il_pri1_a"].max() - hi["il_pri1_a"].min()
    if has_tlvr:
        isec_ac = pre["il_sec_a"] - pre["il_sec_a"].mean()
        i_sec_rms = float(np.sqrt(np.mean(isec_ac**2)))
        i_sec_pp = float(isec_ac.max() - isec_ac.min())
        i_sec_tr_pk = float(up["il_sec_a"].abs().max())
    else:
        i_sec_rms = 0.0
        i_sec_pp = 0.0
        i_sec_tr_pk = 0.0

    return {
        "v_nom_v": float(v_nom),
        "droop_mv": float(droop_mv),
        "overshoot_mv": float(overshoot_mv),
        "il_pri_pp_a": float(il_pp),
        "i_sec_rms_a": i_sec_rms,
        "i_sec_pp_a": i_sec_pp,
        "i_sec_tr_pk_a": i_sec_tr_pk,
    }


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    SPICE_DIR.mkdir(parents=True, exist_ok=True)

    # 1/4-scale Cout (for 4 phases out of 16):
    # Arch A & C: 140/4 = 35 MLCCs * 65uF = 2.275 mF, ESR = 2.5m / 35 = 0.0714 mOhm
    # Arch B: 180/4 = 45 MLCCs * 65uF = 2.925 mF, ESR = 2.5m / 45 = 0.0556 mOhm
    # Arch D (TLVR): 80/4 = 20 MLCCs * 65uF = 1.300 mF, ESR = 2.5m / 20 = 0.125 mOhm
    cases = [
        dict(
            key="arch_a",
            label="A: Two-Stage (12V->1V Buck)",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.36,
            fsw_khz=500.0,
            c_out_mf=2.275,
            esr_out_mohm=0.0714,
            tlvr=False,
            r_source_mohm=2.5,
        ),
        dict(
            key="arch_b",
            label="B: Direct 48V->1V Buck",
            vin_stage2=48.0,
            l_ph_nh=150.0,
            dcr_mohm=0.36,
            fsw_khz=300.0,
            c_out_mf=2.925,
            esr_out_mohm=0.0556,
            tlvr=False,
            r_source_mohm=5.0,
        ),
        dict(
            key="arch_c",
            label="C: Hybrid 4:1 SC-Buck",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.36,
            fsw_khz=500.0,
            c_out_mf=2.275,
            esr_out_mohm=0.0714,
            tlvr=False,
            r_source_mohm=3.5,  # 4:1 SC output impedance R_FSL
        ),
        dict(
            key="arch_d_lc120",
            label="D: Hybrid SC+TLVR (Lc=120nH)",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.46,
            fsw_khz=500.0,
            c_out_mf=1.300,
            esr_out_mohm=0.125,
            tlvr=True,
            lc_nh=120.0,
            r_source_mohm=3.5,
        ),
        # Gap 2 Lc sweep in ngspice (at identical Cout=1.300 mF to show Lc effect directly)
        dict(
            key="arch_d_lc40",
            label="D: Hybrid SC+TLVR (Lc=40nH)",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.46,
            fsw_khz=500.0,
            c_out_mf=1.300,
            esr_out_mohm=0.125,
            tlvr=True,
            lc_nh=40.0,
            r_source_mohm=3.5,
        ),
        dict(
            key="arch_d_lc80",
            label="D: Hybrid SC+TLVR (Lc=80nH)",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.46,
            fsw_khz=500.0,
            c_out_mf=1.300,
            esr_out_mohm=0.125,
            tlvr=True,
            lc_nh=80.0,
            r_source_mohm=3.5,
        ),
        dict(
            key="arch_d_lc200",
            label="D: Hybrid SC+TLVR (Lc=200nH)",
            vin_stage2=12.0,
            l_ph_nh=120.0,
            dcr_mohm=0.46,
            fsw_khz=500.0,
            c_out_mf=1.300,
            esr_out_mohm=0.125,
            tlvr=True,
            lc_nh=200.0,
            r_source_mohm=3.5,
        ),
    ]

    summary_rows = []
    for c in cases:
        key = c["key"]
        cir_path = SPICE_DIR / f"{key}.cir"
        raw_out = RESULTS_DIR / f"spice_raw_{key}.txt"
        netlist = build_multiphase_netlist(
            title=c["label"],
            vin_stage2=c["vin_stage2"],
            l_ph_nh=c["l_ph_nh"],
            dcr_mohm=c["dcr_mohm"],
            fsw_khz=c["fsw_khz"],
            c_out_mf=c["c_out_mf"],
            esr_out_mohm=c["esr_out_mohm"],
            out_csv=raw_out,
            tlvr=c["tlvr"],
            lc_nh=c.get("lc_nh", 120.0),
            r_source_mohm=c["r_source_mohm"],
        )
        cir_path.write_text(netlist)
        print(f"Running ngspice: {cir_path.name} ...")
        run_netlist(cir_path)
        df = parse_wrdata(raw_out, c["tlvr"])
        # Save clean CSV for plotting (downsampled slightly if huge)
        clean_csv = RESULTS_DIR / f"spice_wf_{key}.csv"
        df.to_csv(clean_csv, index=False)
        metrics = analyze_waveform(df, c["tlvr"])
        row = {"key": key, "label": c["label"], "lc_nh": c.get("lc_nh", np.nan), "c_out_slice_mf": c["c_out_mf"], **metrics}
        summary_rows.append(row)
        print(
            f"  -> Droop={metrics['droop_mv']:5.1f} mV | Overshoot={metrics['overshoot_mv']:5.1f} mV | "
            f"dIL_pri={metrics['il_pri_pp_a']:5.1f} A | Isec_rms={metrics['i_sec_rms_a']:4.2f} A (pp={metrics['i_sec_pp_a']:4.1f} A)"
        )

    sum_df = pd.DataFrame(summary_rows)
    sum_df.to_csv(RESULTS_DIR / "spice_transient_summary.csv", index=False)
    print(f"\nSaved {RESULTS_DIR / 'spice_transient_summary.csv'}")


if __name__ == "__main__":
    main()
