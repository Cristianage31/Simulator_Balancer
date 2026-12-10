"""Statistical analysis and figures for saved optimizer comparisons."""

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import uuid


_STATUS_NAMES = ("completed", "failed", "timeout")
_RUN_CSV_FIELDS = (
    "method",
    "target_time",
    "ga_seed",
    "record_verified",
    "run_status",
    "termination_reason",
    "total_evaluations",
    "evaluation_limit",
    "successful_evaluations",
    "failed_evaluations",
    "timed_out_evaluations",
    "best_completion_time",
    "absolute_error",
    "percentage_error",
    "best_parameter_values",
    "completed_generations",
    "intended_generations",
    "wall_clock_seconds",
    "source_record",
)
_TARGET_CSV_FIELDS = (
    "target_time",
    "expected_ga_runs",
    "recorded_ga_runs",
    "verified_ga_runs",
    "ga_runs_with_completed_candidate",
    "missing_ga_seeds",
    "ga_best_seed",
    "ga_best_completion_time",
    "ga_best_absolute_error",
    "ga_mean_absolute_error",
    "ga_median_absolute_error",
    "ga_sample_std_absolute_error",
    "ga_worst_absolute_error",
    "ga_mean_percentage_error",
    "ga_mean_completion_time",
    "ga_total_evaluations",
    "ga_average_evaluations_per_run",
    "ga_completed_evaluations",
    "ga_failed_evaluations",
    "ga_timed_out_evaluations",
    "ga_completed_generations_by_run",
    "grid_best_completion_time",
    "grid_absolute_error",
    "grid_percentage_error",
    "grid_total_evaluations",
    "grid_successful_evaluations",
    "grid_failed_evaluations",
    "grid_timed_out_evaluations",
    "grid_candidate_set_size",
    "grid_candidate_set_exhausted",
    "grid_search_completed",
    "grid_termination_reason",
)
_CONVERGENCE_CSV_FIELDS = (
    "target_time",
    "ga_seed",
    "generation",
    "generation_status",
    "completed",
    "evaluations",
    "successful_evaluations",
    "failed_evaluations",
    "timed_out_evaluations",
    "best_fitness",
    "best_so_far_fitness",
    "average_fitness",
    "worst_fitness",
    "best_completion_time",
    "best_parameter_values",
    "generation_csv_best_fitness_missing",
    "record_verified",
)


def _read_json(path):
    with Path(path).open("r", encoding="utf-8") as source:
        return json.load(source)


def _issue(issues, code, message, source=None):
    item = {"code": code, "message": message}
    if source is not None:
        item["source"] = str(source)
    issues.append(item)


def _equal_number(left, right):
    if left is None or right is None:
        return left is right
    try:
        return math.isclose(
            float(left),
            float(right),
            rel_tol=1e-12,
            abs_tol=1e-9,
        )
    except (TypeError, ValueError, OverflowError):
        return False


def _evaluation_counts(evaluations):
    return {
        status: sum(
            evaluation.get("benchmark_status") == status
            for evaluation in evaluations
        )
        for status in _STATUS_NAMES
    }


def _check_known_statuses(evaluations, issues, source):
    unknown = sorted({
        evaluation.get("benchmark_status")
        for evaluation in evaluations
        if evaluation.get("benchmark_status") not in _STATUS_NAMES
    })
    if unknown:
        _issue(
            issues,
            "unknown_evaluation_status",
            "Unknown evaluation status value(s): {}.".format(unknown),
            source,
        )


def _valid_completed_evaluations(evaluations, issues, source):
    valid = []
    for index, evaluation in enumerate(evaluations, start=1):
        status = evaluation.get("benchmark_status")
        fitness = evaluation.get("fitness")
        completion_time = evaluation.get("completion_time")
        if status == "completed":
            if fitness is None or completion_time is None:
                _issue(
                    issues,
                    "completed_evaluation_missing_result",
                    "Completed evaluation {} has no fitness or completion time."
                    .format(index),
                    source,
                )
                continue
            valid.append(evaluation)
        elif fitness is not None or completion_time is not None:
            _issue(
                issues,
                "noncompleted_evaluation_has_result",
                "Non-completed evaluation {} has a fitness or completion time; "
                "it was excluded from successful-candidate statistics.".format(index),
                source,
            )
    return valid


def _resolve_record_path(saved_path, comparison_path):
    path = Path(saved_path)
    if path.is_absolute():
        return path
    current_directory_candidate = Path.cwd() / path
    if current_directory_candidate.exists():
        return current_directory_candidate
    comparison_path = Path(comparison_path).resolve()
    if len(comparison_path.parents) >= 3:
        project_candidate = comparison_path.parents[2] / path
        if project_candidate.exists():
            return project_candidate
    return current_directory_candidate


