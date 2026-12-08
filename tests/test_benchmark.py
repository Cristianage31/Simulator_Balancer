import unittest
from unittest.mock import patch

from benchmark.episode import (
    BaselinePolicyConfig,
    BenchmarkEpisode,
    EpisodeStatus,
    run_benchmark,
)
from config.map_layout import SPAWN_POSITION
from config.simulation_config import SimulationConfig
from config.wall_simulation import (
    FIRST_WALL_Z,
    STAGE_COUNT,
    WALLS_PER_STAGE,
    get_wall_position,
)
from engine.simulation import SimulatorEngine
from engine.state import Activity


def fast_course_config():
    return SimulationConfig(
        auto_clicker_enabled=False,
        base_click_power=1.0,
        initial_walkspeed=1440.0,
        first_wall_health=0.01,
        base_wall_health_multiplier=1.0,
        wall_health_multiplier_increase=0.0,
        player_base_level_xp_requirement=1000000.0,
    )


class BenchmarkTests(unittest.TestCase):
    def test_baseline_completes_the_configured_course(self):
        result = run_benchmark(
            simulation_config=fast_course_config(),
            policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
            seed=13,
            max_duration=20.0,
            max_steps=1000,
        )

        self.assertEqual(result.status, EpisodeStatus.COMPLETED)
        self.assertEqual(result.final_stage, STAGE_COUNT)
        self.assertEqual(result.final_wall, WALLS_PER_STAGE)
        self.assertGreater(result.simulated_time, 0)
        self.assertGreater(result.steps, 0)
        self.assertGreater(result.wins_spent, 0)
        self.assertTrue(result.gloves_purchased)
        self.assertGreaterEqual(result.wins_earned, result.wins_spent)

    def test_default_benchmark_outcomes_are_independent_of_dt(self):
        results = [
            run_benchmark(
                simulation_config=SimulationConfig(),
                seed=41,
                dt=dt,
            )
            for dt in (0.025, 0.05, 0.1, 0.2)
        ]
        baseline = results[0]

        for result in results:
            self.assertEqual(result.status, EpisodeStatus.COMPLETED)
            self.assertAlmostEqual(result.simulated_time, baseline.simulated_time)
            self.assertEqual(result.player_level, baseline.player_level)
            self.assertEqual(result.final_punch_power, baseline.final_punch_power)
            self.assertEqual(result.wins_earned, baseline.wins_earned)
            self.assertEqual(result.wins_spent, baseline.wins_spent)
            self.assertEqual(result.gloves_purchased, baseline.gloves_purchased)

        self.assertEqual(len({result.steps for result in results}), len(results))

    def test_added_initial_travel_distance_adds_expected_benchmark_time(self):
        config = SimulationConfig(
            auto_clicker_enabled=False,
            manual_click_cooldown=0.0,
            initial_walkspeed=10.0,
            walk_speed_addition=0.0,
            player_base_level_xp_requirement=1e9,
            first_wall_health=0.01,
            base_wall_health_multiplier=1.0,
            wall_health_multiplier_increase=0.0,
            base_win_reward=0.0,
        )
        policy = BaselinePolicyConfig(initial_training_duration=0.0)

        def run_with_wall_offset(offset):
            with patch(
                "config.wall_simulation.FIRST_WALL_Z",
                FIRST_WALL_Z + offset,
            ):
                return run_benchmark(
                    simulation_config=config,
                    policy_config=policy,
                    seed=5,
                    max_duration=1000.0,
                    dt=0.05,
                )

        added_distance = 10.0
        baseline = run_with_wall_offset(0.0)
        farther_course = run_with_wall_offset(added_distance)

        self.assertEqual(baseline.status, EpisodeStatus.COMPLETED)
        self.assertEqual(farther_course.status, EpisodeStatus.COMPLETED)
        self.assertAlmostEqual(
            farther_course.simulated_time - baseline.simulated_time,
            added_distance / config.initial_walkspeed,
            places=7,
        )

    def test_policy_reacts_to_movement_completion_before_large_dt_ends(self):
        distance = abs(
            get_wall_position(1, 1)["z"] - SPAWN_POSITION["z"]
        )
        expected_travel_time = 0.04
        config = SimulationConfig(
            auto_clicker_enabled=False,
            base_click_power=0.0,
            initial_walkspeed=distance / expected_travel_time,
            walk_speed_addition=0.0,
            player_base_level_xp_requirement=1e9,
            first_wall_health=1e9,
        )
        combat_start_times = []
        original_start_combat = SimulatorEngine.start_combat

        def capture_start_combat(engine):
            combat_start_times.append(engine.elapsed_time)
            return original_start_combat(engine)

        with patch.object(SimulatorEngine, "start_combat", capture_start_combat):
            result = run_benchmark(
                simulation_config=config,
                policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
                seed=19,
                max_duration=0.5,
                max_steps=100,
                dt=1.0,
            )

        self.assertEqual(result.status, EpisodeStatus.TIMEOUT)
        self.assertTrue(combat_start_times)
        self.assertAlmostEqual(combat_start_times[0], expected_travel_time)

    def test_policy_does_not_attempt_clicks_while_shopping(self):
        click_activities = []
        original_click = SimulatorEngine.click

        def record_click_activity(engine):
            click_activities.append(engine.player.activity)
            return original_click(engine)

        with patch.object(SimulatorEngine, "click", record_click_activity):
            result = run_benchmark(
                simulation_config=fast_course_config(),
                policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
                seed=23,
                max_duration=20.0,
                max_steps=10000,
            )

        self.assertEqual(result.status, EpisodeStatus.COMPLETED)
        self.assertTrue(result.gloves_purchased)
        self.assertTrue(click_activities)
        self.assertNotIn(Activity.SHOPPING, click_activities)
        self.assertTrue(
            set(click_activities).issubset({Activity.MOVING, Activity.COMBAT})
        )

    def test_duration_limit_reports_timeout_and_simulated_time(self):
        result = run_benchmark(
            simulation_config=fast_course_config(),
            policy_config=BaselinePolicyConfig(initial_training_duration=5.0),
            max_duration=0.1,
            max_steps=1000,
        )

        self.assertEqual(result.status, EpisodeStatus.TIMEOUT)
        self.assertEqual(result.timeout_reason, "max_duration")
        self.assertAlmostEqual(result.simulated_time, 0.1)

    def test_step_limit_reports_timeout(self):
        result = run_benchmark(
            simulation_config=fast_course_config(),
            policy_config=BaselinePolicyConfig(initial_training_duration=5.0),
            max_duration=None,
            max_steps=2,
        )

        self.assertEqual(result.status, EpisodeStatus.TIMEOUT)
        self.assertEqual(result.timeout_reason, "max_steps")
        self.assertEqual(result.steps, 2)

    def test_invalid_configuration_is_reported_as_failed_episode(self):
        config = SimulationConfig(auto_clicker_interval=0.0)

        result = run_benchmark(simulation_config=config)

        self.assertEqual(result.status, EpisodeStatus.FAILED)
        self.assertIn("invalid episode configuration", result.failure_reason)
        self.assertIsNone(result.final_stage)

    def test_rejected_policy_action_reports_failed_episode(self):
        config = fast_course_config()
        config.training_stations = []

        result = run_benchmark(simulation_config=config)

        self.assertEqual(result.status, EpisodeStatus.FAILED)
        self.assertIn(
            "move_to_training_station rejected: unknown_station",
            result.failure_reason,
        )

    def test_repeated_runs_are_reproducible_and_isolated(self):
        config = fast_course_config()
        episode = BenchmarkEpisode(
            simulation_config=config,
            policy_config=BaselinePolicyConfig(initial_training_duration=0.0),
            seed=91,
            max_duration=20.0,
            max_steps=1000,
        )

        first = episode.run()
        second = episode.run()

        self.assertEqual(first, second)
        self.assertEqual(first.status, EpisodeStatus.COMPLETED)
        self.assertGreater(first.wins_spent, 0.0)
        self.assertTrue(first.gloves_purchased)
        self.assertEqual(first.auras_hatched, [])
        first.gloves_purchased.append("test mutation")
        self.assertEqual(episode.run().gloves_purchased, second.gloves_purchased)
        self.assertEqual(config.first_wall_health, 0.01)


if __name__ == "__main__":
    unittest.main()
