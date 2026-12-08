import unittest

from config.map_layout import LOBBY_POSITIONS
from config.simulation_config import SimulationConfig
from config.wall_simulation import get_wall_position, WALLS_PER_STAGE
from engine.simulation import SimulatorEngine


class ProgressionEconomyTests(unittest.TestCase):
    def test_stage_reward_can_be_collected_and_spent_once_on_a_glove(self):
        config = SimulationConfig(base_win_reward=5.0, auto_clicker_enabled=False)
        engine = SimulatorEngine(config=config)
        engine.player.pos_z = get_wall_position(1, 1)["z"]
        engine.combat.walls[1] = [1.0] * WALLS_PER_STAGE
        engine.player.punch_power = 100.0
        self.assertTrue(engine.start_combat()["accepted"])

        result = engine.click()

        self.assertTrue(any(event["type"] == "stage_completed" for event in result["events"]))
        self.assertEqual(engine.player.pending_wins, 5.0)
        self.assertEqual(engine.player.wins, 0.0)
        collected = engine.collect_rewards()
        self.assertTrue(collected["accepted"])
        self.assertEqual(engine.player.wins, 5.0)
        self.assertEqual(engine.player.pending_wins, 0.0)
        self.assertFalse(engine.collect_rewards()["accepted"])
        self.assertEqual(engine.player.wins, 5.0)

        engine.player.pos_z = LOBBY_POSITIONS["glove_shop"]["z"]
        self.assertTrue(engine.start_shopping("glove_shop")["accepted"])
        purchase = engine.purchase("tier_1_glove")

        self.assertTrue(purchase["accepted"])
        self.assertEqual(engine.player.wins, 0.0)
        self.assertEqual(engine.player.equipped_glove_id, "tier_1_glove")
        self.assertEqual(engine.player.glove_multiplier, 2.0)

    def test_punch_power_gain_grants_xp_and_levels_player(self):
        config = SimulationConfig(
            base_click_power=1.0,
            player_base_level_xp_requirement=1.0,
            auto_clicker_enabled=False,
        )
        engine = SimulatorEngine(config=config)

        engine.click()

        self.assertEqual(engine.player.punch_power, 2.0)
        self.assertEqual(engine.player.total_xp, 1.0)
        self.assertEqual(engine.player.level, 2)
        self.assertEqual(engine.player.walkspeed, config.initial_walkspeed + 1.0)

    def test_collecting_rewards_preserves_current_course_progress(self):
        engine = SimulatorEngine(auto_clicker_enabled=False)
        engine.run_for(0.37)
        engine.combat.stage = 2
        initial_wall_health = engine.combat.walls[2][0]
        engine.combat.walls[2][0] -= 7.0
        engine.player.completed_stages = 1
        engine.player.pending_wins = 3.0
        elapsed_before_collection = engine.elapsed_time

        result = engine.collect_rewards()

        self.assertTrue(result["accepted"])
        self.assertEqual(engine.combat.stage, 2)
        self.assertEqual(engine.combat.walls[2][0], initial_wall_health - 7.0)
        self.assertEqual(engine.player.completed_stages, 1)
        self.assertEqual(engine.player.wins, 3.0)
        self.assertEqual(engine.player.pending_wins, 0.0)
        self.assertEqual(engine.player.pos_z, -566.849)
        self.assertEqual(engine.elapsed_time, elapsed_before_collection)

        repeated = engine.collect_rewards()

        self.assertFalse(repeated["accepted"])
        self.assertEqual(engine.player.wins, 3.0)
        self.assertEqual(engine.player.pending_wins, 0.0)
        self.assertEqual(engine.elapsed_time, elapsed_before_collection)


if __name__ == "__main__":
    unittest.main()
