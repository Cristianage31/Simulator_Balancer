# Benchmark Episode

`run_benchmark` runs a fresh simulator instance and returns an `EpisodeStatus` plus
simulated-time and progression metrics. `completed` means the simulator's existing
`game_complete` flag was reached: all 10 walls in each of the 30 configured stages
were destroyed. `timeout` identifies the reached duration or step limit; `failed`
identifies an invalid configuration or a rejected policy action.

The deterministic baseline moves to station 1, trains for five simulated seconds,
then travels to each active wall and attacks. It attempts a manual click whenever
the cooldown allows, including during movement and training. The simulator's
configured auto-clicker also continues generating power throughout the episode.
When pending and collected Wins can buy a higher-tier glove, the baseline collects
the reward, visits the glove shop, and buys the highest affordable upgrade. Reward
collection returns the player to the lobby but preserves the current stage and wall
health. The baseline does not hatch or equip auras or rebirth.

The result's `simulated_time` comes only from `SimulatorEngine.elapsed_time`;
`steps` counts environment advancement calls, not policy actions. Wall-clock
execution time is not measured. Each call creates an independent engine, so
repeating the same simulation config, policy config, seed, limits, and timestep
reproduces the same result.
