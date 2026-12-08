import unittest

from config.map_layout import SPAWN_POSITION
from config.game_params import (
    calculate_ind_wall_health,
    get_stage_reward,
    get_wall_health,
)
from config.simulation_config import SimulationConfig
from config.wall_simulation import (
    STAGE_COUNT,
    WALLS_PER_STAGE,
    get_wall_position,
)
from engine.progression import add_xp, xp_required_for_level
from engine.simulation import SimulatorEngine
from engine.state import PlayerState


class SimulationTests(unittest.TestCase):
    def test_wall_coordinates_are_generated_from_lane_formula(self):
        self.assertEqual((SPAWN_POSITION["x"], SPAWN_POSITION["z"]), (-289.0, -566.849))
        self.assertEqual(get_wall_position(1, 1)["z"], -452.8)
        self.assertEqual(get_wall_position(1, 10)["z"], -380.8)
        self.assertEqual(get_wall_position(2, 1)["z"], -308.8)
        self.assertEqual(get_wall_position(2, 10)["z"], -236.8)
        self.assertEqual(get_wall_position(30, 10)["x"], -289.0)
        self.assertEqual(STAGE_COUNT * WALLS_PER_STAGE, 300)

    def test_default_stage_rewards_follow_exponential_curve(self):
        config = SimulationConfig()
        expected_rewards = {
            1: 1.0,
            2: 2.0,
            3: 4.0,
            10: 512.0,
            30: 536870912.0,
        }

        for stage, expected in expected_rewards.items():
            with self.subTest(stage=stage):
                self.assertEqual(get_stage_reward(stage, config), expected)

        total_rewards = sum(
            get_stage_reward(stage, config)
            for stage in range(1, STAGE_COUNT + 1)
        )
        self.assertEqual(total_rewards, 1073741823.0)

    def test_default_wall_health_and_distribution(self):
        config = SimulationConfig()

        self.assertAlmostEqual(get_wall_health(1, config), 198.81)
        self.assertAlmostEqual(get_wall_health(10, config), 533.61)
        self.assertAlmostEqual(
            calculate_ind_wall_health(1, 1, config),
            15.9048,
        )
        self.assertAlmostEqual(
            calculate_ind_wall_health(1, WALLS_PER_STAGE, config),
            23.8572,
        )

        for stage in (1, 10):
            with self.subTest(stage=stage):
                individual_health = sum(
                    calculate_ind_wall_health(stage, wall, config)
                    for wall in range(1, WALLS_PER_STAGE + 1)
                )
                self.assertAlmostEqual(
                    individual_health,
                    get_wall_health(stage, config),
                    places=10,
                )

    def test_xp_can_cross_multiple_levels_and_sets_walkspeed(self):
        player = PlayerState()
        levels_gained = add_xp(player, 100000)
        self.assertGreater(levels_gained, 1)
        self.assertEqual(player.walkspeed, 16 + player.level - 1)

    def test_xp_threshold_multiplier_changes_after_each_ten_levels(self):
        self.assertAlmostEqual(xp_required_for_level(10), 25.0 * (1.18 ** 8))
        self.assertAlmostEqual(xp_required_for_level(11), 25.0 * (1.20 ** 9))

    def test_movement_and_punch_cooldown(self):
        sim = SimulatorEngine(dt=0.05, auto_clicker_enabled=False)
        self.assertTrue(sim.punch()["accepted"])
        sim.move_to_wall()
        travel_time = abs(get_wall_position(1, 1)["z"] - SPAWN_POSITION["z"]) / 16
        sim.run_for(travel_time)
        self.assertAlmostEqual(sim.player.pos_z, get_wall_position(1, 1)["z"])

        first = sim.punch()
        self.assertTrue(first["accepted"])
        self.assertEqual(sim.player.total_xp, 2.0)
        self.assertEqual(sim.player.punch_power, 3.0)
        sim.run_for(0.119)
        self.assertEqual(sim.punch()["reason"], "cooldown")
        sim.run_for(0.001)
        self.assertTrue(sim.punch()["accepted"])

    def test_short_movement_arrives_at_expected_time_without_overshooting(self):
        config = SimulationConfig(
            initial_walkspeed=10.0,
            walk_speed_addition=0.0,
            auto_clicker_enabled=False,
            player_base_level_xp_requirement=1e9,
        )
        sim = SimulatorEngine(dt=0.05, config=config)
        sim.player.pos_z = 0.0
        destination = 0.2
        distance = destination - sim.player.pos_z
        expected_travel_time = distance / sim.player.walkspeed

        self.assertLess(distance, sim.player.walkspeed * sim.dt)
        self.assertTrue(sim.move_to(destination)["accepted"])
        sim.run_for(expected_travel_time)

        self.assertEqual(sim.player.pos_z, destination)
        self.assertAlmostEqual(sim.elapsed_time, expected_travel_time)

        full_step_sim = SimulatorEngine(dt=0.05, config=config)
        full_step_sim.player.pos_z = 0.0
        self.assertTrue(full_step_sim.move_to(destination)["accepted"])
        full_step_sim.step()
        self.assertEqual(full_step_sim.player.pos_z, destination)

    def test_damage_overflows_within_stage_only(self):
        sim = SimulatorEngine(auto_clicker_enabled=False)
        sim.move_to_wall()
        sim.run_for(abs(get_wall_position(1, 1)["z"] - SPAWN_POSITION["z"]) / 16)
        sim.start_combat()
        sim.combat.walls[1] = [100, 200, 300, 400, 1000, 1000, 1000, 1000, 1000, 1000]
        sim.player.punch_power = 999
        result = sim.punch()
        self.assertTrue(result["accepted"])
        self.assertEqual(sim.combat.walls[1][:4], [0, 0, 0, 0])
        self.assertEqual(sim.combat.walls[1][4], 1000)
        self.assertEqual(sim.combat.stage, 1)
        self.assertGreater(sim.combat.walls[2][0], 0)

    def test_whole_stage_damage_does_not_overflow_into_next_stage(self):
        sim = SimulatorEngine(auto_clicker_enabled=False)
        sim.player.pos_z = get_wall_position(1, 1)["z"]
        sim.start_combat()
        sim.combat.walls[1] = [1] * 10
        sim.player.punch_power = 100
        next_stage = list(sim.combat.walls[2])
        result = sim.punch()
        self.assertTrue(any(event["type"] == "stage_completed" for event in result["events"]))
        self.assertTrue(any(event["type"] == "stage_reward_pending" for event in result["events"]))
        self.assertEqual(sim.combat.stage, 2)
        self.assertEqual(sim.combat.walls[2], next_stage)
        self.assertEqual(sim.player.pending_wins, 1)
        self.assertEqual(sim.player.wins, 0)

    def test_collecting_rewards_is_explicit_and_not_repeatable(self):
        sim = SimulatorEngine()
        sim.player.pending_wins = 3
        collected = sim.collect_rewards()
        self.assertTrue(collected["accepted"])
        self.assertEqual(sim.player.wins, 3)
        self.assertEqual(sim.player.pending_wins, 0)
        self.assertEqual(sim.player.pos_z, SPAWN_POSITION["z"])
        self.assertFalse(sim.collect_rewards()["accepted"])
        self.assertEqual(sim.player.wins, 3)

    def test_training_requires_travel_and_uses_half_second_interval(self):
        sim = SimulatorEngine(dt=0.1, auto_clicker_enabled=False)
        sim.move_to_training_station("station_1")
        sim.run_for(abs(-548.0 - SPAWN_POSITION["z"]) / 16)
        self.assertTrue(sim.start_training("station_1")["accepted"])
        sim.run_for(1.0)
        self.assertEqual(sim.player.punch_power, 3.0)
        self.assertEqual(sim.player.total_xp, 2.0)
        sim.stop_training()
        sim.run_for(1.0)
        self.assertEqual(sim.player.punch_power, 3.0)

    def test_run_respects_exact_max_time(self):
        sim = SimulatorEngine(dt=0.05)
        snapshots = sim.run_to_completion(max_time=0.13)
        self.assertAlmostEqual(sim.elapsed_time, 0.13)
        self.assertEqual(len(snapshots), 3)


if __name__ == "__main__":
    unittest.main()
