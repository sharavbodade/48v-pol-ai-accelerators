%% build_tlvr_simulink_model.m
% Programmatically builds, saves, and runs a Simulink model
% (`tlvr_4phase_transient.slx`) of the 4-phase interleaved coupled-inductor
% TLVR converter (Architecture D) and compares it directly against the
% ngspice waveform in ../results/spice_wf_arch_d_lc120.csv.
%
% Uses ONLY base MATLAB + Simulink blocks (no Simscape Electrical required!)
% by solving the exact 5x5 coupled-inductor state equations:
%     L_mat * dI/dt = V_vec - R_mat * I
% where I = [i_pri1; i_pri2; i_pri3; i_pri4; i_sec] and M = k * L_pri.
%
% Usage:
%   run('matlab/build_tlvr_simulink_model.m')

clear; clc; close all;

scriptDir = fileparts(mfilename('fullpath'));
if isempty(scriptDir)
    scriptDir = pwd;
end
repoRoot   = fileparts(scriptDir);
resultsDir = fullfile(repoRoot, 'results');

%% 1. Coupled-Inductor TLVR Parameters (modifiable in base workspace!)
Vbus   = 12.0;        % 4:1 SC effective rail (V)
Vref   = 1.0;         % Target output voltage (V)
fsw    = 500e3;       % Switching frequency (Hz)
Lpri   = 120e-9;      % Primary inductance per phase (H)
Lsec   = 120e-9;      % Secondary inductance per phase (H)
k_cpl  = 0.96;        % Magnetic coupling factor
Lc     = 120e-9;      % Compensation inductor (H) -- try 40e-9, 80e-9, 200e-9!
Rpri   = 0.46e-3 + 1.1e-3; % Primary DCR + average FET Rds(on) (Ohm)
Rsec   = 0.125e-3;    % Secondary DCR per phase (Ohm)
Rlc    = 0.36e-3;     % Lc DCR (Ohm)
Cout   = 1.300e-3;    % 1/4-scale output capacitance (20 x 65uF = 1.3 mF)
ESR    = 0.125e-3;    % Output bank ESR (Ohm)

% Build exact 5x5 coupled inductance matrix L_mat
M = k_cpl * sqrt(Lpri * Lsec);
L_mat = diag([Lpri, Lpri, Lpri, Lpri, 4*Lsec + Lc]);
L_mat(1:4, 5) = M;
L_mat(5, 1:4) = M;
L_inv = inv(L_mat);

R_vec = [Rpri; Rpri; Rpri; Rpri; 4*Rsec + Rlc];

% Push parameters to base workspace for Simulink
assignin('base', 'Vbus', Vbus);
assignin('base', 'Vref', Vref);
assignin('base', 'fsw', fsw);
assignin('base', 'L_inv', L_inv);
assignin('base', 'R_vec', R_vec);
assignin('base', 'Cout', Cout);
assignin('base', 'ESR', ESR);

%% 2. Programmatically Create Simulink Model
mdl = 'tlvr_4phase_transient';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

% Configure stiff solver matching switching transients
set_param(mdl, ...
    'StopTime', '65e-6', ...
    'Solver', 'ode23tb', ...
    'MaxStep', '25e-9', ...
    'RelTol', '1e-4', ...
    'AbsTol', '1e-6');

% Add Clock
add_block('simulink/Sources/Clock', [mdl '/Clock'], 'Position', [40 120 70 150]);

% Add MATLAB Function block for PWM + Control + Coupled TLVR ODE RHS
blkPath = [mdl '/TLVR_Plant_and_Control'];
add_block('simulink/User-Defined Functions/MATLAB Function', blkPath, ...
    'Position', [180 80 390 220]);

% State Integrator: x = [i1; i2; i3; i4; isec; vcap; vint]
add_block('simulink/Continuous/Integrator', [mdl '/States'], ...
    'Position', [460 110 500 150], ...
    'InitialCondition', '[5; 5; 5; 5; 0; 1.0; 20]');

% Demux / Output logging via To Workspace
add_block('simulink/Sinks/To Workspace', [mdl '/Log_Vout'], ...
    'Position', [460 190 540 220], 'VariableName', 'sim_vout', 'SaveFormat', 'Array');
add_block('simulink/Sinks/To Workspace', [mdl '/Log_Isec'], ...
    'Position', [460 250 540 280], 'VariableName', 'sim_isec', 'SaveFormat', 'Array');
add_block('simulink/Sinks/To Workspace', [mdl '/Log_Time'], ...
    'Position', [180 260 260 290], 'VariableName', 'sim_time', 'SaveFormat', 'Array');
add_block('simulink/Sinks/Scope', [mdl '/Scope_Vout'], 'Position', [580 190 610 220]);

