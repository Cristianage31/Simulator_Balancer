# GA vs. Grid Search statistical analysis

Source comparison: `C:\Users\Crist\Tycoon_Balancer\results\comparisons\comparison-eac6768a1b664b2da2591fd2fea8f2bc.json`

This is a descriptive analysis of saved runs only. It does not rerun either optimizer and makes no global-optimality claim.

## Summary by target

| Target | GA best error (seed) | GA mean error ± sample SD | GA median | Grid error | GA evals (3 seeds) | Grid evals |
|---:|---:|---:|---:|---:|---:|---:|
| 250.0s | 5.9000s (seed 41) | 10.8500s ± 4.4320s | 12.2000s | 0.0800s | 150 | 100 |
| 300.0s | 0.0000s (seed 42) | 0.1200s ± 0.1200s | 0.1200s | 0.2400s | 150 | 100 |
| 400.0s | 0.1600s (seed 43) | 4.8400s ± 6.4208s | 2.2000s | 0.4000s | 134 | 79 |

## Interpretation

- At 250.0s, mean GA absolute error (10.8500s) was higher than the Grid Search error (0.0800s); the best GA run was 5.9000s.
- Best-so-far fitness improved from the first to the last recorded generation for 3/3 GA seeds at 250.0s.
- Recorded evaluation use at 250.0s was 150 across GA seeds versus 100 for Grid Search; GA used more total evaluations. Grid Search candidate-set exhaustion: True.
- At 300.0s, mean GA absolute error (0.1200s) was lower than the Grid Search error (0.2400s). The best GA run was 0.0000s.
- Best-so-far fitness improved from the first to the last recorded generation for 3/3 GA seeds at 300.0s.
- Recorded evaluation use at 300.0s was 150 across GA seeds versus 100 for Grid Search; GA used more total evaluations. Grid Search candidate-set exhaustion: True.
- At 400.0s, mean GA absolute error (4.8400s) was higher than the Grid Search error (0.4000s); the best GA run was 0.1600s.
- Best-so-far fitness improved from the first to the last recorded generation for 3/3 GA seeds at 400.0s.
- Recorded evaluation use at 400.0s was 134 across GA seeds versus 79 for Grid Search; GA used more total evaluations. Grid Search candidate-set exhaustion: False.

- GA variability uses the sample standard deviation across three seeded runs per target; Grid Search has one deterministic result per target, so no Grid Search run-to-run variance is estimable.
- Failed and timed-out evaluations are counted but excluded from successful candidate fitness and completion-time statistics.
- The target-400 Grid Search evaluated only 79/100 candidates and each target-400 GA run completed 4/5 generations. Their best completed candidates remain reportable, but the searches were incomplete.
- The search spaces differ: Grid Search samples the specified discrete candidate set; GA searches continuous parameter values within the stated bounds. Total GA effort aggregates three seeds, whereas Grid Search ran once. These budget and domain differences prevent a definitive optimizer ranking.

## Data quality

Individual GA records verified against the main comparison: 9/9.

Detected data issues:
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\d03eadc912204450b734a31ffe874568_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\acacac931a3d432ab087c1fa0ae71685_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\e32ae553ce6d4a2284a42138e1567f4e_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\97e31ecc04784821898188fe763a9762_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\80329947d04e4278bf244a982ee823c8_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\c56fc5eb9787486a964954f81eacb868_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\b68237b495744344a7faa94751493961_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\902103718c3b4381abd297507fa49fdd_generations.csv`)
- `generation_csv_best_fitness_missing`: 5 generation CSV row(s) leave best_fitness blank although the individual JSON contains best_generation_error. Analysis uses the JSON value. (`C:\Users\Crist\Tycoon_Balancer\results\comparisons\ga_records\95ff64c4c3df4482af8f75b4d180b175_generations.csv`)

Generation convergence was read from each individual JSON `generation_history`. In the generation CSVs, the `best_fitness` column is blank; the JSON `best_generation_error` field was used instead and the CSV limitation is recorded above.

## Figures

- `accuracy_ga_vs_grid.png`
- `seed_variability.png`
- `evaluation_budget.png`
- `convergence_target_250.png`
- `convergence_target_300.png`
- `convergence_target_400.png`

All figures show the observed runs only. Error bars for GA accuracy are mean ± sample standard deviation (n=3); partial-run markers are shown in convergence and evaluation-budget figures.
