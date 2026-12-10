# Technical and Experimental Sections — First Draft

## 1. Problem Definition

This study treats game balancing as a bounded parameter-search problem over a
configurable simulator. For a specified target completion time \(T\), an
optimizer proposes a simulation configuration \(\theta\), and the fixed
benchmark player executes one episode under that configuration. If the episode
completes at simulated time \(t(\theta)\), its objective value is the absolute
target-time error

\[
f(\theta;T)=|t(\theta)-T|.
\]

The optimization task is to find a configuration with a small \(f\), subject
to the parameter bounds and evaluation/runtime limits. A percentage error is
also reported as \(100f/T\). A failed or timed-out episode has no valid
completion time and therefore receives no fitness value; it is not treated as
a successful candidate or assigned a fabricated penalty.

The benchmark completion condition is the simulator's `game_complete` state,
reached after all 10 walls in each of 30 configured stages have been
destroyed. The reported completion time is `SimulatorEngine.elapsed_time`.
It is **simulated game time**, not the host computer's wall-clock execution
duration. Wall-clock time is measured separately for optimizer and evaluation
runtime safeguards.

The comparison optimizes three configuration parameters:

**Table 1. Tuned parameters and comparison search domains.**

| Parameter | Meaning in the simulator | GA search domain | Grid Search values |
|---|---|---:|---|
| `walk_speed_addition` | Increment to walkspeed for each player level gained | Continuous, 1.0–2.0 | 1.0, 1.25, 1.5, 1.75, 2.0 |
| `initial_walkspeed` | Player's starting walkspeed | Continuous, 16.0–22.0 | 16.0, 18.0, 20.0, 22.0 |
| `win_reward_exponent` | Exponent in the stage-reward formula | Continuous, 2.0–2.4 | 2.0, 2.1, 2.2, 2.3, 2.4 |

The Grid Search candidate set is the Cartesian product of its listed values
(100 configurations). It is a discrete subset of the GA's bounded domain,
not the same set of candidates. The experiment evaluates target times of
250, 300, and 400 simulated seconds.

The tuned parameters influence different parts of the measured episode.
`initial_walkspeed` sets the starting movement speed; `walk_speed_addition`
sets how much speed increases as Punch Power-derived XP raises player level;
and `win_reward_exponent` determines stage rewards, which can finance glove
upgrades under the benchmark policy. The search changes simulator parameters,
not the benchmark player's action-selection policy.

The bounds and targets are present in the implementation and experiment
records, but the inspected project materials do not document why these
particular values were selected. **[AUTHOR CLARIFICATION NEEDED: provide the
rationale or provenance for the target times and parameter bounds.]**

Implementation sources: [`SimulationConfig`](../config/simulation_config.py),
the GA's [`DEFAULT_PARAMETER_BOUNDS`](../optimizer/genetic_algorithm.py),
the comparison's [`GRID_CANDIDATE_VALUES`](../optimizer/comparison.py), and
the benchmark completion logic in
[`episode.py`](../benchmark/episode.py).

## 2. System Architecture and Design

The system separates simulation mechanics, benchmark actions, optimization,
and experiment analysis. The configuration layer supplies parameters and
course geometry. `SimulatorEngine` owns the player, training system, wall
combat state, elapsed simulated time, and seeded random generator. The
benchmark creates a fresh engine and applies a fixed baseline policy. The
optimizers vary selected configuration fields and evaluate the same benchmark.
Persistence and analysis operate on saved optimizer results rather than
changing the simulator.

The principal evaluation path is:

```text
       target + base SimulationConfig
                  |
                  v
          GA or Grid Search
                  |
          candidate parameters
                  v
       BenchmarkEpisode / run_benchmark
                  |
                  v
      SimulatorEngine and game state
                  |
                  v
     BenchmarkResult (status, simulated time)
                  |
                  +------ fitness/status ------> GA or Grid Search
                  |
                  +------ saved records ------> JSON / CSV
                                                   |
                                                   v
                                          analysis and figures
```

The fitness/status feedback is used by the optimizer to rank candidates or
construct later GA generations; it is not a second player-policy decision
loop.

