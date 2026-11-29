"""Architecture D: Hybrid 4:1 Soft-Charging SC Front-End + 16-Phase TLVR Output Stage (Gap 2 Focus)."""

import math
from .common import LossBreakdown, ArchResult, analytical_droop_v


def size_tlvr_output_caps(params, l_eq_tr_h, n_pol, v_mid, vout, fsw_pol):
    """Find minimum number of 100uF MLCCs needed to satisfy droop <= droop_limit_v."""
    sys_p = params["system"]
    c_out = params["passives"]["mlcc_out_100uf"]
    delta_i = sys_p["iout_rated_a"] * (sys_p["load_step_end_frac"] - sys_p["load_step_start_frac"])
    droop_lim = sys_p["droop_limit_v"]

    for n_c in range(20, 260, 2):
        c_tot = n_c * c_out["c_eff_1v_f"]
        esr_tot = c_out["esr_ohm"] / n_c
        dv = analytical_droop_v(delta_i, l_eq_tr_h, n_pol, v_mid, vout, c_tot, esr_tot, fsw_pol)
        if dv <= droop_lim:
            return n_c, dv
    return 260, dv


def evaluate_arch_d(
    params,
    iout_a=None,
    vin_v=None,
    vout_v=None,
    fsw_pol_hz=None,
    n_phases_pol=None,
    vin_ripple_pp_v=None,
    lc_h=None,
    coupling_k=None,
    auto_size_cout=False,
):
    sys_p = params["system"]
    arch = params["architectures"]["arch_d_hybrid_sc_tlvr"]
    sc_fet = params["devices"]["sc_frontend_fet"]
    sps = params["devices"]["ti_csd95490q5mc"]
    tlvr = params["passives"]["eaton_tl1212v2_r120"]
    lc_ind = params["passives"]["tlvr_lc_inductor"]
    c_in = params["passives"]["mlcc_in_10uf_100v"]
    c_fly = params["passives"]["mlcc_fly_22uf"]
    c_out = params["passives"]["mlcc_out_100uf"]

    vin = vin_v if vin_v is not None else sys_p["vin_nom_v"]
    vout = vout_v if vout_v is not None else sys_p["vout_v"]
    iout = iout_a if iout_a is not None else sys_p["iout_rated_a"]
    m_sc = arch["sc_ratio"]
    n_sc_mod = arch["n_sc_modules"]
    fsw_sc = arch["fsw_sc_hz"]
    n_pol = n_phases_pol if n_phases_pol is not None else arch["n_phases_pol"]
    n_grp = max(2, n_pol // arch["n_tlvr_groups"])
    n_loops = max(1, n_pol // n_grp)
    fsw_pol = fsw_pol_hz if fsw_pol_hz is not None else arch["fsw_pol_hz"]
    v_rip = vin_ripple_pp_v if vin_ripple_pp_v is not None else sys_p["vin_ripple_pp_v"]
    lc = lc_h if lc_h is not None else arch["lc_h"]
    k = coupling_k if coupling_k is not None else tlvr["coupling_k"]

    pout = vout * iout
    v_mid = vin / m_sc
    v_mid_sw = (vin + 0.5 * v_rip) / m_sc

    # =========================================================================
    # TLVR MAGNETICS & CIRCULATING CURRENT PHYSICS (TI SLUP413 / Fard 2023)
    # =========================================================================
    d2 = vout / v_mid
    i_ph2 = iout / n_pol
    l_pri = tlvr["inductance_pri_h"]
    l_m = k * l_pri
    l_k = (1.0 - k) * l_pri  # per-winding leakage

    # Equivalent per-phase transient inductance when all N_grp phases slew together
    l_eq_tr = 1.0 / (1.0 / l_m + 1.0 / (l_k + lc / n_grp))

    # Magnetizing ripple (same volt-seconds as discrete inductor)
    di_m = (v_mid - vout) * d2 / (l_m * fsw_pol)

    # Secondary-loop circulating current at N_grp * fsw_pol (for D < 1/N_grp)
    l_loop = lc + n_grp * (2.0 * l_k)
    d_eff = min(n_grp * d2, 0.95)
    di_sec_pp = (v_mid * (1.0 - d_eff) * d2) / (l_loop * fsw_pol)
    i_sec_rms = di_sec_pp / math.sqrt(12.0)

    # Total primary phase ripple (magnetizing + coupled secondary circulating ripple)
    di_pri_pp = di_m + di_sec_pp
    i_pri_ac_rms = math.sqrt((di_m**2) / 12.0 + i_sec_rms**2)

    i_rms_hs2 = math.sqrt(d2 * (i_ph2**2 + i_pri_ac_rms**2))
    i_rms_ls2 = math.sqrt((1.0 - d2) * (i_ph2**2 + i_pri_ac_rms**2))

    rds_hs2 = sps["rds_hs_25c_ohm"] * sps["rds_temp_coeff"]
    rds_ls2 = sps["rds_ls_25c_ohm"] * sps["rds_temp_coeff"]
    p2_cond = n_pol * (i_rms_hs2**2 * rds_hs2 + i_rms_ls2**2 * rds_ls2)

    # Turn-off current increases with higher TLVR ripple!
    i_on2 = max(i_ph2 - 0.5 * di_pri_pp, 0.0)
    i_off2 = i_ph2 + 0.5 * di_pri_pp
    p2_sw = n_pol * (
        0.5 * v_mid_sw * (i_on2 * sps["t_rise_s"] + i_off2 * sps["t_fall_s"]) * fsw_pol
        + 0.5 * sps["coss_sw_f"] * (v_mid_sw**2) * fsw_pol
        + sps["qrr_c"] * v_mid_sw * fsw_pol
    )
    p2_gate = n_pol * sps["qg_total_c"] * sps["vdrv_v"] * fsw_pol
    p2_dead = n_pol * 2.0 * sps["v_sd_body_v"] * i_ph2 * sps["t_dead_s"] * fsw_pol

    # Primary + Secondary + Lc copper losses
    dcr_pri = tlvr["dcr_pri_20c_ohm"] * tlvr["dcr_temp_coeff"]
    dcr_sec = tlvr["dcr_sec_20c_ohm"] * tlvr["dcr_temp_coeff"]
    rac_pri = dcr_pri * tlvr["rac_factor_500khz"] * math.sqrt(fsw_pol / 500e3)
    rac_sec = dcr_sec * tlvr["rac_factor_500khz"] * math.sqrt((n_grp * fsw_pol) / 500e3)
    dcr_lc = lc_ind["dcr_25c_ohm"] * lc_ind["dcr_temp_coeff"] * (lc / lc_ind["inductance_nom_h"]) ** 0.5
    rac_lc = dcr_lc * 2.0 * math.sqrt((n_grp * fsw_pol) / 500e3)

    p2_ind_cu_pri = n_pol * (i_ph2**2 * dcr_pri + i_pri_ac_rms**2 * rac_pri)
    p2_ind_cu_sec = n_pol * (i_sec_rms**2 * rac_sec)
    p2_ind_cu_lc = n_loops * (i_sec_rms**2 * rac_lc)
    p2_ind_cu = p2_ind_cu_pri + p2_ind_cu_sec + p2_ind_cu_lc

    # Core loss in TLVR transformers + Lc core loss
    b_ref2 = (12.0 - 1.0) * (1.0 / 12.0) / (120e-9 * 500e3)
    b_ratio2 = di_m / b_ref2
    p2_core_tlvr = n_pol * tlvr["core_loss_coeff_w"] * ((fsw_pol / 500e3) ** tlvr["core_alpha"]) * (b_ratio2 ** tlvr["core_beta"])
    # Lc core loss scales with secondary loop frequency (N_grp * fsw) and flux swing (Lc * di_sec_pp)
    p2_core_lc = n_loops * 0.06 * ((n_grp * fsw_pol / 2.0e6) ** 1.6) * ((lc * di_sec_pp / (120e-9 * 8.4)) ** 2.3)
    p2_ind_core = p2_core_tlvr + p2_core_lc

    # Output capacitance sizing (either fixed nominal or auto-sized for Gap 2 Lc sweep)
    if auto_size_cout:
        n_c_out, droop_v = size_tlvr_output_caps(params, l_eq_tr, n_pol, v_mid, vout, fsw_pol)
    else:
        n_c_out = arch["n_cap_out"]
        delta_i = sys_p["iout_rated_a"] * (sys_p["load_step_end_frac"] - sys_p["load_step_start_frac"])
        droop_v = analytical_droop_v(
            delta_i, l_eq_tr, n_pol, v_mid, vout, n_c_out * c_out["c_eff_1v_f"], c_out["esr_ohm"] / n_c_out, fsw_pol
        )

    esr_out_tot = c_out["esr_ohm"] / n_c_out
    k_cancel = max(0.15, 1.0 / math.sqrt(n_pol))
    i_cout_rms = i_pri_ac_rms * math.sqrt(n_pol) * k_cancel
    p2_cap_out = (i_cout_rms**2) * esr_out_tot

    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_ind_cu + p2_ind_core + p2_cap_out
    p_mid = pout + p2_loss
    i_mid = p_mid / v_mid

    # =========================================================================
    # 4:1 SOFT-CHARGING DICKSON SC FRONT-END (Identical structure to Arch C)
    # =========================================================================
    n_sw_per_cell = m_sc + 4
    n_cfly_per_cell = m_sc - 1
    i_mod_out = i_mid / n_sc_mod
    rds_sc = sc_fet["rds_on_25c_ohm"] * sc_fet["rds_temp_coeff"]

    p1_cond = n_sc_mod * (
        4.0 * 0.5 * ((i_mod_out / m_sc) ** 2) * rds_sc
        + 4.0 * 0.5 * ((i_mod_out / 2.0) ** 2) * rds_sc
    )
    esr_cfly_each = c_fly["esr_ohm"] / arch["n_cfly_per_cap"]
    p1_cfly_esr = n_sc_mod * n_cfly_per_cell * ((i_mod_out / 2.0) ** 2) * esr_cfly_each

    n_c_in = arch["n_cap_in"]
    esr_in_tot = c_in["esr_ohm"] / n_c_in
    i_cin_rms = (i_mid / m_sc) * 0.5 / math.sqrt(n_sc_mod)
    p1_cap_in = (i_cin_rms**2) * esr_in_tot

    v_blk_avg = 1.5 * v_mid
    p1_sw = n_sc_mod * n_sw_per_cell * 0.5 * sc_fet["coss_tr_f"] * (v_blk_avg**2) * fsw_sc
    p1_gate = n_sc_mod * n_sw_per_cell * sc_fet["qg_c"] * sc_fet["vdrv_v"] * fsw_sc
    p1_dead = n_sc_mod * n_sw_per_cell * sc_fet["v_sd_rev_v"] * (i_mod_out / 2.0) * sc_fet["t_dead_s"] * fsw_sc

    losses = LossBreakdown(
        conduction_w=p1_cond + p2_cond,
        switching_w=p1_sw + p2_sw,
        gate_drive_w=p1_gate + p2_gate,
        inductor_copper_w=p2_ind_cu,
        inductor_core_w=p2_ind_core,
        capacitor_esr_w=p1_cap_in + p1_cfly_esr + p2_cap_out,
        dead_time_w=p1_dead + p2_dead,
    )
    pin = pout + losses.total_w
    eta = pout / pin if pin > 0 else 0.0

    # =========================================================================
    # BOARD AREA & POWER DENSITY (Includes Lc inductors, saves Cout MLCCs!)
    # =========================================================================
    area_sc_fets = n_sc_mod * n_sw_per_cell * (sc_fet["pkg_l_mm"] * sc_fet["pkg_w_mm"])
    area_cfly = n_sc_mod * n_cfly_per_cell * arch["n_cfly_per_cap"] * (c_fly["pkg_l_mm"] * c_fly["pkg_w_mm"])
    area_pol_sps = n_pol * (sps["pkg_l_mm"] * sps["pkg_w_mm"])
    area_tlvr_inds = n_pol * (tlvr["pkg_l_mm"] * tlvr["pkg_w_mm"])
    area_lc_inds = n_loops * (lc_ind["pkg_l_mm"] * lc_ind["pkg_w_mm"])
    area_caps = (
        n_c_in * (c_in["pkg_l_mm"] * c_in["pkg_w_mm"])
        + n_c_out * (c_out["pkg_l_mm"] * c_out["pkg_w_mm"])
    )
    board_area_mm2 = (area_sc_fets + area_cfly + area_pol_sps + area_tlvr_inds + area_lc_inds + area_caps) * sys_p["pcb_area_overhead_factor"]
    power_density_w_per_cm2 = (sys_p["vout_v"] * sys_p["iout_rated_a"]) / (board_area_mm2 / 100.0)

    t_amb = sys_p["t_ambient_c"]
    p_per_sps = (p2_cond + p2_sw + p2_gate + p2_dead) / n_pol
    tj_sps = t_amb + p_per_sps * sps["rtheta_ja_eff_c_per_w"]
    p_sc_hot = 0.5 * ((i_mod_out / 2.0) ** 2) * rds_sc + (p1_sw + p1_gate + p1_dead) / (n_sc_mod * n_sw_per_cell)
    tj_sc = t_amb + p_sc_hot * sc_fet["rtheta_ja_eff_c_per_w"]
    tj_max = max(tj_sps, tj_sc)

    return ArchResult(
        arch_id="arch_d",
        arch_name=arch["short_name"],
        vin_v=vin,
        vout_v=vout,
        iout_a=iout,
        pout_w=pout,
        pin_w=pin,
        efficiency=eta,
        losses=losses,
        board_area_mm2=board_area_mm2,
        power_density_w_per_cm2=power_density_w_per_cm2,
        tj_max_c=tj_max,
        tj_detail={"tj_pol_sps_c": tj_sps, "tj_sc_fet_c": tj_sc},
        l_eq_transient_nh=l_eq_tr * 1e9,
        n_cap_out=n_c_out,
        droop_analytical_mv=droop_v * 1e3,
        extra={
            "lc_nh": lc * 1e9,
            "i_sec_rms_a": i_sec_rms,
            "di_sec_pp_a": di_sec_pp,
            "di_pri_pp_a": di_pri_pp,
            "p_tlvr_circ_loss_w": p2_ind_cu_sec + p2_ind_cu_lc + p2_core_lc,
            "cout_area_mm2": n_c_out * (c_out["pkg_l_mm"] * c_out["pkg_w_mm"]) * sys_p["pcb_area_overhead_factor"],
        },
    )
