"""Sequential, deadline-bounded GA versus grid-search comparison."""

import argparse
from collections import OrderedDict
from datetime import datetime, timezone
import itertools
import json
import multiprocessing
import os
from pathlib import Path
import time
import uuid

from benchmark.episode import BaselinePolicyConfig, EpisodeStatus
from config.simulation_config import SimulationConfig
from optimizer.experiment_io import experiment_record, save_experiment
from optimizer.genetic_algorithm import (
    DEFAULT_PARAMETER_BOUNDS,
    genetic_algorithm,
)
from optimizer.grid_search import grid_search


TARGETS = (250.0, 300.0, 400.0)
GA_SEEDS = (41, 42, 43)
BENCHMARK_SEED = 41
DT = 0.05
GA_EVALUATION_BUDGET = 50
GA_RUN_WALL_LIMIT_SECONDS = 50.0
GRID_RUN_WALL_LIMIT_SECONDS = 180.0
GRID_CANDIDATE_WALL_LIMIT_SECONDS = 15.0
COMPARISON_WALL_LIMIT_SECONDS = 1050.0
GRID_MAX_SIMULATED_DURATION = 3600.0
GRID_MAX_STEPS = 1000000
GRID_MAX_CANDIDATES = 100
GRID_CANDIDATE_VALUES = OrderedDict((
    ("walk_speed_addition", (1.0, 1.25, 1.5, 1.75, 2.0)),
    ("initial_walkspeed", (16.0, 18.0, 20.0, 22.0)),
    ("win_reward_exponent", (2.0, 2.1, 2.2, 2.3, 2.4)),
))
_SCHEMA_VERSION = 1


def comparison_plan():
    grid_candidate_count = 1
    for values in GRID_CANDIDATE_VALUES.values():
        grid_candidate_count *= len(values)
    ga_runs = len(TARGETS) * len(GA_SEEDS)
    grid_runs = len(TARGETS)
    return {
        "targets": list(TARGETS),
        "ga_seeds": list(GA_SEEDS),
        "benchmark_seed": BENCHMARK_SEED,
        "dt": DT,
        "optimizer_runs": ga_runs + grid_runs,
        "ga_runs": ga_runs,
        "grid_runs": grid_runs,
        "ga_max_evaluations": ga_runs * GA_EVALUATION_BUDGET,
        "grid_candidates_per_target": grid_candidate_count,
        "grid_max_evaluations": grid_runs * grid_candidate_count,
        "maximum_benchmark_evaluations": (
            ga_runs * GA_EVALUATION_BUDGET
            + grid_runs * grid_candidate_count
        ),
        "ga_parameter_bounds": {
            name: list(bounds)
            for name, bounds in DEFAULT_PARAMETER_BOUNDS.items()
        },
        "grid_candidate_values": {
            name: list(values)
            for name, values in GRID_CANDIDATE_VALUES.items()
        },
        "grid_search_domain_is_discrete_subset_of_ga_bounds": True,
        "ga_run_wall_limit_seconds": GA_RUN_WALL_LIMIT_SECONDS,
        "grid_run_wall_limit_seconds": GRID_RUN_WALL_LIMIT_SECONDS,
        "grid_candidate_wall_limit_seconds": GRID_CANDIDATE_WALL_LIMIT_SECONDS,
        "comparison_wall_limit_seconds": COMPARISON_WALL_LIMIT_SECONDS,
        "planned_maximum_optimizer_runtime_seconds": (
            ga_runs * GA_RUN_WALL_LIMIT_SECONDS
            + grid_runs * GRID_RUN_WALL_LIMIT_SECONDS
        ),
    }


def _grid_candidate_worker(
    connection,
    target_time,
    parameter_values,
    base_config,
    policy_config,
    benchmark_seed,
    dt,
):
    try:
        result = grid_search(
            target_time=target_time,
            base_config=base_config,
            candidate_values={
                name: [value] for name, value in parameter_values.items()
            },
            seed=benchmark_seed,
            dt=dt,
            policy_config=policy_config,
            max_duration=GRID_MAX_SIMULATED_DURATION,
            max_steps=GRID_MAX_STEPS,
            max_candidates=1,
        )
        evaluation = result.evaluations[0]
        payload = (
            "evaluation",
            evaluation.status.value,
            evaluation.simulated_time,
            evaluation.failure_reason,
            evaluation.timeout_reason,
        )
    except Exception as error:
        payload = ("error", "{}: {}".format(type(error).__name__, error))
    try:
        connection.send(payload)
    except (BrokenPipeError, EOFError, OSError):
        pass
    finally:
        connection.close()


def _terminate_and_join(process):
    if process.is_alive():
        process.terminate()
        process.join(timeout=0.5)
    if process.is_alive():
        process.kill()
    process.join()


