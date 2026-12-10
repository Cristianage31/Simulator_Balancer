import csv
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from optimizer.comparison_analysis import (
    analyze_comparison,
    create_analysis_outputs,
    _create_unique_analysis_directory,
)


def _write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _fixture_run(root, seed, error, timeout=False, failed=False, partial=False):
    experiment_id = "experiment-{}".format(seed)
    completion_time = 100.0 + error
    evaluations = [
        {
            "candidate_id": "{}-eval-1".format(experiment_id),
            "generation": 1,
            "parameter_values": {"walk_speed_addition": float(seed) / 100.0},
            "configuration": {},
            "benchmark_status": "completed",
            "completion_time": completion_time,
            "simulated_time": completion_time,
            "fitness": error,
            "absolute_error": error,
            "evaluation_duration_seconds": 0.1,
            "failure_reason": None,
            "timeout_reason": None,
            "benchmark_result": {},
        },
        {
            "candidate_id": "{}-eval-2".format(experiment_id),
            "generation": 1,
            "parameter_values": {"walk_speed_addition": float(seed) / 100.0},
            "configuration": {},
            "benchmark_status": "failed" if failed else "timeout",
            "completion_time": None,
            "simulated_time": 0.0,
            "fitness": None,
            "absolute_error": None,
            "evaluation_duration_seconds": 0.1,
            "failure_reason": "worker exception" if failed else None,
            "timeout_reason": "runtime deadline" if timeout and not failed else None,
            "benchmark_result": {},
        },
    ]
    failed_count = 1 if failed else 0
    timeout_count = 1 if timeout and not failed else 0
    generation = {
        "generation": 1,
        "evaluations": 2,
        "successful_evaluations": 1,
        "failed_evaluations": failed_count,
        "timed_out_evaluations": timeout_count,
        "completed": not partial,
        "best_generation_error": error,
        "best_so_far_error": error,
        "best_so_far_values": evaluations[0]["parameter_values"],
        "average_fitness": error,
        "worst_fitness": error,
        "best_completion_time": completion_time,
        "best_candidate_values": evaluations[0]["parameter_values"],
    }
    summary = {
        "termination_reason": "runtime deadline" if partial else "completed",
        "completed": not partial,
        "completed_generations": 0 if partial else 1,
        "intended_generations": 1,
        "actual_evaluation_count": 2,
        "completed_evaluations": 1,
        "failed_evaluations": failed_count,
        "timed_out_evaluations": timeout_count,
        "best_configuration": evaluations[0]["configuration"],
        "best_parameter_values": evaluations[0]["parameter_values"],
        "best_completion_time": completion_time,
        "best_fitness": error,
        "total_wall_clock_seconds": 0.2,
        "message": "",
    }
    configuration = {
        "target_time": 100.0,
        "ga_seed": seed,
        "benchmark_seed": 41,
        "dt": 0.05,
        "max_evaluations": 3,
    }
    record = {
        "experiment_id": experiment_id,
        "configuration": configuration,
        "summary": summary,
        "evaluations": evaluations,
        "generation_history": [generation],
    }
    json_path = root / "{}.json".format(experiment_id)
    json_path.write_text(json.dumps(record), encoding="utf-8")
    evaluation_rows = []
    for evaluation in evaluations:
        evaluation_rows.append({
            "candidate_id": evaluation["candidate_id"],
            "generation": evaluation["generation"],
            "parameter_values": json.dumps(
                evaluation["parameter_values"],
                sort_keys=True,
                separators=(",", ":"),
            ),
            "benchmark_status": evaluation["benchmark_status"],
            "completion_time": evaluation["completion_time"] or "",
            "simulated_time": evaluation["simulated_time"],
            "fitness": evaluation["fitness"] if evaluation["fitness"] is not None else "",
            "evaluation_duration_seconds": 0.1,
            "failure_reason": evaluation["failure_reason"] or "",
            "timeout_reason": evaluation["timeout_reason"] or "",
        })
    _write_csv(
        root / "{}_evaluations.csv".format(experiment_id),
        [
            "candidate_id",
            "generation",
            "parameter_values",
            "benchmark_status",
            "completion_time",
            "simulated_time",
            "fitness",
            "evaluation_duration_seconds",
            "failure_reason",
            "timeout_reason",
        ],
        evaluation_rows,
    )
    generation_row = {
        "generation": 1,
        "completed": str(not partial),
        "evaluations": 2,
        "successful_evaluations": 1,
        "failed_evaluations": failed_count,
        "timed_out_evaluations": timeout_count,
        "best_fitness": "",
        "average_fitness": error,
        "worst_fitness": error,
        "best_completion_time": completion_time,
        "best_candidate_values": json.dumps(
            evaluations[0]["parameter_values"],
            sort_keys=True,
            separators=(",", ":"),
        ),
        "best_so_far_fitness": error,
    }
    _write_csv(
        root / "{}_generations.csv".format(experiment_id),
        [
            "generation",
            "completed",
            "evaluations",
            "successful_evaluations",
            "failed_evaluations",
            "timed_out_evaluations",
            "best_fitness",
            "average_fitness",
            "worst_fitness",
            "best_completion_time",
            "best_candidate_values",
            "best_so_far_fitness",
        ],
        [generation_row],
    )
    main_run = {
        "method": "genetic_algorithm",
        "target_time": 100.0,
        "ga_seed": seed,
        "benchmark_seed": 41,
        "dt": 0.05,
        "total_evaluations": 2,
        "successful_evaluations": 1,
        "failed_evaluations": failed_count,
        "timed_out_evaluations": timeout_count,
        "best_completion_time": completion_time,
        "absolute_error": error,
        "percentage_error": error,
        "best_configuration": evaluations[0]["parameter_values"],
        "wall_clock_seconds": 0.2,
        "completed": not partial,
        "completed_generations": 0 if partial else 1,
        "termination_reason": summary["termination_reason"],
        "saved_json_path": str(json_path),
        "evaluations": evaluations,
    }
    return main_run


