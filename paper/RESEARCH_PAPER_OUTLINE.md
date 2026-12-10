# Research Paper Outline

## Proposed title

**Simulation-Based Game Balancing with a Genetic Algorithm: A Controlled
Comparison with Grid Search**

This title describes the implemented work without claiming global optimality,
general GA superiority, or validation against live Roblox gameplay.

## Research objective

Investigate whether a bounded Genetic Algorithm (GA) can find simulator
configurations whose deterministic benchmark-player completion times are close
to requested targets. Compare its observed results with an existing discrete
Grid Search baseline at 250, 300, and 400 simulated seconds.

The study concerns the configured simulator and benchmark policy. It does not
establish that these configurations balance a live Roblox game.

## Research questions

1. How close to each requested target did the GA's best run and mean run-level
   performance come under the tested bounds and runtime/evaluation limits?
2. How much variation in best completion-time error was observed across GA
   seeds 41, 42, and 43 at each target?
3. How did the single Grid Search result for each target compare with both the
   best GA run and the mean of the three GA runs?
4. Did the GA's best-so-far fitness improve over the recorded generations?
5. What can and cannot be concluded when the GA and Grid Search used
   non-equivalent search domains, different aggregate budgets, and incomplete
   runs at 400 seconds?

## Assignment and evidence scope

No separate assignment brief, rubric, or required publication template was
found among the repository's documentation files. This outline follows the
project goals and requirements stated in the supplied project materials and
does not assume IEEE, ACM, a word count, or a particular citation style.
Confirm any external assignment requirements before drafting the paper.

The source material inspected includes the root [README](../README.md),
[benchmark README](../benchmark/README.md), [optimizer README](../optimizer/README.md),
source code under [config](../config/), [engine](../engine/),
[benchmark](../benchmark/), and [optimizer](../optimizer/), and tests under
[tests](../tests/). The primary saved records are the
[comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json)
and the nine linked GA JSON/evaluation-CSV/generation-CSV record sets in
[ga_records](../results/comparisons/ga_records/). The statistical outputs are
in [the analysis directory](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/).

## Proposed paper structure and section evidence map

### Abstract

**Purpose and content**

- State the problem, objective, method, comparison design, headline results,
  and principal limitations in a concise format-neutral abstract.
- Identify the work as optimization of a deterministic simulator benchmark,
  not direct optimization of a live game.
- Report both the best GA run and the three-seed GA mean; do not report only
  the best result.

**Evidence**

