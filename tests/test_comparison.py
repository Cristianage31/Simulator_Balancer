import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from benchmark.episode import EpisodeStatus
from optimizer import comparison


def grid_evaluation(status, fitness=None, failure=None, timeout=None):
    completed = status == EpisodeStatus.COMPLETED.value
    return {
        "candidate_id": None,
        "parameter_values": {"walk_speed_addition": 1.0},
        "benchmark_status": status,
        "completion_time": 250.0 + fitness if completed else None,
        "simulated_time": 250.0 if completed else None,
        "fitness": fitness,
        "evaluation_duration_seconds": 0.1,
        "failure_reason": failure,
        "timeout_reason": timeout,
    }


class ComparisonTests(unittest.TestCase):
    def test_plan_reports_run_counts_budget_and_search_domain_difference(self):
        plan = comparison.comparison_plan()

        self.assertEqual(plan["optimizer_runs"], 12)
        self.assertEqual(plan["ga_runs"], 9)
        self.assertEqual(plan["grid_runs"], 3)
        self.assertEqual(plan["ga_max_evaluations"], 450)
        self.assertEqual(plan["grid_max_evaluations"], 300)
        self.assertEqual(plan["maximum_benchmark_evaluations"], 750)
        self.assertTrue(plan["grid_search_domain_is_discrete_subset_of_ga_bounds"])
        self.assertEqual(plan["planned_maximum_optimizer_runtime_seconds"], 990.0)

    def test_runs_sequentially_with_fixed_settings_and_persists_unique_record(self):
        invocations = []
        grid_options = []
        ga_options = []
        fake_ga_result = SimpleNamespace(target_time=250.0)

        def fake_grid_runner(**kwargs):
            invocations.append(("grid", kwargs["parameter_values"]))
            grid_options.append(kwargs)
            return grid_evaluation(EpisodeStatus.COMPLETED.value, 1.0)

        def fake_ga_runner(**kwargs):
            invocations.append(("ga", kwargs["seed"]))
            ga_options.append(kwargs)
            return fake_ga_result

        with tempfile.TemporaryDirectory() as output:
            with patch.multiple(
                comparison,
                TARGETS=(250.0,),
                GA_SEEDS=(41, 42),
                GRID_CANDIDATE_VALUES={"walk_speed_addition": (1.0, 1.5)},
                GRID_MAX_CANDIDATES=2,
                COMPARISON_WALL_LIMIT_SECONDS=100.0,
            ), patch.object(
                comparison,
                "_ga_summary",
                side_effect=lambda result, elapsed, seed: {
                    "method": "genetic_algorithm",
                    "target_time": result.target_time,
                    "ga_seed": seed,
                    "total_evaluations": 1,
                    "successful_evaluations": 1,
                    "failed_evaluations": 0,
                    "timed_out_evaluations": 0,
                    "best_completion_time": 250.0,
                    "absolute_error": 0.0,
                    "percentage_error": 0.0,
                    "best_configuration": {},
                    "wall_clock_seconds": elapsed,
                    "completed": True,
                    "evaluations": [],
                },
            ), patch.object(
                comparison,
                "save_experiment",
                return_value=SimpleNamespace(json_path=Path("saved.json")),
            ) as save_mock:
                record = comparison.run_comparison(
                    output_dir=output,
                    ga_runner=fake_ga_runner,
                    grid_candidate_runner=fake_grid_runner,
                    clock=lambda: 0.0,
                )
                second = comparison.run_comparison(
                    output_dir=output,
                    ga_runner=fake_ga_runner,
                    grid_candidate_runner=fake_grid_runner,
                    clock=lambda: 0.0,
                )

            self.assertEqual(
                [kind for kind, _ in invocations[:4]],
                ["grid", "grid", "ga", "ga"],
            )
            self.assertEqual(
                [seed for kind, seed in invocations if kind == "ga"],
                [41, 42, 41, 42],
            )
            self.assertEqual(save_mock.call_count, 4)
            self.assertTrue(
                all(
                    item["benchmark_seed"] == 41 and item["dt"] == 0.05
                    for item in grid_options
                )
            )
            self.assertTrue(
                all(
                    item["benchmark_seed"] == 41
                    and item["dt"] == 0.05
                    and item["max_evaluations"] == 50
                    and item["max_runtime_seconds"] == 50.0
                    for item in ga_options
                )
            )
            self.assertEqual(record["status"], "completed")
            self.assertEqual(second["status"], "completed")
            self.assertNotEqual(
                record["checkpoint_path"],
                second["checkpoint_path"],
            )
            self.assertEqual(len(record["runs"]), 3)
            self.assertEqual(
                record["runs"][0]["total_evaluations"],
                2,
            )
            checkpoint = Path(record["checkpoint_path"])
            self.assertTrue(checkpoint.exists())
            loaded = json.loads(checkpoint.read_text(encoding="utf-8"))
            self.assertEqual(loaded["status"], "completed")
            self.assertEqual(loaded["plan"]["benchmark_seed"], 41)
            self.assertEqual(loaded["plan"]["dt"], 0.05)

    def test_records_grid_failures_timeouts_and_best_completed_candidate(self):
        outcomes = [
            grid_evaluation(EpisodeStatus.COMPLETED.value, 2.0),
            grid_evaluation(
                EpisodeStatus.FAILED.value,
                failure="worker exception",
            ),
            grid_evaluation(
                EpisodeStatus.TIMEOUT.value,
                timeout="grid_candidate_wall_deadline",
            ),
        ]
        with tempfile.TemporaryDirectory() as output:
            with patch.multiple(
                comparison,
                TARGETS=(250.0,),
                GA_SEEDS=(),
                GRID_CANDIDATE_VALUES={"walk_speed_addition": (1.0, 1.5, 2.0)},
                GRID_MAX_CANDIDATES=3,
                COMPARISON_WALL_LIMIT_SECONDS=100.0,
            ):
                record = comparison.run_comparison(
                    output_dir=output,
                    grid_candidate_runner=lambda **kwargs: outcomes.pop(0),
                    clock=lambda: 0.0,
                )

        summary = record["runs"][0]
        self.assertEqual(summary["successful_evaluations"], 1)
        self.assertEqual(summary["failed_evaluations"], 1)
        self.assertEqual(summary["timed_out_evaluations"], 1)
        self.assertEqual(summary["absolute_error"], 2.0)
        self.assertEqual(len(summary["evaluations"]), 3)
        self.assertEqual(
            summary["evaluations"][1]["failure_reason"],
            "worker exception",
        )
        self.assertEqual(
            summary["evaluations"][2]["timeout_reason"],
            "grid_candidate_wall_deadline",
        )

    def test_overall_deadline_preserves_partial_checkpoint_and_stops(self):
        now = [0.0]

        def fake_grid_runner(**kwargs):
            now[0] = 6.0
            return grid_evaluation(EpisodeStatus.COMPLETED.value, 1.0)

        with tempfile.TemporaryDirectory() as output:
            with patch.multiple(
                comparison,
                TARGETS=(250.0, 300.0),
                GA_SEEDS=(41,),
                GRID_CANDIDATE_VALUES={"walk_speed_addition": (1.0, 1.5)},
                GRID_MAX_CANDIDATES=2,
                COMPARISON_WALL_LIMIT_SECONDS=5.0,
            ):
                record = comparison.run_comparison(
                    output_dir=output,
                    grid_candidate_runner=fake_grid_runner,
                    clock=lambda: now[0],
                )

            self.assertEqual(record["status"], "partial")
            self.assertEqual(
                record["termination_reason"],
                "comparison_wall_deadline",
            )
            self.assertEqual(len(record["runs"]), 1)
            grid_record = record["runs"][0]
            self.assertFalse(grid_record["completed"])
            self.assertEqual(grid_record["total_evaluations"], 1)
            self.assertEqual(
                grid_record["termination_reason"],
                "comparison_wall_deadline",
            )
            checkpoint = json.loads(
                Path(record["checkpoint_path"]).read_text(encoding="utf-8")
            )
            self.assertEqual(checkpoint["status"], "partial")
            self.assertEqual(len(checkpoint["runs"][0]["evaluations"]), 1)


if __name__ == "__main__":
    unittest.main()
