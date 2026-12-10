import time
import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmark.episode import BenchmarkResult, EpisodeStatus
from config.simulation_config import SimulationConfig
from optimizer.genetic_algorithm import (
    DEFAULT_PARAMETER_BOUNDS,
    GACandidateEvaluation,
    _BenchmarkExecution,
    _crossover,
    _mutate,
    _run_benchmark_with_deadline,
    _tournament_select,
    genetic_algorithm,
)


def benchmark_result(status, simulated_time, failure_reason=None, timeout_reason=None):
    return BenchmarkResult(
        status=status,
        simulated_time=simulated_time,
        steps=10,
        final_stage=30 if status is EpisodeStatus.COMPLETED else 1,
        final_wall=10 if status is EpisodeStatus.COMPLETED else 1,
        final_punch_power=100.0,
        player_level=5,
        failure_reason=failure_reason,
        timeout_reason=timeout_reason,
    )


def execution(status, simulated_time, total_limit=False):
    reason = (
        "benchmark_wall_clock_deadline"
        if status is EpisodeStatus.TIMEOUT
        else None
    )
    result = benchmark_result(
        status,
        simulated_time,
        failure_reason="synthetic failure" if status is EpisodeStatus.FAILED else None,
        timeout_reason=reason,
    )
    return _BenchmarkExecution(result, 0.01, total_limit)


def slow_worker(connection, *_args):
    time.sleep(3.0 if _args else 0.0)
    connection.close()


def fast_course_config():
    return SimulationConfig(
        auto_clicker_enabled=False,
        base_click_power=1.0,
        player_base_level_xp_requirement=1000000.0,
        first_wall_health=0.01,
        base_wall_health_multiplier=1.0,
        wall_health_multiplier_increase=0.0,
    )