def _run_grid_candidate(
    target_time,
    parameter_values,
    base_config,
    policy_config,
    benchmark_seed,
    dt,
    grid_deadline,
    comparison_deadline,
):
    started = time.monotonic()
    if started >= min(grid_deadline, comparison_deadline):
        return None

    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_grid_candidate_worker,
        args=(
            sender,
            target_time,
            parameter_values,
            base_config,
            policy_config,
            benchmark_seed,
            dt,
        ),
    )
    try:
        process.start()
    except Exception as error:
        try:
            if process.pid is not None:
                if process.is_alive():
                    _terminate_and_join(process)
                else:
                    process.join()
            process.close()
        finally:
            sender.close()
            receiver.close()
        return {
            "candidate_id": None,
            "parameter_values": dict(parameter_values),
            "benchmark_status": EpisodeStatus.FAILED.value,
            "completion_time": None,
            "simulated_time": 0.0,
            "fitness": None,
            "evaluation_duration_seconds": time.monotonic() - started,
            "failure_reason": "grid worker could not start: {}".format(error),
            "timeout_reason": None,
        }
    sender.close()

    candidate_deadline = started + GRID_CANDIDATE_WALL_LIMIT_SECONDS
    result_payload = None
    timeout_reason = None
    try:
        while True:
            now = time.monotonic()
            if now >= comparison_deadline:
                timeout_reason = "comparison_wall_deadline"
                break
            if now >= grid_deadline:
                timeout_reason = "grid_run_wall_deadline"
                break
            if now >= candidate_deadline:
                timeout_reason = "grid_candidate_wall_deadline"
                break

            wait_time = min(
                0.02,
                comparison_deadline - now,
                grid_deadline - now,
                candidate_deadline - now,
            )
            if receiver.poll(wait_time):
                try:
                    result_payload = receiver.recv()
                except (EOFError, OSError) as error:
                    result_payload = (
                        "error",
                        "grid worker result could not be read: {}".format(error),
                    )
                break
            if not process.is_alive():
                process.join()
                result_payload = (
                    "error",
                    "grid worker exited without returning a result "
                    "(exit code {})".format(process.exitcode),
                )
                break
    finally:
        if process.is_alive():
            _terminate_and_join(process)
        else:
            process.join()
        receiver.close()
        process.close()

    duration = time.monotonic() - started
    if timeout_reason is not None:
        return {
            "candidate_id": None,
            "parameter_values": dict(parameter_values),
            "benchmark_status": EpisodeStatus.TIMEOUT.value,
            "completion_time": None,
            "simulated_time": None,
            "fitness": None,
            "evaluation_duration_seconds": duration,
            "failure_reason": None,
            "timeout_reason": timeout_reason,
        }
    if result_payload is None or result_payload[0] == "error":
        message = (
            "grid worker returned no result"
            if result_payload is None
            else result_payload[1]
        )
        return {
            "candidate_id": None,
            "parameter_values": dict(parameter_values),
            "benchmark_status": EpisodeStatus.FAILED.value,
            "completion_time": None,
            "simulated_time": None,
            "fitness": None,
            "evaluation_duration_seconds": duration,
            "failure_reason": message,
            "timeout_reason": None,
        }

    _, status, simulated_time, failure_reason, timeout_reason = result_payload
    completed = status == EpisodeStatus.COMPLETED.value
    return {
        "candidate_id": None,
        "parameter_values": dict(parameter_values),
        "benchmark_status": status,
        "completion_time": simulated_time if completed else None,
        "simulated_time": simulated_time,
        "fitness": abs(simulated_time - target_time) if completed else None,
        "evaluation_duration_seconds": duration,
        "failure_reason": failure_reason,
        "timeout_reason": timeout_reason,
    }


def _grid_candidates():
    names = tuple(GRID_CANDIDATE_VALUES)
    for values in itertools.product(
        *(GRID_CANDIDATE_VALUES[name] for name in names)
    ):
        yield dict(zip(names, values))


def _grid_summary(evaluations, target_time, elapsed, completed, reason):
    successful = [
        item for item in evaluations
        if item["benchmark_status"] == EpisodeStatus.COMPLETED.value
    ]
    best = min(
        successful,
        key=lambda item: item["fitness"],
        default=None,
    )
    return {
        "method": "grid_search",
        "target_time": target_time,
        "ga_seed": None,
        "benchmark_seed": BENCHMARK_SEED,
        "dt": DT,
        "total_evaluations": len(evaluations),
        "successful_evaluations": len(successful),
        "failed_evaluations": sum(
            item["benchmark_status"] == EpisodeStatus.FAILED.value
            for item in evaluations
        ),
        "timed_out_evaluations": sum(
            item["benchmark_status"] == EpisodeStatus.TIMEOUT.value
            for item in evaluations
        ),
        "best_completion_time": (
            best["completion_time"] if best is not None else None
        ),
        "absolute_error": best["fitness"] if best is not None else None,
        "percentage_error": (
            best["fitness"] / target_time * 100.0
            if best is not None
            else None
        ),
        "best_configuration": (
            best["parameter_values"] if best is not None else None
        ),
        "wall_clock_seconds": elapsed,
        "completed": completed,
        "termination_reason": reason,
        "evaluations": evaluations,
    }


