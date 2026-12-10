# Genetic algorithm experiments

Run an experiment with `genetic_algorithm`, then explicitly save its result.
Saving does not happen automatically:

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

By default, the JSON record and its companion CSV files are written under
`results/ga/`, relative to the current working directory. Supply `output_dir`
to `save_experiment` to choose another folder. Each experiment has a unique ID;
files are created exclusively and existing records are not overwritten.

The JSON stores the target, GA and benchmark seeds, timestep, parameter bounds,
base simulation and policy configurations, all search and benchmark limits,
operator settings, termination state, aggregate results, every evaluation,
failure/timeout details, and generation history. Evaluation CSVs contain
candidate-level status, parameters, fitness, timing, and reasons. Generation
CSVs contain completed/partial state, fitness statistics, completion time,
configuration, and status counts.

Rerun an experiment from its saved JSON:

```python
from optimizer import rerun_experiment

replayed = rerun_experiment(files.json_path)
```

For a concise convergence summary, use `summarize_experiment(files.json_path)`.
It reports the best target error and completion time, evaluation count,
generation fitness history, and recent best-so-far trend.

Replays use the stored GA seed, benchmark seed, base config, bounds, timestep,
policy, and runtime/evaluation limits. Deterministic candidate sequences and
benchmark outputs require the same code and deterministic benchmark behavior.
Wall-clock durations naturally vary. Runtime-limited runs can stop at different
points if machine performance differs, even with identical saved settings.

## GA versus grid-search comparison

The comparison runner is `python -m optimizer.comparison`. It runs sequentially
for targets 250, 300, and 400 seconds, using benchmark seed 41 and `dt=0.05`.
It schedules nine GA runs (seeds 41, 42, and 43; up to 50 evaluations each)
and three grid searches (up to 100 candidates each), for a maximum of 750
candidate evaluations. The GA uses continuous bounds for
`walk_speed_addition` (1.0–2.0), `initial_walkspeed` (16.0–22.0), and
`win_reward_exponent` (2.0–2.4). The grid search uses the documented discrete
values `[1.0, 1.25, 1.5, 1.75, 2.0]`, `[16.0, 18.0, 20.0, 22.0]`, and
`[2.0, 2.1, 2.2, 2.3, 2.4]` respectively. Thus the grid candidate set is a
discrete subset of the GA's bounded domain, not an equivalent search space.

Results are written under `results/comparisons/` by default. Each invocation
creates a uniquely named JSON checkpoint; it is updated after each grid
evaluation and GA run so partial comparison results are retained. Completed
GA runs also use the existing JSON and CSV experiment records under the
comparison directory's `ga_records/` folder. Grid candidate-level records,
status counts, best configuration, and run metadata are embedded in the
comparison JSON.

The top-level comparison status `completed` means every scheduled run was
attempted. It does not imply each optimizer exhausted its candidate/generation
budget. Inspect each run's `completed` flag and `termination_reason`; a
comparison can finish with partial optimizer runs.

The runner limits a GA run to 50 seconds, a grid search to 180 seconds, an
individual grid candidate to 15 seconds, and the complete comparison to 1050
seconds. Grid candidates run in isolated spawned processes and are terminated
on their deadline. These are application-level watchdogs: operating-system
process startup/termination, final joins, and filesystem operations can add
shutdown overhead, so they are not a strict real-time guarantee. For an
additional external cap, run the command under a process supervisor with a
deadline longer than 1050 seconds but no automatic retry.

The runner prints the planned run and evaluation counts before starting. Do
not start it until the comparison plan has been reviewed and explicitly
approved. No comparison experiment is run by the test suite.

## Analyze an existing comparison

The analysis command reads a saved comparison and its linked GA JSON/CSV
records; it does not run either optimizer or modify source experiment files:

```powershell
python -m optimizer.comparison_analysis results\comparisons\comparison-<id>.json
```

It creates a unique directory under `results/analysis/` with a complete
analysis JSON, optimizer-run CSV, target-statistics CSV, convergence CSV,
Markdown report, and Matplotlib PNG figures. Matplotlib is required for figure
export. Missing, inconsistent, or incomplete records are reported in the JSON
and report rather than silently filled in.

Run the automated tests from the repository root with:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```
