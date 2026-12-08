"""One-parameter-at-a-time sensitivity analysis for benchmark completion time."""

from copy import deepcopy
from dataclasses import dataclass
import math
from numbers import Real
from typing import Dict, List, Optional

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
    run_benchmark,
)
from config.simulation_config import SimulationConfig


_TOP_LEVEL_PARAMETERS = frozenset({
    "first_wall_health",
    "base_wall_health_multiplier",
    "wall_health_multiplier_increase",
    "wall_exponent",
    "base_win_reward",
    "win_reward_exponent",
    "glove_cost_base_cost",
    "glove_cost_ratio",
    "base_click_power",
    "default_punch_power_multiplier",
    "auto_clicker_interval",
    "manual_click_cooldown",
    "initial_walkspeed",
    "walk_speed_addition",
})
_STATION_PARAMETERS = {
    "training_stations.station_1.station_multiplier": "station_multiplier",
    "training_stations.station_1.training_interval": "training_interval",
}
_SUPPORTED_PARAMETERS = _TOP_LEVEL_PARAMETERS.union(_STATION_PARAMETERS)


@dataclass
class SensitivityEvaluation:
    parameter_name: str
    candidate_value: Real
    candidate_config: SimulationConfig
    status: EpisodeStatus
    simulated_time: float
    time_difference: Optional[float]
    percentage_change: Optional[float]
    benchmark_result: BenchmarkResult
    failure_reason: Optional[str] = None
    timeout_reason: Optional[str] = None


@dataclass
class SensitivityAnalysisResult:
    parameter_name: str
    baseline_benchmark_result: BenchmarkResult
    baseline_completion_time: Optional[float]
    evaluations: List[SensitivityEvaluation]
    successful_candidates: int
    failed_candidates: int
    timed_out_candidates: int
    message: str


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


def _validate_candidate_values(candidate_values):
    if not isinstance(candidate_values, (list, tuple)):
        raise TypeError("candidate_values must be a list or tuple")
    if not candidate_values:
        raise ValueError("candidate_values must not be empty")
    return [
        _finite_real(value, "candidate value")
        for value in candidate_values
    ]


def _set_candidate_parameter(config, parameter_name, value):
    if parameter_name in _TOP_LEVEL_PARAMETERS:
        setattr(config, parameter_name, value)
        return

    station_field = _STATION_PARAMETERS[parameter_name]
    stations = config.training_stations
    if not isinstance(stations, (list, tuple)):
        raise ValueError("base_config.training_stations must be a list or tuple")
    matching_stations = [
        station
        for station in stations
        if isinstance(station, dict) and station.get("id") == "station_1"
    ]
    if len(matching_stations) != 1:
        raise ValueError(
            "base_config must contain exactly one station_1 to vary {}".format(
                parameter_name
            )
        )
    matching_stations[0][station_field] = value


def analyze_parameter_sensitivity(
    base_config,
    parameter_name,
    candidate_values,
    seed=41,
    dt=0.05,
    policy_config=None,
    max_duration=3600.0,
    max_steps=1000000,
):
    """Compare one config parameter's candidates against a fresh baseline run."""
    if not isinstance(base_config, SimulationConfig):
        raise TypeError("base_config must be a SimulationConfig")
    if (
        not isinstance(parameter_name, str)
        or parameter_name not in _SUPPORTED_PARAMETERS
    ):
        raise ValueError(
            "unsupported sensitivity parameter: {}".format(parameter_name)
        )
    values = _validate_candidate_values(candidate_values)
    dt = _finite_real(dt, "dt")
    if dt <= 0:
        raise ValueError("dt must be positive")
    if parameter_name in _STATION_PARAMETERS:
        _set_candidate_parameter(
            deepcopy(base_config),
            parameter_name,
            values[0],
        )

    baseline_result = run_benchmark(
        simulation_config=deepcopy(base_config),
        policy_config=policy_config,
        seed=seed,
        dt=dt,
        max_duration=max_duration,
        max_steps=max_steps,
    )
    baseline_time = (
        baseline_result.simulated_time
        if baseline_result.status is EpisodeStatus.COMPLETED
        else None
    )

    evaluations = []
    for value in values:
        candidate_config = deepcopy(base_config)
        _set_candidate_parameter(candidate_config, parameter_name, value)
        result = run_benchmark(
            simulation_config=candidate_config,
            policy_config=policy_config,
            seed=seed,
            dt=dt,
            max_duration=max_duration,
            max_steps=max_steps,
        )
        completed_comparison = (
            result.status is EpisodeStatus.COMPLETED
            and baseline_time is not None
        )
        time_difference = (
            result.simulated_time - baseline_time
            if completed_comparison
            else None
        )
        percentage_change = (
            (time_difference / baseline_time) * 100.0
            if completed_comparison
            else None
        )
        evaluations.append(
            SensitivityEvaluation(
                parameter_name=parameter_name,
                candidate_value=value,
                candidate_config=candidate_config,
                status=result.status,
                simulated_time=result.simulated_time,
                time_difference=time_difference,
                percentage_change=percentage_change,
                benchmark_result=result,
                failure_reason=result.failure_reason,
                timeout_reason=result.timeout_reason,
            )
        )

    successful_count = sum(
        evaluation.status is EpisodeStatus.COMPLETED
        for evaluation in evaluations
    )
    failed_count = sum(
        evaluation.status is EpisodeStatus.FAILED
        for evaluation in evaluations
    )
    timeout_count = sum(
        evaluation.status is EpisodeStatus.TIMEOUT
        for evaluation in evaluations
    )
    if baseline_time is None:
        message = "Baseline did not complete; completion-time differences are unavailable."
    else:
        message = "Compared candidates against a {:.6g}-second baseline.".format(
            baseline_time
        )

    return SensitivityAnalysisResult(
        parameter_name=parameter_name,
        baseline_benchmark_result=baseline_result,
        baseline_completion_time=baseline_time,
        evaluations=evaluations,
        successful_candidates=successful_count,
        failed_candidates=failed_count,
        timed_out_candidates=timeout_count,
        message=message,
    )
