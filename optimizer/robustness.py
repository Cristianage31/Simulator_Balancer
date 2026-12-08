"""Paired-seed robustness evaluation for default and optimized configurations."""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
import math
from numbers import Real
from statistics import mean, median, pstdev
from typing import Dict, List, Optional

from benchmark.episode import (
    BenchmarkResult,
    EpisodeStatus,
    run_benchmark,
)
from config.simulation_config import SimulationConfig
from engine.simulation import SimulatorEngine


_SUPPORTED_OVERRIDES = frozenset({
    "walk_speed_addition",
    "win_reward_exponent",
    "initial_walkspeed",
})


@dataclass
class RobustnessRun:
    seed: object
    configuration_label: str
    status: EpisodeStatus
    simulated_time: float
    absolute_error: Optional[float]
    percentage_error: Optional[float]
    benchmark_result: BenchmarkResult
    failure_reason: Optional[str] = None
    timeout_reason: Optional[str] = None


@dataclass
class ConfigurationStatistics:
    configuration_label: str
    runs: int
    successful_runs: int
    failed_runs: int
    timed_out_runs: int
    completion_rate: float
    mean_completion_time: Optional[float]
    median_completion_time: Optional[float]
    minimum_completion_time: Optional[float]
    maximum_completion_time: Optional[float]
    standard_deviation: Optional[float]
    mean_absolute_error: Optional[float]
    mean_percentage_error: Optional[float]
    message: str


@dataclass
class SeedComparison:
    seed: object
    default_status: EpisodeStatus
    optimized_status: EpisodeStatus
    default_completion_time: Optional[float]
    optimized_completion_time: Optional[float]
    time_improvement: Optional[float]


@dataclass
class ImprovementStatistics:
    comparisons: List[SeedComparison]
    comparable_seeds: int
    mean_time_improvement: Optional[float]
    median_time_improvement: Optional[float]
    optimized_faster: int
    optimized_slower: int
    ties: int
    message: str


@dataclass
class RobustnessResult:
    target_time: float
    dt: float
    seeds: List[object]
    optimized_overrides: Dict[str, Real]
    default_runs: List[RobustnessRun]
    optimized_runs: List[RobustnessRun]
    default_statistics: ConfigurationStatistics
    optimized_statistics: ConfigurationStatistics
    improvement_statistics: ImprovementStatistics

    @property
    def benchmark_runs(self):
        return len(self.default_runs) + len(self.optimized_runs)


def _finite_real(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("{} must be a finite number".format(name))
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError):
        finite = False
    if not finite:
        raise ValueError("{} must be a finite number".format(name))
    return value


def _validate_overrides(overrides):
    if not isinstance(overrides, Mapping):
        raise TypeError("optimized_overrides must be a mapping")
    if not overrides:
        raise ValueError("optimized_overrides must not be empty")

    validated = {}
    for name, value in overrides.items():
        if name not in _SUPPORTED_OVERRIDES:
            raise ValueError("unsupported optimized override: {}".format(name))
        if name in validated:
            raise ValueError("duplicate optimized override: {}".format(name))
        value = _finite_real(value, "optimized override {}".format(name))
        if name == "initial_walkspeed" and value <= 0:
            raise ValueError("initial_walkspeed must be positive")
        if name == "walk_speed_addition" and value < 0:
            raise ValueError("walk_speed_addition must be non-negative")
        if name == "win_reward_exponent" and value < 0:
            raise ValueError("win_reward_exponent must be non-negative")
        validated[name] = value
    return validated


def _make_run(seed, label, benchmark_result, target_time):
    completed = benchmark_result.status is EpisodeStatus.COMPLETED
    absolute_error = (
        abs(benchmark_result.simulated_time - target_time)
        if completed
        else None
    )
    percentage_error = (
        (absolute_error / target_time) * 100.0
        if completed
        else None
    )
    return RobustnessRun(
        seed=seed,
        configuration_label=label,
        status=benchmark_result.status,
        simulated_time=benchmark_result.simulated_time,
        absolute_error=absolute_error,
        percentage_error=percentage_error,
        benchmark_result=benchmark_result,
        failure_reason=benchmark_result.failure_reason,
        timeout_reason=benchmark_result.timeout_reason,
    )


