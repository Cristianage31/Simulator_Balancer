"""Bounded genetic search for benchmark completion-time configurations."""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import multiprocessing
from numbers import Real
import random
import time
from typing import Dict, List, Optional
import uuid

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
    run_benchmark,
)
from config.simulation_config import SimulationConfig


DEFAULT_PARAMETER_BOUNDS = {
    "walk_speed_addition": (1.0, 2.0),
    "initial_walkspeed": (16.0, 22.0),
    "win_reward_exponent": (2.0, 2.4),
}
MAX_POPULATION_SIZE = 10
MAX_GENERATIONS = 5
MAX_BENCHMARK_EVALUATIONS = 50
MAX_EXPERIMENT_RUNTIME_SECONDS = 60.0
MAX_BENCHMARK_RUNTIME_SECONDS = 15.0
_PARAMETER_NAMES = tuple(DEFAULT_PARAMETER_BOUNDS)


@dataclass
class GACandidateEvaluation:
    generation: int
    candidate_values: Dict[str, float]
    candidate_config: SimulationConfig
    status: EpisodeStatus
    simulated_time: float
    fitness: Optional[float]
    absolute_error: Optional[float]
    wall_clock_seconds: float
    benchmark_result: BenchmarkResult
    failure_reason: Optional[str] = None
    timeout_reason: Optional[str] = None
    candidate_id: str = ""


@dataclass
class GenerationSummary:
    generation: int
    evaluations: int
    successful_evaluations: int
    completed: bool
    best_generation_error: Optional[float]
    best_so_far_error: Optional[float]
    best_so_far_values: Optional[Dict[str, float]]
    average_fitness: Optional[float] = None
    worst_fitness: Optional[float] = None
    best_completion_time: Optional[float] = None
    best_candidate_values: Optional[Dict[str, float]] = None
    failed_evaluations: int = 0
    timed_out_evaluations: int = 0


@dataclass
class GAExperimentConfig:
    target_time: float
    ga_seed: object
    benchmark_seed: object
    dt: float
    parameter_bounds: Dict[str, tuple]
    population_size: int
    generations: int
    max_evaluations: int
    max_runtime_seconds: float
    benchmark_timeout_seconds: float
    tournament_size: int
    elite_count: int
    mutation_rate: float
    selection_method: str
    crossover_method: str
    mutation_method: str
    fitness_method: str
    base_config: SimulationConfig
    policy_config: BaselinePolicyConfig
    max_simulated_duration: Optional[float]
    max_steps: Optional[int]


@dataclass
class GeneticAlgorithmResult:
    target_time: float
    evaluations: List[GACandidateEvaluation]
    generation_history: List[GenerationSummary]
    best_candidate_config: Optional[SimulationConfig]
    best_candidate_values: Optional[Dict[str, float]]
    best_benchmark_result: Optional[BenchmarkResult]
    best_completion_time: Optional[float]
    best_absolute_error: Optional[float]
    intended_generations: int
    completed_generations: int
    completed: bool
    termination_reason: str
    elapsed_seconds: float
    message: str
    experiment_id: str = ""
    timestamp_utc: str = ""
    experiment_config: Optional[GAExperimentConfig] = None

    @property
    def candidates_evaluated(self):
        return len(self.evaluations)

    @property
    def successful_candidates(self):
        return sum(
            item.status is EpisodeStatus.COMPLETED
            for item in self.evaluations
        )

    @property
    def failed_candidates(self):
        return sum(
            item.status is EpisodeStatus.FAILED
            for item in self.evaluations
        )

    @property
    def timed_out_candidates(self):
        return sum(
            item.status is EpisodeStatus.TIMEOUT
            for item in self.evaluations
        )


@dataclass
class _BenchmarkExecution:
    result: BenchmarkResult
    wall_clock_seconds: float
    total_runtime_limit_reached: bool = False


def _validate_finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("{} must be a finite number".format(name))
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError):
        finite = False
    if not finite:
        raise ValueError("{} must be a finite number".format(name))
    return float(value)


