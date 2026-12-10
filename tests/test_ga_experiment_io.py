import csv
import json
import tempfile
import unittest
from unittest.mock import patch

from benchmark.episode import BenchmarkResult, EpisodeStatus
from config.simulation_config import SimulationConfig
from optimizer.experiment_io import (
    experiment_record,
    load_experiment_record,
    rerun_experiment,
    save_experiment,
    summarize_experiment,
)
from optimizer.genetic_algorithm import (
    DEFAULT_PARAMETER_BOUNDS,
    _BenchmarkExecution,
    genetic_algorithm,
)


def _result(status, simulated_time, failure_reason=None, timeout_reason=None):
    return BenchmarkResult(
        status=status,
        simulated_time=simulated_time,
        steps=10,
        final_stage=30 if status is EpisodeStatus.COMPLETED else 1,
        final_wall=10 if status is EpisodeStatus.COMPLETED else 1,
        final_punch_power=100.0,
        player_level=5,
        failure_reason=failure_reason,
        timeout_reason=timeout_reason,
    )


def _deterministic_execution(**options):
    config = options["candidate_config"]
    completion_time = (
        300.0
        + (config.walk_speed_addition - 1.5) * 20.0
        + (config.initial_walkspeed - 19.0)
        + (config.win_reward_exponent - 2.2) * 10.0
    )
    return _BenchmarkExecution(
        result=_result(EpisodeStatus.COMPLETED, completion_time),
        wall_clock_seconds=0.01,
    )


def _run_mocked(**options):
    with patch(
        "optimizer.genetic_algorithm._run_benchmark_with_deadline",
        side_effect=_deterministic_execution,
    ):
        return genetic_algorithm(**options)