`SimulationConfig` is a dataclass containing the mechanics and balance
parameters. `SimulatorEngine.reset()` validates the configuration and
constructs a new `PlayerState`, `TrainingSystem`, `WallCombat`, and
`random.Random(seed)`. Each benchmark episode creates its own engine, so a
candidate evaluation does not intentionally carry player or wall state into a
subsequent evaluation.

The engine exposes state-changing operations such as movement, training,
combat, clicking, reward collection, shopping, and purchasing. The benchmark
policy chooses when to call these operations; the engine enforces action
preconditions and advances the mechanics. The GA and Grid Search do not choose
player actions. They select simulation configurations and compare the
resulting benchmark completion-time errors.

During the controlled comparison, the GA evaluates candidates in spawned
worker processes so an individual benchmark can be terminated at a wall-clock
deadline. The comparison runner evaluates the nine GA runs and three Grid
Search runs sequentially. Grid Search candidates are likewise run through
isolated workers by the comparison wrapper. These safeguards belong to the
comparison/optimizer execution path; they are distinct from the simulated
episode's duration and step limits.

The architecture is implemented in
[`simulation.py`](../engine/simulation.py),
[`state.py`](../engine/state.py), [`episode.py`](../benchmark/episode.py),
[`genetic_algorithm.py`](../optimizer/genetic_algorithm.py),
[`grid_search.py`](../optimizer/grid_search.py),
[`comparison.py`](../optimizer/comparison.py),
[`experiment_io.py`](../optimizer/experiment_io.py), and
[`comparison_analysis.py`](../optimizer/comparison_analysis.py).

## 3. Simulator Design

### State and initialization

At the start of an episode, the player has Punch Power 1.0, level 1, zero
total XP, zero collected and pending Wins, and walkspeed equal to
`SimulationConfig.initial_walkspeed`. Rebirth count is zero. The initial
Punch Power, training, glove, and aura multipliers are 1.0. Manual-click and
autoclick timers, training state, movement state, stage progress, and wall
health are initialized by their respective state/mechanics components.
`reset()` constructs fresh components and resets `elapsed_time` to zero.

The course contains 30 ordered stages with 10 walls per stage. A stage's
health is calculated from `first_wall_health`, a stage-dependent multiplier,
and `wall_exponent`; the configured wall-health distribution allocates that
health across its 10 walls. Walls are addressed in order. When Punch Power
exceeds the current wall's remaining health, excess damage can be applied to
subsequent walls in that stage. The next stage is entered only after all
walls in the current stage are destroyed.

### Progression and combat mechanics used by the benchmark

Manual clicks and autoclick events add Punch Power. The gain per click is
calculated from `base_click_power`, the player's default Punch Power
multiplier, glove multiplier, and aura multiplier. Training adds Punch Power
using the station multiplier and the player's training, glove, and aura
multipliers. In both paths, the same gained amount is passed to progression as
XP. The progression system updates total XP and level; walkspeed is then
calculated as

\[
\text{walkspeed} =
\text{initial\_walkspeed} +
(\text{level}-1)\times\text{walk\_speed\_addition}.
\]

During combat, each manual or automatic click power-generation event deals
damage equal to the player's current cumulative Punch Power; it does not use
only the increment from that click, nor does the damage consume Punch Power.
Damage is applied to the first surviving wall and can carry over sequentially
to later walls in the same stage. Destroying the final wall of a stage advances
stage state and creates pending Wins according to

\[
\text{stage reward} =
\text{base\_win\_reward}\times
(\text{win\_reward\_exponent})^{(\text{stage}-1)}.
\]

Pending Wins are distinct from collected Wins. Reward collection transfers
pending Wins to the player's balance and returns the player to the lobby; it
does not reset the current stage or restore destroyed walls. The benchmark
collects rewards when it has selected a glove purchase to make. Glove
purchases deduct Wins and set a glove multiplier. In `purchase_glove`,
`power_bonus_base` is assigned to `glove_multiplier`; the implementation
labels this as a placeholder multiplicative factor. Its correspondence to
glove statistics in a live Roblox game has not been validated.

