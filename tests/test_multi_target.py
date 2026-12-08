import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkResult,
    EpisodeStatus,
)
from config.simulation_config import SimulationConfig
from optimizer.grid_search import grid_search
from optimizer.multi_target import multi_target_search
from optimizer.robustness import evaluate_robustness


def benchmark_result(status, simulated_time, failure_reason=None, timeout_reason=None):
    return BenchmarkResult(
        status=status,
        simulated_time=simulated_time,
        steps=10,
        final_stage=30,
        final_wall=10,
        final_punch_power=100.0,
        player_level=5,
        failure_reason=failure_reason,
        timeout_reason=timeout_reason,
    )


def mocked_search_result(
    target,
    simulated_time=None,
    candidate_values=None,
    failed=0,
    timed_out=0,
):
    if simulated_time is None:
        best_result = None
        best_config = None
        ranked = []
        successful = 0
    else:
        best_result = benchmark_result(EpisodeStatus.COMPLETED, simulated_time)
        best_config = SimulationConfig(first_wall_health=0.01)
        ranked = [
            SimpleNamespace(candidate_values=candidate_values or {})
        ]
        successful = 1
    return SimpleNamespace(
        target_time=target,
        candidates_evaluated=3,
        successful_candidates=successful,
        failed_candidates=failed,
        timed_out_candidates=timed_out,
        ranked_successful_candidates=ranked,
        best_benchmark_result=best_result,
        best_candidate_config=best_config,
    )


def fast_course_config():
    return SimulationConfig(
        auto_clicker_enabled=False,
        base_click_power=1.0,
        initial_walkspeed=1440.0,
        walk_speed_addition=0.0,
        player_base_level_xp_requirement=1000000.0,
        first_wall_health=0.01,
        base_wall_health_multiplier=1.0,
        wall_health_multiplier_increase=0.0,
    )


