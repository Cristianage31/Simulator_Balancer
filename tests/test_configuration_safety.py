import unittest

from config.simulation_config import SimulationConfig
from engine.simulation import SimulatorEngine


class ConfigurationSafetyTests(unittest.TestCase):
    def test_zero_generation_and_rewards_remain_valid(self):
        config = SimulationConfig(
            base_click_power=0.0,
            base_win_reward=0.0,
            win_reward_exponent=0.0,
        )

        engine = SimulatorEngine(config=config)

        self.assertEqual(engine.player.punch_power, 1.0)
        self.assertEqual(engine.config.base_click_power, 0.0)

    def test_invalid_click_power_and_reward_values_are_rejected(self):
        for value in (-1.0, float("nan"), float("inf"), float("-inf")):
            with self.subTest(base_click_power=value):
                with self.assertRaisesRegex(ValueError, "base_click_power"):
                    SimulatorEngine(config=SimulationConfig(base_click_power=value))

        invalid_reward_configs = (
            {"base_win_reward": -1.0},
            {"base_win_reward": float("nan")},
            {"win_reward_exponent": -1.0},
            {"win_reward_exponent": float("inf")},
            {"base_win_reward": 1.0, "win_reward_exponent": 1e308},
            {"base_win_reward": 1e308, "win_reward_exponent": 1.0},
        )
        for overrides in invalid_reward_configs:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    SimulatorEngine(config=SimulationConfig(**overrides))

    def test_invalid_wall_health_configurations_are_rejected(self):
        for health in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(first_wall_health=health):
                with self.assertRaisesRegex(ValueError, "first_wall_health"):
                    SimulatorEngine(
                        config=SimulationConfig(first_wall_health=health)
                    )

        for distribution in (
            {},
            {1: 0.0},
            {1: -0.1},
            {1: float("nan")},
        ):
            with self.subTest(wall_health_distribution=distribution):
                with self.assertRaises(ValueError):
                    SimulatorEngine(
                        config=SimulationConfig(
                            wall_health_distribution=distribution
                        )
                    )

    def test_invalid_glove_and_aura_shop_settings_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "glove power_bonus_base"):
            SimulatorEngine(
                config=SimulationConfig(
                    glove_shop_items=[
                        {
                            "id": "test_glove",
                            "tier": 1,
                            "power_bonus_base": float("nan"),
                        }
                    ]
                )
            )
        with self.assertRaisesRegex(ValueError, "glove costs"):
            SimulatorEngine(
                config=SimulationConfig(glove_cost_ratio=1e308)
            )
        with self.assertRaisesRegex(ValueError, "tier-based purchases"):
            SimulatorEngine(config=SimulationConfig(glove_cost_curve="multivariable"))

        invalid_orb = {
            "aura_orb_1": {
                "base_cost": 0.0,
                "drops": [("TestAura", 1.0, 0.5)],
                "position": (0, 0),
            }
        }
        with self.assertRaisesRegex(ValueError, "sum to 1"):
            SimulatorEngine(config=SimulationConfig(aura_orbs=invalid_orb))

        invalid_orb["aura_orb_1"]["drops"] = [
            ("TestAura", float("inf"), 1.0)
        ]
        with self.assertRaisesRegex(ValueError, "aura multipliers"):
            SimulatorEngine(config=SimulationConfig(aura_orbs=invalid_orb))
        invalid_orb["aura_orb_1"]["drops"] = [
            ("TestAura", 1e308, 1.0)
        ]
        with self.assertRaisesRegex(ValueError, "mastery multiplier"):
            SimulatorEngine(config=SimulationConfig(aura_orbs=invalid_orb))

    def test_zero_optional_multipliers_and_prices_are_allowed(self):
        config = SimulationConfig(
            glove_shop_items=[
                {
                    "id": "zero_glove",
                    "tier": 1,
                    "power_bonus_base": 0.0,
                }
            ],
            glove_cost_base_cost=0.0,
            aura_orbs={
                "zero_orb": {
                    "base_cost": 0.0,
                    "drops": [("ZeroAura", 0.0, 1.0)],
                    "position": (0, 0),
                }
            },
        )

        engine = SimulatorEngine(config=config)

        self.assertEqual(engine.config.glove_cost_base_cost, 0.0)
        self.assertEqual(engine.config.aura_orbs["zero_orb"]["base_cost"], 0.0)


if __name__ == "__main__":
    unittest.main()
