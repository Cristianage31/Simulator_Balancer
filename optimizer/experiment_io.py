"""Persistence, replay, and lightweight analysis for GA experiment records."""

import csv
from dataclasses import asdict, dataclass, is_dataclass
from enum import Enum
import json
from pathlib import Path
from collections.abc import Mapping
import platform
import uuid

from benchmark.episode import BaselinePolicyConfig, EpisodeStatus
from config.simulation_config import SimulationConfig
from optimizer.genetic_algorithm import GeneticAlgorithmResult, genetic_algorithm


_RECORD_SCHEMA_VERSION = 1
_DEFAULT_OUTPUT_DIR = Path("results") / "ga"


@dataclass(frozen=True)
class SavedExperimentFiles:
    experiment_id: str
    json_path: Path
    evaluations_csv_path: Path
    generations_csv_path: Path


def _jsonable(value):
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, Mapping):
        if all(isinstance(key, str) for key in value):
            return {key: _jsonable(item) for key, item in value.items()}
        return {
            "__type__": "mapping_pairs",
            "items": [
                [_jsonable(key), _jsonable(item)]
                for key, item in value.items()
            ],
        }
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _restore_jsonable(value):
    if isinstance(value, list):
        return [_restore_jsonable(item) for item in value]
    if isinstance(value, dict):
        if value.get("__type__") == "mapping_pairs":
            return {
                _restore_jsonable(key): _restore_jsonable(item)
                for key, item in value["items"]
            }
        return {
            key: _restore_jsonable(item)
            for key, item in value.items()
        }
    return value


def experiment_record(result):
    """Return the complete JSON-compatible representation of one GA run."""
    if not isinstance(result, GeneticAlgorithmResult):
        raise TypeError("result must be a GeneticAlgorithmResult")
    if result.experiment_config is None:
        raise ValueError("result does not contain its experiment configuration")

    evaluations = []
    for evaluation in result.evaluations:
        completed = evaluation.status is EpisodeStatus.COMPLETED
        evaluations.append({
            "candidate_id": evaluation.candidate_id,
            "generation": evaluation.generation,
            "parameter_values": _jsonable(evaluation.candidate_values),
            "configuration": _jsonable(evaluation.candidate_config),
            "benchmark_status": evaluation.status.value,
            "completion_time": (
                evaluation.simulated_time if completed else None
            ),
            "simulated_time": evaluation.simulated_time,
            "fitness": evaluation.fitness,
            "absolute_error": evaluation.absolute_error,
            "evaluation_duration_seconds": evaluation.wall_clock_seconds,
            "failure_reason": evaluation.failure_reason,
            "timeout_reason": evaluation.timeout_reason,
            "benchmark_result": _jsonable(evaluation.benchmark_result),
        })

    return {
        "schema_version": _RECORD_SCHEMA_VERSION,
        "experiment_id": result.experiment_id,
        "timestamp_utc": result.timestamp_utc,
        "environment": {
            "python_version": platform.python_version(),
        },
        "configuration": _jsonable(result.experiment_config),
        "summary": {
            "termination_reason": result.termination_reason,
            "completed": result.completed,
            "completed_generations": result.completed_generations,
            "intended_generations": result.intended_generations,
            "actual_evaluation_count": result.candidates_evaluated,
            "completed_evaluations": result.successful_candidates,
            "failed_evaluations": result.failed_candidates,
            "timed_out_evaluations": result.timed_out_candidates,
            "best_configuration": _jsonable(result.best_candidate_config),
            "best_parameter_values": _jsonable(result.best_candidate_values),
            "best_completion_time": result.best_completion_time,
            "best_fitness": result.best_absolute_error,
            "total_wall_clock_seconds": result.elapsed_seconds,
            "message": result.message,
        },
        "evaluations": evaluations,
        "generation_history": _jsonable(result.generation_history),
    }


def _write_evaluations_csv(path, evaluations, created):
    columns = (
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
    )
    with path.open("x", newline="", encoding="utf-8") as output:
        created.append(path)
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        for evaluation in evaluations:
            row = dict(evaluation)
            row["parameter_values"] = json.dumps(
                row["parameter_values"],
                sort_keys=True,
                separators=(",", ":"),
            )
            writer.writerow({name: row.get(name) for name in columns})


def _write_generations_csv(path, history, created):
    columns = (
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
    )
    with path.open("x", newline="", encoding="utf-8") as output:
        created.append(path)
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        for generation in history:
            row = dict(generation)
            row["best_candidate_values"] = json.dumps(
                row["best_candidate_values"],
                sort_keys=True,
                separators=(",", ":"),
            )
            row["best_so_far_fitness"] = row["best_so_far_error"]
            writer.writerow({name: row.get(name) for name in columns})


