import unittest

from config.map_layout import LOBBY_POSITIONS, TRAINING_BAG_POSITIONS
from config.simulation_config import SimulationConfig
from config.wall_simulation import get_wall_position
from engine.simulation import SimulatorEngine


class GloveShopTests(unittest.TestCase):
    def ready_at_glove_shop(self, config=None):
        engine = SimulatorEngine(
            auto_clicker_enabled=False,
            config=config,
        )
        engine.player.pos_z = LOBBY_POSITIONS["glove_shop"]["z"]
        self.assertTrue(engine.start_shopping("glove_shop")["accepted"])
        return engine

    def buy_glove(self, engine, item_id, wins):
        engine.player.wins = wins
        result = engine.purchase(item_id)
        self.assertTrue(result["accepted"], result)
        return result

    def test_purchase_deducts_collected_wins_and_replaces_equipped_glove(self):
        engine = self.ready_at_glove_shop()

        first = self.buy_glove(engine, "tier_1_glove", 5)
        self.assertEqual(first["remaining_wins"], 0)
        self.assertEqual(engine.player.equipped_glove_id, "tier_1_glove")
        self.assertEqual(engine.player.glove_multiplier, 2.0)

        second = self.buy_glove(engine, "tier_2_glove", 25)
        self.assertEqual(second["remaining_wins"], 0)
        self.assertEqual(engine.player.equipped_glove_id, "tier_2_glove")
        self.assertEqual(engine.player.glove_multiplier, 4.0)

    def test_configured_cost_curves_are_used_for_glove_purchases(self):
        config = SimulationConfig(glove_cost_curve="linear", glove_cost_increment=10.0)
        engine = self.ready_at_glove_shop(config)
        engine.player.wins = 14.0
        engine.purchase("tier_1_glove")
        engine.player.wins = 15.0

        result = engine.purchase("tier_2_glove")

        self.assertTrue(result["accepted"])
        self.assertEqual(result["cost"], 15.0)
        self.assertEqual(engine.player.wins, 0.0)

    def test_purchase_cannot_replace_a_glove_with_an_equal_or_lower_tier(self):
        engine = self.ready_at_glove_shop()
        self.buy_glove(engine, "tier_2_glove", 25.0)
        wins_after_purchase = engine.player.wins

        for item_id in ("tier_1_glove", "tier_2_glove"):
            result = engine.purchase(item_id)
            self.assertFalse(result["accepted"])
            self.assertEqual(result["reason"], "not_an_upgrade")
            self.assertEqual(engine.player.wins, wins_after_purchase)

    def test_unknown_glove_does_not_spend_wins(self):
        engine = self.ready_at_glove_shop()
        engine.player.wins = 100

        result = engine.purchase("unknown_glove")

        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "unknown_item")
        self.assertEqual(engine.player.wins, 100)
        self.assertIsNone(engine.player.equipped_glove_id)

    def test_glove_bonus_scales_manual_auto_and_training_generation(self):
        engine = self.ready_at_glove_shop()
        self.buy_glove(engine, "tier_1_glove", 5)
        engine.stop_shopping()

        self.assertTrue(engine.click()["accepted"])
        engine.player.auto_clicker_enabled = True
        engine.player.auto_clicker_interval = 0.1
        engine.run_for(0.1)
        self.assertEqual(engine.player.manual_power_gained, 2.0)
        self.assertEqual(engine.player.auto_clicker_power_gained, 2.0)

        engine.player.auto_clicker_enabled = False
        station_z = TRAINING_BAG_POSITIONS["station_1"]["z"]
        engine.player.pos_z = station_z
        self.assertTrue(engine.start_training("station_1")["accepted"])
        engine.run_for(0.5)
        self.assertEqual(engine.player.training_power_gained, 2.0)

    def test_glove_gain_preserves_updated_total_damage_per_click(self):
        engine = self.ready_at_glove_shop()
        self.buy_glove(engine, "tier_1_glove", 5)
        self.assertEqual(engine.player.glove_multiplier, 2.0)
        self.assertEqual(engine.player.punch_power, 1.0)
        engine.stop_shopping()
        engine.player.pos_z = get_wall_position(1, 1)["z"]
        self.assertTrue(engine.start_combat()["accepted"])
        initial_hp = engine.active_wall_hp

        result = engine.click()

        click_event = next(
            event for event in result["events"]
            if event["type"] == "manual_click"
        )
        damage = next(event["damage"] for event in result["events"] if event["type"] == "wall_damage")
        self.assertEqual(click_event["power_gain"], 2.0)
        self.assertEqual(engine.player.punch_power, 3.0)
        self.assertEqual(damage, 3.0)
        self.assertEqual(initial_hp - engine.active_wall_hp, 3.0)

    def test_reset_clears_glove_and_instances_isolate_glove_configuration(self):
        config = SimulationConfig()
        first = SimulatorEngine(auto_clicker_enabled=False, config=config)
        second = SimulatorEngine(auto_clicker_enabled=False, config=config)
        first.config.glove_shop_items[0]["power_bonus_base"] = 9.0
        first.player.pos_z = LOBBY_POSITIONS["glove_shop"]["z"]
        first.start_shopping("glove_shop")
        self.buy_glove(first, "tier_1_glove", 5)
        self.assertEqual(second.config.glove_shop_items[0]["power_bonus_base"], 2.0)

        first.reset()

        self.assertIsNone(first.player.equipped_glove_id)
        self.assertEqual(first.player.glove_multiplier, 1.0)
        self.assertEqual(first.player.wins, 0)
        self.assertEqual(config.glove_shop_items[0]["power_bonus_base"], 2.0)

    def test_aura_shop_does_not_accept_glove_purchases(self):
        engine = SimulatorEngine(auto_clicker_enabled=False)
        engine.player.pos_z = LOBBY_POSITIONS["aura_shop"]["z"]
        self.assertTrue(engine.start_shopping("aura_shop")["accepted"])
        engine.player.wins = 1000

        result = engine.purchase("tier_1_glove")

        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "unknown_item")
        self.assertEqual(engine.player.wins, 1000)


if __name__ == "__main__":
    unittest.main()