def _ga_summary(result, elapsed, ga_seed):
    record = experiment_record(result)
    summary = record["summary"]
    return {
        "method": "genetic_algorithm",
        "target_time": result.target_time,
        "ga_seed": ga_seed,
        "benchmark_seed": BENCHMARK_SEED,
        "dt": DT,
        "total_evaluations": result.candidates_evaluated,
        "successful_evaluations": result.successful_candidates,
        "failed_evaluations": result.failed_candidates,
        "timed_out_evaluations": result.timed_out_candidates,
        "best_completion_time": result.best_completion_time,
        "absolute_error": result.best_absolute_error,
        "percentage_error": (
            result.best_absolute_error / result.target_time * 100.0
            if result.best_absolute_error is not None
            else None
        ),
        "best_configuration": result.best_candidate_values,
        "wall_clock_seconds": elapsed,
        "completed": result.completed,
        "completed_generations": result.completed_generations,
        "termination_reason": result.termination_reason,
        "ga_experiment_id": result.experiment_id,
        "ga_record_summary": summary,
        "evaluations": record["evaluations"],
    }


def _write_checkpoint(path, record):
    temporary_path = path.with_name(
        "{}.{}.tmp".format(path.stem, uuid.uuid4().hex)
    )
    try:
        with temporary_path.open("x", encoding="utf-8") as output:
            json.dump(record, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
        os.replace(str(temporary_path), str(path))
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _allocate_checkpoint_path(directory):
    for _ in range(10):
        path = directory / "comparison-{}.json".format(uuid.uuid4().hex)
        try:
            with path.open("x", encoding="utf-8"):
                pass
        except FileExistsError:
            continue
        return path
    raise FileExistsError("could not allocate a unique comparison record")


def run_comparison(
    output_dir=None,
    ga_runner=None,
    grid_candidate_runner=None,
    clock=None,
):
    """Run all comparisons sequentially and checkpoint after every evaluation."""
    clock = time.monotonic if clock is None else clock
    ga_runner = genetic_algorithm if ga_runner is None else ga_runner
    grid_candidate_runner = (
        _run_grid_candidate
        if grid_candidate_runner is None
        else grid_candidate_runner
    )
    directory = (
        Path(output_dir)
        if output_dir is not None
        else Path("results") / "comparisons"
    )
    directory.mkdir(parents=True, exist_ok=True)
    checkpoint_path = _allocate_checkpoint_path(directory)
    comparison_id = checkpoint_path.stem.replace("comparison-", "")
    ga_output_dir = directory / "ga_records"

    plan = comparison_plan()
    started = clock()
    comparison_deadline = started + COMPARISON_WALL_LIMIT_SECONDS
    record = {
        "schema_version": _SCHEMA_VERSION,
        "comparison_id": comparison_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "plan": plan,
        "status": "in_progress",
        "runs": [],
        "termination_reason": None,
    }
    _write_checkpoint(checkpoint_path, record)

    stop_reason = None
    for target_time in TARGETS:
        if clock() >= comparison_deadline:
            stop_reason = "comparison_wall_deadline"
            break
        grid_started = clock()
        grid_deadline = min(
            grid_started + GRID_RUN_WALL_LIMIT_SECONDS,
            comparison_deadline,
        )
        grid_evaluations = []
        grid_reason = "completed_grid"
        record["runs"].append(
            _grid_summary(
                grid_evaluations,
                target_time,
                0.0,
                False,
                grid_reason,
            )
        )
        _write_checkpoint(checkpoint_path, record)
        for index, parameter_values in enumerate(_grid_candidates(), start=1):
            now = clock()
            if now >= comparison_deadline:
                grid_reason = "comparison_wall_deadline"
                stop_reason = grid_reason
                break
            if now >= grid_deadline:
                grid_reason = "grid_run_wall_deadline"
                break
            evaluation = grid_candidate_runner(
                target_time=target_time,
                parameter_values=parameter_values,
                base_config=SimulationConfig(),
                policy_config=BaselinePolicyConfig(),
                benchmark_seed=BENCHMARK_SEED,
                dt=DT,
                grid_deadline=grid_deadline,
                comparison_deadline=comparison_deadline,
            )
            if evaluation is None:
                grid_reason = "comparison_wall_deadline"
                stop_reason = grid_reason
                break
            evaluation["candidate_id"] = "grid-{}-{:03d}".format(target_time, index)
            grid_evaluations.append(evaluation)
            record["runs"] = [
                run for run in record["runs"]
                if not (
                    run["method"] == "grid_search"
                    and run["target_time"] == target_time
                )
            ]
            record["runs"].append(
                _grid_summary(
                    grid_evaluations,
                    target_time,
                    clock() - grid_started,
                    len(grid_evaluations) == GRID_MAX_CANDIDATES,
                    grid_reason,
                )
            )
            _write_checkpoint(checkpoint_path, record)
            if evaluation["timeout_reason"] == "comparison_wall_deadline":
                grid_reason = "comparison_wall_deadline"
                stop_reason = grid_reason
                break
            if clock() >= comparison_deadline:
                grid_reason = "comparison_wall_deadline"
                stop_reason = grid_reason
                break

        grid_complete = len(grid_evaluations) == GRID_MAX_CANDIDATES
        record["runs"] = [
            run for run in record["runs"]
            if not (
                run["method"] == "grid_search"
                and run["target_time"] == target_time
            )
        ]
        record["runs"].append(
            _grid_summary(
                grid_evaluations,
                target_time,
                clock() - grid_started,
                grid_complete,
                "completed_grid" if grid_complete else grid_reason,
            )
        )
        _write_checkpoint(checkpoint_path, record)
        if stop_reason is not None:
            break

        for ga_seed in GA_SEEDS:
            now = clock()
            if now + GA_RUN_WALL_LIMIT_SECONDS >= comparison_deadline:
                stop_reason = "insufficient_comparison_time_for_next_ga_run"
                break
            ga_started = clock()
            try:
                result = ga_runner(
                    target_time=target_time,
                    seed=ga_seed,
                    benchmark_seed=BENCHMARK_SEED,
                    dt=DT,
                    parameter_bounds=DEFAULT_PARAMETER_BOUNDS,
                    population_size=10,
                    generations=5,
                    max_evaluations=GA_EVALUATION_BUDGET,
                    max_runtime_seconds=GA_RUN_WALL_LIMIT_SECONDS,
                    benchmark_timeout_seconds=15.0,
                    max_simulated_duration=GRID_MAX_SIMULATED_DURATION,
                    max_steps=GRID_MAX_STEPS,
                )
                run = _ga_summary(result, clock() - ga_started, ga_seed)
            except Exception as error:
                run = {
                    "method": "genetic_algorithm",
                    "target_time": target_time,
                    "ga_seed": ga_seed,
                    "benchmark_seed": BENCHMARK_SEED,
                    "dt": DT,
                    "total_evaluations": 0,
                    "successful_evaluations": 0,
                    "failed_evaluations": 0,
                    "timed_out_evaluations": 0,
                    "best_completion_time": None,
                    "absolute_error": None,
                    "percentage_error": None,
                    "best_configuration": None,
                    "wall_clock_seconds": clock() - ga_started,
                    "completed": False,
                    "termination_reason": "ga_runner_error: {}".format(error),
                    "evaluations": [],
                }
                stop_reason = "ga_runner_error"
            else:
                try:
                    save_result = save_experiment(result, ga_output_dir)
                    run["saved_json_path"] = str(save_result.json_path)
                except Exception as error:
                    run["persistence_error"] = "{}: {}".format(
                        type(error).__name__,
                        error,
                    )
            record["runs"].append(run)
            _write_checkpoint(checkpoint_path, record)
            if clock() >= comparison_deadline and stop_reason is None:
                stop_reason = "comparison_wall_deadline"
            if stop_reason is not None:
                break
        if stop_reason is not None:
            break

    record["status"] = "completed" if stop_reason is None else "partial"
    record["termination_reason"] = (
        "completed_all_runs" if stop_reason is None else stop_reason
    )
    record["total_wall_clock_seconds"] = clock() - started
    _write_checkpoint(checkpoint_path, record)
    record["checkpoint_path"] = str(checkpoint_path)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=str(Path("results") / "comparisons"),
    )
    arguments = parser.parse_args(argv)
    plan = comparison_plan()
    print(
        "Sequential plan: {} optimizer runs; at most {} benchmark evaluations; "
        "total wall limit {:.0f}s.".format(
            plan["optimizer_runs"],
            plan["maximum_benchmark_evaluations"],
            plan["comparison_wall_limit_seconds"],
        )
    )
    record = run_comparison(output_dir=arguments.output_dir)
    print(json.dumps({
        "status": record["status"],
        "termination_reason": record["termination_reason"],
        "runs_recorded": len(record["runs"]),
        "total_wall_clock_seconds": record["total_wall_clock_seconds"],
        "checkpoint_path": record["checkpoint_path"],
    }, indent=2))


if __name__ == "__main__":
    main()