class GeneticAlgorithmTests(unittest.TestCase):
    def run_with_fake_benchmark(self, **kwargs):
        options = {
            "target_time": 300.0,
            "seed": 41,
            "population_size": 4,
            "generations": 2,
            "max_evaluations": 8,
            "max_runtime_seconds": 10.0,
            "benchmark_timeout_seconds": 2.0,
        }
        options.update(kwargs)

        def fake_execution(**run_options):
            config = run_options["candidate_config"]
            duration = (
                300.0
                + (config.walk_speed_addition - 1.5) * 20.0
                + (config.initial_walkspeed - 19.0)
                + (config.win_reward_exponent - 2.2) * 10.0
            )
            return execution(EpisodeStatus.COMPLETED, duration)

        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=fake_execution,
        ) as runner:
            result = genetic_algorithm(**options)
        return result, runner

    def test_default_parameter_bounds_match_the_comparison_search(self):
        self.assertEqual(
            DEFAULT_PARAMETER_BOUNDS,
            {
                "walk_speed_addition": (1.0, 2.0),
                "initial_walkspeed": (16.0, 22.0),
                "win_reward_exponent": (2.0, 2.4),
            },
        )

    def test_population_is_bounded_and_fitness_is_absolute_target_error(self):
        result, runner = self.run_with_fake_benchmark()

        self.assertEqual(runner.call_count, 8)
        self.assertEqual(result.candidates_evaluated, 8)
        self.assertEqual(result.completed_generations, 2)
        self.assertTrue(result.completed)
        self.assertEqual(result.termination_reason, "completed_all_generations")
        for item in result.evaluations:
            for name, (lower, upper) in DEFAULT_PARAMETER_BOUNDS.items():
                self.assertGreaterEqual(item.candidate_values[name], lower)
                self.assertLessEqual(item.candidate_values[name], upper)
            self.assertEqual(
                item.fitness,
                abs(item.simulated_time - result.target_time),
            )
        self.assertEqual(
            result.best_absolute_error,
            abs(result.best_completion_time - result.target_time),
        )

    def test_repeated_runs_with_same_seed_are_reproducible(self):
        first, _ = self.run_with_fake_benchmark(seed=1234)
        second, _ = self.run_with_fake_benchmark(seed=1234)

        self.assertEqual(
            [item.candidate_values for item in first.evaluations],
            [item.candidate_values for item in second.evaluations],
        )
        self.assertEqual(first.best_completion_time, second.best_completion_time)
        self.assertEqual(first.best_candidate_values, second.best_candidate_values)

    def test_original_configuration_and_candidate_copies_are_independent(self):
        base_config = SimulationConfig()
        original = deepcopy(base_config)
        configs = []

        def fake_execution(**run_options):
            configs.append(run_options["candidate_config"])
            return execution(EpisodeStatus.COMPLETED, 300.0)

        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=fake_execution,
        ):
            genetic_algorithm(
                target_time=300.0,
                base_config=base_config,
                population_size=3,
                generations=1,
                max_evaluations=3,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertEqual(base_config, original)
        self.assertEqual(len({id(config) for config in configs}), 3)
        configs[0].training_stations[0]["station_multiplier"] = 99.0
        self.assertEqual(configs[1].training_stations[0]["station_multiplier"], 1.0)
        self.assertEqual(base_config.training_stations[0]["station_multiplier"], 1.0)

    def test_elite_from_previous_generation_is_preserved(self):
        result, _ = self.run_with_fake_benchmark(
            target_time=1.5,
            population_size=4,
            generations=2,
            max_evaluations=8,
        )
        first_generation_best = min(
            result.evaluations[:4],
            key=lambda item: item.fitness,
        )
        first_second_generation = result.evaluations[4]

        self.assertEqual(first_second_generation.generation, 2)
        self.assertEqual(
            first_second_generation.candidate_values,
            first_generation_best.candidate_values,
        )

    def test_crossover_and_mutation_keep_genes_inside_bounds(self):
        parent_one = {name: bounds[0] for name, bounds in DEFAULT_PARAMETER_BOUNDS.items()}
        parent_two = {name: bounds[1] for name, bounds in DEFAULT_PARAMETER_BOUNDS.items()}
        import random
        generator = random.Random(12)

        child = _crossover(parent_one, parent_two, DEFAULT_PARAMETER_BOUNDS, generator)
        mutated = _mutate(child, DEFAULT_PARAMETER_BOUNDS, 1.0, generator)

        for name, (lower, upper) in DEFAULT_PARAMETER_BOUNDS.items():
            self.assertGreaterEqual(mutated[name], lower)
            self.assertLessEqual(mutated[name], upper)
        self.assertNotEqual(mutated, child)

    def test_tournament_selection_prefers_lower_error(self):
        candidates = [
            GACandidateEvaluation(
                generation=1,
                candidate_values={"x": value},
                candidate_config=SimulationConfig(),
                status=EpisodeStatus.COMPLETED,
                simulated_time=value,
                fitness=error,
                absolute_error=error,
                wall_clock_seconds=0.0,
                benchmark_result=benchmark_result(
                    EpisodeStatus.COMPLETED,
                    value,
                ),
            )
            for value, error in ((1.0, 5.0), (2.0, 1.0), (3.0, 9.0))
        ]
        import random
        selected = _tournament_select(
            candidates,
            3,
            random.Random(7),
        )

        self.assertIs(selected, candidates[1])

    def test_evaluation_limit_stops_new_work_and_preserves_best(self):
        result, runner = self.run_with_fake_benchmark(
            population_size=4,
            generations=3,
            max_evaluations=5,
        )

        self.assertEqual(runner.call_count, 5)
        self.assertEqual(result.candidates_evaluated, 5)
        self.assertEqual(result.completed_generations, 1)
        self.assertFalse(result.completed)
        self.assertEqual(result.termination_reason, "evaluation_limit_reached")
        self.assertIsNotNone(result.best_candidate_config)
        self.assertIsNotNone(result.best_absolute_error)
        self.assertEqual(result.generation_history[-1].evaluations, 1)
        self.assertFalse(result.generation_history[-1].completed)

    def test_evaluation_limit_can_stop_during_initial_population(self):
        result, runner = self.run_with_fake_benchmark(
            population_size=4,
            generations=2,
            max_evaluations=2,
        )

        self.assertEqual(runner.call_count, 2)
        self.assertEqual(result.candidates_evaluated, 2)
        self.assertEqual(result.completed_generations, 0)
        self.assertFalse(result.completed)
        self.assertEqual(result.termination_reason, "evaluation_limit_reached")
        self.assertIsNotNone(result.best_candidate_config)
        self.assertEqual(result.generation_history[0].evaluations, 2)
        self.assertFalse(result.generation_history[0].completed)

    def test_total_runtime_limit_stops_work_and_preserves_best(self):
        calls = []

        def fake_execution(**kwargs):
            calls.append(kwargs)
            return execution(
                EpisodeStatus.COMPLETED,
                290.0,
                total_limit=True,
            )

        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=fake_execution,
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=4,
                generations=2,
                max_evaluations=8,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertEqual(len(calls), 1)
        self.assertEqual(result.candidates_evaluated, 1)
        self.assertFalse(result.completed)
        self.assertEqual(
            result.termination_reason,
            "total_runtime_limit_reached",
        )
        self.assertEqual(result.best_completion_time, 290.0)
        self.assertEqual(result.best_absolute_error, 10.0)

    def test_worker_supervisor_exception_preserves_previous_best(self):
        responses = [
            execution(EpisodeStatus.COMPLETED, 290.0),
            RuntimeError("pipe poll failed"),
        ]
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=responses,
        ) as runner:
            result = genetic_algorithm(
                target_time=300.0,
                population_size=3,
                generations=2,
                max_evaluations=6,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertEqual(runner.call_count, 2)
        self.assertEqual(result.candidates_evaluated, 2)
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(result.best_completion_time, 290.0)
        self.assertEqual(result.best_absolute_error, 10.0)
        self.assertFalse(result.completed)
        self.assertEqual(result.termination_reason, "benchmark_execution_error")
        self.assertIn("pipe poll failed", result.evaluations[-1].failure_reason)

    def test_failed_and_individually_timed_out_runs_do_not_receive_fitness(self):
        responses = [
            execution(
                EpisodeStatus.TIMEOUT,
                0.0,
            ),
            execution(
                EpisodeStatus.FAILED,
                0.0,
            ),
            execution(EpisodeStatus.COMPLETED, 310.0),
        ]
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            side_effect=responses,
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=3,
                generations=1,
                max_evaluations=3,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertEqual(result.successful_candidates, 1)
        self.assertEqual(result.failed_candidates, 1)
        self.assertEqual(result.timed_out_candidates, 1)
        self.assertIsNone(result.evaluations[0].fitness)
        self.assertIsNone(result.evaluations[1].fitness)
        self.assertEqual(result.best_completion_time, 310.0)

    def test_wall_clock_deadline_terminates_and_joins_worker(self):
        started = time.monotonic()
        result = _run_benchmark_with_deadline(
            candidate_config=SimulationConfig(),
            policy_config=None,
            seed=1,
            dt=0.05,
            max_simulated_duration=3600.0,
            max_steps=100000,
            benchmark_timeout_seconds=0.25,
            experiment_deadline=started + 2.0,
            worker_target=slow_worker,
        )

        self.assertEqual(result.result.status, EpisodeStatus.TIMEOUT)
        self.assertEqual(
            result.result.timeout_reason,
            "benchmark_wall_clock_deadline",
        )
        self.assertLess(result.wall_clock_seconds, 2.0)

    def test_total_deadline_also_terminates_and_joins_worker(self):
        started = time.monotonic()
        result = _run_benchmark_with_deadline(
            candidate_config=SimulationConfig(),
            policy_config=None,
            seed=1,
            dt=0.05,
            max_simulated_duration=3600.0,
            max_steps=100000,
            benchmark_timeout_seconds=2.0,
            experiment_deadline=started + 0.25,
            worker_target=slow_worker,
        )

        self.assertEqual(result.result.status, EpisodeStatus.TIMEOUT)
        self.assertEqual(result.result.timeout_reason, "total_runtime_limit")
        self.assertTrue(result.total_runtime_limit_reached)
        self.assertLess(result.wall_clock_seconds, 2.0)

    def test_deadline_crossed_during_worker_cleanup_marks_run_incomplete(self):
        class FakeConnection:
            def __init__(self, response=None):
                self.response = response
                self.closed = False

            def poll(self, timeout):
                return self.response is not None

            def recv(self):
                response = self.response
                self.response = None
                return response

            def close(self):
                self.closed = True

        class FakeProcess:
            pid = 123

            def __init__(self):
                self.alive = True
                self.closed = False

            def start(self):
                pass

            def is_alive(self):
                return self.alive

            def terminate(self):
                self.alive = False

            def join(self, timeout=None):
                pass

            def kill(self):
                self.alive = False

            def close(self):
                self.closed = True

        class FakeContext:
            def __init__(self):
                self.process = FakeProcess()
                self.receiver = FakeConnection(
                    ("result", benchmark_result(EpisodeStatus.COMPLETED, 300.0))
                )
                self.sender = FakeConnection()

            def Pipe(self, duplex=False):
                return self.receiver, self.sender

            def Process(self, target, args):
                return self.process

        context = FakeContext()
        monotonic_values = iter((0.0, 0.1, 10.1, 10.1))
        with patch(
            "optimizer.genetic_algorithm.multiprocessing.get_context",
            return_value=context,
        ), patch(
            "optimizer.genetic_algorithm.time.monotonic",
            side_effect=lambda: next(monotonic_values),
        ):
            result = _run_benchmark_with_deadline(
                candidate_config=SimulationConfig(),
                policy_config=None,
                seed=1,
                dt=0.05,
                max_simulated_duration=3600.0,
                max_steps=100000,
                benchmark_timeout_seconds=15.0,
                experiment_deadline=10.0,
            )

        self.assertEqual(result.result.status, EpisodeStatus.COMPLETED)
        self.assertTrue(result.total_runtime_limit_reached)
        self.assertTrue(context.process.closed)

    def test_worker_start_exception_is_reported_as_failed_evaluation(self):
        class FakeConnection:
            closed = False

            def close(self):
                self.closed = True

        class FakeProcess:
            pid = None
            closed = False

            def __init__(self):
                self.args = None

            def start(self):
                raise TypeError("candidate config could not be pickled")

            def close(self):
                self.closed = True

        class FakeContext:
            def __init__(self):
                self.process = FakeProcess()
                self.connections = (FakeConnection(), FakeConnection())

            def Pipe(self, duplex=False):
                return self.connections

            def Process(self, target, args):
                self.process.args = args
                return self.process

        started = time.monotonic()
        context = FakeContext()
        with patch(
            "optimizer.genetic_algorithm.multiprocessing.get_context",
            return_value=context,
        ):
            result = _run_benchmark_with_deadline(
                candidate_config=SimulationConfig(),
                policy_config=None,
                seed=1,
                dt=0.05,
                max_simulated_duration=3600.0,
                max_steps=100000,
                benchmark_timeout_seconds=1.0,
                experiment_deadline=started + 5.0,
            )

        self.assertEqual(result.result.status, EpisodeStatus.FAILED)
        self.assertIn("benchmark worker could not start", result.result.failure_reason)
        self.assertFalse(result.total_runtime_limit_reached)
        self.assertTrue(context.process.closed)
        self.assertTrue(all(connection.closed for connection in context.connections))

    def test_no_completed_candidates_returns_no_best(self):
        with patch(
            "optimizer.genetic_algorithm._run_benchmark_with_deadline",
            return_value=execution(EpisodeStatus.FAILED, 0.0),
        ):
            result = genetic_algorithm(
                target_time=300.0,
                population_size=2,
                generations=1,
                max_evaluations=2,
                max_runtime_seconds=5.0,
                benchmark_timeout_seconds=2.0,
            )

        self.assertIsNone(result.best_candidate_config)
        self.assertIsNone(result.best_completion_time)
        self.assertEqual(result.failed_candidates, 2)
        self.assertTrue(result.completed)

    def test_runtime_and_search_limits_cannot_exceed_required_caps(self):
        invalid_options = (
            {"population_size": 11},
            {"generations": 6},
            {"max_evaluations": 51},
            {"max_runtime_seconds": 60.1},
            {"benchmark_timeout_seconds": 15.1},
        )
        for options in invalid_options:
            with self.subTest(options=options):
                with patch(
                    "optimizer.genetic_algorithm._run_benchmark_with_deadline"
                ) as runner:
                    with self.assertRaises(ValueError):
                        genetic_algorithm(target_time=300.0, **options)
                runner.assert_not_called()

    def test_invalid_bounds_and_target_are_rejected(self):
        for target in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    genetic_algorithm(target_time=target)
        for bounds in (
            {"walk_speed_addition": (1.0, 2.0)},
            {
                "walk_speed_addition": (2.0, 1.0),
                "initial_walkspeed": (16.0, 22.0),
                "win_reward_exponent": (2.0, 2.4),
            },
            {
                "walk_speed_addition": (-1.0, 2.0),
                "initial_walkspeed": (16.0, 22.0),
                "win_reward_exponent": (2.0, 2.4),
            },
        ):
            with self.subTest(bounds=bounds):
                with self.assertRaises(ValueError):
                    genetic_algorithm(
                        target_time=300.0,
                        parameter_bounds=bounds,
                    )

    def test_real_benchmark_integration(self):
        result = genetic_algorithm(
            target_time=300.0,
            base_config=fast_course_config(),
            seed=41,
            dt=0.05,
            population_size=2,
            generations=1,
            max_evaluations=2,
            max_runtime_seconds=10.0,
            benchmark_timeout_seconds=5.0,
            max_simulated_duration=3600.0,
            max_steps=100000,
        )

        self.assertEqual(result.candidates_evaluated, 2)
        self.assertTrue(result.completed)
        self.assertTrue(
            all(
                item.status in (
                    EpisodeStatus.COMPLETED,
                    EpisodeStatus.TIMEOUT,
                    EpisodeStatus.FAILED,
                )
                for item in result.evaluations
            )
        )
        self.assertEqual(result.best_benchmark_result.status, EpisodeStatus.COMPLETED)


if __name__ == "__main__":
    unittest.main()