class MultiTargetTests(unittest.TestCase):
    def test_all_requested_targets_invoke_grid_search(self):
        targets = [200.0, 250.0, 300.0]
        with patch(
            "optimizer.multi_target.grid_search",
            side_effect=[
                mocked_search_result(target, target + 2.0)
                for target in targets
            ],
        ) as search_mock:
            result = multi_target_search(
                targets,
                candidate_values={"walk_speed_addition": [1.0]},
            )

        self.assertEqual(result.targets, targets)
        self.assertEqual(search_mock.call_count, len(targets))
        self.assertEqual(
            [call.kwargs["target_time"] for call in search_mock.call_args_list],
            targets,
        )

    def test_results_are_associated_with_the_correct_target(self):
        with patch(
            "optimizer.multi_target.grid_search",
            side_effect=[
                mocked_search_result(200.0, 202.0, {"walk_speed_addition": 1.0}),
                mocked_search_result(300.0, 297.0, {"walk_speed_addition": 1.5}),
            ],
        ):
            result = multi_target_search([200.0, 300.0])

        self.assertEqual(
            [
                (item.target_time, item.achieved_completion_time,
                 item.best_candidate_values)
                for item in result.target_results
            ],
            [
                (200.0, 202.0, {"walk_speed_addition": 1.0}),
                (300.0, 297.0, {"walk_speed_addition": 1.5}),
            ],
        )

    def test_each_target_gets_an_independent_configuration_copy(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)

        def fake_search(**kwargs):
            config = kwargs["base_config"]
            config.training_stations[0]["station_multiplier"] = kwargs["target_time"]
            return mocked_search_result(kwargs["target_time"], 100.0)

        with patch("optimizer.multi_target.grid_search", side_effect=fake_search) as search_mock:
            multi_target_search([200.0, 300.0], base_config=base_config)

        configs = [
            call.kwargs["base_config"] for call in search_mock.call_args_list
        ]
        self.assertEqual(len({id(config) for config in configs}), 2)
        self.assertIsNot(
            configs[0].training_stations,
            configs[1].training_stations,
        )
        self.assertEqual(base_config, original)

    def test_original_configuration_is_unchanged(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)
        with patch(
            "optimizer.multi_target.grid_search",
            side_effect=lambda **kwargs: mocked_search_result(
                kwargs["target_time"], 100.0
            ),
        ):
            multi_target_search([200.0, 300.0], base_config=base_config)

        self.assertEqual(base_config, original)

    def test_target_errors_and_direction_are_calculated(self):
        with patch(
            "optimizer.multi_target.grid_search",
            side_effect=[
                mocked_search_result(200.0, 190.0),
                mocked_search_result(250.0, 250.0),
                mocked_search_result(300.0, 315.0),
            ],
        ):
            result = multi_target_search([200.0, 250.0, 300.0])

        first, exact, last = result.target_results
        self.assertEqual((first.absolute_error, first.percentage_error), (10.0, 5.0))
        self.assertEqual(first.direction, "faster")
        self.assertFalse(first.exact_target_reached)
        self.assertEqual((exact.absolute_error, exact.percentage_error), (0.0, 0.0))
        self.assertEqual(exact.direction, "exact")
        self.assertTrue(exact.exact_target_reached)
        self.assertEqual((last.absolute_error, last.percentage_error), (15.0, 5.0))
        self.assertEqual(last.direction, "slower")

    def test_failed_and_timed_out_candidates_are_reported_without_best(self):
        with patch(
            "optimizer.multi_target.grid_search",
            return_value=mocked_search_result(
                200.0,
                failed=2,
                timed_out=1,
            ),
        ):
            result = multi_target_search([200.0])

        target = result.target_results[0]
        self.assertIsNone(target.achieved_completion_time)
        self.assertIsNone(target.absolute_error)
        self.assertIsNone(target.percentage_error)
        self.assertIsNone(target.best_candidate_values)
        self.assertEqual(target.failed_candidates, 2)
        self.assertEqual(target.timed_out_candidates, 1)
        self.assertFalse(target.exact_target_reached)
        self.assertIsNone(target.direction)

    def test_empty_targets_are_rejected_before_search(self):
        with patch("optimizer.multi_target.grid_search") as search_mock:
            with self.assertRaisesRegex(ValueError, "must not be empty"):
                multi_target_search([])
        search_mock.assert_not_called()

    def test_invalid_targets_are_rejected_before_search(self):
        for targets in ([0], [-1], [float("nan")], [float("inf")], [True], ["300"]):
            with self.subTest(targets=targets):
                with patch("optimizer.multi_target.grid_search") as search_mock:
                    with self.assertRaises(ValueError):
                        multi_target_search(targets)
                search_mock.assert_not_called()

    def test_candidate_limit_is_enforced_before_benchmark_execution(self):
        candidates = {
            "walk_speed_addition": [1.0, 1.25, 1.5],
            "initial_walkspeed": [16.0, 18.0],
        }
        with patch("optimizer.grid_search.run_benchmark") as benchmark_mock:
            with self.assertRaisesRegex(ValueError, "exceeding max_candidates=5"):
                multi_target_search(
                    [200.0, 300.0],
                    candidate_values=candidates,
                    max_candidates=5,
                )

        benchmark_mock.assert_not_called()

    def test_seed_dt_and_candidate_limit_are_forwarded(self):
        with patch(
            "optimizer.multi_target.grid_search",
            side_effect=[
                mocked_search_result(200.0, 200.0),
                mocked_search_result(300.0, 300.0),
            ],
        ) as search_mock:
            multi_target_search(
                [200.0, 300.0],
                candidate_values={"walk_speed_addition": [1.0]},
                seed=23,
                dt=0.1,
                max_candidates=100,
            )

        for call in search_mock.call_args_list:
            self.assertEqual(call.kwargs["seed"], 23)
            self.assertEqual(call.kwargs["dt"], 0.1)
            self.assertEqual(call.kwargs["max_candidates"], 100)

    def test_repeated_real_grid_search_runs_are_reproducible(self):
        base_config = fast_course_config()
        options = {
            "target_times": [3.0, 4.0],
            "candidate_values": {"first_wall_health": [0.01]},
            "base_config": base_config,
            "seed": 13,
            "dt": 0.05,
            "policy_config": BaselinePolicyConfig(initial_training_duration=0.0),
            "max_duration": 20.0,
            "max_steps": 1000,
            "max_candidates": 1,
        }

        first = multi_target_search(**options)
        second = multi_target_search(**options)

        self.assertEqual(first.candidates_evaluated, 2)
        self.assertEqual(
            [item.achieved_completion_time for item in first.target_results],
            [item.achieved_completion_time for item in second.target_results],
        )
        self.assertTrue(
            all(item.successful_candidates == 1 for item in first.target_results)
        )
        self.assertEqual(base_config.first_wall_health, 0.01)

    def test_existing_grid_search_and_robustness_apis_remain_usable(self):
        base_config = fast_course_config()
        search = grid_search(
            target_time=3.0,
            base_config=base_config,
            candidate_values={"first_wall_health": [0.01]},
            seed=13,
            dt=0.05,
            policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
            max_duration=20.0,
            max_steps=1000,
            max_candidates=1,
        )
        robustness = evaluate_robustness(
            base_config=base_config,
            optimized_overrides={
                "initial_walkspeed": 1500.0,
                "walk_speed_addition": 0.1,
                "win_reward_exponent": 2.1,
            },
            target_time=3.0,
            seeds=[13],
            dt=0.05,
            policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
            max_duration=20.0,
            max_steps=1000,
        )

        self.assertEqual(search.candidates_evaluated, 1)
        self.assertEqual(search.successful_candidates, 1)
        self.assertEqual(robustness.benchmark_runs, 2)
        self.assertEqual(robustness.default_statistics.successful_runs, 1)
        self.assertEqual(robustness.optimized_statistics.successful_runs, 1)


if __name__ == "__main__":
    unittest.main()