% Populate MATLAB Function code
rt = sfroot;
emChart = rt.find('-isa', 'Stateflow.EMChart', 'Path', blkPath);
emChart.Script = sprintf([ ...
    'function [xdot, vout, isec] = tlvr_ode(t, x, Vbus, Vref, fsw, L_inv, R_vec, Cout, ESR)\n' ...
    '%% State vector x = [i1; i2; i3; i4; isec; vcap; vint]\n' ...
    'I    = x(1:5);\n' ...
    'vcap = x(6);\n' ...
    'vint = x(7);\n\n' ...
    '%% Load step: 20 A -> 160 A at 20us (560ns rise) -> 20 A at 40us\n' ...
    'if t < 20e-6\n' ...
    '    iload = 20.0;\n' ...
    'elseif t < 20.56e-6\n' ...
    '    iload = 20.0 + 140.0 * (t - 20e-6) / 0.56e-6;\n' ...
    'elseif t < 40e-6\n' ...
    '    iload = 160.0;\n' ...
    'elseif t < 40.56e-6\n' ...
    '    iload = 160.0 - 140.0 * (t - 40e-6) / 0.56e-6;\n' ...
    'else\n' ...
    '    iload = 20.0;\n' ...
    'end\n\n' ...
    'iltot = sum(I(1:4));\n' ...
    'vout  = vcap + ESR * (iltot - iload);\n' ...
    'verr  = Vref - vout;\n\n' ...
    '%% Average current-mode PI control (matches spice/run_spice_transients.py)\n' ...
    'icmd  = min(320.0, max(0.0, 4500.0 * verr + vint));\n' ...
    'd_cmd = min(0.95, max(0.0, (Vref / Vbus) + 0.012 * (icmd - iltot)));\n\n' ...
    '%% 4-phase interleaved PWM switch nodes\n' ...
    'vsw = zeros(4, 1);\n' ...
    'for ph = 1:4\n' ...
    '    phase_arg = t * fsw + (ph - 1) / 4.0;\n' ...
    '    ramp = phase_arg - floor(phase_arg);\n' ...
    '    if d_cmd > ramp\n' ...
    '        vsw(ph) = Vbus;\n' ...
    '    else\n' ...
    '        vsw(ph) = 0.0;\n' ...
    '    end\n' ...
    'end\n\n' ...
    '%% Exact 5x5 coupled-inductor TLVR dynamics\n' ...
    'V_vec = [vsw - vout; 0.0];\n' ...
    'dIdt  = L_inv * (V_vec - R_vec .* I);\n' ...
    'dvcap = (iltot - iload) / Cout;\n' ...
    'dvint = 3.2e8 * verr;\n\n' ...
    'xdot = [dIdt; dvcap; dvint];\n' ...
    'isec = I(5);\n' ...
    'end\n']);

% Bind workspace parameters on the MATLAB Function block
paramNames = {'Vbus','Vref','fsw','L_inv','R_vec','Cout','ESR'};
for k = 1:numel(paramNames)
    d = emChart.find('-isa', 'Stateflow.Data', 'Name', paramNames{k});
    if ~isempty(d)
        d.Scope = 'Parameter';
    end
end

% Connect blocks
add_line(mdl, 'Clock/1', 'TLVR_Plant_and_Control/1', 'autorouting', 'on');
add_line(mdl, 'States/1', 'TLVR_Plant_and_Control/2', 'autorouting', 'on');
add_line(mdl, 'TLVR_Plant_and_Control/1', 'States/1', 'autorouting', 'on');
add_line(mdl, 'TLVR_Plant_and_Control/2', 'Log_Vout/1', 'autorouting', 'on');
add_line(mdl, 'TLVR_Plant_and_Control/2', 'Scope_Vout/1', 'autorouting', 'on');
add_line(mdl, 'TLVR_Plant_and_Control/3', 'Log_Isec/1', 'autorouting', 'on');
add_line(mdl, 'Clock/1', 'Log_Time/1', 'autorouting', 'on');

slxPath = fullfile(scriptDir, [mdl '.slx']);
save_system(mdl, slxPath);
fprintf('Saved Simulink model: %s\n', slxPath);

%% 3. Run Simulink Simulation & Overlay Against ngspice
fprintf('Running Simulink simulation (0 to 65 us)...\n');
simOut = sim(mdl);
t_sim  = simOut.get('sim_time');
v_sim  = simOut.get('sim_vout');
is_sim = simOut.get('sim_isec');

% Compute Simulink transient metrics
pre_m = t_sim >= 12e-6 & t_sim <= 19.5e-6;
up_m  = t_sim >= 20e-6 & t_sim <= 35e-6;
dn_m  = t_sim >= 40e-6 & t_sim <= 60e-6;
v_nom_s = mean(v_sim(pre_m));
droop_s = (v_nom_s - min(v_sim(up_m))) * 1e3;
over_s  = (max(v_sim(dn_m)) - v_nom_s) * 1e3;
fprintf('Simulink Arch D (Lc=%.0f nH): Droop = %.1f mV | Overshoot = %.1f mV\n', Lc*1e9, droop_s, over_s);

% Overlay against ngspice CSV
wfSp = readtable(fullfile(resultsDir, 'spice_wf_arch_d_lc120.csv'));
mSp  = wfSp.time_s >= 18e-6 & wfSp.time_s <= 52e-6;
mSm  = t_sim >= 18e-6 & t_sim <= 52e-6;

figure('Name', 'Simulink vs ngspice TLVR Transient', 'Position', [150 150 780 500]);
subplot(2,1,1); hold on; grid on;
plot(wfSp.time_s(mSp)*1e6, wfSp.vout_v(mSp), 'b-', 'LineWidth', 1.5, 'DisplayName', 'ngspice (4-ph TLVR, L_c=120nH)');
plot(t_sim(mSm)*1e6, v_sim(mSm), 'r--', 'LineWidth', 1.4, 'DisplayName', 'Simulink (Exact 5x5 L-matrix)');
yline(1.05, 'k:'); yline(0.95, 'k:');
ylabel('V_{out} (V)'); title('Simulink vs. ngspice Verification: Arch D (Hybrid SC+TLVR)');
legend('Location', 'northeast'); ylim([0.94 1.06]);

subplot(2,1,2); hold on; grid on;
plot(wfSp.time_s(mSp)*1e6, wfSp.il_sec_a(mSp), 'b-', 'LineWidth', 1.3, 'DisplayName', 'ngspice I_{Lc}');
plot(t_sim(mSm)*1e6, is_sim(mSm), 'r--', 'LineWidth', 1.3, 'DisplayName', 'Simulink I_{Lc}');
xlabel('Time (\mus)'); ylabel('TLVR Loop I_{Lc} (A)');
legend('Location', 'southeast');
