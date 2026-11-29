.PHONY: all test spice sweeps plots clean

PYTHON ?= python3

all: test spice sweeps plots

test:
	$(PYTHON) -m pytest -v tests/

spice:
	$(PYTHON) spice/run_spice_transients.py

sweeps:
	$(PYTHON) sweeps/run_all_sweeps.py

plots:
	MPLCONFIGDIR=/tmp/matplotlib_cache $(PYTHON) sweeps/draw_schematics.py
	MPLCONFIGDIR=/tmp/matplotlib_cache $(PYTHON) sweeps/generate_plots.py

clean:
	rm -f results/*.csv results/*.txt results/*.png results/*.pdf
