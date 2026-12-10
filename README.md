# Tycoon Balancer

Tycoon Balancer is a Python simulation and parameter-search project. It models
a configurable, headless progression course and searches game parameters for
configurations whose deterministic benchmark-player completion time is close
to a requested target. The target is a desired simulated gameplay duration in
seconds; it is not wall-clock runtime.

The simulator and benchmark are separate from the optimizers:

- `config/` holds game, map, course, shop, and simulation configuration.
- `engine/` implements player/game state, movement, training, combat,
  progression, economy, formulas, and RNG-backed aura support.
- `benchmark/` creates a fresh engine and executes the deterministic baseline
  policy. A completed episode means clearing all 30 stages of 10 walls each.
- `optimizer/grid_search.py` evaluates every candidate in a supplied discrete
  Cartesian product.
- `optimizer/genetic_algorithm.py` uses tournament selection, blend arithmetic
  crossover, per-gene uniform-resample mutation, elitism, and absolute
  completion-time error as fitness. Its default search bounds cover
  `walk_speed_addition`, `initial_walkspeed`, and `win_reward_exponent`.
- `optimizer/experiment_io.py` saves and replays GA experiment records.
- `optimizer/comparison.py` runs the configured GA/Grid Search comparison
  sequentially and checkpoints partial results.
- `optimizer/comparison_analysis.py` validates saved comparison records and
  generates statistical tables and figures without running either optimizer.

The benchmark baseline trains initially, moves to walls, clicks and uses the
configured autoclicker, and visits the glove shop when it can afford an
upgrade. It does not hatch or equip auras or rebirth. These are simulator
abstractions, not a validated reproduction of all Roblox runtime mechanics.
Review `benchmark/README.md` and `optimizer/README.md` before interpreting
results. The modeled cost and progression formulas should not be treated as
empirical Roblox data unless separately validated.

## Run the simulator

From the repository root:

```powershell
python main.py
```

This runs the small headless simulator demonstration in `main.py`; it does not
run the full benchmark or an optimizer.

## Run a benchmark or optimizer

Use the Python API for one benchmark:

```python
from benchmark import run_benchmark

result = run_benchmark(seed=41, dt=0.05)
print(result.status, result.simulated_time)
```

The benchmark result distinguishes completed, failed, and timed-out episodes.
The benchmark uses a simulated-duration or step cap; its `simulated_time` is
not wall-clock execution time.

A GA experiment can be run and saved explicitly:

```python
from optimizer import genetic_algorithm, save_experiment

result = genetic_algorithm(
    target_time=300.0,
    seed=41,
    benchmark_seed=41,
    dt=0.05,
)
files = save_experiment(result)
print(files.json_path)
```

The optimizer API has no general CLI for arbitrary Grid Search runs; call
`grid_search(...)` from `optimizer.grid_search` with an explicit target and
candidate-value mapping. Never interpret the best candidate as globally
optimal: Grid Search is limited to the supplied candidates and GA searches
only its configured bounded domain.

## Reproduce the saved comparison analysis

The latest comparison artifacts are under `results/comparisons/`. To analyze
the saved comparison without rerunning optimizers:

```powershell
python -m optimizer.comparison_analysis results\comparisons\comparison-eac6768a1b664b2da2591fd2fea8f2bc.json
```

The analysis command creates a new unique directory under `results/analysis/`
containing JSON statistics, run/target/convergence CSV files, a Markdown
report, and Matplotlib figures. Existing comparison and analysis records are
not overwritten. The three-target comparison uses one Grid Search run and
three GA seeds per target, and includes incomplete runs; it is a limited
descriptive experiment rather than evidence of general optimizer superiority.
See `optimizer/README.md` for search domains, outputs, replay, and runtime
limitations.

## Install dependencies and run tests

Create a virtual environment and install the declared dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run the test suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

The analysis module requires Matplotlib to export figures. The requirements
file declares it; if it is unavailable in the selected environment, analysis
statistics can still be inspected by calling `analyze_comparison`, but figure
generation will fail explicitly.

## Research limitations

- The benchmark is a fixed deterministic policy, not a learned agent or a
  policy search.
- The simulator contains approximations and reserved/unimplemented mechanics.
  Model assumptions need validation against the intended Roblox game before
  treating outputs as real-game predictions.
- A fixed random seed and saved settings help reproduce runs under the same
  code and deterministic environment. Runtime-limited runs can stop at
  different points on different machines.
- Comparison results use a discrete Grid Search domain and continuous GA
  bounds, with different aggregate evaluation budgets. They do not establish
  global optimality or general superiority.