class GAExperimentIOTests(unittest.TestCase):
    def test_json_record_contains_reproduction_settings_and_result(self):
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=_deterministic_execution,
        ) as benchmark_mock:
            result = genetic_algorithm(
                target_time=300.0,
                seed=41,
                benchmark_seed=99,
                dt=0.1,
                population_size=3,
                generations=1,
                max_evaluations=3,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        record = experiment_record(result)
        configuration = record["configuration"]
        self.assertEqual(record["experiment_id"], result.experiment_id)
        self.assertTrue(record["timestamp_utc"].endswith("+00:00"))
        self.assertEqual(configuration["ga_seed"], 41)
        self.assertEqual(configuration["benchmark_seed"], 99)
        self.assertEqual(configuration["selection_method"], "tournament")
        self.assertEqual(configuration["mutation_method"], "per_gene_uniform_resample")
        self.assertEqual(configuration["crossover_method"], "blend_arithmetic")
        self.assertIn("python_version", record["environment"])
        self.assertEqual(configuration["dt"], 0.1)
        self.assertEqual(
            configuration["parameter_bounds"],
            {
                name: list(bounds)
                for name, bounds in DEFAULT_PARAMETER_BOUNDS.items()
            },
        )
        self.assertEqual(configuration["max_simulated_duration"], 3600.0)
        self.assertEqual(configuration["max_steps"], 1000000)
        self.assertEqual(record["summary"]["actual_evaluation_count"], 3)
        self.assertEqual(record["summary"]["best_fitness"], result.best_absolute_error)
        self.assertEqual(
            [evaluation["candidate_id"] for evaluation in record["evaluations"]],
            [
                "{}-eval-00001".format(result.experiment_id),
                "{}-eval-00002".format(result.experiment_id),
                "{}-eval-00003".format(result.experiment_id),
            ],
        )
        self.assertEqual(benchmark_mock.call_count, 3)
        self.assertTrue(
            all(call.kwargs["benchmark_seed"] == 99 for call in benchmark_mock.call_args_list)
        )

        json.dumps(record, allow_nan=False)

    def test_json_csv_unique_names_and_no_overwrite(self):
        first = _run_mocked(
            target_time=300.0,
            population_size=2,
            generations=1,
            max_evaluations=2,
            max_runtime_seconds=5.0,
            benchmark_timeout_seconds=2.0,
        )
        second = _run_mocked(
            target_time=250.0,
            population_size=2,
            generations=1,
            max_evaluations=2,
            max_runtime_seconds=5.0,
            benchmark_timeout_seconds=2.0,
        )

        with tempfile.TemporaryDirectory() as output:
            first_files = save_experiment(first, output)
            second_files = save_experiment(second, output)
            repeated_files = save_experiment(first, output)

            self.assertNotEqual(first_files.json_path, second_files.json_path)
            self.assertNotEqual(first_files.json_path, repeated_files.json_path)
            for files in (first_files, second_files, repeated_files):
                self.assertTrue(files.json_path.exists())
                self.assertTrue(files.evaluations_csv_path.exists())
                self.assertTrue(files.generations_csv_path.exists())

            before = first_files.json_path.read_text(encoding="utf-8")
            self.assertEqual(before, repeated_files.json_path.read_text(encoding="utf-8"))
            loaded = load_experiment_record(first_files.json_path)
            with first_files.evaluations_csv_path.open(
                "r",
                newline="",
                encoding="utf-8",
            ) as source:
                evaluations = list(csv.DictReader(source))
            with first_files.generations_csv_path.open(
                "r",
                newline="",
                encoding="utf-8",
            ) as source:
                generations = list(csv.DictReader(source))

            self.assertEqual(len(evaluations), first.candidates_evaluated)
            self.assertEqual(len(generations), first.intended_generations)
            self.assertEqual(loaded["summary"]["actual_evaluation_count"], 2)

    def test_failed_and_timed_out_reasons_are_saved_without_fitness(self):
        outcomes = [
            _BenchmarkExecution(_result(
                EpisodeStatus.FAILED,
                7.0,
                failure_reason="invalid fixture",
            ), 0.02),
            _BenchmarkExecution(_result(
                EpisodeStatus.TIMEOUT,
                12.0,
                timeout_reason="benchmark_wall_clock_deadline",
            ), 0.03),
        ]
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=outcomes,
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=2,
                generations=1,
                max_evaluations=2,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        record = experiment_record(result)
        failed, timed_out = record["evaluations"]
        self.assertEqual(failed["benchmark_status"], "failed")
        self.assertEqual(failed["failure_reason"], "invalid fixture")
        self.assertIsNone(failed["completion_time"])
        self.assertIsNone(failed["fitness"])
        self.assertEqual(timed_out["benchmark_status"], "timeout")
        self.assertEqual(
            timed_out["timeout_reason"],
            "benchmark_wall_clock_deadline",
        )
        self.assertIsNone(timed_out["completion_time"])
        self.assertIsNone(timed_out["fitness"])

    def test_generation_statistics_use_completed_candidates_only(self):
        outcomes = [
            _BenchmarkExecution(_result(EpisodeStatus.COMPLETED, 310.0), 0.01),
            _BenchmarkExecution(_result(
                EpisodeStatus.FAILED,
                0.0,
                failure_reason="broken",
            ), 0.02),
            _BenchmarkExecution(_result(
                EpisodeStatus.TIMEOUT,
                20.0,
                timeout_reason="deadline",
            ), 0.03),
        ]
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=outcomes,
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=3,
                generations=1,
                max_evaluations=3,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        generation = result.generation_history[0]
        self.assertEqual(generation.evaluations, 3)
        self.assertEqual(generation.successful_evaluations, 1)
        self.assertEqual(generation.failed_evaluations, 1)
        self.assertEqual(generation.timed_out_evaluations, 1)
        self.assertEqual(generation.best_generation_error, 10.0)
        self.assertEqual(generation.average_fitness, 10.0)
        self.assertEqual(generation.worst_fitness, 10.0)
        self.assertEqual(generation.best_completion_time, 310.0)
        self.assertIsNotNone(generation.best_candidate_values)

    def test_partial_generation_is_recorded_with_actual_counts(self):
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=_deterministic_execution,
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=3,
                generations=2,
                max_evaluations=4,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertEqual(result.candidates_evaluated, 4)
        self.assertEqual(result.completed_generations, 1)
        self.assertEqual(len(result.generation_history), 2)
        first, partial = result.generation_history
        self.assertTrue(first.completed)
        self.assertEqual(first.evaluations, 3)
        self.assertFalse(partial.completed)
        self.assertEqual(partial.evaluations, 1)
        self.assertEqual(partial.successful_evaluations, 1)

    def test_saved_settings_reproduce_candidate_sequence_and_best_result(self):
        options = {
            "target_time": 300.0,
            "seed": 41,
            "benchmark_seed": 123,
            "dt": 0.1,
            "population_size": 3,
            "generations": 2,
            "max_evaluations": 6,
            "max_runtime_seconds": 5.0,
            "benchmark_timeout_seconds": 2.0,
            "mutation_rate": 0.25,
            "elite_count": 1,
        }
        original = _run_mocked(**options)

        with tempfile.TemporaryDirectory() as output:
            saved = save_experiment(original, output)
            with patch(
                "optimizer.genetic_algorithm._run_benchmark_with_deadline",
                side_effect=_deterministic_execution,
            ):
                replayed = rerun_experiment(saved.json_path)

        self.assertEqual(
            [item.candidate_values for item in original.evaluations],
            [item.candidate_values for item in replayed.evaluations],
        )
        self.assertEqual(original.best_candidate_values, replayed.best_candidate_values)
        self.assertEqual(original.best_completion_time, replayed.best_completion_time)
        self.assertEqual(original.best_absolute_error, replayed.best_absolute_error)
        self.assertEqual(
            original.experiment_config.base_config.wall_health_distribution,
            replayed.experiment_config.base_config.wall_health_distribution,
        )
        self.assertTrue(
            all(
                isinstance(key, int)
                for key in replayed.experiment_config.base_config.wall_health_distribution
            )
        )
        self.assertEqual(
            original.experiment_config.benchmark_seed,
            replayed.experiment_config.benchmark_seed,
        )

    def test_summary_utility_reports_convergence_trend(self):
        result = _run_mocked(
            target_time=300.0,
            population_size=3,
            generations=2,
            max_evaluations=6,
            max_runtime_seconds=5.0,
            benchmark_timeout_seconds=2.0,
        )
        summary = summarize_experiment(experiment_record(result))

        self.assertEqual(summary["target_time"], 300.0)
        self.assertEqual(summary["evaluations_completed"], 6)
        self.assertEqual(len(summary["generation_best_fitness"]), 2)
        self.assertIn(
            summary["recent_best_so_far_trend"],
            ("improved", "stagnated", "worsened"),
        )


if __name__ == "__main__":
    unittest.main()