The simulator contains aura inventory, orb-hatching, and aura-mastery
mechanics, but the benchmark policy does not hatch or equip auras. Player
state also includes rebirth counters and multipliers, but the code marks
rebirth implementation as reserved for future work; it does not implement a
rebirth action or progression mechanic. The aura multiplier therefore remains
at its initial value of 1.0 during these runs; no aura progression or rebirth
progression changes the reported results.

### Time advancement

The comparison uses `dt = 0.05` seconds. This is the engine's default step
duration and, in the benchmark path, the maximum requested advancement
duration for one policy iteration; it is not a wall-clock delay. The
`step(duration=...)` API can accept a caller-supplied duration, which is
internally divided at relevant event boundaries. In the benchmark path, the
engine can divide the requested interval at movement completion, autoclick
timing, training timing, or (when requested) manual-click readiness. It
advances position and timers over each subinterval, updates elapsed simulated
time, then processes due autoclick events followed by due training events.
When `stop_at_policy_event=True`, it can return control to the policy at
movement, wall/stage, or manual-click-ready events. Manual clicks themselves
are explicit policy actions, not automatically generated by the engine's
manual cooldown timer.

Consequently, a benchmark policy decision is not simply one action per
uninterrupted `dt` tick: the policy and engine can synchronize at event
boundaries while still advancing the simulation in intervals no larger than
the configured `dt`. The benchmark result's `steps` field counts calls to
environment advancement, not clicks, combat actions, or all internal
subintervals. A duration limit is expressed in simulated seconds; optimizer
deadlines are separately measured in wall-clock seconds.

The implementation of state, formulas, and time advancement is in
[`simulation.py`](../engine/simulation.py),
[`state.py`](../engine/state.py), [`movement.py`](../engine/movement.py),
[`training.py`](../engine/training.py),
[`combat.py`](../engine/combat.py),
[`progression.py`](../engine/progression.py),
[`economy.py`](../engine/economy.py),
[`game_params.py`](../config/game_params.py), and
[`wall_simulation.py`](../config/wall_simulation.py). The Roblox fidelity of
these modeled mechanics has not been validated in the project materials. The
repository also does not establish the empirical origin or calibration of
these formulas. **[AUTHOR CLARIFICATION NEEDED: identify any source data or
calibration used for the wall-health, reward, XP, training, and equipment
formulas; otherwise characterize them as simulator assumptions.]**

## 4. Benchmark Player Policy

The benchmark is a fixed scripted policy, `_BaselinePlayerPolicy`, not the
Genetic Algorithm and not a learned or adaptive player agent. The GA changes
the simulation configuration; the benchmark's action rules remain fixed.
`BaselinePolicyConfig` sets the initial training duration to 5.0 simulated
seconds and selects `station_1`. In the comparison's default
`SimulationConfig`, autoclicking is enabled with a 0.15-second interval and
the manual-click cooldown is 0.12 seconds.

The policy begins by moving from the spawn position to training station 1.
While traveling, it attempts a manual click whenever the engine reports that
the cooldown allows one. Once at the station, it trains until the simulated
training deadline has elapsed, also attempting manual clicks while training.
After training, it proceeds to the current wall. It starts combat only when
within interaction distance, and attempts a manual click during combat when
ready. If the player is in combat but no longer within interaction distance
of the active wall, the policy stops combat and repositions.

The configured autoclicker is enabled independently of those explicit manual
actions and continues generating Punch Power during the episode. When the
policy identifies a higher-tier glove that is affordable using collected plus
pending Wins, it collects any pending reward, travels to the glove shop,
purchases the highest-tier affordable upgrade, and resumes wall progression.
Reward collection returns the player to the lobby while preserving stage and
wall progress. The policy does not purchase or hatch aura orbs, equip auras,
or rebirth.

Under the current implementation, these rules make the benchmark repeatable
for a fixed configuration, policy, seed, timestep, and limits. They do not
establish that the scripted behavior represents human player behavior. The
five-second training interval and other fixed policy decisions are encoded in
the implementation, but a design rationale is not documented.
**[AUTHOR CLARIFICATION NEEDED: explain the intended player archetype and
rationale for the baseline policy and its five-second initial training
period, if known.]**

