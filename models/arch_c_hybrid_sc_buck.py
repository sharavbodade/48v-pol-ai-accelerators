"""Architecture C: Hybrid 4:1 Soft-Charging Dickson SC Front-End + 16-Phase Regulated Buck."""

import math
from .common import LossBreakdown, ArchResult, analytical_droop_v


def evaluate_arch_c(
    params,
    iout_a=None,
    vin_v=None,
    vout_v=None,
    fsw_pol_hz=None,
    n_phases_pol=None,
    vin_ripple_pp_v=None,
    sc_ratio=None,
):
    sys_p = params["system"]
    arch = params["architectures"]["arch_c_hybrid_sc_buck"]
    sc_fet = params["devices"]["sc_frontend_fet"]
    sps = params["devices"]["ti_csd95490q5mc"]
    ind_pol = params["passives"]["coilcraft_slr1075_121"]
    c_in = params["passives"]["mlcc_in_10uf_100v"]
    c_fly = params["passives"]["mlcc_fly_22uf"]
    c_out = params["passives"]["mlcc_out_100uf"]

    vin = vin_v if vin_v is not None else sys_p["vin_nom_v"]
    vout = vout_v if vout_v is not None else sys_p["vout_v"]
    iout = iout_a if iout_a is not None else sys_p["iout_rated_a"]
    m_sc = sc_ratio if sc_ratio is not None else arch["sc_ratio"]
    n_sc_mod = arch["n_sc_modules"]
    fsw_sc = arch["fsw_sc_hz"]
    n_pol = n_phases_pol if n_phases_pol is not None else arch["n_phases_pol"]
    fsw_pol = fsw_pol_hz if fsw_pol_hz is not None else arch["fsw_pol_hz"]
    v_rip = vin_ripple_pp_v if vin_ripple_pp_v is not None else sys_p["vin_ripple_pp_v"]

    pout = vout * iout

    # Effective intermediate rail seen by the regulated buck stage (tracks Vin / M_sc)
    v_mid = vin / m_sc
    v_mid_sw = (vin + 0.5 * v_rip) / m_sc

    # =========================================================================
    # REGULATED BUCK OUTPUT STAGE (V_mid -> 1.0V, 16 phases)
    # =========================================================================
    d2 = vout / v_mid
    i_ph2 = iout / n_pol
    l2 = ind_pol["inductance_h"]
    di_l2 = (v_mid - vout) * d2 / (l2 * fsw_pol)

    i_rms_hs2 = math.sqrt(d2 * (i_ph2**2 + (di_l2**2) / 12.0))
    i_rms_ls2 = math.sqrt((1.0 - d2) * (i_ph2**2 + (di_l2**2) / 12.0))
    i_rms_l2_ac = di_l2 / math.sqrt(12.0)

    rds_hs2 = sps["rds_hs_25c_ohm"] * sps["rds_temp_coeff"]
    rds_ls2 = sps["rds_ls_25c_ohm"] * sps["rds_temp_coeff"]
    p2_cond = n_pol * (i_rms_hs2**2 * rds_hs2 + i_rms_ls2**2 * rds_ls2)

    i_on2 = max(i_ph2 - 0.5 * di_l2, 0.0)
    i_off2 = i_ph2 + 0.5 * di_l2
    p2_sw = n_pol * (
        0.5 * v_mid_sw * (i_on2 * sps["t_rise_s"] + i_off2 * sps["t_fall_s"]) * fsw_pol
        + 0.5 * sps["coss_sw_f"] * (v_mid_sw**2) * fsw_pol
        + sps["qrr_c"] * v_mid_sw * fsw_pol
    )
    p2_gate = n_pol * sps["qg_total_c"] * sps["vdrv_v"] * fsw_pol
    p2_dead = n_pol * 2.0 * sps["v_sd_body_v"] * i_ph2 * sps["t_dead_s"] * fsw_pol

    dcr2 = ind_pol["dcr_25c_ohm"] * ind_pol["dcr_temp_coeff"]
    rac2 = dcr2 * ind_pol["rac_factor_500khz"] * math.sqrt(fsw_pol / 500e3)
    p2_ind_cu = n_pol * (i_ph2**2 * dcr2 + i_rms_l2_ac**2 * rac2)

    b_ref2 = (12.0 - 1.0) * (1.0 / 12.0) / (120e-9 * 500e3)
    b_ratio2 = di_l2 / b_ref2
    p2_ind_core = n_pol * ind_pol["core_loss_coeff_w"] * ((fsw_pol / 500e3) ** ind_pol["core_alpha"]) * (b_ratio2 ** ind_pol["core_beta"])

    n_c_out = arch["n_cap_out"]
    esr_out_tot = c_out["esr_ohm"] / n_c_out
    k_cancel = max(0.15, 1.0 / math.sqrt(n_pol))
    i_cout_rms = (di_l2 / math.sqrt(12.0)) * math.sqrt(n_pol) * k_cancel
    p2_cap_out = (i_cout_rms**2) * esr_out_tot

    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_ind_cu + p2_ind_core + p2_cap_out
    p_mid = pout + p2_loss
    i_mid = p_mid / v_mid  # Total current delivered by the 4:1 Dickson SC front-end

    # =========================================================================
    # 4:1 SOFT-CHARGING DICKSON SC FRONT-END (N_sc_mod parallel cells)
    # Each 4:1 Dickson cell has (M_sc + 4) = 8 switches and (M_sc - 1) = 3 flying caps.
    # Inductive soft-charging eliminates 1/2*C*dV^2*f hard-charge loss; losses are
    # FSL conduction + flying-cap ESR + low-frequency Coss/gate/dead-time.
    # =========================================================================
    n_sw_per_cell = m_sc + 4  # 8 switches per 4:1 Dickson cell
    n_cfly_per_cell = m_sc - 1  # 3 flying capacitors per 4:1 Dickson cell
    i_mod_out = i_mid / n_sc_mod

    # In a 4:1 Dickson SC stage, each flying capacitor carries I_mod_out / 2 RMS in 2-phase soft-charging;
    # switch charge multipliers: 2 top switches carry I_in = I_mod_out/4 (50% duty -> I_rms = I_mod_out/(4*sqrt(0.5))),
    # remaining 6 switches carry I_mod_out/2 at 50% duty -> sum(a_i^2 / D_i) * R_on = R_FSL.
    rds_sc = sc_fet["rds_on_25c_ohm"] * sc_fet["rds_temp_coeff"]
    # Exact Dickson FSL equivalent output resistance per module:
    # Top 4 series switches carry I_mod_out/M_sc at 50% duty -> 4 * 2 * (1/M_sc)^2 = 8/M_sc^2
    # Bottom 4 ground-side switches carry I_mod_out/2 at 50% duty -> 4 * 2 * (1/4) ... wait:
    # For a 4:1 Dickson (4 phases/branches delivering I_mod_out total -> I_mod_out/4 per branch,
    # each switch conducts for 50% duty at I_mod_out/2 -> 2*(1/2)^2 + ...):
    # Using standard Seeman & Sanders (2008) Dickson R_FSL = 2 * R_on * (1 + (M_sc - 1)/M_sc^2) * 2
    # Let's use the explicit switch-by-switch sum for M_sc=4:
    # 4 upper switches @ I_mod_out/4 (D=0.5) + 4 lower switches @ I_mod_out/2 (D=0.5)
    p1_cond_per_mod = (
        4.0 * 0.5 * ((i_mod_out / m_sc) ** 2) * rds_sc
        + 4.0 * 0.5 * ((i_mod_out / 2.0) ** 2) * rds_sc
    )
    p1_cond = n_sc_mod * p1_cond_per_mod

    # Flying capacitor ESR loss (each of the 3 flying caps carries I_mod_out/2 RMS, soft-charged)
    esr_cfly_each = c_fly["esr_ohm"] / arch["n_cfly_per_cap"]
    p1_cfly_esr = n_sc_mod * n_cfly_per_cell * ((i_mod_out / 2.0) ** 2) * esr_cfly_each

    # Input capacitor ESR loss (48V side)
    n_c_in = arch["n_cap_in"]
    esr_in_tot = c_in["esr_ohm"] / n_c_in
    i_cin_rms = (i_mid / m_sc) * 0.5 / math.sqrt(n_sc_mod)
    p1_cap_in = (i_cin_rms**2) * esr_in_tot

    # Low-frequency SC switching (soft-charging -> zero V-I overlap, only Coss & gate & dead-time)
    # Blocking voltage per SC switch is ~V_mid (12V) for outer/bottom switches and 2*V_mid (24V) for inner switches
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
    # BOARD AREA & POWER DENSITY (No bulky IBC inductors!)
    # =========================================================================
    area_sc_fets = n_sc_mod * n_sw_per_cell * (sc_fet["pkg_l_mm"] * sc_fet["pkg_w_mm"])
    area_cfly = n_sc_mod * n_cfly_per_cell * arch["n_cfly_per_cap"] * (c_fly["pkg_l_mm"] * c_fly["pkg_w_mm"])
    area_pol_sps = n_pol * (sps["pkg_l_mm"] * sps["pkg_w_mm"])
    area_pol_inds = n_pol * (ind_pol["pkg_l_mm"] * ind_pol["pkg_w_mm"])
    area_caps = (
        n_c_in * (c_in["pkg_l_mm"] * c_in["pkg_w_mm"])
        + n_c_out * (c_out["pkg_l_mm"] * c_out["pkg_w_mm"])
    )
    board_area_mm2 = (area_sc_fets + area_cfly + area_pol_sps + area_pol_inds + area_caps) * sys_p["pcb_area_overhead_factor"]
    power_density_w_per_cm2 = (sys_p["vout_v"] * sys_p["iout_rated_a"]) / (board_area_mm2 / 100.0)

    # =========================================================================
    # THERMAL ESTIMATE
    # =========================================================================
    t_amb = sys_p["t_ambient_c"]
    p_per_sps = (p2_cond + p2_sw + p2_gate + p2_dead) / n_pol
    tj_sps = t_amb + p_per_sps * sps["rtheta_ja_eff_c_per_w"]

    # Hottest SC switch is one of the 4 lower switches carrying I_mod_out/2
    p_sc_hot = 0.5 * ((i_mod_out / 2.0) ** 2) * rds_sc + (p1_sw + p1_gate + p1_dead) / (n_sc_mod * n_sw_per_cell)
    tj_sc = t_amb + p_sc_hot * sc_fet["rtheta_ja_eff_c_per_w"]
    tj_max = max(tj_sps, tj_sc)

    # =========================================================================
    # ANALYTICAL TRANSIENT DROOP (Note: lower V_mid slows step-up slew rate!)
    # =========================================================================
    delta_i = sys_p["iout_rated_a"] * (sys_p["load_step_end_frac"] - sys_p["load_step_start_frac"])
    c_out_tot = n_c_out * c_out["c_eff_1v_f"]
    droop_v = analytical_droop_v(delta_i, l2, n_pol, v_mid, vout, c_out_tot, esr_out_tot, fsw_pol)

    return ArchResult(
        arch_id="arch_c",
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
        l_eq_transient_nh=l2 * 1e9,
        n_cap_out=n_c_out,
        droop_analytical_mv=droop_v * 1e3,
        extra={"v_mid_v": v_mid, "eta_sc_pct": 100.0 * p_mid / pin, "eta_pol_pct": 100.0 * pout / p_mid, "di_l_pol_a": di_l2},
    )
