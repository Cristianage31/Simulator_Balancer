import unittest
from collections.abc import Mapping
from copy import deepcopy
from unittest.mock import patch

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
)
from config.simulation_config import SimulationConfig
from optimizer.grid_search import grid_search
from optimizer.sensitivity import analyze_parameter_sensitivity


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


class GridSearchTests(unittest.TestCase):
    def test_default_candidate_generation_produces_nine_candidates(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 300.0),
        ):
            result = grid_search(target_time=300.0)

        self.assertEqual(result.candidates_evaluated, 9)
        self.assertEqual(result.successful_candidates, 9)
        self.assertEqual(
            [evaluation.candidate_values for evaluation in result.evaluations],
            [
                {"first_wall_health": health, "base_wall_health_multiplier": multiplier}
                for health in (80, 100, 120)
                for multiplier in (1.31, 1.41, 1.51)
            ],
        )

    def test_empty_mapping_uses_default_candidates(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 300.0),
        ):
            result = grid_search(target_time=300.0, candidate_values={})

        self.assertEqual(result.candidates_evaluated, 9)

    def test_candidate_parameter_combinations_follow_product_order(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 100.0),
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={
                    "first_wall_health": [80, 120],
                    "base_wall_health_multiplier": [1.31, 1.51],
                },
            )

        self.assertEqual(
            [evaluation.candidate_values for evaluation in result.evaluations],
            [
                {"first_wall_health": 80, "base_wall_health_multiplier": 1.31},
                {"first_wall_health": 80, "base_wall_health_multiplier": 1.51},
                {"first_wall_health": 120, "base_wall_health_multiplier": 1.31},
                {"first_wall_health": 120, "base_wall_health_multiplier": 1.51},
            ],
        )

    def test_multi_parameter_product_and_all_values_are_applied(self):
        candidate_values = {
            "walk_speed_addition": [0.5, 1.0, 1.5],
            "win_reward_exponent": [1.8, 2.0, 2.2],
            "initial_walkspeed": [12.0, 16.0, 20.0],
        }
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 100.0),
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values=candidate_values,
            )

        self.assertEqual(result.candidates_evaluated, 27)
        for evaluation in result.evaluations:
            values = evaluation.candidate_values
            config = evaluation.candidate_config
            self.assertEqual(config.walk_speed_addition, values["walk_speed_addition"])
            self.assertEqual(config.win_reward_exponent, values["win_reward_exponent"])
            self.assertEqual(config.initial_walkspeed, values["initial_walkspeed"])
            self.assertEqual(config.base_win_reward, 1.0)
            self.assertEqual(config.first_wall_health, 100.0)

    def test_original_base_configuration_remains_unchanged(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)

        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 100.0),
        ):
            grid_search(
                target_time=100.0,
                base_config=base_config,
                candidate_values={
                    "first_wall_health": [80, 120],
                    "base_wall_health_multiplier": [1.31],
                },
            )

        self.assertEqual(base_config, original)

    def test_candidate_configurations_are_independent(self):
        base_config = SimulationConfig()
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 100.0),
        ):
            result = grid_search(
                target_time=100.0,
                base_config=base_config,
                candidate_values={"first_wall_health": [80, 120]},
            )

        first, second = result.evaluations
        self.assertIsNot(first.candidate_config, second.candidate_config)
        self.assertIsNot(
            first.candidate_config.training_stations,
            second.candidate_config.training_stations,
        )
        self.assertIsNot(
            first.candidate_config.wall_health_distribution,
            second.candidate_config.wall_health_distribution,
        )

        first.candidate_config.training_stations[0]["station_multiplier"] = 99.0
        first.candidate_config.wall_health_distribution[1] = 0.5

        self.assertEqual(
            second.candidate_config.training_stations[0]["station_multiplier"],
            1.0,
        )
        self.assertEqual(second.candidate_config.wall_health_distribution[1], 0.08)
        self.assertEqual(base_config.training_stations[0]["station_multiplier"], 1.0)
        self.assertEqual(base_config.wall_health_distribution[1], 0.08)

    def test_completed_candidate_error_and_best_selection(self):
        responses = [
            benchmark_result(EpisodeStatus.COMPLETED, 110.0),
            benchmark_result(EpisodeStatus.FAILED, 0.0, failure_reason="invalid"),
            benchmark_result(EpisodeStatus.COMPLETED, 102.0),
            benchmark_result(EpisodeStatus.COMPLETED, 105.0),
        ]
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=responses,
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [80, 90, 100, 110]},
            )

        self.assertEqual(
            [evaluation.absolute_error for evaluation in result.evaluations],
            [10.0, None, 2.0, 5.0],
        )
        self.assertEqual(result.best_absolute_error, 2.0)
        self.assertAlmostEqual(
            result.evaluations[2].percentage_error,
            2.0,
        )
        self.assertEqual(result.best_candidate_config.first_wall_health, 100)
        self.assertEqual(result.best_benchmark_result.simulated_time, 102.0)
        self.assertEqual(result.successful_candidates, 3)
        self.assertEqual(result.failed_candidates, 1)

    def test_equal_errors_keep_candidate_generation_order(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 90.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
            ],
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [80, 120]},
            )

        self.assertEqual(result.best_absolute_error, 10.0)
        self.assertEqual(result.best_candidate_config.first_wall_health, 80)
        self.assertEqual(
            [item.candidate_values["first_wall_health"]
             for item in result.ranked_successful_candidates],
            [80, 120],
        )

    def test_failed_candidate_is_not_ranked(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=[
                benchmark_result(
                    EpisodeStatus.FAILED,
                    0.0,
                    failure_reason="invalid candidate",
                ),
                benchmark_result(EpisodeStatus.COMPLETED, 105.0),
            ],
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [0, 100]},
            )

        failed = result.evaluations[0]
        self.assertEqual(failed.status, EpisodeStatus.FAILED)
        self.assertIsNone(failed.absolute_error)
        self.assertEqual(failed.failure_reason, "invalid candidate")
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(len(result.ranked_successful_candidates), 1)
        self.assertEqual(result.best_candidate_config.first_wall_health, 100)

    def test_timed_out_candidate_is_not_ranked(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=[
                benchmark_result(
                    EpisodeStatus.TIMEOUT,
                    50.0,
                    timeout_reason="max_duration",
                ),
                benchmark_result(EpisodeStatus.COMPLETED, 105.0),
            ],
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [80, 100]},
            )

        timed_out = result.evaluations[0]
        self.assertEqual(timed_out.status, EpisodeStatus.TIMEOUT)
        self.assertIsNone(timed_out.absolute_error)
        self.assertEqual(timed_out.timeout_reason, "max_duration")
        self.assertEqual(result.timed_out_candidates, 1)
        self.assertEqual(len(result.ranked_successful_candidates), 1)
        self.assertEqual(result.best_candidate_config.first_wall_health, 100)

    def test_no_successful_candidates_returns_no_best_result(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.FAILED, 0.0, failure_reason="invalid"),
                benchmark_result(
                    EpisodeStatus.TIMEOUT,
                    20.0,
                    timeout_reason="max_steps",
                ),
            ],
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [0, 80]},
            )

        self.assertIsNone(result.best_candidate_config)
        self.assertIsNone(result.best_benchmark_result)
        self.assertIsNone(result.best_absolute_error)
        self.assertEqual(result.successful_candidates, 0)
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(result.timed_out_candidates, 1)
        self.assertIn("No successful configuration", result.message)

    def test_unsupported_parameters_are_rejected(self):
        with patch("optimizer.grid_search.run_benchmark") as run_mock:
            with self.assertRaisesRegex(ValueError, "unsupported optimization parameter"):
                grid_search(
                    target_time=100.0,
                    candidate_values={"base_click_power": [1.0]},
                )

        run_mock.assert_not_called()

    def test_invalid_target_times_and_empty_candidate_lists_are_rejected(self):
        for target in (0, -1, float("nan"), float("inf"), True, "100"):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    grid_search(target_time=target)

        with self.assertRaisesRegex(ValueError, "must not be empty"):
            grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": []},
            )

    def test_duplicate_parameter_ranges_are_rejected(self):
        class DuplicateParameterMapping(Mapping):
            def __getitem__(self, key):
                if key != "first_wall_health":
                    raise KeyError(key)
                return [80, 120]

            def __iter__(self):
                return iter(("first_wall_health", "first_wall_health"))

            def __len__(self):
                return 2

        with patch("optimizer.grid_search.run_benchmark") as run_mock:
            with self.assertRaisesRegex(ValueError, "duplicate optimization parameter"):
                grid_search(
                    target_time=100.0,
                    candidate_values=DuplicateParameterMapping(),
                )

        run_mock.assert_not_called()

    def test_candidate_limit_is_enforced_before_benchmark_execution(self):
        with patch("optimizer.grid_search.run_benchmark") as run_mock:
            with self.assertRaisesRegex(ValueError, "exceeding max_candidates=8"):
                grid_search(
                    target_time=100.0,
                    candidate_values={
                        "walk_speed_addition": [0.5, 1.0, 1.5],
                        "initial_walkspeed": [12.0, 16.0, 20.0],
                    },
                    max_candidates=8,
                )

        run_mock.assert_not_called()

    def test_max_candidate_limit_must_be_a_positive_integer(self):
        for limit in (0, -1, 1.5, True):
            with self.subTest(limit=limit):
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    grid_search(target_time=100.0, max_candidates=limit)

    def test_non_numeric_and_non_finite_candidate_values_are_rejected(self):
        for value in (True, "100", float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "candidate value"):
                    grid_search(
                        target_time=100.0,
                        candidate_values={"first_wall_health": [value]},
                    )

    def test_seed_and_timestep_are_passed_to_every_benchmark(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            return_value=benchmark_result(EpisodeStatus.COMPLETED, 100.0),
        ) as run_mock:
            result = grid_search(
                target_time=100.0,
                candidate_values={"first_wall_health": [80, 100]},
                seed=23,
                dt=0.1,
            )

        self.assertEqual(run_mock.call_count, 2)
        for call in run_mock.call_args_list:
            self.assertEqual(call.kwargs["seed"], 23)
            self.assertEqual(call.kwargs["dt"], 0.1)
        for evaluation in result.evaluations:
            self.assertEqual(evaluation.seed, 23)
            self.assertEqual(evaluation.dt, 0.1)

    def test_invalid_numeric_candidate_is_reported_by_engine(self):
        result = grid_search(
            target_time=100.0,
            candidate_values={"first_wall_health": [-1.0]},
        )

        self.assertEqual(result.candidates_evaluated, 1)
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(result.evaluations[0].status, EpisodeStatus.FAILED)
        self.assertIn("first_wall_health", result.evaluations[0].failure_reason)
        self.assertIsNone(result.evaluations[0].absolute_error)

    def test_real_benchmark_runs_are_reproducible(self):
        base_config = fast_course_config()
        candidates = {
            "first_wall_health": [0.01],
            "base_wall_health_multiplier": [1.0],
        }
        options = {
            "target_time": 3.0,
            "base_config": base_config,
            "candidate_values": candidates,
            "seed": 13,
            "dt": 0.05,
            "policy_config": BaselinePolicyConfig(initial_training_duration=0.0),
            "max_duration": 20.0,
            "max_steps": 1000,
        }

        first = grid_search(**options)
        second = grid_search(**options)

        self.assertEqual(first.candidates_evaluated, 1)
        self.assertEqual(first.successful_candidates, 1)
        self.assertEqual(first.best_benchmark_result.status, EpisodeStatus.COMPLETED)
        self.assertEqual(first.best_benchmark_result, second.best_benchmark_result)
        self.assertEqual(first.best_absolute_error, second.best_absolute_error)
        self.assertEqual(base_config.first_wall_health, 0.01)

    def test_wall_health_search_remains_supported(self):
        with patch(
            "optimizer.grid_search.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 120.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
            ],
        ):
            result = grid_search(
                target_time=100.0,
                candidate_values={
                    "first_wall_health": [80, 120],
                    "base_wall_health_multiplier": [1.31],
                },
            )

        self.assertEqual(result.successful_candidates, 2)
        self.assertEqual(result.best_candidate_config.first_wall_health, 80)
        self.assertEqual(
            result.best_candidate_config.base_wall_health_multiplier,
            1.31,
        )

    def test_phase_four_c_sensitivity_analysis_remains_usable(self):
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [120],
            )

        self.assertEqual(result.baseline_completion_time, 100.0)
        self.assertEqual(result.evaluations[0].time_difference, 10.0)
        self.assertEqual(result.evaluations[0].percentage_change, 10.0)


if __name__ == "__main__":
    unittest.main()
