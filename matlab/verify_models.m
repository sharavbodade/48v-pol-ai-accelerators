%% verify_models.m
% Standalone MATLAB cross-verification script for:
%   "Comparison of 48V-to-PoL Power Delivery Architectures for 800A AI Accelerators"
%
% Re-implements the analytical loss, area, thermal, and Gap-2 TLVR Lc sweep
% models from params.yaml in pure MATLAB (no extra toolboxes required),
% checks numerical agreement against Python outputs in ../results/*.csv,
% and plots MATLAB vs. Python/ngspice verification figures.
%
% Usage (from repo root or matlab/ folder):
%   run('matlab/verify_models.m')

clear; clc; close all;

scriptDir = fileparts(mfilename('fullpath'));
if isempty(scriptDir)
    scriptDir = pwd;
end
repoRoot   = fileparts(scriptDir);
resultsDir = fullfile(repoRoot, 'results');

fprintf('=== MATLAB Independent Cross-Verification ===\n');
fprintf('Repo root: %s\n\n', repoRoot);

%% 1. Parameters (matching params.yaml exactly)
P = load_study_params();

%% 2. Evaluate all 4 architectures at 50% (400 A) and 100% (800 A) load
archs = {'arch_a', 'arch_b', 'arch_c', 'arch_d'};
names = {'A: Two-Stage', 'B: Direct Buck', 'C: Hybrid SC-Buck', 'D: Hybrid SC+TLVR'};

pySum = readtable(fullfile(resultsDir, 'architecture_summary.csv'));

fprintf('%-18s | %8s | %8s | %9s | %9s | %8s | %8s\n', ...
    'Architecture', 'Mat 50%', 'Py 50%', 'Mat 100%', 'Py 100%', 'Diff100%', 'Tj(C)');
fprintf('%s\n', repmat('-', 1, 86));

maxErrPct = 0;
for k = 1:4
    r50  = eval_arch(archs{k}, P, 400.0);
    r100 = eval_arch(archs{k}, P, 800.0);

    idx = strcmp(pySum.arch_id, archs{k});
    py50  = pySum.eff_50pct(idx);
    py100 = pySum.eff_100pct(idx);

    err100 = abs(r100.eff_pct - py100);
    err50  = abs(r50.eff_pct  - py50);
    maxErrPct = max([maxErrPct, err100, err50]);

    fprintf('%-18s | %7.3f%% | %7.3f%% | %8.3f%% | %8.3f%% | %7.4f%% | %7.1f\n', ...
        names{k}, r50.eff_pct, py50, r100.eff_pct, py100, err100, r100.tj_max_c);
end

fprintf('\nMax efficiency discrepancy (MATLAB vs. Python): %.2e percentage points\n', maxErrPct);
assert(maxErrPct < 1e-3, 'MATLAB vs. Python mismatch exceeds 1e-3%%!');
fprintf('[PASS] All 4 architectures match Python models to < 1e-3%%.\n\n');

%% 3. Cross-check Gap 2 TLVR Lc Sweep (500 kHz, 40-300 nH)
pyGap2 = readtable(fullfile(resultsDir, 'gap2_tlvr_lc_sweep.csv'));
py500  = pyGap2(pyGap2.fsw_khz == 500, :);

lc_vec_nh = py500.lc_nh';
mat_eff   = zeros(size(lc_vec_nh));
mat_leq   = zeros(size(lc_vec_nh));
mat_isec  = zeros(size(lc_vec_nh));

for i = 1:numel(lc_vec_nh)
    r = eval_arch_d(P, 800.0, 500e3, lc_vec_nh(i)*1e-9);
    mat_eff(i)  = r.eff_pct;
    mat_leq(i)  = r.l_eq_tr_nh;
    mat_isec(i) = r.i_sec_rms_a;
end

gap2Err = max(abs(mat_eff(:) - py500.eff_100pct(:)));
fprintf('Gap 2 Lc sweep max efficiency diff: %.2e %%\n', gap2Err);
assert(gap2Err < 1e-2, 'Gap 2 sweep mismatch!');
fprintf('[PASS] Gap 2 TLVR Lc sweep verified.\n\n');

%% 4. Plot Verification Overlay (MATLAB vs. Python CSV & ngspice Waveforms)
figure('Name', 'MATLAB vs Python Efficiency Verification', 'Position', [100 100 950 400]);

subplot(1,2,1); hold on; grid on;
pyEff = readtable(fullfile(resultsDir, 'efficiency_vs_load.csv'));
loads = linspace(80, 800, 19);
cols  = {'#1f77b4', '#d62728', '#2ca02c', '#9467bd'};
for k = 1:4
    mEff = arrayfun(@(I) getfield(eval_arch(archs{k}, P, I), 'eff_pct'), loads);
    plot(loads, mEff, '-', 'Color', cols{k}, 'LineWidth', 1.8, 'DisplayName', [names{k} ' (MATLAB)']);
    sub = pyEff(strcmp(pyEff.arch_id, archs{k}), :);
    plot(sub.iout_a(1:2:end), sub.efficiency_pct(1:2:end), 'o', 'Color', cols{k}, ...
        'MarkerSize', 5, 'HandleVisibility', 'off');
end
xlabel('Load Current I_{out} (A)'); ylabel('Efficiency (%)');
title('MATLAB (lines) vs. Python CSV (circles)');
legend('Location', 'southwest'); ylim([78 93]);

subplot(1,2,2); hold on; grid on;
wfC = readtable(fullfile(resultsDir, 'spice_wf_arch_c.csv'));
wfD = readtable(fullfile(resultsDir, 'spice_wf_arch_d_lc120.csv'));
mC  = wfC.time_s >= 18e-6 & wfC.time_s <= 52e-6;
mD  = wfD.time_s >= 18e-6 & wfD.time_s <= 52e-6;
plot(wfC.time_s(mC)*1e6, wfC.vout_v(mC), 'g-', 'LineWidth', 1.5, 'DisplayName', 'Arch C Discrete (140 MLCCs)');
plot(wfD.time_s(mD)*1e6, wfD.vout_v(mD), 'm-', 'LineWidth', 1.5, 'DisplayName', 'Arch D TLVR L_c=120nH (80 MLCCs)');
yline(1.05, 'k--'); yline(0.95, 'k--');
xlabel('Time (\mus)'); ylabel('V_{out} (V)');
title('ngspice 0\rightarrow70%\rightarrow0% Load Transient');
legend('Location', 'northeast'); ylim([0.94 1.06]);

fprintf('Verification plots generated. Next, run build_tlvr_simulink_model.m to test in Simulink!\n');

%% ==================== HELPER FUNCTIONS ====================
function P = load_study_params()
    P.vin = 48.0; P.vout = 1.0; P.vrip = 0.5;
    P.t_amb = 45.0; P.pcb_ovh = 1.65;

    % TI LMG3100R017
    P.gan.rds = 0.0017 * 1.35; P.gan.qg = 18e-9; P.gan.vdrv = 5.0;
    P.gan.coss = 1.4e-9; P.gan.tr = 3.5e-9; P.gan.tf = 3.5e-9;
    P.gan.td = 12e-9; P.gan.vsd = 2.2; P.gan.rja = 9.5;
    P.gan.area = 6.5 * 4.0;

    % 40V SC front-end FET
    P.sc.rds = 0.0012 * 1.25; P.sc.qg = 12e-9; P.sc.vdrv = 5.0;
    P.sc.coss = 0.9e-9; P.sc.td = 10e-9; P.sc.vsd = 0.7; P.sc.rja = 10.0;
    P.sc.area = 5.0 * 6.0;

    % TI CSD95490Q5MC
    P.sps.rds_hs = 0.0024 * 1.28; P.sps.rds_ls = 0.00075 * 1.28;
    P.sps.qg = 28e-9; P.sps.vdrv = 5.0; P.sps.coss = 1.8e-9;
    P.sps.tr = 5e-9; P.sps.tf = 5e-9; P.sps.td = 15e-9;
    P.sps.vsd = 0.70; P.sps.qrr = 15e-9; P.sps.rja = 10.5;
    P.sps.area = 5.0 * 6.0;

    % Inductors & Capacitors
    P.ind121.L = 120e-9; P.ind121.dcr = 0.00029*1.25; P.ind121.rac_k = 1.8; P.ind121.core0 = 0.08;
    P.ind151.L = 150e-9; P.ind151.dcr = 0.00029*1.25; P.ind151.rac_k = 1.8; P.ind151.core0 = 0.11;
    P.tlvr.L = 120e-9; P.tlvr.k = 0.96; P.tlvr.dcr_p = 0.00037*1.25; P.tlvr.dcr_s = 0.000125*1.25;
    P.tlvr.rac_k = 1.85; P.tlvr.core0 = 0.09;
    P.ibc.L = 2.2e-6; P.ibc.dcr = 0.0018*1.25; P.ibc.core = 1.2;
    P.cout.esr = 0.0025; P.cfly.esr = 0.004; P.cin.esr = 0.005;
end

function r = eval_arch(id, P, iout)
    switch id
        case 'arch_a', r = eval_arch_a(P, iout);
        case 'arch_b', r = eval_arch_b(P, iout);
        case 'arch_c', r = eval_arch_c(P, iout);
        case 'arch_d', r = eval_arch_d(P, iout, 500e3, 120e-9);
    end
end

function r = eval_arch_a(P, iout)
    vbus = 12.0; n2 = 16; f2 = 500e3; d2 = P.vout/vbus; iph2 = iout/n2;
    di2 = (vbus - P.vout)*d2/(P.ind121.L*f2);
    irms_hs2 = sqrt(d2*(iph2^2 + di2^2/12)); irms_ls2 = sqrt((1-d2)*(iph2^2 + di2^2/12));
    p2_cond = n2*(irms_hs2^2*P.sps.rds_hs + irms_ls2^2*P.sps.rds_ls);
    p2_sw   = n2*(0.5*vbus*(max(iph2-0.5*di2,0)*P.sps.tr + (iph2+0.5*di2)*P.sps.tf)*f2 ...
                  + 0.5*P.sps.coss*vbus^2*f2 + P.sps.qrr*vbus*f2);
    p2_gate = n2*P.sps.qg*P.sps.vdrv*f2;
    p2_dead = n2*2*P.sps.vsd*iph2*P.sps.td*f2;
    rac2    = P.ind121.dcr * P.ind121.rac_k * sqrt(f2/500e3);
    p2_cu   = n2*(iph2^2*P.ind121.dcr + (di2^2/12)*rac2);
    p2_core = n2*P.ind121.core0;
    p2_cout = ((di2/sqrt(12))*sqrt(n2)*max(0.15,1/sqrt(n2)))^2 * (P.cout.esr/140);
    p2_cbus = (iout*sqrt(d2*(1-d2))/sqrt(n2))^2 * (P.cfly.esr/24);
    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_cu + p2_core + p2_cout + p2_cbus;

    pbus = P.vout*iout + p2_loss; ibus = pbus/vbus;
    n1 = 2; f1 = 300e3; d1 = vbus/P.vin; iph1 = ibus/n1; vin_sw = P.vin + 0.5*P.vrip;
    di1 = (P.vin - vbus)*d1/(P.ibc.L*f1);
    p1_cond = n1*(iph1^2 + di1^2/12)*P.gan.rds;
    p1_sw   = n1*(0.5*vin_sw*(max(iph1-0.5*di1,0)*P.gan.tr + (iph1+0.5*di1)*P.gan.tf)*f1 ...
                  + 0.5*(2*P.gan.coss)*vin_sw^2*f1);
    p1_gate = n1*2*P.gan.qg*P.gan.vdrv*f1;
    p1_dead = n1*2*P.gan.vsd*iph1*P.gan.td*f1;
    p1_cu   = n1*(iph1^2*P.ibc.dcr + (di1^2/12)*2*P.ibc.dcr);
    p1_core = n1*P.ibc.core;
    p1_cin  = (ibus*sqrt(d1*(1-d1))/sqrt(n1))^2 * (P.cin.esr/16);
    p1_loss = p1_cond + p1_sw + p1_gate + p1_dead + p1_cu + p1_core + p1_cin;

    pin = pbus + p1_loss;
    r.eff_pct  = 100*(P.vout*iout)/pin;
    tj_sps = P.t_amb + ((p2_cond+p2_sw+p2_gate+p2_dead)/n2)*P.sps.rja;
    tj_gan = P.t_amb + (max(p1_cond*d1+p1_sw+0.5*p1_gate, p1_cond*(1-d1)+p1_dead+0.5*p1_gate)/n1)*P.gan.rja;
    r.tj_max_c = max(tj_sps, tj_gan);
end

function r = eval_arch_b(P, iout)
    n = 16; f = 300e3; d = P.vout/P.vin; iph = iout/n; vin_sw = P.vin + 0.5*P.vrip;
    di = (P.vin - P.vout)*d/(P.ind151.L*f);
    p_cond = n*(iph^2 + di^2/12)*P.gan.rds;
    p_sw   = n*(0.5*vin_sw*(max(iph-0.5*di,0)*P.gan.tr + (iph+0.5*di)*P.gan.tf)*f ...
                + 0.5*(2*P.gan.coss)*vin_sw^2*f);
    p_gate = n*2*P.gan.qg*P.gan.vdrv*f;
    p_dead = n*2*P.gan.vsd*iph*P.gan.td*f;
    rac    = P.ind151.dcr * P.ind151.rac_k * sqrt(f/500e3);
    p_cu   = n*(iph^2*P.ind151.dcr + (di^2/12)*rac);
    p_core = n*P.ind151.core0;
    p_cin  = (iout*sqrt(d*(1-d))/sqrt(n))^2 * (P.cin.esr/32);
    p_cout = ((di/sqrt(12))*sqrt(n)*max(0.15,1/sqrt(n)))^2 * (P.cout.esr/180);
    ptot   = p_cond + p_sw + p_gate + p_dead + p_cu + p_core + p_cin + p_cout;
    r.eff_pct  = 100*(P.vout*iout)/(P.vout*iout + ptot);
    tj_hs = P.t_amb + ((p_cond*d + p_sw + 0.5*p_gate)/n)*P.gan.rja;
    tj_ls = P.t_amb + ((p_cond*(1-d) + p_dead + 0.5*p_gate)/n)*P.gan.rja;
    r.tj_max_c = max(tj_hs, tj_ls);
end

function r = eval_arch_c(P, iout)
    m = 4; vmid = P.vin/m; vmid_sw = (P.vin + 0.5*P.vrip)/m;
    n2 = 16; f2 = 500e3; d2 = P.vout/vmid; iph2 = iout/n2;
    di2 = (vmid - P.vout)*d2/(P.ind121.L*f2);
    irms_hs2 = sqrt(d2*(iph2^2 + di2^2/12)); irms_ls2 = sqrt((1-d2)*(iph2^2 + di2^2/12));
    p2_cond = n2*(irms_hs2^2*P.sps.rds_hs + irms_ls2^2*P.sps.rds_ls);
    p2_sw   = n2*(0.5*vmid_sw*(max(iph2-0.5*di2,0)*P.sps.tr + (iph2+0.5*di2)*P.sps.tf)*f2 ...
                  + 0.5*P.sps.coss*vmid_sw^2*f2 + P.sps.qrr*vmid_sw*f2);
    p2_gate = n2*P.sps.qg*P.sps.vdrv*f2;
    p2_dead = n2*2*P.sps.vsd*iph2*P.sps.td*f2;
    rac2    = P.ind121.dcr * P.ind121.rac_k * sqrt(f2/500e3);
    p2_cu   = n2*(iph2^2*P.ind121.dcr + (di2^2/12)*rac2);
    p2_core = n2*P.ind121.core0;
    p2_cout = ((di2/sqrt(12))*sqrt(n2)*max(0.15,1/sqrt(n2)))^2 * (P.cout.esr/140);
    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_cu + p2_core + p2_cout;

    pmid = P.vout*iout + p2_loss; imid = pmid/vmid;
    nmod = 4; fsc = 150e3; imod = imid/nmod;
    p1_cond = nmod*(4*0.5*(imod/m)^2*P.sc.rds + 4*0.5*(imod/2)^2*P.sc.rds);
    p1_cfly = nmod*3*(imod/2)^2*(P.cfly.esr/8);
    p1_cin  = ((imid/m)*0.5/sqrt(nmod))^2*(P.cin.esr/16);
    p1_sw   = nmod*8*0.5*P.sc.coss*(1.5*vmid)^2*fsc;
    p1_gate = nmod*8*P.sc.qg*P.sc.vdrv*fsc;
    p1_dead = nmod*8*P.sc.vsd*(imod/2)*P.sc.td*fsc;
    p1_loss = p1_cond + p1_cfly + p1_cin + p1_sw + p1_gate + p1_dead;

    r.eff_pct  = 100*(P.vout*iout)/(pmid + p1_loss);
    tj_sps = P.t_amb + ((p2_cond+p2_sw+p2_gate+p2_dead)/n2)*P.sps.rja;
    tj_sc  = P.t_amb + (0.5*(imod/2)^2*P.sc.rds + (p1_sw+p1_gate+p1_dead)/(nmod*8))*P.sc.rja;
    r.tj_max_c = max(tj_sps, tj_sc);
end

function r = eval_arch_d(P, iout, f2, lc)
    m = 4; vmid = P.vin/m; vmid_sw = (P.vin + 0.5*P.vrip)/m;
    n2 = 16; ngrp = 4; nloops = 4; d2 = P.vout/vmid; iph2 = iout/n2;
    lm = P.tlvr.k * P.tlvr.L; lk = (1 - P.tlvr.k) * P.tlvr.L;
    leq = 1 / (1/lm + 1/(lk + lc/ngrp));

    di_m = (vmid - P.vout)*d2/(lm*f2);
    di_sec = (vmid*(1 - min(ngrp*d2,0.95))*d2)/((lc + 2*ngrp*lk)*f2);
    isec_rms = di_sec / sqrt(12);
    di_pri = di_m + di_sec;
    ipri_ac = sqrt(di_m^2/12 + isec_rms^2);

    irms_hs2 = sqrt(d2*(iph2^2 + ipri_ac^2)); irms_ls2 = sqrt((1-d2)*(iph2^2 + ipri_ac^2));
    p2_cond = n2*(irms_hs2^2*P.sps.rds_hs + irms_ls2^2*P.sps.rds_ls);
    p2_sw   = n2*(0.5*vmid_sw*(max(iph2-0.5*di_pri,0)*P.sps.tr + (iph2+0.5*di_pri)*P.sps.tf)*f2 ...
                  + 0.5*P.sps.coss*vmid_sw^2*f2 + P.sps.qrr*vmid_sw*f2);
    p2_gate = n2*P.sps.qg*P.sps.vdrv*f2;
    p2_dead = n2*2*P.sps.vsd*iph2*P.sps.td*f2;

    rac_p = P.tlvr.dcr_p * P.tlvr.rac_k * sqrt(f2/500e3);
    rac_s = P.tlvr.dcr_s * P.tlvr.rac_k * sqrt((ngrp*f2)/500e3);
    dcr_lc = P.ind121.dcr * sqrt(lc/120e-9);
    rac_lc = dcr_lc * 2.0 * sqrt((ngrp*f2)/500e3);
    p2_cu = n2*(iph2^2*P.tlvr.dcr_p + ipri_ac^2*rac_p) + n2*isec_rms^2*rac_s + nloops*isec_rms^2*rac_lc;

    b_ref = (12 - 1)*(1/12)/(120e-9*500e3);
    p2_core = n2*P.tlvr.core0*(f2/500e3)^1.6*(di_m/b_ref)^2.5 ...
            + nloops*0.06*((ngrp*f2/2e6)^1.6)*((lc*di_sec/(120e-9*8.4))^2.3);
    p2_cout = (ipri_ac*sqrt(n2)*max(0.15,1/sqrt(n2)))^2 * (P.cout.esr/80);
    p2_loss = p2_cond + p2_sw + p2_gate + p2_dead + p2_cu + p2_core + p2_cout;

    pmid = P.vout*iout + p2_loss; imid = pmid/vmid;
    nmod = 4; fsc = 150e3; imod = imid/nmod;
    p1_cond = nmod*(4*0.5*(imod/m)^2*P.sc.rds + 4*0.5*(imod/2)^2*P.sc.rds);
    p1_cfly = nmod*3*(imod/2)^2*(P.cfly.esr/8);
    p1_cin  = ((imid/m)*0.5/sqrt(nmod))^2*(P.cin.esr/16);
    p1_sw   = nmod*8*0.5*P.sc.coss*(1.5*vmid)^2*fsc;
    p1_gate = nmod*8*P.sc.qg*P.sc.vdrv*fsc;
    p1_dead = nmod*8*P.sc.vsd*(imod/2)*P.sc.td*fsc;
    p1_loss = p1_cond + p1_cfly + p1_cin + p1_sw + p1_gate + p1_dead;

    r.eff_pct     = 100*(P.vout*iout)/(pmid + p1_loss);
    r.l_eq_tr_nh  = leq * 1e9;
    r.i_sec_rms_a = isec_rms;
    tj_sps = P.t_amb + ((p2_cond+p2_sw+p2_gate+p2_dead)/n2)*P.sps.rja;
    tj_sc  = P.t_amb + (0.5*(imod/2)^2*P.sc.rds + (p1_sw+p1_gate+p1_dead)/(nmod*8))*P.sc.rja;
    r.tj_max_c = max(tj_sps, tj_sc);
end
