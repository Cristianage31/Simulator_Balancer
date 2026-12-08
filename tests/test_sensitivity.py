import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
)
from config.simulation_config import SimulationConfig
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


class SensitivityAnalysisTests(unittest.TestCase):
    def test_base_configuration_remains_unchanged(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
                benchmark_result(EpisodeStatus.COMPLETED, 90.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                base_config,
                "first_wall_health",
                [80, 120],
            )

        self.assertEqual(base_config, original)
        self.assertEqual(result.successful_candidates, 2)

    def test_each_candidate_receives_an_independent_configuration(self):
        base_config = SimulationConfig()
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 90.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
            ],
        ) as run_mock:
            result = analyze_parameter_sensitivity(
                base_config,
                "first_wall_health",
                [80, 120],
            )

        baseline_config = run_mock.call_args_list[0].kwargs["simulation_config"]
        first, second = (
            evaluation.candidate_config for evaluation in result.evaluations
        )
        self.assertIsNot(baseline_config, first)
        self.assertIsNot(first, second)
        self.assertIsNot(first.training_stations, second.training_stations)
        self.assertIsNot(
            first.training_stations[0],
            second.training_stations[0],
        )

        first.training_stations[0]["station_multiplier"] = 99.0
        self.assertEqual(second.training_stations[0]["station_multiplier"], 1.0)
        self.assertEqual(base_config.training_stations[0]["station_multiplier"], 1.0)

    def test_only_the_requested_parameter_changes_per_candidate(self):
        base_config = SimulationConfig()
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                base_config,
                "first_wall_health",
                [80],
            )

        expected = deepcopy(base_config)
        expected.first_wall_health = 80
        self.assertEqual(result.evaluations[0].candidate_config, expected)

    def test_nested_station_parameter_changes_only_station_one_field(self):
        base_config = SimulationConfig()
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                base_config,
                "training_stations.station_1.station_multiplier",
                [1.5],
            )

        expected = deepcopy(base_config)
        expected.training_stations[0]["station_multiplier"] = 1.5
        self.assertEqual(result.evaluations[0].candidate_config, expected)

    def test_completion_time_difference_and_percentage_are_calculated(self):
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 110.0),
                benchmark_result(EpisodeStatus.COMPLETED, 80.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [90, 110],
            )

        self.assertEqual(result.baseline_completion_time, 100.0)
        self.assertEqual(
            [evaluation.time_difference for evaluation in result.evaluations],
            [10.0, -20.0],
        )
        self.assertEqual(
            [evaluation.percentage_change for evaluation in result.evaluations],
            [10.0, -20.0],
        )

    def test_failed_and_timed_out_runs_have_no_completion_comparison(self):
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(
                    EpisodeStatus.FAILED,
                    90.0,
                    failure_reason="invalid config",
                ),
                benchmark_result(
                    EpisodeStatus.TIMEOUT,
                    110.0,
                    timeout_reason="max_duration",
                ),
                benchmark_result(EpisodeStatus.COMPLETED, 102.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [0, 100, 120],
            )

        failed, timed_out, completed = result.evaluations
        self.assertEqual(failed.status, EpisodeStatus.FAILED)
        self.assertEqual(timed_out.status, EpisodeStatus.TIMEOUT)
        self.assertEqual(completed.status, EpisodeStatus.COMPLETED)
        self.assertIsNone(failed.time_difference)
        self.assertIsNone(failed.percentage_change)
        self.assertIsNone(timed_out.time_difference)
        self.assertIsNone(timed_out.percentage_change)
        self.assertEqual(completed.time_difference, 2.0)
        self.assertEqual(completed.percentage_change, 2.0)
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(result.timed_out_candidates, 1)
        self.assertEqual(result.successful_candidates, 1)

    def test_incomplete_baseline_disables_all_completion_comparisons(self):
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(
                    EpisodeStatus.TIMEOUT,
                    100.0,
                    timeout_reason="max_steps",
                ),
                benchmark_result(EpisodeStatus.COMPLETED, 90.0),
            ],
        ):
            result = analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [80],
            )

        self.assertIsNone(result.baseline_completion_time)
        self.assertIsNone(result.evaluations[0].time_difference)
        self.assertIsNone(result.evaluations[0].percentage_change)
        self.assertIn("Baseline did not complete", result.message)

    def test_invalid_parameter_names_are_rejected(self):
        for parameter_name in (
            "base_click_power_typo",
            "training_stations.station_2.station_multiplier",
            None,
        ):
            with self.subTest(parameter_name=parameter_name):
                with self.assertRaises(ValueError):
                    analyze_parameter_sensitivity(
                        SimulationConfig(),
                        parameter_name,
                        [1.0],
                    )

    def test_station_parameter_requires_station_one_in_base_config(self):
        config = SimulationConfig(training_stations=[])
        with patch("optimizer.sensitivity.run_benchmark") as run_mock:
            with self.assertRaisesRegex(ValueError, "exactly one station_1"):
                analyze_parameter_sensitivity(
                    config,
                    "training_stations.station_1.station_multiplier",
                    [1.5],
                )

        run_mock.assert_not_called()

    def test_empty_or_non_numeric_candidate_values_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [],
            )
        with self.assertRaisesRegex(ValueError, "candidate value"):
            analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [float("nan")],
            )

    def test_seed_and_dt_are_passed_to_baseline_and_candidates(self):
        with patch(
            "optimizer.sensitivity.run_benchmark",
            side_effect=[
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
                benchmark_result(EpisodeStatus.COMPLETED, 100.0),
            ],
        ) as run_mock:
            analyze_parameter_sensitivity(
                SimulationConfig(),
                "first_wall_health",
                [80, 120],
                seed=23,
                dt=0.1,
            )

        self.assertEqual(run_mock.call_count, 3)
        for call in run_mock.call_args_list:
            self.assertEqual(call.kwargs["seed"], 23)
            self.assertEqual(call.kwargs["dt"], 0.1)

    def test_real_benchmark_runs_are_reproducible(self):
        base_config = fast_course_config()
        policy = BaselinePolicyConfig(initial_training_duration=0.0)
        first = analyze_parameter_sensitivity(
            base_config,
            "first_wall_health",
            [0.01],
            seed=13,
            dt=0.05,
            policy_config=policy,
            max_duration=20.0,
            max_steps=1000,
        )
        second = analyze_parameter_sensitivity(
            base_config,
            "first_wall_health",
            [0.01],
            seed=13,
            dt=0.05,
            policy_config=policy,
            max_duration=20.0,
            max_steps=1000,
        )

        self.assertEqual(first.baseline_benchmark_result, second.baseline_benchmark_result)
        self.assertEqual(
            first.evaluations[0].benchmark_result,
            second.evaluations[0].benchmark_result,
        )
        self.assertEqual(first.evaluations[0].time_difference, 0.0)
        self.assertEqual(base_config.first_wall_health, 0.01)


if __name__ == "__main__":
    unittest.main()