The action sequence and failure checks are implemented in
[`episode.py`](../benchmark/episode.py), with mechanics enforced by
[`simulation.py`](../engine/simulation.py). The benchmark documentation is in
[`benchmark/README.md`](../benchmark/README.md).

## 5. Genetic Algorithm Methodology

### Candidate representation and objective

Each candidate is a mapping with the three real-valued parameters
`walk_speed_addition`, `initial_walkspeed`, and `win_reward_exponent`, sampled
within the bounds in Section 1. For a completed benchmark, its fitness is the
absolute completion-time error \(f(\theta;T)=|t(\theta)-T|\); lower values are
preferred. Failed or timed-out evaluations retain their status and reason but
have no fitness. The best-so-far candidate is selected only from completed
evaluations.

### Operators and generation loop

The initial population is sampled uniformly and independently within each
parameter's bounds using a seeded `random.Random` instance. The comparison
uses a population size of 10 and intends five generations. The initial
population is generation 1. For each later generation, the algorithm first
copies one elite candidate from the prior generation. It fills the remaining
population by selecting parents with tournament selection (tournament size
3), applying blend arithmetic crossover, and then applying per-gene mutation
with probability 0.1. For a parameter, crossover uses

\[
x_{\mathrm{child}}=\alpha x_1+(1-\alpha)x_2,\qquad \alpha\sim U(0,1),
\]

and clamps the result to that parameter's bounds. A mutated gene is replaced
by a new uniform sample from its full bound interval. The elite count is 1.

These are the operators present in the project implementation; no claim is
made here that they are uniquely optimal or that they were selected through a
separate hyperparameter study. **[CITATION NEEDED: cite an appropriate
scholarly source if the paper discusses standard GA terminology or theoretical
properties.]** The repository does not document the rationale for the
population size, generation count, tournament size, elite count, mutation
rate, evaluation budget, runtime limits, or search bounds.
**[AUTHOR CLARIFICATION NEEDED: provide that rationale if it exists.]**

### Evaluation and stopping

For the comparison, each GA run has a maximum of 50 candidate evaluations, a
50-second wall-clock run limit, and a 15-second wall-clock timeout per
benchmark evaluation. The benchmark itself is also bounded by 3,600 simulated
seconds and 1,000,000 advancement calls. The comparison passes benchmark seed
41 and `dt = 0.05`; GA seeds are 41, 42, and 43. A GA generation is marked complete when all candidate slots have been
processed. A candidate recorded as failed or timed out does not, by itself,
make the generation partial; a run-level deadline, evaluation cap, or
exception that interrupts the candidate loop can do so. Partial generation
summaries retain the evaluations already completed.

The implementation preserves the best completed candidate if a run stops
early. Evaluation exceptions and worker failures are represented as failed
evaluations; wall-clock deadlines produce timeout status. These outcomes are
not assigned numeric fitness. The run records termination reason and
completed-generation count separately from the intended generation count.

Algorithm implementation: [`genetic_algorithm.py`](../optimizer/genetic_algorithm.py).
The settings and outcomes for the comparison are in the
[main comparison record](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json)
and the individual records under
[`ga_records/`](../results/comparisons/ga_records/).

## 6. Grid Search Baseline

The comparison's Grid Search evaluates the Cartesian product of three
explicit parameter lists:

- `walk_speed_addition`: 1.0, 1.25, 1.5, 1.75, and 2.0;
- `initial_walkspeed`: 16.0, 18.0, 20.0, and 22.0; and
- `win_reward_exponent`: 2.0, 2.1, 2.2, 2.3, and 2.4.

The product contains \(5\times4\times5=100\) discrete candidates per target.
The same benchmark policy, benchmark seed 41, and timestep 0.05 seconds are
used. Completed candidates are ranked by absolute target-time error. Failed
and timed-out candidates have no valid fitness and are not included in that
ranking.

The generic search implementation enumerates the product of the supplied
candidate values. For this comparison, `optimizer.comparison` supplies the
lists above and wraps each candidate evaluation in a spawned worker. Its
limits are 15 seconds per candidate, 180 seconds per target's Grid Search,
and 1,050 seconds for the complete comparison. The underlying benchmark is
limited to 3,600 simulated seconds or 1,000,000 advancement calls. These
wall-clock safeguards are distinct from the simulated-time cap.

