"""Run the existing grid search independently for multiple target times."""

import math
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from numbers import Real
from typing import Dict, List, Optional

from benchmark.episode import BenchmarkResult
from config.simulation_config import SimulationConfig
from optimizer.grid_search import GridSearchResult, grid_search


@dataclass
class TargetSearchResult:
    target_time: float
    achieved_completion_time: Optional[float]
    absolute_error: Optional[float]
    percentage_error: Optional[float]
    best_candidate_values: Optional[Dict[str, Real]]
    best_candidate_config: Optional[SimulationConfig]
    candidates_evaluated: int
    successful_candidates: int
    failed_candidates: int
    timed_out_candidates: int
    exact_target_reached: bool
    direction: Optional[str]
    grid_search_result: GridSearchResult


@dataclass
class MultiTargetSearchResult:
    target_results: List[TargetSearchResult]

    @property
    def targets(self):
        return [result.target_time for result in self.target_results]

    @property
    def candidates_evaluated(self):
        return sum(
            result.candidates_evaluated for result in self.target_results
        )


def _validate_target_times(target_times):
    if not isinstance(target_times, (list, tuple)):
        raise TypeError("target_times must be a list or tuple")
    if not target_times:
        raise ValueError("target_times must not be empty")

    validated = []
    for target in target_times:
        if isinstance(target, bool) or not isinstance(target, Real):
            raise ValueError("each target time must be a finite positive number")
        try:
            is_finite = math.isfinite(target)
        except (OverflowError, TypeError):
            is_finite = False
        if not is_finite or target <= 0:
            raise ValueError("each target time must be a finite positive number")
        validated.append(float(target))
    return validated


def multi_target_search(
    target_times,
    candidate_values=None,
    base_config=None,
    seed=41,
    dt=0.05,
    max_candidates=1000,
    policy_config=None,
    max_duration=3600.0,
    max_steps=1000000,
):
    """Find the best supplied-grid candidate independently for each target."""
    targets = _validate_target_times(target_times)
    if base_config is None:
        base_config = SimulationConfig()
    elif not isinstance(base_config, SimulationConfig):
        raise TypeError("base_config must be a SimulationConfig")
    if candidate_values is not None and not isinstance(candidate_values, Mapping):
        raise TypeError("candidate_values must be a mapping")

    target_results = []
    for target in targets:
        target_config = deepcopy(base_config)
        search_result = grid_search(
            target_time=target,
            base_config=target_config,
            candidate_values=deepcopy(candidate_values),
            seed=seed,
            dt=dt,
            policy_config=policy_config,
            max_duration=max_duration,
            max_steps=max_steps,
            max_candidates=max_candidates,
        )

        best_evaluation = (
            search_result.ranked_successful_candidates[0]
            if search_result.ranked_successful_candidates
            else None
        )
        benchmark_result = search_result.best_benchmark_result
        achieved_time = (
            benchmark_result.simulated_time
            if best_evaluation is not None and benchmark_result is not None
            else None
        )
        absolute_error = (
            abs(achieved_time - target) if achieved_time is not None else None
        )
        percentage_error = (
            absolute_error / target * 100.0
            if absolute_error is not None
            else None
        )

        target_results.append(
            TargetSearchResult(
                target_time=target,
                achieved_completion_time=achieved_time,
                absolute_error=absolute_error,
                percentage_error=percentage_error,
                best_candidate_values=(
                    dict(best_evaluation.candidate_values)
                    if best_evaluation is not None
                    else None
                ),
                best_candidate_config=(
                    deepcopy(search_result.best_candidate_config)
                    if best_evaluation is not None
                    else None
                ),
                candidates_evaluated=search_result.candidates_evaluated,
                successful_candidates=search_result.successful_candidates,
                failed_candidates=search_result.failed_candidates,
                timed_out_candidates=search_result.timed_out_candidates,
                exact_target_reached=(
                    achieved_time == target if achieved_time is not None else False
                ),
                direction=(
                    "exact"
                    if achieved_time == target
                    else "faster"
                    if achieved_time is not None and achieved_time < target
                    else "slower"
                    if achieved_time is not None
                    else None
                ),
                grid_search_result=search_result,
            )
        )

    return MultiTargetSearchResult(target_results=target_results)
