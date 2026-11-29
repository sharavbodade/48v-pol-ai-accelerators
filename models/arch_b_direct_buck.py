"""Architecture B: Direct 48V->1.0V 16-Phase GaN Synchronous Buck (High Step-Down Ratio)."""

import math
from .common import LossBreakdown, ArchResult, analytical_droop_v


def evaluate_arch_b(
    params,
    iout_a=None,
    vin_v=None,
    vout_v=None,
    fsw_hz=None,
    n_phases=None,
    vin_ripple_pp_v=None,
):
    sys_p = params["system"]
    arch = params["architectures"]["arch_b_direct_buck"]
    gan = params["devices"]["ti_lmg3100r017"]
    ind = params["passives"]["coilcraft_slr1075_151"]
    c_in = params["passives"]["mlcc_in_10uf_100v"]
    c_out = params["passives"]["mlcc_out_100uf"]

    vin = vin_v if vin_v is not None else sys_p["vin_nom_v"]
    vout = vout_v if vout_v is not None else sys_p["vout_v"]
    iout = iout_a if iout_a is not None else sys_p["iout_rated_a"]
    n_ph = n_phases if n_phases is not None else arch["n_phases"]
    fsw = fsw_hz if fsw_hz is not None else arch["fsw_hz"]
    v_rip = vin_ripple_pp_v if vin_ripple_pp_v is not None else sys_p["vin_ripple_pp_v"]

    pout = vout * iout
    d = vout / vin
    i_ph = iout / n_ph
    l_ph = ind["inductance_h"]
    vin_eff_sw = vin + 0.5 * v_rip

    di_l = (vin - vout) * d / (l_ph * fsw)
    i_rms_hs = math.sqrt(d * (i_ph**2 + (di_l**2) / 12.0))
    i_rms_ls = math.sqrt((1.0 - d) * (i_ph**2 + (di_l**2) / 12.0))
    i_rms_l_ac = di_l / math.sqrt(12.0)

    rds_gan = gan["rds_on_25c_ohm"] * gan["rds_temp_coeff"]
    p_cond = n_ph * (i_rms_hs**2 + i_rms_ls**2) * rds_gan

    # Hard-switching at 48V dominates!
    i_on = max(i_ph - 0.5 * di_l, 0.0)
    i_off = i_ph + 0.5 * di_l
    p_sw_vi = n_ph * 0.5 * vin_eff_sw * (i_on * gan["t_rise_s"] + i_off * gan["t_fall_s"]) * fsw
    p_coss = n_ph * 0.5 * (2.0 * gan["coss_tr_f"]) * (vin_eff_sw**2) * fsw
    p_sw = p_sw_vi + p_coss

    p_gate = n_ph * 2.0 * gan["qg_c"] * gan["vdrv_v"] * fsw
    # GaN reverse conduction voltage drop (~2.2V) during dead time is severe at 50A/ph
    p_dead = n_ph * 2.0 * gan["v_sd_rev_v"] * i_ph * gan["t_dead_s"] * fsw

    dcr = ind["dcr_25c_ohm"] * ind["dcr_temp_coeff"]
    rac = dcr * ind["rac_factor_500khz"] * math.sqrt(fsw / 500e3)
    p_ind_cu = n_ph * (i_ph**2 * dcr + i_rms_l_ac**2 * rac)

    b_ref = (48.0 - 1.0) * (1.0 / 48.0) / (150e-9 * 300e3)
    b_ratio = di_l / b_ref
    p_ind_core = n_ph * ind["core_loss_coeff_w"] * ((fsw / 300e3) ** ind["core_alpha"]) * (b_ratio ** ind["core_beta"])

    n_c_in = arch["n_cap_in"]
    esr_in_tot = c_in["esr_ohm"] / n_c_in
    i_cin_rms = iout * math.sqrt(max(d * (1.0 - d), 1e-6)) / math.sqrt(n_ph)
    p_cap_in = (i_cin_rms**2) * esr_in_tot

    n_c_out = arch["n_cap_out"]
    esr_out_tot = c_out["esr_ohm"] / n_c_out
    k_cancel = max(0.15, 1.0 / math.sqrt(n_ph))
    i_cout_rms = (di_l / math.sqrt(12.0)) * math.sqrt(n_ph) * k_cancel
    p_cap_out = (i_cout_rms**2) * esr_out_tot

    losses = LossBreakdown(
        conduction_w=p_cond,
        switching_w=p_sw,
        gate_drive_w=p_gate,
        inductor_copper_w=p_ind_cu,
        inductor_core_w=p_ind_core,
        capacitor_esr_w=p_cap_in + p_cap_out,
        dead_time_w=p_dead,
    )
    pin = pout + losses.total_w
    eta = pout / pin if pin > 0 else 0.0

    area_fets = n_ph * 2 * (gan["pkg_l_mm"] * gan["pkg_w_mm"])
    area_inds = n_ph * (ind["pkg_l_mm"] * ind["pkg_w_mm"])
    area_caps = (
        n_c_in * (c_in["pkg_l_mm"] * c_in["pkg_w_mm"])
        + n_c_out * (c_out["pkg_l_mm"] * c_out["pkg_w_mm"])
    )
    board_area_mm2 = (area_fets + area_inds + area_caps) * sys_p["pcb_area_overhead_factor"]
    power_density_w_per_cm2 = (sys_p["vout_v"] * sys_p["iout_rated_a"]) / (board_area_mm2 / 100.0)

    t_amb = sys_p["t_ambient_c"]
    p_hs_each = (p_cond * d + p_sw + 0.5 * p_gate) / n_ph
    p_ls_each = (p_cond * (1.0 - d) + p_dead + 0.5 * p_gate) / n_ph
    tj_hs = t_amb + p_hs_each * gan["rtheta_ja_eff_c_per_w"]
    tj_ls = t_amb + p_ls_each * gan["rtheta_ja_eff_c_per_w"]
    tj_max = max(tj_hs, tj_ls)

    delta_i = sys_p["iout_rated_a"] * (sys_p["load_step_end_frac"] - sys_p["load_step_start_frac"])
    c_out_tot = n_c_out * c_out["c_eff_1v_f"]
    droop_v = analytical_droop_v(delta_i, l_ph, n_ph, vin, vout, c_out_tot, esr_out_tot, fsw)

    return ArchResult(
        arch_id="arch_b",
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
        tj_detail={"tj_hs_gan_c": tj_hs, "tj_ls_gan_c": tj_ls},
        l_eq_transient_nh=l_ph * 1e9,
        n_cap_out=n_c_out,
        droop_analytical_mv=droop_v * 1e3,
        extra={"duty_cycle": d, "t_on_ns": (d / fsw) * 1e9, "di_l_a": di_l},
    )