- Target-level results and counts: [analysis JSON](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/analysis.json),
  [analysis report](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/report.md),
  and [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
- The GA, Grid Search, and benchmark methods are implemented in
  [genetic_algorithm.py](../optimizer/genetic_algorithm.py),
  [grid_search.py](../optimizer/grid_search.py), and
  [episode.py](../benchmark/episode.py).

**Claims supported**

- Three targets were tested; three GA seeds were run for each target, while
  Grid Search was run once per target.
- The recorded GA mean absolute errors were approximately 10.85 s, 0.12 s,
  and 4.84 s for targets 250 s, 300 s, and 400 s respectively. The corresponding
  single Grid Search errors were approximately 0.08 s, 0.24 s, and 0.40 s.
- Runs at 400 s were incomplete.

**Figures/tables**

- No figure is necessary in the abstract. Use the proposed target summary
  table in Results to select concise numerical abstract claims.

**Still needed**

- Any assignment-mandated abstract length or keywords.
- Final wording after the paper's methods and limitations are agreed.

### 1. Introduction

**Purpose and content**

- Motivate the general challenge of choosing game parameters to obtain a
  desired progression duration.
- Introduce the project objective: search for simulator configurations whose
  benchmark completion time is close to a requested target.
- State the contribution narrowly: a configurable simulator, deterministic
  benchmark policy, bounded GA, discrete Grid Search baseline, saved
  experiment records, and descriptive analysis.
- Preview research questions and limitations.

**Evidence**

- Project framing and intended scope: [root README](../README.md).
- Entry-point demo: [main.py](../main.py).
- Benchmark definition: [benchmark README](../benchmark/README.md).

**Claims supported**

- The project is a headless, configurable simulation and parameter-search
  system.
- Its target is simulated gameplay time, not wall-clock execution time.
- Its benchmark is a fixed policy and is not a learned agent.

**Figures/tables**

- Optional Figure 1: a high-level system overview, drafted from the source
  architecture (see System Architecture).

**Still needed**

- A sourced explanation of the practical game-balancing problem and why the
  selected duration targets matter to a player, designer, or operator.
- Any real-game stakeholder requirements or gameplay data; none are supplied
  by the inspected repository.

### 2. Background and Related Concepts

**Purpose and content**

- Explain simulation-based parameter search and target-error objectives.
- Introduce GA population search and the specific operators actually
  implemented.
- Explain exhaustive Cartesian Grid Search as a bounded discrete baseline.
- Define deterministic benchmark evaluation, random seeds, and why repeated
  runs can differ for a stochastic optimizer even with a deterministic
  benchmark.
- Contrast optimizing configuration parameters with learning a player policy;
  this project does the former.

**Evidence**

- Operator implementation: [genetic_algorithm.py](../optimizer/genetic_algorithm.py).
- Cartesian candidate enumeration: [grid_search.py](../optimizer/grid_search.py).
- Benchmark determinism and policy description: [benchmark README](../benchmark/README.md).

**Claims supported**

- The GA uses tournament parent selection, blend-arithmetic crossover,
  per-gene uniform resampling for mutation, and elitism.
- Fitness is absolute completion-time error for completed benchmark
  evaluations.
- Grid Search evaluates all combinations in a supplied finite set, subject
  to its candidate cap.

**Figures/tables**

- Optional Table 1: terminology and method comparison (GA vs. Grid Search).

**Still needed**

- Verified, appropriate academic references for genetic algorithms,
  simulation-based optimization, and exhaustive/grid search.
- Verified references for any claimed standard practice or algorithm
  rationale. No bibliography or citations were found in the repository; do
  not invent references or present code comments as scholarly sources.

### 3. Problem Definition

**Purpose and content**

- Define a candidate configuration as values for
  `walk_speed_addition`, `initial_walkspeed`, and `win_reward_exponent`.
- Define target time \(T\), achieved completion time \(t\), and objective
  \(f = |t - T|\).
- Explain that completion means clearing all 30 stages of 10 walls each.
- State that failed or timed-out episodes do not receive valid candidate
  fitness.
- State the search bounds and note the Grid Search's discrete subset.

**Evidence**

- Bounds and validation: [genetic_algorithm.py](../optimizer/genetic_algorithm.py)
  and [comparison JSON plan](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
- Objective calculation and successful-candidate ranking:
  [genetic_algorithm.py](../optimizer/genetic_algorithm.py) and
  [grid_search.py](../optimizer/grid_search.py).
- Course completion definition: [benchmark README](../benchmark/README.md),
  [wall_simulation.py](../config/wall_simulation.py), and
  [episode.py](../benchmark/episode.py).

**Supported parameter domains**

| Parameter | GA domain (continuous bounds) | Grid Search candidate values |
|---|---:|---|
| `walk_speed_addition` | 1.0–2.0 | 1.0, 1.25, 1.5, 1.75, 2.0 |
| `initial_walkspeed` | 16.0–22.0 | 16.0, 18.0, 20.0, 22.0 |
| `win_reward_exponent` | 2.0–2.4 | 2.0, 2.1, 2.2, 2.3, 2.4 |

The Cartesian Grid Search set contains 100 candidates per target. The GA's
domain is continuous within its bounds; it is not the same candidate set.

**Figures/tables**

- Table 1: parameter domains and objective.
- Optional equation: \(f(\theta;T)=|t(\theta)-T|\), defined only when the
  benchmark completes.

**Still needed**

- A cited rationale for the three target durations and chosen parameter
  bounds.
- Any domain-specific constraints or acceptable-error threshold; none should
  be inferred from the current runs.

### 4. System Architecture and Design

**Purpose and content**

- Describe the data flow from `SimulationConfig` through `SimulatorEngine`,
  `BenchmarkEpisode`, optimizer evaluation, result persistence, comparison,
  and analysis.
- Distinguish simulation responsibilities from benchmark policy and search
  responsibilities.
- Explain that the comparison runner executes sequentially and checkpoints
  the comparison record.

**Evidence**

- Configuration: [simulation_config.py](../config/simulation_config.py).
- Engine: [simulation.py](../engine/simulation.py), [state.py](../engine/state.py),
  [movement.py](../engine/movement.py), [training.py](../engine/training.py),
  [combat.py](../engine/combat.py), [economy.py](../engine/economy.py), and
  [progression.py](../engine/progression.py).
- Benchmark: [episode.py](../benchmark/episode.py).
- Search: [genetic_algorithm.py](../optimizer/genetic_algorithm.py) and
  [grid_search.py](../optimizer/grid_search.py).
- Persistence and replay: [experiment_io.py](../optimizer/experiment_io.py).
- Comparison and analysis: [comparison.py](../optimizer/comparison.py) and
  [comparison_analysis.py](../optimizer/comparison_analysis.py).

**Claims supported**

- The engine owns game/player state and mechanics; the benchmark supplies
  policy actions; the optimizer changes selected config parameters and
  evaluates the benchmark.
- GA candidate evaluations are supervised in worker processes with timeouts;
  the comparison's Grid Search evaluates candidates sequentially in isolated
  spawned processes.
- GA experiments and comparison records are stored separately from
  generated statistical analysis.

**Figures/tables**

- Figure 1 (proposed): architecture/data-flow diagram with
  `config -> engine -> benchmark -> optimizer -> JSON/CSV -> analysis`.
- This figure is a new paper illustration, not one of the saved analysis
  images.

**Still needed**

- Confirm whether the paper may include a new architecture diagram and
  whether a source-code repository link or commit identifier should be cited.

### 5. Simulator Design

**Purpose and content**

- Explain configurable state, movement, training, clicks/autoclicks, wall
  health and damage, stage transitions, XP/level/walk speed, Wins, and
  glove purchases only to the extent they affect benchmark completion.
- Explain fixed-step advancement (`dt`) and event-boundary stepping used by
  the benchmark policy.
- Distinguish simulated time from host wall-clock runtime.
- Describe the 30-stage, 10-wall course and configured completion flag.
- Clearly mark auras, rebirth, gear, and other reserved/approximated
  mechanics as outside the measured policy path where applicable.

**Evidence**

- Runtime/state/timestep: [simulation.py](../engine/simulation.py) and
  [state.py](../engine/state.py).
- Game configuration and formulas: [simulation_config.py](../config/simulation_config.py),
  [game_params.py](../config/game_params.py), and
  [wall_simulation.py](../config/wall_simulation.py).
- Mechanics: [movement.py](../engine/movement.py),
  [training.py](../engine/training.py), [combat.py](../engine/combat.py),
  [progression.py](../engine/progression.py), and
  [economy.py](../engine/economy.py).
- Benchmark runtime definition: [benchmark README](../benchmark/README.md).
- Formula and lifecycle test evidence: [test_simulation.py](../tests/test_simulation.py),
  [test_generation_activities.py](../tests/test_generation_activities.py),
  [test_simulation_lifecycle.py](../tests/test_simulation_lifecycle.py), and
  [test_progression_economy.py](../tests/test_progression_economy.py).

**Claims supported**

- The benchmark's reported completion time comes from simulator elapsed time;
  its step count counts environment advancement calls.
- The deterministic policy tests include checks for timestep-dependent
  mechanics and repeated-run consistency, but this is not proof of
  equivalence to Roblox.
- The benchmark includes initial training, manual and automatic power
  generation, movement/combat, reward collection, and glove upgrading.

**Figures/tables**

- Figure 2 (proposed): one episode timeline showing training, travel, combat,
  reward collection/shop visits, and terminal course completion.
- Table 2 (optional): active vs. out-of-scope/approximated mechanics.

**Still needed**

- Validation data comparing simulator timing/progression to Roblox gameplay.
- The origin and empirical calibration of game parameters, course geometry,
  reward and wall formulas, and glove effect model.
- Determine whether the research paper needs a detailed formula appendix;
  source code alone does not establish empirical validity.

### 6. Benchmark Player Policy

**Purpose and content**

- Explain that the benchmark is a fixed scripted baseline, not a GA decision
  policy and not reinforcement learning.
- Describe the five simulated seconds of initial training, movement to
  station 1 and walls, manual clicks whenever cooldown permits, configured
  autoclicking, stage reward collection, and highest affordable glove
  purchases.
- Note that it does not hatch/equip auras or rebirth.
- State deterministic episode completion and failure/timeout statuses.

**Evidence**

- Policy state machine: [episode.py](../benchmark/episode.py).
- Human-readable description: [benchmark README](../benchmark/README.md).
- Policy tests: [test_benchmark.py](../tests/test_benchmark.py).

**Claims supported**

- Same simulation/policy settings, seed, limits, and timestep reproduce the
  same deterministic benchmark result according to the benchmark
  implementation and tests.
- `simulated_time` is not wall-clock runtime.

**Figures/tables**

- Include the proposed episode timeline as Figure 2 or as a compact policy
  pseudocode listing.

**Still needed**

- Any external validation or justification that this scripted policy
  represents the intended player behavior.

### 7. Genetic Algorithm Methodology

**Purpose and content**

- Describe candidate encoding, bounds, initial random population, tournament
  selection, blend arithmetic crossover, per-gene uniform-resample mutation,
  elite preservation, and absolute-error fitness.
- State population size 10, 5 intended generations, elite count 1, tournament
  size 3, mutation rate 0.1, maximum 50 evaluations, maximum 50 seconds per
  comparison run, and 15-second individual benchmark timeout.
- Explain the GA seed controls candidate generation and benchmark seed is
  independently fixed at 41 in the comparison.
- Explain stopping behavior and preservation of the best completed candidate.

**Evidence**

- Operators, validation, and generation loop:
  [genetic_algorithm.py](../optimizer/genetic_algorithm.py).
- Saved run configuration and evaluation details:
  [GA experiment records](../results/comparisons/ga_records/).
- Persistence/replay: [experiment_io.py](../optimizer/experiment_io.py).
- GA tests: [test_genetic_algorithm.py](../tests/test_genetic_algorithm.py)
  and [test_ga_experiment_io.py](../tests/test_ga_experiment_io.py).

**Claims supported**

- The method and its limits are explicitly recorded in experiment settings.
- The GA returns partial-generation records and preserves a best completed
  candidate when stopping early.
- The three 400-second GA runs terminated at the total runtime limit after
  four completed generations each.

**Figures/tables**

- Table 3: GA settings and search bounds.
- Figure 3: one convergence graph per target, showing best-so-far absolute
  error over generations and distinguishing the partial fifth generation.
  Existing figures:
  [250s convergence](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_250.png),
  [300s convergence](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_300.png),
  [400s convergence](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_400.png).

**Still needed**

- A scholarly citation for the GA design choices and any claim that these
  settings are standard or suitable.
- A source revision identifier and a pinned environment if exact replay is
  required for the paper.

### 8. Grid Search Baseline

**Purpose and content**

- Describe the Cartesian product of 5 walk-speed additions, 4 initial
  walk-speeds, and 5 reward exponents: 100 discrete candidates per target.
- Explain that Grid Search evaluates every candidate in its set, subject to
  the comparison's per-target runtime limit, and ranks completed runs by
  absolute target error.
- State that Grid Search ran once per target with benchmark seed 41 and
  `dt=0.05`.
- Make clear that its candidate set is a discrete subset of GA bounds and
  therefore is not an equivalent search domain.

**Evidence**

- General implementation: [grid_search.py](../optimizer/grid_search.py).
- Comparison-specific parameters and limits: [comparison.py](../optimizer/comparison.py)
  and [comparison JSON plan](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
- Actual run rows and candidate status: [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json)
  and [optimizer_runs.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).

**Claims supported**

- Grid Search fully evaluated 100 candidates at 250 s and 300 s.
- At 400 s it evaluated 79 candidates, of which 78 completed and one timed
  out; it did not exhaust its candidate set.

**Figures/tables**

- Table 3: domains, per-run budgets, and termination outcomes.
- Figure 6: [evaluation budget](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/evaluation_budget.png),
  where hatched bars denote incomplete runs.

**Still needed**

- A justification that this discrete candidate set is an appropriate
  baseline, or an explicitly qualified statement that it is the existing
  project baseline rather than a matched-budget benchmark.

### 9. Experiment Persistence and Reproducibility

**Purpose and content**

- Describe JSON experiment records and evaluation-/generation-level CSVs.
- Explain saved configuration fields, candidate results, status/reason
  fields, convergence history, and rerun utility.
- Distinguish deterministic candidate sequences from wall-clock stopping
  behavior.
- Explain comparison checkpoints and the generated analysis output directory.

**Evidence**

- JSON/CSV persistence and replay: [experiment_io.py](../optimizer/experiment_io.py).
- Comparison checkpoint behavior: [comparison.py](../optimizer/comparison.py).
- Analysis generation: [comparison_analysis.py](../optimizer/comparison_analysis.py).
- Experiment instructions: [optimizer README](../optimizer/README.md).

**Claims supported**

- The records preserve GA/benchmark seeds, timestep, base/policy config,
  bounds, search limits, method identifiers, outcomes, and generation
  history.
- Runtime-limited runs can stop at different points across machines; the
  recorded GA records contain Python version but do not record a source
  revision or a fully locked dependency set.
- The source generation CSV writer leaves `best_fitness` blank; the JSON
  history contains `best_generation_error`, which the analysis uses and
  reports as a data-quality issue.

**Figures/tables**

- Table 4 (optional): record types and fields used in the analysis.
- No graph required.

**Still needed**

- Whether source revision, operating system, dependency versions, and
  hardware must be included as a formal reproducibility protocol.
- A decision about how to address the blank `best_fitness` CSV field in a
  future data release. Do not silently edit the records used for this study.

### 10. Experimental Setup

**Purpose and content**

- Report targets 250, 300, and 400 seconds; GA seeds 41, 42, 43; benchmark
  seed 41; timestep 0.05 seconds.
- State GA population 10, five intended generations, 50-candidate evaluation
  cap and configured comparison limits: 50 seconds per GA run, 15 seconds per
  benchmark evaluation, 180 seconds per Grid Search target, and 1,050 seconds
  overall.
- State that the comparison runner executed runs sequentially.
- Explain the difference between an overall comparison being marked
  `completed` (all scheduled runs attempted) and an individual optimizer run
  being complete.

**Evidence**

- Configuration: [comparison.py](../optimizer/comparison.py) and
  [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
- Per-run actual counts/timings: [optimizer_runs.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).
- Runtime limitations: [optimizer README](../optimizer/README.md).

**Claims supported**

- The comparison record contains 12 optimizer runs and reports total elapsed
  time 878.781 seconds.
- All 250s and 300s runs completed their intended work.
- The 400s Grid Search and all three 400s GA runs stopped early. Observed
  runtime limits are application-level watchdogs, not guaranteed real-time
  cutoffs.

**Figures/tables**

- Table 3: experimental settings and maximum planned budgets.
- Table 5: actual candidate counts/statuses and termination per run.

**Still needed**

- Any preregistered protocol, rationale for the seed count, or target
  selection rationale; none was found in the repository.
- Whether a compute-environment description is required by the assignment.

### 11. Results

**Purpose and content**

- Present both the best individual GA run and mean GA performance across all
  three seeds. Include median, worst, sample standard deviation, and run-level
  completion time as useful context.
- Report Grid Search as one result per target, not as a distribution.
- Report evaluations, successful/failed/timed-out counts, generation
  completion, and Grid Search candidate-set exhaustion.
- Keep absolute error in seconds primary; include percentage error as
  secondary context.

**Evidence**

- Target aggregates: [analysis report](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/report.md),
  [analysis JSON](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/analysis.json),
  and [target_statistics.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/target_statistics.csv).
- All run-level best values, configs, counts, and timings:
  [optimizer_runs.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).
- Primary source record: [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json)
  and linked individual records in [ga_records](../results/comparisons/ga_records/).

**Observed results (rounded for outline planning)**

| Target | GA best error (seed) | GA mean error ± sample SD (n=3) | GA median / worst error | GA mean completion time | Grid error | GA evaluations across runs | Grid evaluations |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 250 s | 5.90 s (41) | 10.85 ± 4.43 s | 12.20 / 14.45 s | 260.85 s | 0.08 s | 150; 150 completed, 0 failed, 0 timed out | 100; 100 completed, 0 failed, 0 timed out |
| 300 s | effectively 0 s (42; raw error ≈1.81×10⁻¹¹ s) | 0.12 ± 0.12 s | 0.12 / 0.24 s | 300.04 s | 0.24 s | 150; 150 completed, 0 failed, 0 timed out | 100; 100 completed, 0 failed, 0 timed out |
| 400 s | 0.16 s (43) | 4.84 ± 6.42 s | 2.20 / 12.16 s | 395.16 s | 0.40 s | 134; 131 completed, 0 failed, 3 timed out | 79; 78 completed, 0 failed, 1 timed out |

All three GA runs at 250 s and 300 s completed 5/5 generations. At 400 s,
each completed 4/5 generations. Grid Search completed all 100 candidates at
250 s and 300 s, but only 79/100 at 400 s. The GA's 400s evaluation counts
were 47, 44, and 43 for seeds 41, 42, and 43 respectively.

**Figures/tables**

- Table 5 (primary): target-level comparison with best GA, GA mean and sample
  SD, and Grid Search result.
- Table 6 (supplementary): each of the 12 optimizer runs and best parameter
  configuration.
- Figure 4: [GA vs. Grid Search accuracy](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/accuracy_ga_vs_grid.png);
  the GA error bars are mean ± sample SD across three runs, while Grid Search
  has one observation per target.
- Figure 5: [GA seed variability](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/seed_variability.png);
  emphasize that n=3 seeds per target.
- Figure 6: [evaluation budget](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/evaluation_budget.png);
  hatched bars denote incomplete runs.
- Figure 3: per-target convergence plots linked under Genetic Algorithm
  Methodology.

**Claims supported**

- At 250 s, Grid Search's single result was closer than both the GA mean and
  the best GA run.
- At 300 s, GA's mean error was lower than the Grid Search result; one GA run
  was effectively exact at the numerical precision in the saved result.
- At 400 s, the best GA run was closer than Grid Search, while the mean GA
  error was higher than the single Grid Search error. Both searches were
  incomplete.
- The sample standard deviations quantify variation among the three observed
  GA runs only; they do not establish population-level performance.

**Still needed**

- Any inferential analysis or uncertainty procedure required by the
  assignment. The existing results are descriptive; no significance test or
  confidence interval is present.
- Final precision/rounding policy for reporting near-zero floating-point
  error.

### 12. Convergence Analysis

**Purpose and content**

- Describe generation-level best, average, and worst successful fitness,
  best completion time, successful/failed/timed-out counts, and whether a
  generation was complete or partial.
- Use best-so-far fitness for the existing convergence figures; distinguish
  this from the best score among candidates in each individual generation.
- Explicitly show partial generation 5 for all 400s runs.

**Evidence**

- JSON generation histories: the nine individual GA records in
  [ga_records](../results/comparisons/ga_records/).
- Normalized generation table: [convergence.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/convergence.csv).
- Figure generation logic: [comparison_analysis.py](../optimizer/comparison_analysis.py).

**Claims supported**

- Best-so-far fitness improved between the first and last recorded generation
  in all nine GA runs.
- The last recorded generation at 400 s was partial in each seed and includes
  the timeout status; its completed-candidate fitness values are available.
- The generation CSV `best_fitness` column is blank; the convergence CSV and
  figures use the corresponding JSON `best_generation_error` values and mark
  the source issue.

**Figures/tables**

- Three existing per-target convergence figures: 250 s, 300 s, 400 s
  (links in Section 7).
- [Convergence CSV](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/convergence.csv)
  as supplementary material.

**Still needed**

- Decide whether to include average/worst fitness graphs in addition to the
  saved best-so-far plots. The data are recorded, but those plots are not
  currently generated.

### 13. Discussion

**Purpose and content**

- Interpret each target separately, distinguishing best GA run from average
  GA performance and the single Grid Search result.
- Discuss observed seed variability and best-so-far convergence without
  implying monotonic improvement of every generation's current best score.
- Discuss evaluation counts, incomplete runs, search-space differences, and
  the absence of a Grid Search variance estimate.
- Explain that apparent success at 300 s does not establish general
  superiority; the experiment covers only three targets and three GA seeds
  per target.

**Evidence**

- [analysis report](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/report.md),
  [target statistics CSV](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/target_statistics.csv),
  and [optimizer runs CSV](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).

**Claims supported**

- Relative performance differs by target: Grid Search is better at 250 s;
  GA mean is better at 300 s; at 400 s GA's best run is better but its mean
  is worse, with both methods incomplete.
- Observed best-so-far fitness improved across recorded generations in each
  of the nine runs.
- The experiment is not a matched comparison: GA uses three runs per target
  and a continuous domain, while Grid Search uses one run and a discrete
  candidate set.

**Figures/tables**

- Refer to the Results tables and accuracy, seed-variability, convergence,
  and evaluation-budget figures. Avoid duplicating all data in prose.

**Still needed**

- Any external comparison method, baseline justification, or minimum
  practically meaningful target-error threshold required by the assignment.

### 14. Limitations and Threats to Validity

**Purpose and content**

- Internal validity: partial 400s runs, timeout-driven selection of observed
  candidates, non-equivalent domains and budgets, and only one Grid Search
  run per target.
- Construct validity: the fixed scripted policy and modeled completion time
  may not represent human players or actual Roblox progression.
- External validity: one configured course and three target durations cannot
  establish general behavior across games, targets, policies, or parameter
  spaces.
- Reproducibility: saved settings support reruns, but runtime-limited stops
  can vary; records lack code revision and complete environment lock.
- Data quality: generation CSV `best_fitness` fields are blank, although the
  JSON generation histories preserve the corresponding values.
- Report that comparison-level `completed` means all scheduled runs were
  attempted; per-run completion flags show budget/generation exhaustion.

**Evidence**

- Data and status: [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json),
  [analysis report](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/report.md),
  and individual records under [ga_records](../results/comparisons/ga_records/).
- Runtime/reproducibility documentation: [optimizer README](../optimizer/README.md)
  and [experiment_io.py](../optimizer/experiment_io.py).
- Model assumptions: [root README](../README.md), [benchmark README](../benchmark/README.md),
  [economy.py](../engine/economy.py), and [game_params.py](../config/game_params.py).

**Figures/tables**

- Table 7 (optional): threats to validity, observed evidence, and mitigation
  or future action.
- Retain the incomplete-run hatching in the evaluation-budget figure.

**Still needed**

- Any real-game validation, external player-study data, or model calibration
  required to support claims about Roblox gameplay.

### 15. Conclusion and Future Work

**Purpose and content**

- Answer the research questions within the limits of this experiment.
- Summarize that the GA found close configurations at some targets, but
  performance varied across seeds and targets and the Grid Search comparison
  does not support a general superiority claim.
- Propose future work: complete 400s searches under a preregistered matched
  budget, repeat Grid Search or use repeated randomized baselines where
  meaningful, test more targets/seeds, calibrate against Roblox data, and
  track source/environment provenance.

**Evidence**

- Saved result summaries and discussion evidence: [analysis report](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/report.md)
  and [comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).

**Claims supported**

- Conclusions must be specific to the tested simulator, policy, bounds,
  targets, seeds, and incomplete-run outcomes.
- Do not claim global optimality or general GA superiority.

**Figures/tables**

- No new figure needed; refer to the target comparison and convergence
  results.

**Still needed**

- Assignment-specific required conclusion format or future-work expectations,
  if any.

### 16. References

**Purpose and content**

- Cite the verified algorithm literature, simulation/optimization concepts,
  and any external game-mechanics sources used to justify the model.
- Cite the project repository and software artifacts according to the
  eventual required style, including a revision identifier if available.
- Apply one consistent citation style only after confirming the assignment's
  requirements.

**Evidence**

- Project implementation and docs:
  [source tree](../), [root README](../README.md),
  [benchmark README](../benchmark/README.md), and
  [optimizer README](../optimizer/README.md).
- The inspected repository contains no bibliography or cited academic
  references.

**Claims supported**

- At present, only implementation and saved experiment claims can be tied to
  project artifacts listed in this outline.

**Figures/tables**

- None.

**Still needed**

- Verified bibliographic details for all external claims. Do not fabricate
  titles, authors, venues, publication years, DOIs, or URLs.

## Proposed tables and figures inventory

### Tables

1. **Problem variables and search domains** — three tuned parameters, GA
   continuous bounds, Grid Search discrete values, and the 100-point grid.
2. **Simulator and benchmark configuration** — course definition, policy,
   `dt`, seeds, runtime limits, and episode completion criteria.
3. **GA method settings** — population, generations, tournament size, elite
   count, mutation rate, operators, fitness, bounds, and stopping limits.
4. **Per-run outcomes** — all 12 optimizer runs, including seed, best
   configuration, completion time, error, counts, duration, and termination
   state. Base this on [optimizer_runs.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).
5. **Target-level statistics** — best GA run, mean/median/sample SD/worst GA
   error, GA run counts, Grid Search result and candidate exhaustion. Base
   this on [target_statistics.csv](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/target_statistics.csv).
6. **Optional data-quality/validity table** — missing CSV best fitness and
   incomplete target-400 runs.

### Figures

1. **Architecture diagram** — new diagram derived from code; not an existing
   generated analysis figure.
2. **Benchmark episode timeline** — new schematic derived from policy code.
3. **GA vs. Grid Search accuracy** — existing
   [accuracy figure](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/accuracy_ga_vs_grid.png);
   GA mean ± sample SD, n=3, and one Grid Search result per target.
4. **GA convergence at 250 s, 300 s, and 400 s** — existing
   [250s](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_250.png),
   [300s](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_300.png),
   and [400s](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_400.png)
   plots. These show best-so-far fitness; partial generation points use an
   `X` marker.
5. **GA seed variability** — existing
   [seed variability figure](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/seed_variability.png),
   with three GA observations per target.
6. **Evaluation budget** — existing
   [budget figure](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/evaluation_budget.png);
   hatched bars indicate incomplete optimizer runs.

Before submission, check that figure labels, table captions, numerical
rounding, and source citations match the selected assignment/publication
format. The three-target GA/Grid Search comparison must remain explicitly
qualified as descriptive and non-equivalent in both domain and budget.

## Information gaps to resolve before drafting

1. **Assignment details:** no separate requirements/rubric file was found.
   The required format, length, citation style, and marking criteria therefore
   remain unknown.
2. **Problem motivation:** why the selected game, completion-time objective,
   three targets, and parameter bounds represent a meaningful balancing
   problem.
3. **Model grounding:** source data and validation showing how simulator
   formulas, map/course layout, and glove effects relate to actual Roblox
   gameplay.
4. **Baseline rationale:** why this discrete Grid Search candidate set and
   one run per target are suitable for comparison with three GA runs per
   target.
5. **Incomplete runs:** whether the paper should report only the existing
   results, or whether the research plan permits a separately approved,
   complete follow-up experiment. This outline does not request or run one.
6. **Reproducibility metadata:** code revision, exact Python/platform
   environment, and dependency versions associated with the experiments.
7. **External references:** verified academic sources and authoritative game
   documentation; none are supplied in the repository.
8. **Analysis policy:** desired rounding/significant figures and treatment of
   the near-zero numerical error at 300 seconds.

## Recommended writing order

1. Finalize the problem definition and evidence-backed method details.
2. Draft Experimental Setup and Results directly from the saved records and
   analysis CSV/JSON; preserve all partial-run qualifiers.
3. Draft Simulator Design, Benchmark Policy, GA Methodology, Grid Search, and
   Architecture from the implementation.
4. Write Discussion and Limitations after the results tables and figures are
   stable.
5. Write Introduction and Background after the contribution and limits are
   clear; add only verified external literature.
6. Write Conclusion, then Abstract last.
7. Apply the assignment's actual structure and citation requirements once
   confirmed; verify every numerical claim against the source records.