def save_experiment(result, output_dir=None):
    """Save a JSON record and evaluation/generation CSVs without overwriting."""
    record = experiment_record(result)
    directory = Path(output_dir) if output_dir is not None else _DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    experiment_id = result.experiment_id or uuid.uuid4().hex

    for attempt in range(10):
        suffix = "" if attempt == 0 else "-{}".format(uuid.uuid4().hex)
        stem = "{}{}".format(experiment_id, suffix)
        paths = (
            directory / "{}.json".format(stem),
            directory / "{}_evaluations.csv".format(stem),
            directory / "{}_generations.csv".format(stem),
        )
        created = []
        try:
            with paths[0].open("x", encoding="utf-8") as output:
                created.append(paths[0])
                json.dump(record, output, indent=2, sort_keys=True, allow_nan=False)
                output.write("\n")
            _write_evaluations_csv(paths[1], record["evaluations"], created)
            _write_generations_csv(
                paths[2],
                record["generation_history"],
                created,
            )
            return SavedExperimentFiles(
                experiment_id=result.experiment_id,
                json_path=paths[0],
                evaluations_csv_path=paths[1],
                generations_csv_path=paths[2],
            )
        except FileExistsError:
            for path in created:
                path.unlink(missing_ok=True)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise

    raise FileExistsError("could not allocate unique experiment output filenames")


def load_experiment_record(path):
    with Path(path).open("r", encoding="utf-8") as source:
        record = _restore_jsonable(json.load(source))
    if record.get("schema_version") != _RECORD_SCHEMA_VERSION:
        raise ValueError("unsupported experiment record schema version")
    if not isinstance(record.get("configuration"), dict):
        raise ValueError("experiment record is missing configuration")
    return record


def rerun_experiment(path):
    """Rerun a GA using the complete configuration stored in its JSON record."""
    record = load_experiment_record(path)
    configuration = record["configuration"]
    required = {
        "target_time",
        "ga_seed",
        "benchmark_seed",
        "dt",
        "parameter_bounds",
        "population_size",
        "generations",
        "max_evaluations",
        "max_runtime_seconds",
        "benchmark_timeout_seconds",
        "tournament_size",
        "elite_count",
        "mutation_rate",
        "base_config",
        "policy_config",
        "max_simulated_duration",
        "max_steps",
    }
    missing = required.difference(configuration)
    if missing:
        raise ValueError(
            "experiment record is missing reproducibility settings: {}".format(
                ", ".join(sorted(missing))
            )
        )
    if configuration.get("crossover_method") != "blend_arithmetic":
        raise ValueError("unsupported saved crossover method")
    if configuration.get("selection_method") != "tournament":
        raise ValueError("unsupported saved selection method")
    if configuration.get("mutation_method") != "per_gene_uniform_resample":
        raise ValueError("unsupported saved mutation method")
    if configuration.get("fitness_method") != "absolute_completion_time_error":
        raise ValueError("unsupported saved fitness method")
    options = dict(configuration)
    options.pop("selection_method", None)
    options.pop("crossover_method", None)
    options.pop("mutation_method", None)
    options.pop("fitness_method", None)
    options["seed"] = options.pop("ga_seed")
    options["base_config"] = SimulationConfig(**options["base_config"])
    options["policy_config"] = BaselinePolicyConfig(**options["policy_config"])
    return genetic_algorithm(**options)


def summarize_experiment(path):
    """Summarize best result and best-so-far convergence from saved JSON."""
    record = path if isinstance(path, Mapping) else load_experiment_record(path)
    summary = record["summary"]
    history = record.get("generation_history", [])
    convergence = [
        {
            "generation": item["generation"],
            "best_fitness": item.get("best_generation_error"),
            "best_so_far_fitness": item.get("best_so_far_error"),
            "completed": item["completed"],
        }
        for item in history
    ]
    best_so_far = [
        item["best_so_far_fitness"]
        for item in convergence
        if item["best_so_far_fitness"] is not None
    ]
    if len(best_so_far) < 2:
        trend = "insufficient_history"
    elif best_so_far[-1] < best_so_far[-2]:
        trend = "improved"
    elif best_so_far[-1] > best_so_far[-2]:
        trend = "worsened"
    else:
        trend = "stagnated"
    return {
        "experiment_id": record["experiment_id"],
        "target_time": record["configuration"]["target_time"],
        "best_target_time_error": summary["best_fitness"],
        "best_completion_time": summary["best_completion_time"],
        "evaluations_completed": summary["actual_evaluation_count"],
        "generation_best_fitness": convergence,
        "recent_best_so_far_trend": trend,
    }
