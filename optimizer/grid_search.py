"""Grid search over a small, explicit set of simulation parameters."""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
import itertools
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


_DEFAULT_CANDIDATE_VALUES = {
    "first_wall_health": [80, 100, 120],
    "base_wall_health_multiplier": [1.31, 1.41, 1.51],
}
_SUPPORTED_PARAMETERS = frozenset({
    "first_wall_health",
    "base_wall_health_multiplier",
    "initial_walkspeed",
    "walk_speed_addition",
    "base_win_reward",
    "win_reward_exponent",
    "glove_cost_base_cost",
    "glove_cost_ratio",
})
DEFAULT_MAX_CANDIDATES = 1000


@dataclass
class CandidateEvaluation:
    candidate_values: Dict[str, Real]
    candidate_config: SimulationConfig
    status: EpisodeStatus
    simulated_time: float
    absolute_error: Optional[float]
    percentage_error: Optional[float]
    seed: object
    dt: float
    benchmark_result: BenchmarkResult
    failure_reason: Optional[str] = None
    timeout_reason: Optional[str] = None


@dataclass
class GridSearchResult:
    target_time: float
    candidates_evaluated: int
    successful_candidates: int
    failed_candidates: int
    timed_out_candidates: int
    evaluations: List[CandidateEvaluation]
    ranked_successful_candidates: List[CandidateEvaluation] = field(
        default_factory=list
    )
    best_candidate_config: Optional[SimulationConfig] = None
    best_benchmark_result: Optional[BenchmarkResult] = None
    best_absolute_error: Optional[float] = None
    message: str = ""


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


def _normalise_candidate_values(candidate_values):
    if candidate_values is None:
        source = _DEFAULT_CANDIDATE_VALUES
    elif not isinstance(candidate_values, Mapping):
        raise TypeError("candidate_values must be a mapping")
    elif not candidate_values:
        source = _DEFAULT_CANDIDATE_VALUES
    else:
        source = candidate_values

    normalized = {}
    for parameter, values in source.items():
        if parameter not in _SUPPORTED_PARAMETERS:
            raise ValueError(
                "unsupported optimization parameter: {}".format(parameter)
            )
        if parameter in normalized:
            raise ValueError(
                "duplicate optimization parameter: {}".format(parameter)
            )
        if not isinstance(values, (list, tuple)):
            raise TypeError(
                "candidate values for {} must be a list or tuple".format(parameter)
            )
        if not values:
            raise ValueError(
                "candidate values for {} must not be empty".format(parameter)
            )
        normalized[parameter] = tuple(
            _finite_real(value, "candidate value for {}".format(parameter))
            for value in values
        )
    return normalized


def grid_search(
    target_time,
    base_config=None,
    candidate_values=None,
    seed=41,
    dt=0.05,
    policy_config=None,
    max_duration=3600.0,
    max_steps=1000000,
    max_candidates=DEFAULT_MAX_CANDIDATES,
):
    """Evaluate every candidate combination and rank completed benchmark runs."""
    target_time = _finite_real(target_time, "target_time")
    if target_time <= 0:
        raise ValueError("target_time must be positive")
    dt = _finite_real(dt, "dt")
    if dt <= 0:
        raise ValueError("dt must be positive")
    if (
        isinstance(max_candidates, bool)
        or not isinstance(max_candidates, int)
        or max_candidates <= 0
    ):
        raise ValueError("max_candidates must be a positive integer")

    if base_config is None:
        base_config = SimulationConfig()
    elif not isinstance(base_config, SimulationConfig):
        raise TypeError("base_config must be a SimulationConfig")

    values_by_parameter = _normalise_candidate_values(candidate_values)
    parameter_names = list(values_by_parameter)
    candidate_count = 1
    for parameter in parameter_names:
        candidate_count *= len(values_by_parameter[parameter])
    if candidate_count > max_candidates:
        raise ValueError(
            "candidate product contains {} combinations, exceeding "
            "max_candidates={}".format(candidate_count, max_candidates)
        )

    evaluations = []

    for combination in itertools.product(
        *(values_by_parameter[name] for name in parameter_names)
    ):
        parameters = dict(zip(parameter_names, combination))
        candidate_config = deepcopy(base_config)
        for name, value in parameters.items():
            setattr(candidate_config, name, value)

        benchmark_result = run_benchmark(
            simulation_config=candidate_config,
            policy_config=policy_config,
            seed=seed,
            dt=dt,
            max_duration=max_duration,
            max_steps=max_steps,
        )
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
        evaluations.append(
            CandidateEvaluation(
                candidate_values=parameters,
                candidate_config=candidate_config,
                status=benchmark_result.status,
                simulated_time=benchmark_result.simulated_time,
                absolute_error=absolute_error,
                percentage_error=percentage_error,
                seed=seed,
                dt=dt,
                benchmark_result=benchmark_result,
                failure_reason=benchmark_result.failure_reason,
                timeout_reason=benchmark_result.timeout_reason,
            )
        )

    ranked = sorted(
        (
            evaluation
            for evaluation in evaluations
            if evaluation.status is EpisodeStatus.COMPLETED
        ),
        key=lambda evaluation: evaluation.absolute_error,
    )
    best = ranked[0] if ranked else None
    failed_count = sum(
        evaluation.status is EpisodeStatus.FAILED for evaluation in evaluations
    )
    timeout_count = sum(
        evaluation.status is EpisodeStatus.TIMEOUT for evaluation in evaluations
    )

    if best is None:
        message = "No successful configuration was found."
    else:
        message = "Best completed candidate has absolute error {:.6g} seconds.".format(
            best.absolute_error
        )

    return GridSearchResult(
        target_time=target_time,
        candidates_evaluated=len(evaluations),
        successful_candidates=len(ranked),
        failed_candidates=failed_count,
        timed_out_candidates=timeout_count,
        evaluations=evaluations,
        ranked_successful_candidates=ranked,
        best_candidate_config=(
            deepcopy(best.candidate_config) if best is not None else None
        ),
        best_benchmark_result=(
            best.benchmark_result if best is not None else None
        ),
        best_absolute_error=(
            best.absolute_error if best is not None else None
        ),
        message=message,
    )
