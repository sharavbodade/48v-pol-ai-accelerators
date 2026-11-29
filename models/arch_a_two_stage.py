"""Architecture A: Two-Stage 48V->12V Non-Isolated GaN Buck IBC + 12V->1V 16-Phase NexFET Buck."""

import math
from .common import LossBreakdown, ArchResult, analytical_droop_v


def evaluate_arch_a(
    params,
    iout_a=None,
    vin_v=None,
    vout_v=None,
    fsw_pol_hz=None,
    n_phases_pol=None,
    vin_ripple_pp_v=None,
):
    sys_p = params["system"]
    arch = params["architectures"]["arch_a_two_stage"]
    gan = params["devices"]["ti_lmg3100r017"]
    sps = params["devices"]["ti_csd95490q5mc"]
    ind_ibc = params["passives"]["ibc_inductor"]
    ind_pol = params["passives"]["coilcraft_slr1075_121"]
    c_in = params["passives"]["mlcc_in_10uf_100v"]
    c_bus = params["passives"]["mlcc_fly_22uf"]
    c_out = params["passives"]["mlcc_out_100uf"]

    vin = vin_v if vin_v is not None else sys_p["vin_nom_v"]
    vout = vout_v if vout_v is not None else sys_p["vout_v"]
    iout = iout_a if iout_a is not None else sys_p["iout_rated_a"]
    v_bus = arch["v_bus_v"]
    n_ibc = arch["n_phases_ibc"]
    fsw_ibc = arch["fsw_ibc_hz"]
    n_pol = n_phases_pol if n_phases_pol is not None else arch["n_phases_pol"]
    fsw_pol = fsw_pol_hz if fsw_pol_hz is not None else arch["fsw_pol_hz"]
    v_rip = vin_ripple_pp_v if vin_ripple_pp_v is not None else sys_p["vin_ripple_pp_v"]

    pout = vout * iout

    # =========================================================================
    # STAGE 2: 12V -> 1.0V N-Phase Synchronous Buck (TI CSD95490Q5MC + SLR1075)
    # =========================================================================
    d2 = vout / v_bus
    i_ph2 = iout / n_pol
    l2 = ind_pol["inductance_h"]
    di_l2 = (v_bus - vout) * d2 / (l2 * fsw_pol)

    i_rms_hs2 = math.sqrt(d2 * (i_ph2**2 + (di_l2**2) / 12.0))
    i_rms_ls2 = math.sqrt((1.0 - d2) * (i_ph2**2 + (di_l2**2) / 12.0))
    i_rms_l2_ac = di_l2 / math.sqrt(12.0)

    rds_hs2 = sps["rds_hs_25c_ohm"] * sps["rds_temp_coeff"]
    rds_ls2 = sps["rds_ls_25c_ohm"] * sps["rds_temp_coeff"]

    p2_cond = n_pol * (i_rms_hs2**2 * rds_hs2 + i_rms_ls2**2 * rds_ls2)

    i_on2 = max(i_ph2 - 0.5 * di_l2, 0.0)
    i_off2 = i_ph2 + 0.5 * di_l2
    p2_sw_vi = n_pol * 0.5 * v_bus * (i_on2 * sps["t_rise_s"] + i_off2 * sps["t_fall_s"]) * fsw_pol
    p2_coss = n_pol * 0.5 * sps["coss_sw_f"] * (v_bus**2) * fsw_pol
    p2_qrr = n_pol * sps["qrr_c"] * v_bus * fsw_pol
    p2_sw = p2_sw_vi + p2_coss + p2_qrr

    p2_gate = n_pol * sps["qg_total_c"] * sps["vdrv_v"] * fsw_pol
    p2_dead = n_pol * 2.0 * sps["v_sd_body_v"] * i_ph2 * sps["t_dead_s"] * fsw_pol

    dcr2 = ind_pol["dcr_25c_ohm"] * ind_pol["dcr_temp_coeff"]
    rac2 = dcr2 * ind_pol["rac_factor_500khz"] * math.sqrt(fsw_pol / 500e3)
    p2_ind_cu = n_pol * (i_ph2**2 * dcr2 + i_rms_l2_ac**2 * rac2)

    # Steinmetz scaling relative to 500kHz, 12V->1V baseline
    b_ratio2 = (di_l2 / ((12.0 - 1.0) * (1.0 / 12.0) / (120e-9 * 500e3)))
    p2_ind_core = n_pol * ind_pol["core_loss_coeff_w"] * ((fsw_pol / 500e3) ** ind_pol["core_alpha"]) * (b_ratio2 ** ind_pol["core_beta"])

    # Output capacitor ESR loss (interleaved ripple cancellation factor)
    n_c_out = arch["n_cap_out"]
    esr_out_tot = c_out["esr_ohm"] / n_c_out
    k_cancel = max(0.15, 1.0 / math.sqrt(n_pol))  # Interleaved cancellation
    i_cout_rms = (di_l2 / math.sqrt(12.0)) * math.sqrt(n_pol) * k_cancel
    p2_cap_out = (i_cout_rms**2) * esr_out_tot

    # Bus capacitor (12V) ESR loss
    n_c_bus = arch["n_cap_bus"]
    esr_bus_tot = c_bus["esr_ohm"] / n_c_bus
    i_cbus_rms = iout * math.sqrt(max(d2 * (1.0 - d2), 1e-6)) / math.sqrt(n_pol)
    p2_cap_bus = (i_cbus_rms**2) * esr_bus_tot

    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_ind_cu + p2_ind_core + p2_cap_out + p2_cap_bus
    p_bus = pout + p2_loss
    i_bus = p_bus / v_bus

    # =========================================================================
    # STAGE 1: 48V -> 12V 2-Phase Regulated GaN Buck IBC (TI LMG3100R017)
    # =========================================================================
    d1 = v_bus / vin
    i_ph1 = i_bus / n_ibc
    l1 = ind_ibc["inductance_h"]
    # Input ripple slightly increases peak voltage stress on switching loss
    vin_eff_sw = vin + 0.5 * v_rip
    di_l1 = (vin - v_bus) * d1 / (l1 * fsw_ibc)

    i_rms_hs1 = math.sqrt(d1 * (i_ph1**2 + (di_l1**2) / 12.0))
    i_rms_ls1 = math.sqrt((1.0 - d1) * (i_ph1**2 + (di_l1**2) / 12.0))
    i_rms_l1_ac = di_l1 / math.sqrt(12.0)

    rds_gan = gan["rds_on_25c_ohm"] * gan["rds_temp_coeff"]
    p1_cond = n_ibc * (i_rms_hs1**2 + i_rms_ls1**2) * rds_gan

    i_on1 = max(i_ph1 - 0.5 * di_l1, 0.0)
    i_off1 = i_ph1 + 0.5 * di_l1
    p1_sw_vi = n_ibc * 0.5 * vin_eff_sw * (i_on1 * gan["t_rise_s"] + i_off1 * gan["t_fall_s"]) * fsw_ibc
    p1_coss = n_ibc * 0.5 * (2.0 * gan["coss_tr_f"]) * (vin_eff_sw**2) * fsw_ibc
    p1_sw = p1_sw_vi + p1_coss

    p1_gate = n_ibc * 2.0 * gan["qg_c"] * gan["vdrv_v"] * fsw_ibc
    p1_dead = n_ibc * 2.0 * gan["v_sd_rev_v"] * i_ph1 * gan["t_dead_s"] * fsw_ibc

    dcr1 = ind_ibc["dcr_25c_ohm"] * ind_ibc["dcr_temp_coeff"]
    p1_ind_cu = n_ibc * (i_ph1**2 * dcr1 + i_rms_l1_ac**2 * dcr1 * 2.0)
    p1_ind_core = n_ibc * ind_ibc["core_loss_w_per_ph"] * ((vin / 48.0) ** 2.0)

    n_c_in = arch["n_cap_in"]
    esr_in_tot = c_in["esr_ohm"] / n_c_in
    i_cin_rms = i_bus * math.sqrt(max(d1 * (1.0 - d1), 1e-6)) / math.sqrt(n_ibc)
    p1_cap_in = (i_cin_rms**2) * esr_in_tot

    losses = LossBreakdown(
        conduction_w=p1_cond + p2_cond,
        switching_w=p1_sw + p2_sw,
        gate_drive_w=p1_gate + p2_gate,
        inductor_copper_w=p1_ind_cu + p2_ind_cu,
        inductor_core_w=p1_ind_core + p2_ind_core,
        capacitor_esr_w=p1_cap_in + p2_cap_bus + p2_cap_out,
        dead_time_w=p1_dead + p2_dead,
    )
    pin = pout + losses.total_w
    eta = pout / pin if pin > 0 else 0.0

    # =========================================================================
    # BOARD AREA & POWER DENSITY (Datasheet packages * PCB overhead factor)
    # =========================================================================
    area_ibc_fets = n_ibc * 2 * (gan["pkg_l_mm"] * gan["pkg_w_mm"])
    area_ibc_inds = n_ibc * (ind_ibc["pkg_l_mm"] * ind_ibc["pkg_w_mm"])
    area_pol_sps = n_pol * (sps["pkg_l_mm"] * sps["pkg_w_mm"])
    area_pol_inds = n_pol * (ind_pol["pkg_l_mm"] * ind_pol["pkg_w_mm"])
    area_caps = (
        n_c_in * (c_in["pkg_l_mm"] * c_in["pkg_w_mm"])
        + n_c_bus * (c_bus["pkg_l_mm"] * c_bus["pkg_w_mm"])
        + n_c_out * (c_out["pkg_l_mm"] * c_out["pkg_w_mm"])
    )
    area_raw = area_ibc_fets + area_ibc_inds + area_pol_sps + area_pol_inds + area_caps
    board_area_mm2 = area_raw * sys_p["pcb_area_overhead_factor"]
    power_density_w_per_cm2 = (sys_p["vout_v"] * sys_p["iout_rated_a"]) / (board_area_mm2 / 100.0)

    # =========================================================================
    # THERMAL ESTIMATE (Junction Temp per hottest semiconductor package)
    # =========================================================================
    t_amb = sys_p["t_ambient_c"]
    p_per_sps = (p2_cond + p2_sw + p2_gate + p2_dead) / n_pol
    tj_sps = t_amb + p_per_sps * sps["rtheta_ja_eff_c_per_w"]

    # Stage-1 IBC has 2 FETs per phase (HS + LS); LS carries ~(1-D1) conduction, HS carries switching
    p_per_gan_hs = (p1_cond * d1 + p1_sw + 0.5 * p1_gate) / n_ibc
    p_per_gan_ls = (p1_cond * (1.0 - d1) + p1_dead + 0.5 * p1_gate) / n_ibc
    tj_gan_ibc = t_amb + max(p_per_gan_hs, p_per_gan_ls) * gan["rtheta_ja_eff_c_per_w"]
    tj_max = max(tj_sps, tj_gan_ibc)

    # =========================================================================
    # ANALYTICAL TRANSIENT DROOP (0 -> 70% load step)
    # =========================================================================
    delta_i = sys_p["iout_rated_a"] * (sys_p["load_step_end_frac"] - sys_p["load_step_start_frac"])
    c_out_tot = n_c_out * c_out["c_eff_1v_f"]
    droop_v = analytical_droop_v(delta_i, l2, n_pol, v_bus, vout, c_out_tot, esr_out_tot, fsw_pol)

    return ArchResult(
        arch_id="arch_a",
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
        tj_detail={"tj_pol_sps_c": tj_sps, "tj_ibc_gan_c": tj_gan_ibc},
        l_eq_transient_nh=l2 * 1e9,
        n_cap_out=n_c_out,
        droop_analytical_mv=droop_v * 1e3,
        extra={"eta_stage1_pct": 100.0 * p_bus / pin, "eta_stage2_pct": 100.0 * pout / p_bus, "di_l_pol_a": di_l2},
    )
