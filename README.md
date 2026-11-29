# 48 V-to-Point-of-Load Power Delivery Architectures for AI Server Accelerator Boards (~1 V Rail, 500–1000 A Class)

A reproducible, open-tool simulation study and IEEE conference paper draft comparing four 48 V → 1.0 V (800 A rated) power-delivery architectures for AI server accelerators, with a focused investigation on the **steady-state loss vs. output-capacitance area trade-off in Hybrid Switched-Capacitor + Trans-Inductor Voltage Regulator (SC+TLVR)** stages.

## Architectures Compared
- **Architecture A (Two-Stage):** 48 V → 12 V 2-phase regulated GaN buck IBC (TI `LMG3100R017`) + 12 V → 1.0 V 16-phase NexFET smart power stage buck (TI `CSD95490Q5MC` + Coilcraft `SLR1075-121KE`).
- **Architecture B (Direct Buck):** Direct 48 V → 1.0 V 16-phase GaN synchronous buck (`LMG3100R017` + Coilcraft `SLR1075-151KE`).
- **Architecture C (Hybrid SC-Buck):** 4:1 soft-charging Dickson switched-capacitor front-end (Murata `GRM31CR61E226KE15` flying caps) + 16-phase regulated buck (`CSD95490Q5MC` + `SLR1075-121KE`).
- **Architecture D (Hybrid SC+TLVR — Gap 2 Focus):** 4:1 soft-charging Dickson SC front-end + 16-phase TLVR output stage (`CSD95490Q5MC` + Eaton `TL1212V2-R120-R` dual-winding inductors + swept compensation inductor $L_c \in [40, 300]\,\text{nH}$).

## Repository Structure
- `params.yaml` — All datasheet and explicitly tagged `ASSUMED` device/passive/system parameters.
- `literature_review.md` — 22 Crossref/OpenAlex-verified papers + OCP ORv3 & TI public references + research gaps.
- `models/` — Python analytical loss, area, thermal, and transient-sizing models for all four architectures.
- `spice/` — `ngspice` 4-phase switching & load-transient netlists (including coupled-inductor TLVR loops) and runner.
- `sweeps/` — Steady-state, AI load-swing, Gap 2 $L_c$/$f_{sw}$ Pareto, sensitivity, and plotting scripts.
- `results/` — Generated CSV datasets and IEEE-ready figures (300 DPI PNG + vector PDF).
- `tests/` — `pytest` energy-conservation, thermal-bound, and limiting-case sanity tests.
- `paper/` — IEEE conference-format LaTeX source (`main.tex`) and verified `references.bib`.

## One-Command Reproduction

### Prerequisites
- Python 3.10+ with `numpy`, `scipy`, `matplotlib`, `pandas`, `pyyaml`, `pytest`
- `ngspice` (tested with ngspice 47 via `brew install ngspice`)
- Optional for compiling the PDF paper: `pdflatex` + `bibtex` (TeX Live / MacTeX) with `IEEEtran.cls`

### Run Everything
```bash
make all
```
This runs:
1. `make test` — executes `pytest -v tests/` (22 energy-balance & limiting-case checks).
2. `make spice` — generates and simulates all 7 `ngspice` switching/transient netlists.
3. `make sweeps` — computes efficiency, loss breakdowns, Gap 2 $L_c$ Pareto curves, sensitivities, and literature validation CSVs.
4. `make plots` — generates `results/fig1_*.{png,pdf}` through `results/fig6_*.{png,pdf}`.

### Compile the IEEE Paper (if TeX Live / MacTeX is installed)
```bash
cd paper && pdflatex main.tex && bibtex main && pdflatex main.tex && pdflatex main.tex
```

## Disclaimer
All component parameters are taken from public datasheets or explicitly flagged as `ASSUMED` in `params.yaml`. No confidential or non-public vendor information is used, and no vendor endorsement or affiliation is claimed.