def _summarize_runs(label, runs):
    completed = [
        run for run in runs
        if run.status is EpisodeStatus.COMPLETED
    ]
    completion_times = [run.simulated_time for run in completed]
    absolute_errors = [run.absolute_error for run in completed]
    percentage_errors = [run.percentage_error for run in completed]
    failed = sum(run.status is EpisodeStatus.FAILED for run in runs)
    timed_out = sum(run.status is EpisodeStatus.TIMEOUT for run in runs)

    if completion_times:
        message = "Completion statistics use completed runs only; standard deviation is population standard deviation."
        average_time = mean(completion_times)
        median_time = median(completion_times)
        minimum_time = min(completion_times)
        maximum_time = max(completion_times)
        standard_deviation = pstdev(completion_times)
        average_error = mean(absolute_errors)
        average_percentage_error = mean(percentage_errors)
    else:
        message = "No completed runs; completion statistics are unavailable."
        average_time = None
        median_time = None
        minimum_time = None
        maximum_time = None
        standard_deviation = None
        average_error = None
        average_percentage_error = None

    return ConfigurationStatistics(
        configuration_label=label,
        runs=len(runs),
        successful_runs=len(completed),
        failed_runs=failed,
        timed_out_runs=timed_out,
        completion_rate=(len(completed) / len(runs)) if runs else 0.0,
        mean_completion_time=average_time,
        median_completion_time=median_time,
        minimum_completion_time=minimum_time,
        maximum_completion_time=maximum_time,
        standard_deviation=standard_deviation,
        mean_absolute_error=average_error,
        mean_percentage_error=average_percentage_error,
        message=message,
    )


def _summarize_improvements(seeds, default_runs, optimized_runs):
    comparisons = []
    improvements = []
    for seed, default_run, optimized_run in zip(
        seeds,
        default_runs,
        optimized_runs,
    ):
        both_completed = (
            default_run.status is EpisodeStatus.COMPLETED
            and optimized_run.status is EpisodeStatus.COMPLETED
        )
        default_time = default_run.simulated_time if both_completed else None
        optimized_time = optimized_run.simulated_time if both_completed else None
        improvement = (
            default_time - optimized_time
            if both_completed
            else None
        )
        if improvement is not None:
            improvements.append(improvement)
        comparisons.append(
            SeedComparison(
                seed=seed,
                default_status=default_run.status,
                optimized_status=optimized_run.status,
                default_completion_time=default_time,
                optimized_completion_time=optimized_time,
                time_improvement=improvement,
            )
        )

    if improvements:
        message = "Improvement statistics use seeds where both configurations completed."
        average_improvement = mean(improvements)
        median_improvement = median(improvements)
    else:
        message = "No seeds had successful runs for both configurations."
        average_improvement = None
        median_improvement = None

    return ImprovementStatistics(
        comparisons=comparisons,
        comparable_seeds=len(improvements),
        mean_time_improvement=average_improvement,
        median_time_improvement=median_improvement,
        optimized_faster=sum(value > 0 for value in improvements),
        optimized_slower=sum(value < 0 for value in improvements),
        ties=sum(value == 0 for value in improvements),
        message=message,
    )


def evaluate_robustness(
    base_config,
    optimized_overrides,
    target_time,
    seeds,
    dt=0.05,
    policy_config=None,
    max_duration=3600.0,
    max_steps=1000000,
):
    """Run paired default/optimized benchmarks and summarize their outcomes."""
    if not isinstance(base_config, SimulationConfig):
        raise TypeError("base_config must be a SimulationConfig")
    target_time = _finite_real(target_time, "target_time")
    if target_time <= 0:
        raise ValueError("target_time must be positive")
    dt = _finite_real(dt, "dt")
    if dt <= 0:
        raise ValueError("dt must be positive")
    if not isinstance(seeds, (list, tuple)):
        raise TypeError("seeds must be a list or tuple")
    if not seeds:
        raise ValueError("seeds must not be empty")

    overrides = _validate_overrides(optimized_overrides)
    default_config = deepcopy(base_config)
    optimized_config = deepcopy(base_config)
    for name, value in overrides.items():
        setattr(optimized_config, name, value)

    try:
        SimulatorEngine(config=optimized_config)
    except (TypeError, ValueError, ArithmeticError) as error:
        raise ValueError("optimized configuration is invalid: {}".format(error)) from error

    default_runs = []
    optimized_runs = []
    for seed in seeds:
        default_result = run_benchmark(
            simulation_config=deepcopy(default_config),
            policy_config=policy_config,
            seed=seed,
            dt=dt,
            max_duration=max_duration,
            max_steps=max_steps,
        )
        default_runs.append(
            _make_run(seed, "default", default_result, target_time)
        )

        optimized_result = run_benchmark(
            simulation_config=deepcopy(optimized_config),
            policy_config=policy_config,
            seed=seed,
            dt=dt,
            max_duration=max_duration,
            max_steps=max_steps,
        )
        optimized_runs.append(
            _make_run(seed, "optimized", optimized_result, target_time)
        )

    return RobustnessResult(
        target_time=target_time,
        dt=dt,
        seeds=list(seeds),
        optimized_overrides=overrides,
        default_runs=default_runs,
        optimized_runs=optimized_runs,
        default_statistics=_summarize_runs("default", default_runs),
        optimized_statistics=_summarize_runs("optimized", optimized_runs),
        improvement_statistics=_summarize_improvements(
            seeds,
            default_runs,
            optimized_runs,
        ),
    )
