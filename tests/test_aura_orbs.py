import unittest

from config.aura_orbs import ORB_SHOP
from config.map_layout import LOBBY_POSITIONS
from config.shop_items import AURA_SHOP
from config.simulation_config import SimulationConfig
from engine.rng.aura_system import AuraOrbSystem
from engine.simulation import SimulatorEngine


class SequenceRng:
    def __init__(self, values):
        self.values = iter(values)

    def random(self):
        return next(self.values)


class AuraOrbTests(unittest.TestCase):
    def custom_config(self):
        config = SimulationConfig()
        config.aura_orbs = {
            "aura_orb_1": {
                "base_cost": 5.0,
                "drops": [("TestAura", 8.0, 1.0)],
                "position": (0, 0),
            }
        }
        return config

    def ready_at_orb_shop(self, config=None, seed=11):
        engine = SimulatorEngine(
            auto_clicker_enabled=False,
            config=config,
            seed=seed,
        )
        engine.player.pos_z = LOBBY_POSITIONS["aura_shop"]["z"]
        self.assertTrue(engine.start_shopping("aura_shop")["accepted"])
        return engine

    def test_selected_orb_prices_are_shared_by_shop_and_roll_config(self):
        self.assertEqual(
            [item["base_cost"] for item in AURA_SHOP],
            [ORB_SHOP[f"aura_orb_{number}"]["base_cost"] for number in range(1, 4)],
        )
        for orb_id, orb in ORB_SHOP.items():
            self.assertEqual(AuraOrbSystem(orb_id).cost, orb["base_cost"])

    def test_hatching_spends_collected_wins_and_adds_inventory_without_equipping(self):
        engine = self.ready_at_orb_shop(self.custom_config())
        engine.player.wins = 5
        engine.player.pending_wins = 3

        result = engine.purchase("aura_orb_1")

        self.assertTrue(result["accepted"])
        self.assertEqual(result["aura_id"], "TestAura")
        self.assertEqual(engine.player.wins, 0)
        self.assertEqual(engine.player.pending_wins, 3)
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_level"], 1)
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_xp"], 0)
        self.assertIsNone(engine.player.equipped_aura_id)
        self.assertEqual(engine.player.aura_multiplier, 1.0)

    def test_insufficient_collected_wins_does_not_hatch_or_consume_randomness(self):
        config = self.custom_config()
        engine = self.ready_at_orb_shop(config, seed=29)
        engine.player.pending_wins = 5
        rng_state = engine.rng.getstate()

        result = engine.purchase("aura_orb_1")

        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "insufficient_wins")
        self.assertEqual(engine.player.wins, 0)
        self.assertEqual(engine.player.aura_inventory, {})
        self.assertEqual(engine.rng.getstate(), rng_state)

        sufficient = self.ready_at_orb_shop(config, seed=29)
        sufficient.player.wins = 5
        self.assertEqual(
            sufficient.purchase("aura_orb_1")["aura_id"],
            "TestAura",
        )

    def test_duplicates_add_xp_and_level_multiplier_caps_at_two(self):
        engine = self.ready_at_orb_shop(self.custom_config())
        engine.player.wins = 250
        engine.purchase("aura_orb_1")

        for _ in range(45):
            engine.purchase("aura_orb_1")

        aura = engine.player.aura_inventory["TestAura"]
        self.assertEqual(aura["mastery_xp"], 45)
        self.assertEqual(aura["mastery_level"], 10)
        self.assertEqual(aura["mastery_multiplier"], 2.0)
        self.assertEqual(aura["stat_multiplier"], 16.0)

        engine.purchase("aura_orb_1")
        self.assertEqual(aura["mastery_xp"], 46)
        self.assertEqual(aura["mastery_level"], 10)
        self.assertEqual(aura["stat_multiplier"], 16.0)

    def test_seeded_hatches_repeat_after_reset_and_instances_are_independent(self):
        first = self.ready_at_orb_shop(seed=137)
        second = self.ready_at_orb_shop(seed=137)
        first.player.wins = second.player.wins = ORB_SHOP["aura_orb_1"]["base_cost"]

        first_result = first.purchase("aura_orb_1")
        second_result = second.purchase("aura_orb_1")
        self.assertEqual(first_result["aura_id"], second_result["aura_id"])

        first.reset()
        first.player.pos_z = LOBBY_POSITIONS["aura_shop"]["z"]
        self.assertTrue(first.start_shopping("aura_shop")["accepted"])
        first.player.wins = ORB_SHOP["aura_orb_1"]["base_cost"]
        reset_result = first.purchase("aura_orb_1")
        self.assertEqual(first_result["aura_id"], reset_result["aura_id"])
        aura = first.player.aura_inventory[reset_result["aura_id"]]
        self.assertEqual(aura["mastery_level"], 1)

    def test_existing_mastery_does_not_change_the_hatch_result(self):
        first = self.ready_at_orb_shop(seed=53)
        second = self.ready_at_orb_shop(seed=53)
        first.player.wins = second.player.wins = ORB_SHOP["aura_orb_1"]["base_cost"]
        second.player.aura_inventory["ExistingAura"] = {
            "base_multiplier": 2.0,
            "mastery_xp": 45,
            "mastery_level": 10,
            "mastery_multiplier": 2.0,
            "stat_multiplier": 4.0,
        }

        self.assertEqual(
            first.purchase("aura_orb_1")["aura_id"],
            second.purchase("aura_orb_1")["aura_id"],
        )

    def test_aura_orb_configuration_isolated_between_simulations(self):
        config = self.custom_config()
        first = self.ready_at_orb_shop(config)
        second = self.ready_at_orb_shop(config)
        first.config.aura_orbs["aura_orb_1"]["drops"][0] = ("ChangedAura", 12.0, 1.0)
        first.player.wins = 5
        second.player.wins = 5

        self.assertEqual(first.purchase("aura_orb_1")["aura_id"], "ChangedAura")
        self.assertEqual(second.purchase("aura_orb_1")["aura_id"], "TestAura")
        self.assertEqual(config.aura_orbs["aura_orb_1"]["drops"][0][0], "TestAura")

    def test_hatched_auras_can_be_equipped_and_replaced(self):
        config = self.custom_config()
        config.aura_orbs["aura_orb_1"]["drops"] = [
            ("TestAura", 2.0, 0.5),
            ("SecondAura", 4.0, 0.5),
        ]
        engine = self.ready_at_orb_shop(config)
        engine.rng = SequenceRng([0.1, 0.8])
        engine.player.wins = 10
        first = engine.purchase("aura_orb_1")
        second = engine.purchase("aura_orb_1")

        self.assertEqual(first["aura_id"], "TestAura")
        self.assertEqual(second["aura_id"], "SecondAura")
        self.assertIsNone(engine.player.equipped_aura_id)
        self.assertEqual(engine.player.aura_multiplier, 1.0)
        self.assertTrue(engine.equip_aura("TestAura")["accepted"])
        self.assertEqual(engine.player.aura_multiplier, 2.0)

        replacement = engine.equip_aura("SecondAura")

        self.assertTrue(replacement["accepted"])
        self.assertEqual(engine.player.equipped_aura_id, "SecondAura")
        self.assertEqual(engine.player.aura_multiplier, 4.0)
        self.assertEqual(
            engine.get_observation()["player"]["aura_inventory"]["SecondAura"]["stat_multiplier"],
            4.0,
        )

    def test_equipped_aura_mastery_updates_without_compounding(self):
        engine = self.ready_at_orb_shop(self.custom_config())
        engine.player.wins = 10
        engine.purchase("aura_orb_1")
        engine.equip_aura("TestAura")

        duplicate = engine.purchase("aura_orb_1")
        expected_multiplier = 8.0 * (1.0 + 1.0 / 9.0)

        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_level"], 2)
        self.assertAlmostEqual(engine.player.aura_multiplier, expected_multiplier)
        self.assertAlmostEqual(
            engine.equip_aura("TestAura")["aura_multiplier"],
            expected_multiplier,
        )
        self.assertFalse(engine.equip_aura("UnknownAura")["accepted"])

        engine.reset()
        self.assertIsNone(engine.player.equipped_aura_id)
        self.assertEqual(engine.player.aura_multiplier, 1.0)
        self.assertEqual(engine.player.aura_inventory, {})


if __name__ == "__main__":
    unittest.main()
