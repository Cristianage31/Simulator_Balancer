import math
import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
)
from config.simulation_config import SimulationConfig
from optimizer.robustness import evaluate_robustness


OVERRIDES = {
    "walk_speed_addition": 1.5,
    "win_reward_exponent": 2.2,
    "initial_walkspeed": 20.0,
}


def benchmark_result(
    status,
    simulated_time,
    failure_reason=None,
    timeout_reason=None,
):
    return BenchmarkResult(
        status=status,
        simulated_time=simulated_time,
        steps=10,
        final_stage=30,
        final_wall=10,
        final_punch_power=100.0,
        player_level=5,
        failure_reason=failure_reason,
        timeout_reason=timeout_reason,
    )


def fast_course_config():
    return SimulationConfig(
        auto_clicker_enabled=False,
        base_click_power=1.0,
        initial_walkspeed=1440.0,
        walk_speed_addition=0.0,
        player_base_level_xp_requirement=1000000.0,
        first_wall_health=0.01,
        base_wall_health_multiplier=1.0,
        wall_health_multiplier_increase=0.0,
    )


class RobustnessTests(unittest.TestCase):
    def test_paired_runs_use_identical_seeds_and_timestep(self):
        seeds = [1, 7, 21]
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0)
                for _ in range(2 * len(seeds))
            ],
        ) as run_mock:
            result = evaluate_robustness(
                SimulationConfig(),
                OVERRIDES,
                300.0,
                seeds,
                dt=0.1,
            )

        self.assertEqual(result.seeds, seeds)
        self.assertEqual(result.benchmark_runs, 6)
        for index, seed in enumerate(seeds):
            default_call = run_mock.call_args_list[index * 2]
            optimized_call = run_mock.call_args_list[index * 2 + 1]
            for call in (default_call, optimized_call):
                self.assertEqual(call.kwargs["seed"], seed)
                self.assertEqual(call.kwargs["dt"], 0.1)
            self.assertEqual(result.default_runs[index].seed, seed)
            self.assertEqual(result.optimized_runs[index].seed, seed)
            self.assertEqual(result.default_runs[index].configuration_label, "default")
            self.assertEqual(result.optimized_runs[index].configuration_label, "optimized")

    def test_each_benchmark_run_gets_an_independent_config_copy(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0)
                for _ in range(4)
            ],
        ) as run_mock:
            evaluate_robustness(
                base_config,
                OVERRIDES,
                300.0,
                [1, 2],
            )

        configs = [
            call.kwargs["simulation_config"]
            for call in run_mock.call_args_list
        ]
        self.assertEqual(len({id(config) for config in configs}), 4)
        self.assertEqual(base_config, original)
        self.assertEqual(configs[0].initial_walkspeed, 16.0)
        self.assertEqual(configs[1].initial_walkspeed, 20.0)
        self.assertEqual(configs[1].walk_speed_addition, 1.5)
        self.assertEqual(configs[1].win_reward_exponent, 2.2)

        configs[1].training_stations[0]["station_multiplier"] = 99.0
        self.assertEqual(configs[3].training_stations[0]["station_multiplier"], 1.0)
        self.assertEqual(base_config.training_stations[0]["station_multiplier"], 1.0)

    def test_original_configuration_remains_unchanged(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 90.0),
            ],
        ):
            evaluate_robustness(base_config, OVERRIDES, 300.0, [41])

        self.assertEqual(base_config, original)

    def test_statistics_use_completed_runs_and_population_standard_deviation(self):
        responses = [
            benchmark_result(EpisodeStatus.COMPLETED, 10.0),
            benchmark_result(EpisodeStatus.COMPLETED, 8.0),
            benchmark_result(EpisodeStatus.COMPLETED, 20.0),
            benchmark_result(
                EpisodeStatus.TIMEOUT,
                15.0,
                timeout_reason="max_duration",
            ),
            benchmark_result(EpisodeStatus.COMPLETED, 30.0),
            benchmark_result(EpisodeStatus.COMPLETED, 35.0),
            benchmark_result(EpisodeStatus.COMPLETED, 40.0),
            benchmark_result(EpisodeStatus.COMPLETED, 40.0),
            benchmark_result(
                EpisodeStatus.FAILED,
                5.0,
                failure_reason="policy failed",
            ),
            benchmark_result(EpisodeStatus.COMPLETED, 50.0),
        ]
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=responses,
        ):
            result = evaluate_robustness(
                SimulationConfig(),
                OVERRIDES,
                20.0,
                [1, 2, 3, 4, 5],
            )

        default = result.default_statistics
        optimized = result.optimized_statistics
        self.assertEqual(
            (
                default.runs,
                default.successful_runs,
                default.failed_runs,
                default.timed_out_runs,
            ),
            (5, 4, 1, 0),
        )
        self.assertEqual(default.completion_rate, 0.8)
        self.assertEqual(default.mean_completion_time, 25.0)
        self.assertEqual(default.median_completion_time, 25.0)
        self.assertEqual(default.minimum_completion_time, 10.0)
        self.assertEqual(default.maximum_completion_time, 40.0)
        self.assertAlmostEqual(default.standard_deviation, math.sqrt(125.0))
        self.assertEqual(default.mean_absolute_error, 10.0)
        self.assertEqual(default.mean_percentage_error, 50.0)
        self.assertIn("population standard deviation", default.message)

        self.assertEqual(
            (
                optimized.runs,
                optimized.successful_runs,
                optimized.failed_runs,
                optimized.timed_out_runs,
            ),
            (5, 4, 0, 1),
        )
        self.assertEqual(optimized.completion_rate, 0.8)
        self.assertEqual(optimized.mean_completion_time, 33.25)
        self.assertEqual(optimized.median_completion_time, 37.5)
        self.assertEqual(optimized.minimum_completion_time, 8.0)
        self.assertEqual(optimized.maximum_completion_time, 50.0)
        self.assertAlmostEqual(
            optimized.standard_deviation,
            math.sqrt(241.6875),
        )
        self.assertEqual(optimized.mean_absolute_error, 19.25)
        self.assertEqual(optimized.mean_percentage_error, 96.25)

    def test_seed_comparisons_only_use_seeds_completed_by_both(self):
        responses = [
            benchmark_result(EpisodeStatus.COMPLETED, 10.0),
            benchmark_result(EpisodeStatus.COMPLETED, 8.0),
            benchmark_result(EpisodeStatus.COMPLETED, 20.0),
            benchmark_result(
                EpisodeStatus.TIMEOUT,
                15.0,
                timeout_reason="max_duration",
            ),
            benchmark_result(EpisodeStatus.COMPLETED, 30.0),
            benchmark_result(EpisodeStatus.COMPLETED, 35.0),
            benchmark_result(EpisodeStatus.COMPLETED, 40.0),
            benchmark_result(EpisodeStatus.COMPLETED, 40.0),
            benchmark_result(
                EpisodeStatus.FAILED,
                5.0,
                failure_reason="policy failed",
            ),
            benchmark_result(EpisodeStatus.COMPLETED, 50.0),
        ]
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=responses,
        ):
            result = evaluate_robustness(
                SimulationConfig(),
                OVERRIDES,
                20.0,
                [1, 2, 3, 4, 5],
            )

        comparison = result.improvement_statistics
        self.assertEqual(comparison.comparable_seeds, 3)
        self.assertEqual(
            [item.time_improvement for item in comparison.comparisons],
            [2.0, None, -5.0, 0.0, None],
        )
        self.assertEqual(comparison.mean_time_improvement, -1.0)
        self.assertEqual(comparison.median_time_improvement, 0.0)
        self.assertEqual(comparison.optimized_faster, 1)
        self.assertEqual(comparison.optimized_slower, 1)
        self.assertEqual(comparison.ties, 1)
        self.assertEqual(comparison.comparisons[0].time_improvement, 2.0)

    def test_no_completed_runs_have_unavailable_statistics(self):
        with patch(
            "optimizer.robustness.run_benchmark",
            side_effect=[
                benchmark_result(
                    EpisodeStatus.TIMEOUT,
                    50.0,
                    timeout_reason="max_steps",
                ),
                benchmark_result(
                    EpisodeStatus.FAILED,
                    0.0,
                    failure_reason="invalid config",
                ),
            ],
        ):
            result = evaluate_robustness(
                SimulationConfig(),
                OVERRIDES,
                300.0,
                [1],
            )

        self.assertEqual(result.default_statistics.completion_rate, 0.0)
        self.assertIsNone(result.default_statistics.mean_completion_time)
        self.assertIsNone(result.default_statistics.standard_deviation)
        self.assertIn("No completed runs", result.default_statistics.message)
        self.assertEqual(result.improvement_statistics.comparable_seeds, 0)
        self.assertIsNone(result.improvement_statistics.mean_time_improvement)

    def test_empty_seed_list_is_rejected(self):
        with patch("optimizer.robustness.run_benchmark") as run_mock:
            with self.assertRaisesRegex(ValueError, "seeds must not be empty"):
                evaluate_robustness(
                    SimulationConfig(),
                    OVERRIDES,
                    300.0,
                    [],
                )

        run_mock.assert_not_called()

    def test_invalid_optimized_overrides_are_rejected(self):
        invalid_overrides = (
            {"unsupported": 1.0},
            {},
            {"initial_walkspeed": 0.0},
            {"walk_speed_addition": -0.1},
            {"win_reward_exponent": -1.0},
            {"win_reward_exponent": float("nan")},
            {"win_reward_exponent": 1e308},
        )
        for overrides in invalid_overrides:
            with self.subTest(overrides=overrides):
                with patch("optimizer.robustness.run_benchmark") as run_mock:
                    with self.assertRaises(ValueError):
                        evaluate_robustness(
                            SimulationConfig(),
                            overrides,
                            300.0,
                            [1],
                        )
                run_mock.assert_not_called()

    def test_real_benchmark_runs_are_reproducible(self):
        base_config = fast_course_config()
        options = {
            "base_config": base_config,
            "optimized_overrides": {
                "initial_walkspeed": 1500.0,
                "walk_speed_addition": 0.1,
                "win_reward_exponent": 2.1,
            },
            "target_time": 3.0,
            "seeds": [13],
            "dt": 0.05,
            "policy_config": BaselinePolicyConfig(initial_training_duration=0.0),
            "max_duration": 20.0,
            "max_steps": 1000,
        }

        first = evaluate_robustness(**options)
        second = evaluate_robustness(**options)

        self.assertEqual(first.benchmark_runs, 2)
        self.assertEqual(first.default_runs[0].status, EpisodeStatus.COMPLETED)
        self.assertEqual(first.optimized_runs[0].status, EpisodeStatus.COMPLETED)
        self.assertEqual(
            first.default_runs[0].benchmark_result,
            second.default_runs[0].benchmark_result,
        )
        self.assertEqual(
            first.optimized_runs[0].benchmark_result,
            second.optimized_runs[0].benchmark_result,
        )
        self.assertEqual(base_config.initial_walkspeed, 1440.0)
        self.assertEqual(base_config.walk_speed_addition, 0.0)


if __name__ == "__main__":
    unittest.main()