The GA and Grid Search domains overlap but are not equivalent. Grid Search
uses a finite discrete subset of the GA's continuous bounds. Moreover, three
GA runs were performed per target while Grid Search was run once, so aggregate
candidate budgets differ even before considering the timeout-limited 400-second
runs. This is a comparison of the existing methods under the recorded
conditions, not a matched-budget comparison. The run counts and search domains
also do not support an inferential ranking of the methods.

The standalone defaults in `grid_search()` are not the candidate set used in
this experiment: they vary `first_wall_health` over 80, 100, and 120 and
`base_wall_health_multiplier` over 1.31, 1.41, and 1.51. The comparison
runner explicitly overrides those defaults with the three parameter lists
above. This distinction matters when reproducing the comparison from the
generic optimizer API.

The enumeration and fitness ranking are implemented in
[`grid_search.py`](../optimizer/grid_search.py); comparison-specific values
and process deadlines are in
[`comparison.py`](../optimizer/comparison.py). The comparison run data are
embedded in the [saved comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
**[CITATION NEEDED: add a scholarly source only if the paper makes broader
claims about Grid Search as a general optimization method.]**
The project materials do not explain why this grid spacing or the single
Grid Search run per target was selected. **[AUTHOR CLARIFICATION NEEDED:
provide the candidate-set and baseline-run rationale, if available.]**

## 7. Experiment Persistence and Reproducibility

Each saved GA experiment is represented by a JSON record accompanied by an
evaluation-level CSV and a generation-level CSV. The JSON includes a schema
version, unique experiment ID, UTC timestamp, Python version, complete
experiment configuration, aggregate summary, individual evaluations, and
generation history. Configuration fields include the target, GA and benchmark
seeds, timestep, parameter bounds, base simulation and policy configurations,
population/generation/evaluation limits, timeouts, operator settings, and
benchmark duration/step limits. Evaluation entries include candidate ID,
generation, parameter values, benchmark status, completion time when
available, fitness, evaluation duration, failure/timeout reasons, and the
benchmark result. The summary records termination reason, completed
generations, evaluation counts by status, best configuration and result, and
wall-clock duration.

The evaluation CSV is candidate-level; the generation CSV is
generation-level. Files are created exclusively and unique experiment IDs or
collision suffixes prevent overwriting earlier records. The comparison
runner's top-level JSON contains its plan and optimizer runs, including
Grid Search candidate records and links to the individual GA records. It
updates the comparison checkpoint as work proceeds. The statistical analysis
is written separately under `results/analysis/`.

The replay utility reconstructs the saved `SimulationConfig` and
`BaselinePolicyConfig`, checks that required settings and supported operator
identifiers are present, and invokes the GA with the saved target, seeds,
bounds, timestep, limits, and other settings. Under the same code and Python
version, the saved GA seed reproduces the candidate sequence; with the same
benchmark configuration and deterministic policy path, the benchmark seed
reproduces episode outputs.
Wall-clock durations naturally vary; because runtime deadlines can end a run
at different points on different machines, the same settings do not guarantee
an identical partial-run boundary. The records include the Python version but
do not include a source revision identifier or a fully locked dependency
environment, which limits end-to-end reproducibility.

One data-format limitation affects convergence reporting: all 45 individual
generation-CSV rows have a blank `best_fitness` field, although the individual
JSON generation histories contain `best_generation_error`. The analysis
detected this condition and used the JSON history for the corresponding
convergence values; it did not fill in or alter the saved experiment records.

Persistence and replay are implemented in
[`experiment_io.py`](../optimizer/experiment_io.py); comparison checkpointing
is in [`comparison.py`](../optimizer/comparison.py); record verification and
derived outputs are in
[`comparison_analysis.py`](../optimizer/comparison_analysis.py). The
experiment instructions are in
[`optimizer/README.md`](../optimizer/README.md).

## 8. Experimental Setup

The comparison evaluated three target completion times. For each target, the
GA was run three times with GA seeds 41, 42, and 43, while benchmark seed and
timestep were held constant across both methods.

**Table 2. Comparison settings and configured runtime safeguards.**

| Setting | Genetic Algorithm | Grid Search |
|---|---|---|
| Targets | 250, 300, and 400 simulated seconds | 250, 300, and 400 simulated seconds |
| Runs per target | 3 (GA seeds 41, 42, 43) | 1 |
| Benchmark seed | 41 | 41 |
| Timestep | 0.05 s | 0.05 s |
| Search domain | Continuous bounds for three parameters | 100 discrete combinations |
| Maximum evaluations per run | 50 | 100 candidates |
| Wall-clock run limit | 50 s per GA run | 180 s per target |
| Candidate wall-clock timeout | 15 s per benchmark evaluation | 15 s per candidate |
| Benchmark episode safeguards | 3,600 simulated seconds or 1,000,000 advancement calls | 3,600 simulated seconds or 1,000,000 advancement calls |
| Overall comparison limit | 1,050 s | 1,050 s |

The planned maximum was 9 GA runs and 3 Grid Search runs (12 optimizer runs),
with up to 450 GA evaluations and 300 Grid Search evaluations, or 750 total
candidate evaluations. Runs were executed sequentially. The main comparison
record reports 878.781 seconds of wall-clock comparison duration. This
execution duration is not a simulated completion time.

All runs attempted for 250- and 300-second targets completed their intended
optimizer work: each GA run evaluated 50 candidates over five completed
generations, and each Grid Search exhausted its 100-candidate set. For the
400-second target, each GA run completed four of five intended generations;
the Grid Search stopped after 79 of 100 candidates. Thus the comparison
record's overall status indicates that scheduled runs were attempted, not
that every individual search exhausted its budget.

The design was not a matched-budget experiment. The GA's 50-evaluation cap
applies to each of three seeds per target, whereas one Grid Search run has a
100-candidate set per target. The aggregate GA effort for a target can
therefore reach 150 evaluations. The methods also use different candidate
sets, and the 400-second searches were stopped early by their wall-clock
limits.

The records establish the selected three GA seeds and one Grid Search run per
target, but not the rationale for that replication design.
**[AUTHOR CLARIFICATION NEEDED: explain the intended rationale for the run
counts, or retain this as a study-design limitation.]**

The targets, seeds, timestep, candidate lists, and execution limits are
recorded in [`comparison.py`](../optimizer/comparison.py) and the
[comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json).
Run-level timings and statuses are in
[`optimizer_runs.csv`](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv).
The configured wall-clock limits are application watchdog deadlines rather
than strict real-time guarantees: worker termination, process joins, and
filesystem operations can add overhead. In the saved runs, for example, one
GA run lasted 50.281 s against its 50 s limit, and the 400-second Grid Search
lasted 180.672 s against its 180 s per-target limit.

## 9. Results

The saved comparison contains nine GA runs and three Grid Search runs. The
analysis verified all nine individual GA records against the main comparison
record. Statistics below use each run's best completed candidate. Failed and
timed-out evaluations are counted but excluded from successful-candidate
fitness and completion-time statistics. GA means and sample standard
deviations describe the three observed GA runs per target; Grid Search has
only one run per target.

### Target-level accuracy and evaluation outcomes

**Table 3. Target-time accuracy; GA summaries are across three run-level best candidates.**

| Target | GA best completion (seed) | GA best absolute error | GA mean absolute error ± sample SD | GA median / worst absolute error | GA mean completion time | GA mean percentage error | Grid best completion | Grid absolute / percentage error |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 250 s | 255.90 s (41) | 5.90 s | 10.85 ± 4.43 s | 12.20 / 14.45 s | 260.85 s | 4.34% | 250.08 s | 0.08 s / 0.032% |
| 300 s | 300.00 s (42) | approximately 0 s (raw: \(1.81\times10^{-11}\) s) | 0.12 ± 0.12 s | 0.12 / 0.24 s | 300.04 s | 0.04% | 299.76 s | 0.24 s / 0.080% |
| 400 s | 399.84 s (43) | 0.16 s | 4.84 ± 6.42 s | 2.20 / 12.16 s | 395.16 s | 1.21% | 399.60 s | 0.40 s / 0.100% |

The 300-second GA best is effectively exact at the numerical precision of the
saved run; the raw residual is a floating-point-scale difference, not
evidence of meaningful sub-picosecond simulation precision. The tabulated
mean completion time and mean percentage error are averages over the three
GA runs' best completed candidates.

Across all targets and both methods, the records contain 713 candidate
evaluations: 709 completed, zero failed, and four timed out.

**Table 4. Actual evaluation counts and completion status.**

| Target | GA evaluations (completed / failed / timed out) | GA generations completed | Grid evaluations (completed / failed / timed out) | Grid candidate set exhausted? |
|---:|---:|---:|---:|---|
| 250 s | 150 (150 / 0 / 0) | 5/5 for each of 3 runs | 100 (100 / 0 / 0) | Yes |
| 300 s | 150 (150 / 0 / 0) | 5/5 for each of 3 runs | 100 (100 / 0 / 0) | Yes |
| 400 s | 134 (131 / 0 / 3) | 4/5 for each of 3 runs | 79 (78 / 0 / 1) | No |

At 250 seconds, the single Grid Search result had lower absolute error than
both the best GA run and the GA mean. At 300 seconds, the GA mean error was
lower than the Grid Search error, and the best GA run was effectively exact.
At 400 seconds, the best GA run was closer than the single Grid Search result,
but the GA mean error was higher; both methods were incomplete. These are
descriptive comparisons under the recorded conditions, not evidence of
statistical significance or a general ranking.

The 400-second GA result with the smallest error (0.16 s, seed 43) was
observed in that run's partial fifth generation. It is a valid completed
candidate evaluation, but it does not indicate what the unevaluated remainder
of that generation or a sixth generation would have produced. The other
400-second GA runs evaluated 47 candidates (46 completed, 1 timed out) for
seed 41 and 44 candidates (43 completed, 1 timed out) for seed 42; seed 43
evaluated 43 candidates (42 completed, 1 timed out). The Grid Search's best
candidate was selected from its 78 completed evaluations, not from its one
timed-out candidate.

Accordingly, the 400-second GA mean and best-run figures summarize the best
completed candidates found before each run stopped; they are not outcomes
from three completed five-generation searches. The Grid Search result is
likewise the best observed among a candidate set that was not fully evaluated.

### Best configurations

The following are the best completed configurations found in each method's
recorded run for each target; they are not claims of globally optimal
configurations.

**Table 5. Best completed configurations observed in each method's recorded runs.**

| Target | Method and run | `walk_speed_addition` | `initial_walkspeed` | `win_reward_exponent` |
|---:|---|---:|---:|---:|
| 250 s | GA, seed 41 | 1.901605 | 20.880595 | 2.320816 |
| 250 s | Grid Search | 2.00 | 18.0 | 2.4 |
| 300 s | GA, seed 42 | 1.750520 | 16.635029 | 2.135534 |
| 300 s | Grid Search | 1.75 | 18.0 | 2.1 |
| 400 s | GA, seed 43 | 1.045555 | 16.494073 | 2.308466 |
| 400 s | Grid Search | 1.25 | 16.0 | 2.0 |

The comparison values are reproduced in
[`target_statistics.csv`](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/target_statistics.csv)
and [`optimizer_runs.csv`](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/optimizer_runs.csv);
the detailed candidate-level evidence is in the
[comparison JSON](../results/comparisons/comparison-eac6768a1b664b2da2591fd2fea8f2bc.json)
and linked GA experiment records.

Figure 1 compares the mean GA error with the single Grid Search error for
each target. The GA error bars represent sample standard deviation across
three runs, not confidence intervals. The figure therefore summarizes
observed variation and does not provide an inferential comparison.

![Figure 1. GA mean absolute error and Grid Search absolute error by target.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/accuracy_ga_vs_grid.png)

*Figure 1. GA mean absolute error (error bars: sample standard deviation,
\(n=3\)) and the single Grid Search absolute error at each target.*

Figure 2 shows the individual GA errors by seed. It makes the three-run
sample size visible; it should not be interpreted as a population
distribution.

![Figure 2. GA run-level absolute error by target and seed.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/seed_variability.png)

*Figure 2. Run-level GA absolute errors for the three observed seeds at each
target.*

Figure 3 reports the actual evaluation counts. Its incomplete-run styling
distinguishes candidate counts from the planned budgets, particularly for
the 400-second target.

![Figure 3. Actual optimizer evaluations by target.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/evaluation_budget.png)

*Figure 3. Actual evaluation counts; incomplete optimizer runs are
distinguished in the figure.*

## 10. Convergence Analysis

Generation histories record the generation number, number of evaluations,
successful/failed/timed-out counts, whether the generation completed,
best-generation fitness, best-so-far fitness and configuration, average and
worst fitness among successful evaluations, and best completion time. The
analysis uses JSON `generation_history` as its source of truth for
`best_generation_error`, because the corresponding `best_fitness` values are
blank in the individual generation CSVs. The generation-level table contains
45 rows (nine runs by five intended generations); the last generation is
partial for each 400-second GA run.

The following sequences show **best-so-far absolute error in seconds** by
generation. The fifth value marked `*` is the recorded partial fifth
generation, not a completed generation. Values are rounded for readability.

**Table 6. Best-so-far absolute error (seconds) by GA generation and seed.**

| Target | GA seed | Generation 1 | Generation 2 | Generation 3 | Generation 4 | Generation 5 |
|---:|---:|---:|---:|---:|---:|---:|
| 250 s | 41 | 14.90 | 14.90 | 10.55 | 5.90 | 5.90 |
| 250 s | 42 | 28.88 | 28.88 | 17.60 | 14.12 | 12.20 |
| 250 s | 43 | 54.80 | 48.56 | 48.56 | 15.20 | 14.45 |
| 300 s | 41 | 3.48 | 1.44 | 0.24 | 0.24 | 0.12 |
| 300 s | 42 | 11.55 | approximately 0 | approximately 0 | approximately 0 | approximately 0 |
| 300 s | 43 | 4.80 | 1.44 | 1.08 | 0.24 | 0.24 |
| 400 s | 41 | 15.16 | 15.16 | 15.16 | 12.16 | 12.16* |
| 400 s | 42 | 4.52 | 3.88 | 2.20 | 2.20 | 2.20* |
| 400 s | 43 | 8.44 | 4.85 | 0.80 | 0.56 | 0.16* |

The best-so-far error decreased from generation 1 to the last recorded
generation in all nine runs. Best-so-far is defined as the best completed
candidate observed up to that point and therefore cannot increase; this
descriptive pattern is not independent evidence of convergence to a global
optimum. It also does not imply that every generation's average or
current-generation best fitness improved monotonically. Generations 1–5 were
complete for all 250- and 300-second runs; generation 5 was partial for all
three 400-second runs. At 400 seconds, GA seeds 41, 42, and 43 evaluated
7, 4, and 3 candidates in partial generation 5, respectively. Their
successful counts in that partial generation were 6, 3, and 2, with one
timed-out evaluation in each run. No failures were recorded.

Figures 4(a)–4(c) plot best-so-far fitness over generations for the 250-,
300-, and 400-second targets, respectively. The marker on the partial final
generation at 400 seconds distinguishes observed values from completed
generations.

![Figure 4(a). GA convergence at the 250-second target.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_250.png)

![Figure 4(b). GA convergence at the 300-second target.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_300.png)

![Figure 4(c). GA convergence at the 400-second target.](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/figures/convergence_target_400.png)

*Figure 4. Best-so-far absolute error by generation for (a) 250 s, (b) 300 s,
and (c) 400 s. The fifth generation is partial for all three 400-second runs.*

The normalized [`convergence.csv`](../results/analysis/comparison-analysis-20261209T194959.253648Z-5e2c66ba/convergence.csv)
contains best-generation and best-so-far fitness, average and worst fitness,
successful and unsuccessful status counts, best completion time, and a
partial-generation indicator for each recorded generation. It also flags the
missing generation-CSV `best_fitness` values. Those missing CSV cells do not
prevent this analysis from extracting the JSON history, but should be
disclosed when sharing the raw records.