def _validate_seed(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(
            "{} must be a JSON-compatible int, float, or string".format(name)
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("{} must be finite".format(name))
    return value


def _validate_positive_integer(value, name, maximum):
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
        or value > maximum
    ):
        raise ValueError(
            "{} must be a positive integer no greater than {}".format(
                name,
                maximum,
            )
        )
    return value


def _validate_bounds(parameter_bounds):
    if parameter_bounds is None:
        parameter_bounds = DEFAULT_PARAMETER_BOUNDS
    if not isinstance(parameter_bounds, Mapping):
        raise TypeError("parameter_bounds must be a mapping")
    if set(parameter_bounds) != set(_PARAMETER_NAMES):
        raise ValueError(
            "parameter_bounds must define exactly: {}".format(
                ", ".join(_PARAMETER_NAMES)
            )
        )

    validated = {}
    for name in _PARAMETER_NAMES:
        bounds = parameter_bounds[name]
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
            raise ValueError(
                "bounds for {} must contain a lower and upper value".format(name)
            )
        lower = _validate_finite_number(bounds[0], "{} lower bound".format(name))
        upper = _validate_finite_number(bounds[1], "{} upper bound".format(name))
        if lower > upper:
            raise ValueError("lower bound exceeds upper bound for {}".format(name))
        if name == "initial_walkspeed" and lower <= 0:
            raise ValueError("initial_walkspeed bounds must be positive")
        if name in ("walk_speed_addition", "win_reward_exponent") and lower < 0:
            raise ValueError("{} bounds must be non-negative".format(name))
        validated[name] = (lower, upper)
    return validated


def _validate_options(
    target_time,
    base_config,
    dt,
    population_size,
    generations,
    max_evaluations,
    max_runtime_seconds,
    benchmark_timeout_seconds,
    tournament_size,
    elite_count,
    mutation_rate,
    max_simulated_duration,
    max_steps,
):
    target_time = _validate_finite_number(target_time, "target_time")
    if target_time <= 0:
        raise ValueError("target_time must be positive")
    if base_config is not None and not isinstance(base_config, SimulationConfig):
        raise TypeError("base_config must be a SimulationConfig")
    dt = _validate_finite_number(dt, "dt")
    if dt <= 0:
        raise ValueError("dt must be positive")

    population_size = _validate_positive_integer(
        population_size, "population_size", MAX_POPULATION_SIZE
    )
    if population_size < 2:
        raise ValueError("population_size must be at least 2")
    generations = _validate_positive_integer(
        generations, "generations", MAX_GENERATIONS
    )
    max_evaluations = _validate_positive_integer(
        max_evaluations, "max_evaluations", MAX_BENCHMARK_EVALUATIONS
    )

    max_runtime_seconds = _validate_finite_number(
        max_runtime_seconds, "max_runtime_seconds"
    )
    if not 0 < max_runtime_seconds <= MAX_EXPERIMENT_RUNTIME_SECONDS:
        raise ValueError(
            "max_runtime_seconds must be positive and no greater than {}".format(
                MAX_EXPERIMENT_RUNTIME_SECONDS
            )
        )
    benchmark_timeout_seconds = _validate_finite_number(
        benchmark_timeout_seconds, "benchmark_timeout_seconds"
    )
    if not 0 < benchmark_timeout_seconds <= MAX_BENCHMARK_RUNTIME_SECONDS:
        raise ValueError(
            "benchmark_timeout_seconds must be positive and no greater than "
            "{}".format(MAX_BENCHMARK_RUNTIME_SECONDS)
        )

    if (
        isinstance(tournament_size, bool)
        or not isinstance(tournament_size, int)
        or not 2 <= tournament_size <= MAX_POPULATION_SIZE
    ):
        raise ValueError(
            "tournament_size must be between 2 and {}".format(
                MAX_POPULATION_SIZE
            )
        )
    tournament_size = min(tournament_size, population_size)
    if (
        isinstance(elite_count, bool)
        or not isinstance(elite_count, int)
        or not 1 <= elite_count < population_size
    ):
        raise ValueError("elite_count must be between 1 and population_size - 1")
    mutation_rate = _validate_finite_number(mutation_rate, "mutation_rate")
    if not 0 <= mutation_rate <= 1:
        raise ValueError("mutation_rate must be between 0 and 1")

    if max_simulated_duration is not None:
        max_simulated_duration = _validate_finite_number(
            max_simulated_duration,
            "max_simulated_duration",
        )
        if max_simulated_duration <= 0:
            raise ValueError("max_simulated_duration must be positive")
    if max_steps is not None and (
        isinstance(max_steps, bool)
        or not isinstance(max_steps, int)
        or max_steps <= 0
    ):
        raise ValueError("max_steps must be a positive integer or None")

    return (
        target_time,
        dt,
        population_size,
        generations,
        max_evaluations,
        max_runtime_seconds,
        benchmark_timeout_seconds,
        tournament_size,
        elite_count,
        mutation_rate,
        max_simulated_duration,
        max_steps,
    )


def _benchmark_worker(
    connection,
    candidate_config,
    policy_config,
    benchmark_seed,
    dt,
    max_simulated_duration,
    max_steps,
):
    try:
        result = run_benchmark(
            simulation_config=candidate_config,
            policy_config=policy_config,
            seed=benchmark_seed,
            dt=dt,
            max_duration=max_simulated_duration,
            max_steps=max_steps,
        )
        payload = ("result", result)
    except Exception as error:
        payload = (
            "error",
            "{}: {}".format(type(error).__name__, error),
        )

    try:
        connection.send(payload)
    except (BrokenPipeError, EOFError, OSError):
        pass
    finally:
        connection.close()


def _empty_benchmark_result(status, reason):
    if status is EpisodeStatus.TIMEOUT:
        return BenchmarkResult(
            status=status,
            simulated_time=0.0,
            steps=0,
            final_stage=None,
            final_wall=None,
            final_punch_power=None,
            player_level=None,
            timeout_reason=reason,
        )
    return BenchmarkResult(
        status=status,
        simulated_time=0.0,
        steps=0,
        final_stage=None,
        final_wall=None,
        final_punch_power=None,
        player_level=None,
        failure_reason=reason,
    )


def _terminate_and_join(process):
    if process.is_alive():
        process.terminate()
        process.join(timeout=0.5)
    if process.is_alive():
        process.kill()
    process.join()


def _run_benchmark_with_deadline(
    candidate_config,
    policy_config,
    seed,
    dt,
    max_simulated_duration,
    max_steps,
    benchmark_timeout_seconds,
    experiment_deadline,
    worker_target=None,
    benchmark_seed=None,
):
    """Run one benchmark in a killable child process with wall-clock deadlines."""
    started = time.monotonic()
    benchmark_seed = seed if benchmark_seed is None else benchmark_seed
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=worker_target or _benchmark_worker,
        args=(
            sender,
            candidate_config,
            policy_config,
            benchmark_seed,
            dt,
            max_simulated_duration,
            max_steps,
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
        total_limit_reached = time.monotonic() >= experiment_deadline
        return _BenchmarkExecution(
            result=_empty_benchmark_result(
                EpisodeStatus.FAILED,
                "benchmark worker could not start: {}".format(error),
            ),
            wall_clock_seconds=time.monotonic() - started,
            total_runtime_limit_reached=total_limit_reached,
        )
    sender.close()

    benchmark_deadline = started + benchmark_timeout_seconds
    result = None
    total_limit_reached = False
    timeout_reason = None
    try:
        while True:
            now = time.monotonic()
            if now >= experiment_deadline:
                total_limit_reached = True
                timeout_reason = "total_runtime_limit"
                break
            if now >= benchmark_deadline:
                timeout_reason = "benchmark_wall_clock_deadline"
                break

            wait_time = min(
                0.02,
                experiment_deadline - now,
                benchmark_deadline - now,
            )
            if receiver.poll(wait_time):
                try:
                    kind, payload = receiver.recv()
                except (EOFError, OSError) as error:
                    result = _empty_benchmark_result(
                        EpisodeStatus.FAILED,
                        "benchmark worker result could not be read: {}".format(error),
                    )
                else:
                    if kind == "result" and isinstance(payload, BenchmarkResult):
                        result = payload
                    elif kind == "error":
                        result = _empty_benchmark_result(
                            EpisodeStatus.FAILED,
                            "benchmark worker failed: {}".format(payload),
                        )
                    else:
                        result = _empty_benchmark_result(
                            EpisodeStatus.FAILED,
                            "benchmark worker returned an invalid result",
                        )
                break

            if not process.is_alive():
                process.join()
                result = _empty_benchmark_result(
                    EpisodeStatus.FAILED,
                    "benchmark worker exited without returning a result "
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

    if time.monotonic() >= experiment_deadline:
        total_limit_reached = True
    if timeout_reason is not None:
        result = _empty_benchmark_result(EpisodeStatus.TIMEOUT, timeout_reason)
    return _BenchmarkExecution(
        result=result,
        wall_clock_seconds=time.monotonic() - started,
        total_runtime_limit_reached=total_limit_reached,
    )


def _random_candidate(generator, bounds):
    return {
        name: generator.uniform(lower, upper)
        for name, (lower, upper) in bounds.items()
    }


def _crossover(parent_one, parent_two, bounds, generator):
    child = {}
    for name, (lower, upper) in bounds.items():
        alpha = generator.random()
        value = alpha * parent_one[name] + (1.0 - alpha) * parent_two[name]
        child[name] = min(upper, max(lower, value))
    return child


def _mutate(candidate, bounds, mutation_rate, generator):
    mutated = dict(candidate)
    for name, (lower, upper) in bounds.items():
        if generator.random() < mutation_rate and lower != upper:
            mutated[name] = generator.uniform(lower, upper)
    return mutated


def _fitness_key(evaluation):
    if evaluation.fitness is None:
        return (1, math.inf)
    return (0, evaluation.fitness)


def _tournament_select(population, tournament_size, generator):
    competitors = generator.sample(
        population,
        min(tournament_size, len(population)),
    )
    return min(competitors, key=_fitness_key)


def _make_candidate_evaluation(
    generation,
    target_time,
    candidate_values,
    base_config,
    execution,
    candidate_id,
):
    benchmark_result = execution.result
    completed = benchmark_result.status is EpisodeStatus.COMPLETED
    absolute_error = (
        abs(benchmark_result.simulated_time - target_time)
        if completed
        else None
    )
    return GACandidateEvaluation(
        generation=generation,
        candidate_values=dict(candidate_values),
        candidate_config=deepcopy(base_config),
        status=benchmark_result.status,
        simulated_time=benchmark_result.simulated_time,
        fitness=absolute_error,
        absolute_error=absolute_error,
        wall_clock_seconds=execution.wall_clock_seconds,
        benchmark_result=benchmark_result,
        failure_reason=benchmark_result.failure_reason,
        timeout_reason=benchmark_result.timeout_reason,
        candidate_id=candidate_id,
    )


def _make_result(
    target_time,
    evaluations,
    history,
    best,
    generations,
    completed_generations,
    completed,
    termination_reason,
    started,
    message,
    experiment_id,
    timestamp_utc,
    experiment_config,
):
    return GeneticAlgorithmResult(
        target_time=target_time,
        evaluations=evaluations,
        generation_history=history,
        best_candidate_config=(
            deepcopy(best.candidate_config) if best is not None else None
        ),
        best_candidate_values=(
            dict(best.candidate_values) if best is not None else None
        ),
        best_benchmark_result=(
            best.benchmark_result if best is not None else None
        ),
        best_completion_time=(
            best.simulated_time if best is not None else None
        ),
        best_absolute_error=(
            best.absolute_error if best is not None else None
        ),
        intended_generations=generations,
        completed_generations=completed_generations,
        completed=completed,
        termination_reason=termination_reason,
        elapsed_seconds=time.monotonic() - started,
        message=message,
        experiment_id=experiment_id,
        timestamp_utc=timestamp_utc,
        experiment_config=experiment_config,
    )


def genetic_algorithm(
    target_time,
    base_config=None,
    seed=41,
    dt=0.05,
    parameter_bounds=None,
    population_size=10,
    generations=5,
    max_evaluations=50,
    max_runtime_seconds=60.0,
    benchmark_timeout_seconds=15.0,
    tournament_size=3,
    elite_count=1,
    mutation_rate=0.1,
    policy_config=None,
    max_simulated_duration=3600.0,
    max_steps=1000000,
    benchmark_seed=None,
):
    """Search bounded configurations while enforcing wall-clock run limits.

    ``generations`` counts the initial population as generation one.
    ``benchmark_timeout_seconds`` is a wall-clock deadline; the benchmark's
    ``max_simulated_duration`` remains a separate simulated-time limit.
    """
    (
        target_time,
        dt,
        population_size,
        generations,
        max_evaluations,
        max_runtime_seconds,
        benchmark_timeout_seconds,
        tournament_size,
        elite_count,
        mutation_rate,
        max_simulated_duration,
        max_steps,
    ) = _validate_options(
        target_time,
        base_config,
        dt,
        population_size,
        generations,
        max_evaluations,
        max_runtime_seconds,
        benchmark_timeout_seconds,
        tournament_size,
        elite_count,
        mutation_rate,
        max_simulated_duration,
        max_steps,
    )
    bounds = _validate_bounds(parameter_bounds)
    seed = _validate_seed(seed, "seed")
    benchmark_seed = (
        seed
        if benchmark_seed is None
        else _validate_seed(benchmark_seed, "benchmark_seed")
    )
    if base_config is None:
        base_config = SimulationConfig()
    base_config = deepcopy(base_config)
    if policy_config is None:
        policy_config = BaselinePolicyConfig()
    if not isinstance(policy_config, BaselinePolicyConfig):
        raise TypeError("policy_config must be a BaselinePolicyConfig")
    try:
        generator = random.Random(seed)
    except (TypeError, ValueError) as error:
        raise ValueError("seed must be accepted by random.Random") from error

    started = time.monotonic()
    experiment_deadline = started + max_runtime_seconds
    timestamp_utc = datetime.now(timezone.utc).isoformat()
    experiment_id = uuid.uuid4().hex
    experiment_config = GAExperimentConfig(
        target_time=target_time,
        ga_seed=seed,
        benchmark_seed=benchmark_seed,
        dt=dt,
        parameter_bounds=dict(bounds),
        population_size=population_size,
        generations=generations,
        max_evaluations=max_evaluations,
        max_runtime_seconds=max_runtime_seconds,
        benchmark_timeout_seconds=benchmark_timeout_seconds,
        tournament_size=tournament_size,
        elite_count=elite_count,
        mutation_rate=mutation_rate,
        selection_method="tournament",
        crossover_method="blend_arithmetic",
        mutation_method="per_gene_uniform_resample",
        fitness_method="absolute_completion_time_error",
        base_config=deepcopy(base_config),
        policy_config=policy_config,
        max_simulated_duration=max_simulated_duration,
        max_steps=max_steps,
    )
    evaluations = []
    history = []
    best = None
    completed_generations = 0
    previous_generation = []
    termination_reason = "completed_all_generations"

    for generation_index in range(generations):
        generation_number = generation_index + 1
        if generation_index == 0:
            population = [
                _random_candidate(generator, bounds)
                for _ in range(population_size)
            ]
        else:
            ranked_previous = sorted(previous_generation, key=_fitness_key)
            population = [
                dict(item.candidate_values)
                for item in ranked_previous[:elite_count]
            ]
            while len(population) < population_size:
                parent_one = _tournament_select(
                    previous_generation,
                    tournament_size,
                    generator,
                )
                parent_two = _tournament_select(
                    previous_generation,
                    tournament_size,
                    generator,
                )
                child = _crossover(
                    parent_one.candidate_values,
                    parent_two.candidate_values,
                    bounds,
                    generator,
                )
                population.append(
                    _mutate(child, bounds, mutation_rate, generator)
                )

        generation_evaluations = []
        generation_complete = True
        for candidate_values in population:
            if time.monotonic() >= experiment_deadline:
                termination_reason = "total_runtime_limit_reached"
                generation_complete = False
                break
            if len(evaluations) >= max_evaluations:
                termination_reason = "evaluation_limit_reached"
                generation_complete = False
                break

            candidate_config = deepcopy(base_config)
            for name, value in candidate_values.items():
                setattr(candidate_config, name, value)
            execution_error = False
            try:
                execution = _run_benchmark_with_deadline(
                    candidate_config=candidate_config,
                    policy_config=policy_config,
                    seed=seed,
                    benchmark_seed=benchmark_seed,
                    dt=dt,
                    max_simulated_duration=max_simulated_duration,
                    max_steps=max_steps,
                    benchmark_timeout_seconds=benchmark_timeout_seconds,
                    experiment_deadline=experiment_deadline,
                )
            except Exception as error:
                execution_error = True
                execution = _BenchmarkExecution(
                    result=_empty_benchmark_result(
                        EpisodeStatus.FAILED,
                        "benchmark execution failed: {}".format(error),
                    ),
                    wall_clock_seconds=0.0,
                    total_runtime_limit_reached=(
                        time.monotonic() >= experiment_deadline
                    ),
                )
            evaluation = _make_candidate_evaluation(
                generation_number,
                target_time,
                candidate_values,
                candidate_config,
                execution,
                "{}-eval-{:05d}".format(
                    experiment_id,
                    len(evaluations) + 1,
                ),
            )
            evaluations.append(evaluation)
            generation_evaluations.append(evaluation)

            if (
                evaluation.fitness is not None
                and (best is None or evaluation.fitness < best.fitness)
            ):
                best = evaluation

            if execution.total_runtime_limit_reached:
                termination_reason = "total_runtime_limit_reached"
                generation_complete = False
                break
            if execution_error:
                termination_reason = "benchmark_execution_error"
                generation_complete = False
                break

        successful_generation = [
            item for item in generation_evaluations
            if item.fitness is not None
        ]
        generation_best = (
            min(successful_generation, key=_fitness_key)
            if successful_generation
            else None
        )
        generation_fitnesses = [
            item.fitness for item in successful_generation
        ]
        history.append(
            GenerationSummary(
                generation=generation_number,
                evaluations=len(generation_evaluations),
                successful_evaluations=len(successful_generation),
                completed=generation_complete,
                best_generation_error=(
                    generation_best.fitness
                    if generation_best is not None
                    else None
                ),
                best_so_far_error=best.fitness if best is not None else None,
                best_so_far_values=(
                    dict(best.candidate_values) if best is not None else None
                ),
                average_fitness=(
                    sum(generation_fitnesses) / len(generation_fitnesses)
                    if generation_fitnesses
                    else None
                ),
                worst_fitness=(
                    max(generation_fitnesses)
                    if generation_fitnesses
                    else None
                ),
                best_completion_time=(
                    generation_best.simulated_time
                    if generation_best is not None
                    else None
                ),
                best_candidate_values=(
                    dict(generation_best.candidate_values)
                    if generation_best is not None
                    else None
                ),
                failed_evaluations=sum(
                    item.status is EpisodeStatus.FAILED
                    for item in generation_evaluations
                ),
                timed_out_evaluations=sum(
                    item.status is EpisodeStatus.TIMEOUT
                    for item in generation_evaluations
                ),
            )
        )

        if not generation_complete:
            break
        completed_generations += 1
        previous_generation = generation_evaluations

    completed = completed_generations == generations
    if completed:
        termination_reason = "completed_all_generations"
        message = (
            "All {} generations completed with {} benchmark evaluations.".format(
                completed_generations,
                len(evaluations),
            )
        )
    elif best is None:
        message = (
            "Search stopped because {}; no completed candidate was found.".format(
                termination_reason
            )
        )
    else:
        message = (
            "Search stopped because {}; best completed candidate was preserved."
            .format(termination_reason)
        )

    return _make_result(
        target_time=target_time,
        evaluations=evaluations,
        history=history,
        best=best,
        generations=generations,
        completed_generations=completed_generations,
        completed=completed,
        termination_reason=termination_reason,
        started=started,
        message=message,
        experiment_id=experiment_id,
        timestamp_utc=timestamp_utc,
        experiment_config=experiment_config,
    )