def _write_fixture(root, mismatch_seed=None):
    errors = {41: 1.0, 42: 3.0, 43: 5.0}
    runs = [
        _fixture_run(
            root,
            seed,
            error,
            timeout=seed in (41, 43),
            failed=seed == 42,
            partial=seed == 43,
        )
        for seed, error in errors.items()
    ]
    if mismatch_seed is not None:
        next(run for run in runs if run["ga_seed"] == mismatch_seed)[
            "absolute_error"
        ] = 99.0
    grid_eval = {
        "candidate_id": "grid-100",
        "parameter_values": {"walk_speed_addition": 1.0},
        "benchmark_status": "completed",
        "completion_time": 102.0,
        "simulated_time": 102.0,
        "fitness": 2.0,
        "failure_reason": None,
        "timeout_reason": None,
    }
    grid_run = {
        "method": "grid_search",
        "target_time": 100.0,
        "ga_seed": None,
        "benchmark_seed": 41,
        "dt": 0.05,
        "total_evaluations": 1,
        "successful_evaluations": 1,
        "failed_evaluations": 0,
        "timed_out_evaluations": 0,
        "best_completion_time": 102.0,
        "absolute_error": 2.0,
        "percentage_error": 2.0,
        "best_configuration": grid_eval["parameter_values"],
        "wall_clock_seconds": 0.1,
        "completed": True,
        "termination_reason": "completed_grid",
        "evaluations": [grid_eval],
    }
    comparison = {
        "comparison_id": "fixture",
        "status": "completed",
        "termination_reason": "completed_all_runs",
        "total_wall_clock_seconds": 1.0,
        "plan": {
            "targets": [100.0],
            "ga_seeds": [41, 42, 43],
            "benchmark_seed": 41,
            "dt": 0.05,
            "ga_max_evaluations": 9,
            "grid_candidates_per_target": 1,
            "ga_parameter_bounds": {},
            "grid_candidate_values": {},
        },
        "runs": [grid_run] + runs,
    }
    path = root / "comparison.json"
    path.write_text(json.dumps(comparison), encoding="utf-8")
    return path


class ComparisonAnalysisTests(unittest.TestCase):
    def test_statistics_use_three_verified_seeds_and_sample_deviation(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = _write_fixture(Path(temporary))
            result = analyze_comparison(path)
        target = result["target_statistics"][0]

        self.assertEqual(result["data_quality"]["individual_ga_records"], 3)
        self.assertEqual(target["ga_mean_absolute_error"], 3.0)
        self.assertEqual(target["ga_median_absolute_error"], 3.0)
        self.assertEqual(target["ga_sample_std_absolute_error"], 2.0)
        self.assertEqual(target["ga_best_absolute_error"], 1.0)
        self.assertEqual(target["ga_worst_absolute_error"], 5.0)
        self.assertEqual(target["ga_mean_percentage_error"], 3.0)
        self.assertEqual(target["ga_mean_completion_time"], 103.0)
        self.assertEqual(target["ga_total_evaluations"], 6)
        self.assertEqual(target["ga_average_evaluations_per_run"], 2.0)
        self.assertEqual(target["ga_completed_evaluations"], 3)
        self.assertEqual(target["ga_failed_evaluations"], 1)
        self.assertEqual(target["ga_timed_out_evaluations"], 2)
        self.assertEqual(target["ga_best_seed"], 41)
        self.assertEqual(target["grid_absolute_error"], 2.0)
        self.assertEqual(target["grid_total_evaluations"], 1)

    def test_partial_generation_and_missing_csv_best_fitness_are_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = analyze_comparison(_write_fixture(Path(temporary)))

        partial = next(
            row for row in result["convergence"]
            if row["ga_seed"] == 43
        )
        self.assertEqual(partial["generation_status"], "partial")
        self.assertFalse(partial["completed"])
        self.assertEqual(partial["best_fitness"], 5.0)
        self.assertTrue(partial["generation_csv_best_fitness_missing"])
        self.assertEqual(
            sum(
                issue["code"] == "generation_csv_best_fitness_missing"
                for issue in result["data_quality"]["issues"]
            ),
            3,
        )

    def test_main_and_individual_record_mismatch_is_not_aggregated(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = analyze_comparison(
                _write_fixture(Path(temporary), mismatch_seed=41)
            )

        target = result["target_statistics"][0]
        self.assertEqual(target["verified_ga_runs"], 2)
        self.assertEqual(target["missing_ga_seeds"], [41])
        self.assertEqual(target["ga_mean_absolute_error"], 4.0)
        self.assertTrue(
            any(
                issue["code"] == "ga_record_mismatch"
                for issue in result["data_quality"]["issues"]
            )
        )

    def test_exports_are_unique_and_include_required_outputs(self):
        if importlib.util.find_spec("matplotlib") is None:
            self.skipTest("Matplotlib is not installed")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _write_fixture(root)
            output_root = root / "analysis"
            first = create_analysis_outputs(source, output_root)
            second = _create_unique_analysis_directory(output_root)

            self.assertNotEqual(first, second)
            self.assertTrue((first / "analysis.json").exists())
            self.assertTrue((first / "optimizer_runs.csv").exists())
            self.assertTrue((first / "target_statistics.csv").exists())
            self.assertTrue((first / "convergence.csv").exists())
            self.assertTrue((first / "report.md").exists())
            figures = list((first / "figures").glob("*.png"))
            self.assertEqual(len(figures), 4)


if __name__ == "__main__":
    unittest.main()
