# Solver workspace

Edit loadshift.py in this directory. The full contract is in the
task instruction.md: maintain the 96 slot microgrid scheduler across
four evolution rounds, keep every invariant (power balance within
1e-6 kW, SOC 10 to 95 percent, ramp, derated feeder, reserve without
double counting, carbon cap) and keep the round 1 entry point
compatible. Standard library only, deterministic, no network.