def _csv_rows(path, issues, kind):
    path = Path(path)
    if not path.exists():
        _issue(issues, "missing_{}_csv".format(kind), "CSV file is missing.", path)
        return None, []
    with path.open("r", newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        return reader.fieldnames or [], list(reader)


def _check_evaluation_csv(csv_rows, evaluations, path, issues):
    if csv_rows is None:
        return False
    if len(csv_rows) != len(evaluations):
        _issue(
            issues,
            "evaluation_csv_row_count_mismatch",
            "Evaluation CSV contains {} rows; JSON contains {}.".format(
                len(csv_rows),
                len(evaluations),
            ),
            path,
        )
        return False
    valid = True
    for row, evaluation in zip(csv_rows, evaluations):
        if row.get("candidate_id") != evaluation.get("candidate_id"):
            valid = False
        if row.get("benchmark_status") != evaluation.get("benchmark_status"):
            valid = False
        if row.get("generation") != str(evaluation.get("generation")):
            valid = False
        try:
            parameters = json.loads(row.get("parameter_values") or "{}")
        except json.JSONDecodeError:
            parameters = None
        if parameters != evaluation.get("parameter_values"):
            valid = False
        if row.get("fitness", ""):
            if not _equal_number(row["fitness"], evaluation.get("fitness")):
                valid = False
        elif evaluation.get("fitness") is not None:
            valid = False
    if not valid:
        _issue(
            issues,
            "evaluation_csv_content_mismatch",
            "Evaluation CSV rows do not match the individual JSON record.",
            path,
        )
    return valid


def _check_generation_csv(csv_rows, history, path, issues):
    if csv_rows is None:
        return False
    if len(csv_rows) != len(history):
        _issue(
            issues,
            "generation_csv_row_count_mismatch",
            "Generation CSV contains {} rows; JSON contains {}.".format(
                len(csv_rows),
                len(history),
            ),
            path,
        )
        return False
    valid = True
    missing_best_fitness = 0
    for row, generation in zip(csv_rows, history):
        if row.get("generation") != str(generation.get("generation")):
            valid = False
        if row.get("completed") != str(generation.get("completed")):
            valid = False
        for csv_name, json_name in (
            ("evaluations", "evaluations"),
            ("successful_evaluations", "successful_evaluations"),
            ("failed_evaluations", "failed_evaluations"),
            ("timed_out_evaluations", "timed_out_evaluations"),
        ):
            if row.get(csv_name) != str(generation.get(json_name)):
                valid = False
        if row.get("best_fitness", ""):
            if not _equal_number(
                row["best_fitness"],
                generation.get("best_generation_error"),
            ):
                valid = False
        elif generation.get("best_generation_error") is not None:
            missing_best_fitness += 1
        if row.get("best_so_far_fitness", ""):
            if not _equal_number(
                row["best_so_far_fitness"],
                generation.get("best_so_far_error"),
            ):
                valid = False
        elif generation.get("best_so_far_error") is not None:
            valid = False
    if missing_best_fitness:
        _issue(
            issues,
            "generation_csv_best_fitness_missing",
            "{} generation CSV row(s) leave best_fitness blank although the "
            "individual JSON contains best_generation_error. Analysis uses "
            "the JSON value.".format(missing_best_fitness),
            path,
        )
    if not valid:
        _issue(
            issues,
            "generation_csv_content_mismatch",
            "Generation CSV does not match the individual JSON history.",
            path,
        )
    return valid


def _validate_grid_run(run, candidate_set_size, issues):
    evaluations = run.get("evaluations", [])
    _check_known_statuses(
        evaluations,
        issues,
        "Grid Search target {}".format(run.get("target_time")),
    )
    counts = _evaluation_counts(evaluations)
    for status, field in (
        ("completed", "successful_evaluations"),
        ("failed", "failed_evaluations"),
        ("timeout", "timed_out_evaluations"),
    ):
        if counts[status] != run.get(field):
            _issue(
                issues,
                "grid_status_count_mismatch",
                "Grid Search {} count is {}, but its evaluation records contain {}."
                .format(status, run.get(field), counts[status]),
                "target {}".format(run.get("target_time")),
            )
    if len(evaluations) != run.get("total_evaluations"):
        _issue(
            issues,
            "grid_evaluation_count_mismatch",
            "Grid Search summary count does not match its evaluation records.",
            "target {}".format(run.get("target_time")),
        )
    valid = _valid_completed_evaluations(
        evaluations,
        issues,
        "Grid Search target {}".format(run.get("target_time")),
    )
    best = min(valid, key=lambda item: item["fitness"], default=None)
    if best is not None:
        if not _equal_number(best.get("fitness"), run.get("absolute_error")):
            _issue(
                issues,
                "grid_best_error_mismatch",
                "Grid Search best error differs from its evaluation records.",
                "target {}".format(run.get("target_time")),
            )
        if not _equal_number(
            best.get("completion_time"),
            run.get("best_completion_time"),
        ):
            _issue(
                issues,
                "grid_best_time_mismatch",
                "Grid Search best completion time differs from its evaluation records.",
                "target {}".format(run.get("target_time")),
            )
    expected_exhausted = len(evaluations) == candidate_set_size
    return {
        "method": "grid_search",
        "target_time": run.get("target_time"),
        "ga_seed": None,
        "record_verified": True,
        "run_status": (
            "completed"
            if run.get("completed") and expected_exhausted
            else "partial"
        ),
        "termination_reason": run.get("termination_reason"),
        "total_evaluations": len(evaluations),
        "evaluation_limit": candidate_set_size,
        "successful_evaluations": counts["completed"],
        "failed_evaluations": counts["failed"],
        "timed_out_evaluations": counts["timeout"],
        "best_completion_time": (
            best.get("completion_time") if best is not None else None
        ),
        "absolute_error": best.get("fitness") if best is not None else None,
        "percentage_error": (
            best["fitness"] / run["target_time"] * 100.0
            if best is not None
            else None
        ),
        "best_parameter_values": (
            best.get("parameter_values") if best is not None else None
        ),
        "completed_generations": None,
        "intended_generations": None,
        "wall_clock_seconds": run.get("wall_clock_seconds"),
        "source_record": "main comparison JSON",
        "candidate_set_exhausted": expected_exhausted,
        "search_completed": bool(run.get("completed")) and expected_exhausted,
    }


def _validate_ga_run(run, comparison_path, issues):
    saved_path_value = run.get("saved_json_path")
    if not saved_path_value:
        _issue(
            issues,
            "missing_ga_record_path",
            "GA run has no saved_json_path in the main comparison record.",
            "target {}, seed {}".format(run.get("target_time"), run.get("ga_seed")),
        )
        individual = None
        saved_path = None
    else:
        saved_path = _resolve_record_path(saved_path_value, comparison_path)
        if not saved_path.exists():
            _issue(
                issues,
                "missing_ga_record",
                "Individual GA JSON record is missing.",
                saved_path,
            )
            individual = None
        else:
            individual = _read_json(saved_path)

    if individual is None:
        return None, []

    summary = individual.get("summary", {})
    configuration = individual.get("configuration", {})
    evaluations = individual.get("evaluations", [])
    history = individual.get("generation_history", [])
    evaluation_path = saved_path.with_name(saved_path.stem + "_evaluations.csv")
    generation_path = saved_path.with_name(saved_path.stem + "_generations.csv")
    _, evaluation_csv_rows = _csv_rows(
        evaluation_path,
        issues,
        "evaluation",
    )
    _, generation_csv_rows = _csv_rows(
        generation_path,
        issues,
        "generation",
    )
    evaluation_csv_matches = _check_evaluation_csv(
        evaluation_csv_rows if evaluation_path.exists() else None,
        evaluations,
        evaluation_path,
        issues,
    )
    generation_csv_matches = _check_generation_csv(
        generation_csv_rows if generation_path.exists() else None,
        history,
        generation_path,
        issues,
    )
    counts = _evaluation_counts(evaluations)
    valid_evaluations = _valid_completed_evaluations(
        evaluations,
        issues,
        saved_path,
    )
    _check_known_statuses(evaluations, issues, saved_path)
    best = min(valid_evaluations, key=lambda item: item["fitness"], default=None)
    completed_generations = sum(
        bool(generation.get("completed")) for generation in history
    )
    checks = {
        "target": configuration.get("target_time") == run.get("target_time"),
        "ga_seed": configuration.get("ga_seed") == run.get("ga_seed"),
        "evaluation_count": (
            len(evaluations)
            == summary.get("actual_evaluation_count")
            == run.get("total_evaluations")
        ),
        "evaluation_csv": evaluation_csv_matches,
        "generation_count": (
            len(history) == run.get("completed_generations", 0)
            + sum(not bool(item.get("completed")) for item in history)
        ),
        "completed_generation_count": (
            completed_generations == run.get("completed_generations")
            == summary.get("completed_generations")
        ),
        "best_completion_time": _equal_number(
            summary.get("best_completion_time"),
            run.get("best_completion_time"),
        ),
        "best_error": _equal_number(
            summary.get("best_fitness"),
            run.get("absolute_error"),
        ),
        "best_parameter_values": (
            summary.get("best_parameter_values")
            == run.get("best_configuration")
        ),
        "benchmark_seed": (
            configuration.get("benchmark_seed") == run.get("benchmark_seed")
        ),
        "dt": _equal_number(configuration.get("dt"), run.get("dt")),
        "completed": (
            summary.get("completed") == run.get("completed")
        ),
        "termination_reason": (
            summary.get("termination_reason") == run.get("termination_reason")
        ),
        "successful_count": (
            counts["completed"]
            == summary.get("completed_evaluations")
            == run.get("successful_evaluations")
        ),
        "failed_count": (
            counts["failed"]
            == summary.get("failed_evaluations")
            == run.get("failed_evaluations")
        ),
        "timeout_count": (
            counts["timeout"]
            == summary.get("timed_out_evaluations")
            == run.get("timed_out_evaluations")
        ),
        "best_candidate": (
            (best is None and summary.get("best_fitness") is None)
            or (
                best is not None
                and _equal_number(best.get("fitness"), summary.get("best_fitness"))
                and _equal_number(
                    best.get("completion_time"),
                    summary.get("best_completion_time"),
                )
            )
        ),
        "main_evaluations": run.get("evaluations") == evaluations,
        "generation_csv": generation_csv_matches,
    }
    verified = all(checks.values())
    for name, passed in checks.items():
        if not passed:
            _issue(
                issues,
                "ga_record_mismatch",
                "GA consistency check '{}' failed.".format(name),
                saved_path,
            )

    row = {
        "method": "genetic_algorithm",
        "target_time": configuration.get("target_time", run.get("target_time")),
        "ga_seed": configuration.get("ga_seed", run.get("ga_seed")),
        "record_verified": verified,
        "run_status": "completed" if summary.get("completed") else "partial",
        "termination_reason": summary.get("termination_reason"),
        "total_evaluations": len(evaluations),
        "evaluation_limit": configuration.get("max_evaluations"),
        "successful_evaluations": counts["completed"],
        "failed_evaluations": counts["failed"],
        "timed_out_evaluations": counts["timeout"],
        "best_completion_time": (
            best.get("completion_time") if best is not None else None
        ),
        "absolute_error": best.get("fitness") if best is not None else None,
        "percentage_error": (
            best["fitness"] / configuration["target_time"] * 100.0
            if best is not None and configuration.get("target_time")
            else None
        ),
        "best_parameter_values": (
            summary.get("best_parameter_values")
            if best is not None
            else None
        ),
        "completed_generations": completed_generations,
        "intended_generations": summary.get("intended_generations"),
        "wall_clock_seconds": summary.get("total_wall_clock_seconds"),
        "source_record": str(saved_path),
        "candidate_set_exhausted": (
            len(evaluations) >= configuration.get("max_evaluations", math.inf)
        ),
        "search_completed": bool(summary.get("completed")),
    }

    convergence = []
    generation_csv_by_number = {
        row.get("generation"): row for row in generation_csv_rows
    }
    for generation in history:
        generation_number = generation.get("generation")
        csv_row = generation_csv_by_number.get(str(generation_number), {})
        convergence.append({
            "target_time": row["target_time"],
            "ga_seed": row["ga_seed"],
            "generation": generation_number,
            "generation_status": (
                "completed" if generation.get("completed") else "partial"
            ),
            "completed": bool(generation.get("completed")),
            "evaluations": generation.get("evaluations"),
            "successful_evaluations": generation.get("successful_evaluations"),
            "failed_evaluations": generation.get("failed_evaluations"),
            "timed_out_evaluations": generation.get("timed_out_evaluations"),
            "best_fitness": generation.get("best_generation_error"),
            "best_so_far_fitness": generation.get("best_so_far_error"),
            "average_fitness": generation.get("average_fitness"),
            "worst_fitness": generation.get("worst_fitness"),
            "best_completion_time": generation.get("best_completion_time"),
            "best_parameter_values": generation.get("best_candidate_values"),
            "generation_csv_best_fitness_missing": bool(
                not csv_row.get("best_fitness")
                and generation.get("best_generation_error") is not None
            ),
            "record_verified": verified,
        })
    return row, convergence


def _aggregate_target(target, ga_runs, grid_run, expected_seeds, issues):
    verified = [
        run for run in ga_runs
        if run.get("record_verified")
    ]
    errors = [
        run["absolute_error"]
        for run in verified
        if run.get("absolute_error") is not None
    ]
    percentages = [
        run["percentage_error"]
        for run in verified
        if run.get("percentage_error") is not None
    ]
    completion_times = [
        run["best_completion_time"]
        for run in verified
        if run.get("best_completion_time") is not None
    ]
    best_run = min(
        (
            run for run in verified
            if run.get("absolute_error") is not None
        ),
        key=lambda run: run["absolute_error"],
        default=None,
    )
    recorded_seeds = [run.get("ga_seed") for run in ga_runs]
    verified_seeds = {
        run.get("ga_seed") for run in verified
    }
    missing_seeds = [
        seed for seed in expected_seeds if seed not in verified_seeds
    ]
    if missing_seeds:
        _issue(
            issues,
            "missing_or_unverified_ga_seeds",
            "Target {} has missing or unverified GA seed records: {}."
            .format(target, missing_seeds),
            "target {}".format(target),
        )
    grid_candidate_size = (
        grid_run.get("evaluation_limit") if grid_run is not None else None
    )
    if grid_run is not None and grid_run.get("total_evaluations") is not None:
        grid_candidate_set_exhausted = (
            grid_run["total_evaluations"] == grid_candidate_size
        )
    else:
        grid_candidate_set_exhausted = False

    return {
        "target_time": target,
        "expected_ga_runs": len(expected_seeds),
        "recorded_ga_runs": len(ga_runs),
        "verified_ga_runs": len(verified),
        "ga_runs_with_completed_candidate": len(completion_times),
        "missing_ga_seeds": missing_seeds,
        "ga_best_seed": best_run.get("ga_seed") if best_run else None,
        "ga_best_completion_time": (
            best_run.get("best_completion_time") if best_run else None
        ),
        "ga_best_absolute_error": (
            best_run.get("absolute_error") if best_run else None
        ),
        "ga_best_parameter_values": (
            best_run.get("best_parameter_values") if best_run else None
        ),
        "ga_mean_absolute_error": statistics.mean(errors) if errors else None,
        "ga_median_absolute_error": (
            statistics.median(errors) if errors else None
        ),
        "ga_sample_std_absolute_error": (
            statistics.stdev(errors) if len(errors) >= 2 else None
        ),
        "ga_worst_absolute_error": max(errors) if errors else None,
        "ga_mean_percentage_error": (
            statistics.mean(percentages) if percentages else None
        ),
        "ga_mean_completion_time": (
            statistics.mean(completion_times) if completion_times else None
        ),
        "ga_total_evaluations": sum(
            run.get("total_evaluations", 0) for run in verified
        ),
        "ga_average_evaluations_per_run": (
            statistics.mean(
                run.get("total_evaluations", 0) for run in verified
            )
            if verified
            else None
        ),
        "ga_completed_evaluations": sum(
            run.get("successful_evaluations", 0) for run in verified
        ),
        "ga_failed_evaluations": sum(
            run.get("failed_evaluations", 0) for run in verified
        ),
        "ga_timed_out_evaluations": sum(
            run.get("timed_out_evaluations", 0) for run in verified
        ),
        "ga_completed_generations_by_run": [
            {
                "seed": run.get("ga_seed"),
                "completed_generations": run.get("completed_generations"),
                "intended_generations": run.get("intended_generations"),
                "run_status": run.get("run_status"),
            }
            for run in verified
        ],
        "grid_best_completion_time": (
            grid_run.get("best_completion_time") if grid_run else None
        ),
        "grid_absolute_error": (
            grid_run.get("absolute_error") if grid_run else None
        ),
        "grid_percentage_error": (
            grid_run.get("percentage_error") if grid_run else None
        ),
        "grid_total_evaluations": (
            grid_run.get("total_evaluations") if grid_run else None
        ),
        "grid_successful_evaluations": (
            grid_run.get("successful_evaluations") if grid_run else None
        ),
        "grid_failed_evaluations": (
            grid_run.get("failed_evaluations") if grid_run else None
        ),
        "grid_timed_out_evaluations": (
            grid_run.get("timed_out_evaluations") if grid_run else None
        ),
        "grid_candidate_set_size": grid_candidate_size,
        "grid_candidate_set_exhausted": grid_candidate_set_exhausted,
        "grid_search_completed": (
            grid_run.get("search_completed") if grid_run else None
        ),
        "grid_termination_reason": (
            grid_run.get("termination_reason") if grid_run else None
        ),
        "ga_recorded_seeds": recorded_seeds,
    }


def analyze_comparison(comparison_path):
    """Load saved comparison files, validate them, and calculate statistics."""
    comparison_path = Path(comparison_path).resolve()
    main_record = _read_json(comparison_path)
    if not isinstance(main_record, dict) or not isinstance(
        main_record.get("runs"),
        list,
    ):
        raise ValueError("comparison JSON must contain a runs list")

    plan = main_record.get("plan", {})
    targets = plan.get("targets", [])
    expected_seeds = plan.get("ga_seeds", [])
    candidate_set_size = plan.get("grid_candidates_per_target")
    if not isinstance(candidate_set_size, int) or candidate_set_size < 0:
        candidate_set_size = None
    issues = []
    run_rows = []
    convergence = []
    ga_by_target = {target: [] for target in targets}
    grid_by_target = {}

    for run in main_record["runs"]:
        method = run.get("method")
        target = run.get("target_time")
        if target not in ga_by_target:
            _issue(
                issues,
                "unexpected_target",
                "Run target {} is not listed in the plan.".format(target),
            )
        if method == "grid_search":
            limit = candidate_set_size if candidate_set_size is not None else 0
            row = _validate_grid_run(run, limit, issues)
            run_rows.append(row)
            if target in grid_by_target:
                _issue(
                    issues,
                    "duplicate_grid_run",
                    "More than one Grid Search run is recorded for target {}."
                    .format(target),
                )
            grid_by_target[target] = row
        elif method == "genetic_algorithm":
            row, run_convergence = _validate_ga_run(
                run,
                comparison_path,
                issues,
            )
            if row is None:
                row = {
                    "method": "genetic_algorithm",
                    "target_time": target,
                    "ga_seed": run.get("ga_seed"),
                    "record_verified": False,
                    "run_status": "missing_record",
                    "termination_reason": run.get("termination_reason"),
                    "total_evaluations": run.get("total_evaluations"),
                    "evaluation_limit": None,
                    "successful_evaluations": run.get("successful_evaluations"),
                    "failed_evaluations": run.get("failed_evaluations"),
                    "timed_out_evaluations": run.get("timed_out_evaluations"),
                    "best_completion_time": run.get("best_completion_time"),
                    "absolute_error": run.get("absolute_error"),
                    "percentage_error": run.get("percentage_error"),
                    "best_parameter_values": run.get("best_configuration"),
                    "completed_generations": run.get("completed_generations"),
                    "intended_generations": None,
                    "wall_clock_seconds": run.get("wall_clock_seconds"),
                    "source_record": run.get("saved_json_path"),
                    "candidate_set_exhausted": None,
                    "search_completed": run.get("completed"),
                }
            if target in ga_by_target:
                ga_by_target[target].append(row)
            run_rows.append(row)
            convergence.extend(run_convergence)
        else:
            _issue(
                issues,
                "unknown_optimizer_method",
                "Unknown optimizer method {!r}.".format(method),
            )

    for target in targets:
        actual_seeds = [
            run.get("ga_seed") for run in ga_by_target.get(target, [])
        ]
        for seed in expected_seeds:
            if actual_seeds.count(seed) == 0:
                _issue(
                    issues,
                    "missing_ga_run",
                    "Target {} has no GA run for seed {}.".format(target, seed),
                    comparison_path,
                )
        for seed in set(actual_seeds):
            if actual_seeds.count(seed) > 1:
                _issue(
                    issues,
                    "duplicate_ga_run",
                    "Target {} has {} GA runs for seed {}.".format(
                        target,
                        actual_seeds.count(seed),
                        seed,
                    ),
                    comparison_path,
                )
        if target not in grid_by_target:
            _issue(
                issues,
                "missing_grid_run",
                "Target {} has no Grid Search run.".format(target),
                comparison_path,
            )

    target_statistics = []
    for target in targets:
        target_statistics.append(
            _aggregate_target(
                target,
                ga_by_target.get(target, []),
                grid_by_target.get(target),
                expected_seeds,
                issues,
            )
        )

    return {
        "schema_version": 1,
        "source_comparison": str(comparison_path),
        "comparison_id": main_record.get("comparison_id"),
        "comparison_status": main_record.get("status"),
        "comparison_termination_reason": main_record.get("termination_reason"),
        "comparison_wall_clock_seconds": main_record.get(
            "total_wall_clock_seconds"
        ),
        "settings": {
            "targets": targets,
            "ga_seeds": expected_seeds,
            "benchmark_seed": plan.get("benchmark_seed"),
            "dt": plan.get("dt"),
            "ga_evaluation_limit_per_run": (
                plan.get("ga_max_evaluations", 0) // len(expected_seeds)
                if expected_seeds
                else None
            ),
            "grid_candidate_set_size": candidate_set_size,
            "ga_parameter_bounds": plan.get("ga_parameter_bounds"),
            "grid_candidate_values": plan.get("grid_candidate_values"),
        },
        "data_quality": {
            "individual_ga_records": len(
                [
                    row for row in run_rows
                    if row["method"] == "genetic_algorithm"
                    and row["record_verified"]
                ]
            ),
            "issues": issues,
        },
        "optimizer_runs": run_rows,
        "target_statistics": target_statistics,
        "convergence": convergence,
    }


def _interpretation(analysis):
    statements = []
    for target in analysis["target_statistics"]:
        value = target["target_time"]
        ga_mean = target["ga_mean_absolute_error"]
        grid_error = target["grid_absolute_error"]
        ga_best = target["ga_best_absolute_error"]
        if ga_mean is None or grid_error is None:
            statements.append(
                "At {}s, a mean GA-versus-Grid comparison is unavailable "
                "because one or both methods lack a usable result.".format(value)
            )
        elif ga_mean < grid_error:
            statements.append(
                "At {}s, mean GA absolute error ({:.4f}s) was lower than the "
                "Grid Search error ({:.4f}s). The best GA run was {:.4f}s."
                .format(value, ga_mean, grid_error, ga_best)
            )
        elif ga_mean > grid_error:
            statements.append(
                "At {}s, mean GA absolute error ({:.4f}s) was higher than the "
                "Grid Search error ({:.4f}s); the best GA run was {:.4f}s."
                .format(value, ga_mean, grid_error, ga_best)
            )
        else:
            statements.append(
                "At {}s, mean GA absolute error equaled the Grid Search error "
                "({:.4f}s); the best GA run was {:.4f}s."
                .format(value, grid_error, ga_best)
            )

        convergence_runs = [
            run for run in analysis["convergence"]
            if run["target_time"] == value
        ]
        seeds_improved = 0
        for seed in set(run["ga_seed"] for run in convergence_runs):
            generations = sorted(
                (
                    row for row in convergence_runs
                    if row["ga_seed"] == seed
                    and row.get("best_so_far_fitness") is not None
                ),
                key=lambda row: row["generation"],
            )
            if (
                len(generations) >= 2
                and generations[-1]["best_so_far_fitness"]
                < generations[0]["best_so_far_fitness"]
            ):
                seeds_improved += 1
        statements.append(
            "Best-so-far fitness improved from the first to the last recorded "
            "generation for {}/{} GA seeds at {}s.".format(
                seeds_improved,
                len(set(run["ga_seed"] for run in convergence_runs)),
                value,
            )
        )

        if target["grid_total_evaluations"] is not None:
            ga_total = target["ga_total_evaluations"]
            grid_total = target["grid_total_evaluations"]
            statements.append(
                "Recorded evaluation use at {}s was {} across GA seeds versus "
                "{} for Grid Search; GA used {} total evaluations. Grid Search "
                "candidate-set exhaustion: {}.".format(
                    value,
                    ga_total,
                    grid_total,
                    "fewer" if ga_total < grid_total else (
                        "more" if ga_total > grid_total else "the same number of"
                    ),
                    target["grid_candidate_set_exhausted"],
                )
            )
    return statements


def _require_matplotlib():
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as pyplot

    return matplotlib, pyplot


def _plot_accuracy(analysis, output_path, pyplot):
    targets = analysis["target_statistics"]
    x_values = [item["target_time"] for item in targets]
    ga_means = [item["ga_mean_absolute_error"] for item in targets]
    ga_stds = [item["ga_sample_std_absolute_error"] for item in targets]
    grid_errors = [item["grid_absolute_error"] for item in targets]
    pyplot.figure(figsize=(8.5, 5.2))
    pyplot.errorbar(
        x_values,
        ga_means,
        yerr=ga_stds,
        marker="o",
        capsize=5,
        linewidth=2,
        label="GA mean ± sample SD (n=3)",
        color="#2369a1",
    )
    pyplot.plot(
        x_values,
        grid_errors,
        marker="D",
        linewidth=2,
        label="Grid Search (single run)",
        color="#c35a11",
    )
    pyplot.xticks(x_values)
    pyplot.xlabel("Target completion time (seconds)")
    pyplot.ylabel("Absolute completion-time error (seconds)")
    pyplot.title("GA and Grid Search target-time accuracy")
    pyplot.grid(True, alpha=0.25)
    pyplot.legend()
    pyplot.tight_layout()
    pyplot.savefig(output_path, dpi=300, bbox_inches="tight")
    pyplot.close()


def _plot_convergence(analysis, output_directory, pyplot):
    for target in analysis["settings"]["targets"]:
        rows = [
            row for row in analysis["convergence"]
            if row["target_time"] == target
        ]
        pyplot.figure(figsize=(8.5, 5.2))
        for seed in sorted(set(row["ga_seed"] for row in rows)):
            seed_rows = sorted(
                (row for row in rows if row["ga_seed"] == seed),
                key=lambda row: row["generation"],
            )
            x = [row["generation"] for row in seed_rows]
            y = [row["best_so_far_fitness"] for row in seed_rows]
            pyplot.plot(
                x,
                y,
                marker="o",
                linewidth=1.8,
                label="Seed {}".format(seed),
            )
            partial = [
                row for row in seed_rows
                if row["generation_status"] == "partial"
                and row["best_so_far_fitness"] is not None
            ]
            if partial:
                pyplot.scatter(
                    [row["generation"] for row in partial],
                    [row["best_so_far_fitness"] for row in partial],
                    marker="X",
                    s=90,
                    zorder=4,
                )
        pyplot.xlabel("Generation")
        pyplot.ylabel("Best-so-far absolute error (seconds)")
        pyplot.title(
            "GA convergence at {}s target (X marks partial generation)"
            .format(target)
        )
        pyplot.xticks(sorted(set(row["generation"] for row in rows)))
        pyplot.grid(True, alpha=0.25)
        pyplot.legend()
        pyplot.tight_layout()
        pyplot.savefig(
            output_directory / "convergence_target_{}.png".format(int(target)),
            dpi=300,
            bbox_inches="tight",
        )
        pyplot.close()


def _plot_seed_variability(analysis, output_path, pyplot):
    target_rows = analysis["target_statistics"]
    seeds = analysis["settings"]["ga_seeds"]
    colors = ("#2369a1", "#43a047", "#8e5aa8")
    pyplot.figure(figsize=(8.5, 5.2))
    for index, seed in enumerate(seeds):
        offsets = [
            (position - (len(seeds) - 1) / 2.0) * 2.0
            for position in range(len(seeds))
        ]
        xs = []
        ys = []
        for target in target_rows:
            run = next(
                (
                    item for item in analysis["optimizer_runs"]
                    if item["method"] == "genetic_algorithm"
                    and item["target_time"] == target["target_time"]
                    and item["ga_seed"] == seed
                    and item["record_verified"]
                ),
                None,
            )
            if run is not None and run.get("absolute_error") is not None:
                xs.append(target["target_time"] + offsets[index])
                ys.append(run["absolute_error"])
        pyplot.scatter(
            xs,
            ys,
            label="GA seed {}".format(seed),
            color=colors[index % len(colors)],
            s=55,
        )
    grid_x = [
        row["target_time"] for row in target_rows
        if row.get("grid_absolute_error") is not None
    ]
    grid_y = [
        row["grid_absolute_error"] for row in target_rows
        if row.get("grid_absolute_error") is not None
    ]
    pyplot.scatter(
        grid_x,
        grid_y,
        label="Grid Search (one run)",
        marker="D",
        color="#c35a11",
        s=65,
    )
    pyplot.xticks([row["target_time"] for row in target_rows])
    pyplot.xlabel("Target completion time (seconds)")
    pyplot.ylabel("Absolute completion-time error (seconds)")
    pyplot.title("GA seed variability (three seeds per target)")
    pyplot.grid(True, alpha=0.25)
    pyplot.legend()
    pyplot.tight_layout()
    pyplot.savefig(output_path, dpi=300, bbox_inches="tight")
    pyplot.close()


def _plot_evaluation_budget(analysis, output_path, pyplot):
    runs = analysis["optimizer_runs"]
    targets = analysis["settings"]["targets"]
    seeds = analysis["settings"]["ga_seeds"]
    labels = []
    values = []
    colors = []
    incomplete = []
    for target in targets:
        for seed in seeds:
            run = next(
                (
                    item for item in runs
                    if item["method"] == "genetic_algorithm"
                    and item["target_time"] == target
                    and item["ga_seed"] == seed
                ),
                None,
            )
            if run is not None:
                labels.append("{}\nGA {}".format(int(target), seed))
                values.append(run.get("total_evaluations") or 0)
                colors.append("#2369a1")
                incomplete.append(not run.get("search_completed"))
        grid = next(
            (
                item for item in runs
                if item["method"] == "grid_search"
                and item["target_time"] == target
            ),
            None,
        )
        if grid is not None:
            labels.append("{}\nGrid".format(int(target)))
            values.append(grid.get("total_evaluations") or 0)
            colors.append("#c35a11")
            incomplete.append(not grid.get("search_completed"))
    pyplot.figure(figsize=(12, 5.5))
    bars = pyplot.bar(range(len(values)), values, color=colors, edgecolor="#333333")
    for bar, is_incomplete, value in zip(bars, incomplete, values):
        if is_incomplete:
            bar.set_hatch("//")
        pyplot.text(
            bar.get_x() + bar.get_width() / 2,
            value + 1,
            str(value),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    pyplot.xticks(range(len(labels)), labels, rotation=0)
    pyplot.ylabel("Actual candidate evaluations")
    pyplot.title("Evaluation use by optimizer run (hatched bars are incomplete)")
    pyplot.grid(axis="y", alpha=0.25)
    pyplot.tight_layout()
    pyplot.savefig(output_path, dpi=300, bbox_inches="tight")
    pyplot.close()


def _json_text(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _write_csv(path, rows, fields):
    with Path(path).open("x", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            normalized = dict(row)
            for name in fields:
                if isinstance(normalized.get(name), (dict, list)):
                    normalized[name] = _json_text(normalized[name])
            writer.writerow(normalized)


def _make_report(analysis, figure_names):
    lines = [
        "# GA vs. Grid Search statistical analysis",
        "",
        "Source comparison: `{}`".format(analysis["source_comparison"]),
        "",
        "This is a descriptive analysis of saved runs only. It does not rerun "
        "either optimizer and makes no global-optimality claim.",
        "",
        "## Summary by target",
        "",
        "| Target | GA best error (seed) | GA mean error ± sample SD | GA median | "
        "Grid error | GA evals (3 seeds) | Grid evals |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in analysis["target_statistics"]:
        best = (
            "{:.4f}s (seed {})".format(
                item["ga_best_absolute_error"],
                item["ga_best_seed"],
            )
            if item["ga_best_absolute_error"] is not None
            else "unavailable"
        )
        mean_sd = (
            "{:.4f}s ± {:.4f}s".format(
                item["ga_mean_absolute_error"],
                item["ga_sample_std_absolute_error"],
            )
            if item["ga_mean_absolute_error"] is not None
            and item["ga_sample_std_absolute_error"] is not None
            else "unavailable"
        )
        median = (
            "{:.4f}s".format(item["ga_median_absolute_error"])
            if item["ga_median_absolute_error"] is not None
            else "unavailable"
        )
        grid = (
            "{:.4f}s".format(item["grid_absolute_error"])
            if item["grid_absolute_error"] is not None
            else "unavailable"
        )
        lines.append(
            "| {}s | {} | {} | {} | {} | {} | {} |".format(
                item["target_time"],
                best,
                mean_sd,
                median,
                grid,
                item["ga_total_evaluations"],
                item["grid_total_evaluations"],
            )
        )

    lines.extend(["", "## Interpretation", ""])
    lines.extend(
        "- {}".format(statement)
        for statement in _interpretation(analysis)
    )
    expected_records = (
        len(analysis["settings"]["targets"])
        * len(analysis["settings"]["ga_seeds"])
    )
    lines.extend([
        "",
        "- GA variability uses the sample standard deviation across three "
        "seeded runs per target; Grid Search has one deterministic result per "
        "target, so no Grid Search run-to-run variance is estimable.",
        "- Failed and timed-out evaluations are counted but excluded from "
        "successful candidate fitness and completion-time statistics.",
        "- The target-400 Grid Search evaluated only "
        "{}/{} candidates and each target-400 GA run completed {}/{} "
        "generations. Their best completed candidates remain reportable, but "
        "the searches were incomplete.".format(
            next(
                (x["grid_total_evaluations"] for x in analysis["target_statistics"]
                 if x["target_time"] == 400.0),
                "unknown",
            ),
            next(
                (x["grid_candidate_set_size"] for x in analysis["target_statistics"]
                 if x["target_time"] == 400.0),
                "unknown",
            ),
            min(
                (
                    x["completed_generations"]
                    for x in analysis["optimizer_runs"]
                    if x["method"] == "genetic_algorithm"
                    and x["target_time"] == 400.0
                    and x["completed_generations"] is not None
                ),
                default="unknown",
            ),
            next(
                (
                    x["intended_generations"]
                    for x in analysis["optimizer_runs"]
                    if x["method"] == "genetic_algorithm"
                    and x["target_time"] == 400.0
                    and x["intended_generations"] is not None
                ),
                "unknown",
            ),
        ),
        "- The search spaces differ: Grid Search samples the specified discrete "
        "candidate set; GA searches continuous parameter values within the "
        "stated bounds. Total GA effort aggregates three seeds, whereas Grid "
        "Search ran once. These budget and domain differences prevent a "
        "definitive optimizer ranking.",
        "",
        "## Data quality",
        "",
        "Individual GA records verified against the main comparison: {}/{}."
        .format(
            analysis["data_quality"]["individual_ga_records"],
            expected_records,
        ),
    ])
    if analysis["data_quality"]["issues"]:
        lines.extend(["", "Detected data issues:"])
        for item in analysis["data_quality"]["issues"]:
            lines.append(
                "- `{}`: {}{}".format(
                    item["code"],
                    item["message"],
                    " (`{}`)".format(item["source"])
                    if item.get("source")
                    else "",
                )
            )
    else:
        lines.append("No missing or inconsistent source records were detected.")
    lines.extend([
        "",
        "Generation convergence was read from each individual JSON "
        "`generation_history`. In the generation CSVs, the `best_fitness` "
        "column is blank; the JSON `best_generation_error` field was used "
        "instead and the CSV limitation is recorded above.",
        "",
        "## Figures",
        "",
    ])
    lines.extend("- `{}`".format(name) for name in figure_names)
    lines.extend([
        "",
        "All figures show the observed runs only. Error bars for GA accuracy "
        "are mean ± sample standard deviation (n=3); partial-run markers are "
        "shown in convergence and evaluation-budget figures.",
        "",
    ])
    return "\n".join(lines)


def _create_unique_analysis_directory(output_root):
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    for _ in range(10):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        directory = root / "comparison-analysis-{}-{}".format(
            stamp,
            uuid.uuid4().hex[:8],
        )
        try:
            directory.mkdir()
            return directory
        except FileExistsError:
            continue
    raise FileExistsError("could not allocate a unique analysis directory")


def create_analysis_outputs(comparison_path, output_root="results/analysis"):
    """Create unique JSON, CSV, Markdown, and Matplotlib figure outputs."""
    analysis = analyze_comparison(comparison_path)
    matplotlib, pyplot = _require_matplotlib()
    del matplotlib

    directory = _create_unique_analysis_directory(output_root)
    figures_directory = directory / "figures"
    figures_directory.mkdir()
    figure_names = [
        "accuracy_ga_vs_grid.png",
        "seed_variability.png",
        "evaluation_budget.png",
    ] + [
        "convergence_target_{}.png".format(int(target))
        for target in analysis["settings"]["targets"]
    ]
    _plot_accuracy(
        analysis,
        figures_directory / figure_names[0],
        pyplot,
    )
    _plot_seed_variability(
        analysis,
        figures_directory / figure_names[1],
        pyplot,
    )
    _plot_evaluation_budget(
        analysis,
        figures_directory / figure_names[2],
        pyplot,
    )
    _plot_convergence(analysis, figures_directory, pyplot)

    analysis["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    analysis["output_directory"] = str(directory.resolve())
    analysis["figures"] = [
        str(Path("figures") / name) for name in figure_names
    ]
    analysis["interpretation"] = _interpretation(analysis)

    with (directory / "analysis.json").open("x", encoding="utf-8") as output:
        json.dump(analysis, output, indent=2, sort_keys=True, allow_nan=False)
        output.write("\n")

    csv_run_rows = []
    for row in analysis["optimizer_runs"]:
        csv_run_rows.append({
            **row,
            "best_parameter_values": row.get("best_parameter_values"),
        })
    target_rows = []
    for row in analysis["target_statistics"]:
        target_rows.append({
            **row,
            "missing_ga_seeds": row.get("missing_ga_seeds"),
            "ga_completed_generations_by_run": row.get(
                "ga_completed_generations_by_run"
            ),
        })
    _write_csv(
        directory / "optimizer_runs.csv",
        csv_run_rows,
        _RUN_CSV_FIELDS,
    )
    _write_csv(
        directory / "target_statistics.csv",
        target_rows,
        _TARGET_CSV_FIELDS,
    )
    _write_csv(
        directory / "convergence.csv",
        analysis["convergence"],
        _CONVERGENCE_CSV_FIELDS,
    )
    with (directory / "report.md").open("x", encoding="utf-8", newline="\n") as output:
        output.write(_make_report(analysis, figure_names))
    return directory


def _find_comparison_record():
    matches = [
        path for path in (Path("results") / "comparisons").glob("*.json")
        if path.is_file()
    ]
    if len(matches) != 1:
        raise ValueError(
            "specify a comparison JSON path; found {} top-level JSON files."
            .format(len(matches))
        )
    return matches[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "comparison_json",
        nargs="?",
        help="saved main comparison JSON; inferred only if exactly one exists",
    )
    parser.add_argument(
        "--output-root",
        default="results/analysis",
        help="directory under which a unique analysis folder is created",
    )
    arguments = parser.parse_args(argv)
    source = arguments.comparison_json or _find_comparison_record()
    output_directory = create_analysis_outputs(source, arguments.output_root)
    print(output_directory)


if __name__ == "__main__":
    main()
