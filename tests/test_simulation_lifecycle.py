import math
import unittest

from config.simulation_config import SimulationConfig
from engine.progression import add_xp, xp_required_for_level
from engine.simulation import SimulatorEngine
from engine.state import Activity, PlayerState


class SimulationLifecycleTests(unittest.TestCase):
    def test_invalid_initial_walkspeeds_are_rejected(self):
        for walkspeed in (0.0, -1.0, float("nan"), float("inf"), float("-inf")):
            with self.subTest(walkspeed=walkspeed):
                with self.assertRaisesRegex(ValueError, "initial_walkspeed"):
                    SimulatorEngine(
                        config=SimulationConfig(initial_walkspeed=walkspeed)
                    )

    def test_invalid_walkspeed_progression_settings_are_rejected(self):
        for addition in (-1.0, float("nan"), float("inf"), float("-inf")):
            with self.subTest(walk_speed_addition=addition):
                with self.assertRaisesRegex(ValueError, "walk_speed_addition"):
                    SimulatorEngine(
                        config=SimulationConfig(walk_speed_addition=addition)
                    )

        with self.assertRaisesRegex(ValueError, "produce finite walkspeed"):
            SimulatorEngine(
                config=SimulationConfig(
                    initial_walkspeed=1e308,
                    walk_speed_addition=1e308,
                )
            )

    def test_invalid_xp_progression_settings_are_rejected(self):
        for requirement in (
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(player_base_level_xp_requirement=requirement):
                with self.assertRaisesRegex(
                    ValueError,
                    "player_base_level_xp_requirement",
                ):
                    SimulatorEngine(
                        config=SimulationConfig(
                            player_base_level_xp_requirement=requirement
                        )
                    )

        invalid_configs = (
            {"player_level_base_xp_multiplier": 0.0},
            {"player_level_base_xp_multiplier": float("nan")},
            {"player_level_base_xp_multiplier": float("inf")},
            {"player_level_base_xp_multiplier": 1e308},
            {"player_levels_xp_addition": -0.1},
            {"player_levels_xp_addition": float("nan")},
            {"player_levels_xp_addition": float("inf")},
            {"player_levels_threshold": 0},
            {"player_levels_threshold": -1},
            {"player_levels_threshold": 1.5},
            {
                "player_level_base_xp_multiplier": 1.0,
                "player_levels_xp_addition": 0.0,
            },
        )
        for overrides in invalid_configs:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    SimulatorEngine(config=SimulationConfig(**overrides))

    def test_valid_configured_xp_thresholds_and_leveling_are_unchanged(self):
        config = SimulationConfig(
            player_base_level_xp_requirement=1.0,
            player_level_base_xp_multiplier=2.0,
            player_levels_xp_addition=0.1,
        )
        player = PlayerState(config=config)

        self.assertEqual(xp_required_for_level(2, config), 1.0)
        self.assertEqual(xp_required_for_level(3, config), 2.0)
        self.assertEqual(add_xp(player, 1.0, config), 1)
        self.assertEqual(
            (player.total_xp, player.level, player.walkspeed),
            (1.0, 2, 17.0),
        )
        self.assertEqual(add_xp(player, 1.0, config), 1)
        self.assertEqual(
            (player.total_xp, player.level, player.walkspeed),
            (2.0, 3, 18.0),
        )

    def test_decreasing_xp_thresholds_with_later_growth_remain_finite(self):
        config = SimulationConfig(
            player_base_level_xp_requirement=1.0,
            player_level_base_xp_multiplier=0.5,
            player_levels_xp_addition=0.1,
        )
        player = PlayerState(config=config)

        levels_gained = add_xp(player, 1.0, config)

        self.assertGreater(levels_gained, 1)
        self.assertTrue(math.isfinite(xp_required_for_level(player.level + 1, config)))

    def test_non_finite_xp_gain_is_rejected_without_mutating_progression(self):
        engine = SimulatorEngine(auto_clicker_enabled=False)
        before = (
            engine.player.total_xp,
            engine.player.level,
            engine.player.walkspeed,
        )

        for amount in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(amount=amount):
                with self.assertRaisesRegex(ValueError, "XP gain must be finite"):
                    add_xp(engine.player, amount, engine.config)
                self.assertEqual(
                    (
                        engine.player.total_xp,
                        engine.player.level,
                        engine.player.walkspeed,
                    ),
                    before,
                )

    def test_invalid_global_training_intervals_are_rejected(self):
        for interval in (
            0.0,
            -0.1,
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(training_interval=interval):
                with self.assertRaisesRegex(ValueError, "training_interval"):
                    SimulatorEngine(
                        config=SimulationConfig(training_interval=interval)
                    )

    def test_invalid_station_training_intervals_are_rejected(self):
        for interval in (
            0.0,
            -0.1,
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            station = {
                "id": "station_1",
                "station_multiplier": 1.0,
                "required_gate": 0,
                "training_interval": interval,
            }
            with self.subTest(training_interval=interval):
                with self.assertRaisesRegex(ValueError, "training_interval"):
                    SimulatorEngine(
                        config=SimulationConfig(training_stations=[station])
                    )

    def test_invalid_training_station_multipliers_are_rejected(self):
        for multiplier in (-1.0, float("nan"), float("inf"), float("-inf")):
            station = {
                "id": "station_1",
                "station_multiplier": multiplier,
                "required_gate": 0,
            }
            with self.subTest(station_multiplier=multiplier):
                with self.assertRaisesRegex(ValueError, "station_multiplier"):
                    SimulatorEngine(
                        config=SimulationConfig(training_stations=[station])
                    )

    def test_valid_station_interval_override_is_used(self):
        config = SimulationConfig(
            training_stations=[
                {
                    "id": "station_1",
                    "station_multiplier": 1.0,
                    "required_gate": 0,
                    "training_interval": 0.25,
                }
            ],
            auto_clicker_enabled=False,
        )
        engine = SimulatorEngine(config=config)
        engine.player.pos_z = -548.0
        self.assertTrue(engine.start_training("station_1")["accepted"])

        engine.run_for(0.5)

        self.assertEqual(engine.player.training_event_count, 2)
        self.assertEqual(engine.player.training_power_gained, 2.0)

    def test_mutated_training_interval_is_rejected_before_advancing(self):
        engine = SimulatorEngine(auto_clicker_enabled=False)
        engine.player.pos_z = -548.0
        self.assertTrue(engine.start_training("station_1")["accepted"])
        engine.config.training_interval = 0.0

        with self.assertRaisesRegex(ValueError, "training interval"):
            engine.step()

    def test_valid_walkspeed_settings_and_level_up_are_preserved(self):
        config = SimulationConfig(
            initial_walkspeed=10.0,
            walk_speed_addition=2.0,
            player_base_level_xp_requirement=1.0,
            auto_clicker_enabled=False,
        )

        engine = SimulatorEngine(config=config)

        self.assertEqual(engine.player.walkspeed, 10.0)
        self.assertTrue(engine.click()["accepted"])
        self.assertEqual(engine.player.level, 2)
        self.assertEqual(engine.player.walkspeed, 12.0)

    def test_reset_restores_initial_state_and_preserves_configuration(self):
        config = SimulationConfig(
            base_click_power=2.0,
            default_punch_power_multiplier=3.0,
            auto_clicker_enabled=False,
            first_wall_health=200.0,
        )
        engine = SimulatorEngine(dt=0.1, config=config)
        expected = SimulatorEngine(dt=0.1, config=config).get_observation()

        engine.run_for(0.3)
        engine.click()
        engine.player.training_timer = 0.25
        engine.player.auto_clicker_timer = 0.08
        engine.player.activity = Activity.MOVING
        engine.combat.walls[1][0] = 0
        engine.combat.stage = 2
        engine.last_events.append({"type": "stale"})

        reset_observation = engine.reset()

        self.assertEqual(reset_observation, expected)
        self.assertEqual(engine.elapsed_time, 0.0)
        self.assertEqual(engine.config.base_click_power, 2.0)
        self.assertEqual(engine.combat.walls[1][0], 200.0 * (1.41 ** 2) * 0.08)

    def test_instances_isolate_supplied_and_nested_station_configuration(self):
        config = SimulationConfig()
        first = SimulatorEngine(config=config)
        second = SimulatorEngine(config=config)

        first.config.base_click_power = 7.0
        first.training.stations["station_1"]["station_multiplier"] = 9.0

        self.assertEqual(config.base_click_power, 1.0)
        self.assertEqual(config.training_stations[0]["station_multiplier"], 1.0)
        self.assertEqual(second.config.base_click_power, 1.0)
        self.assertEqual(second.training.stations["station_1"]["station_multiplier"], 1.0)

    def test_configuration_controls_active_power_progression_and_training(self):
        config = SimulationConfig(
            base_click_power=2.0,
            default_punch_power_multiplier=3.0,
            auto_clicker_enabled=False,
            player_base_level_xp_requirement=1.0,
            training_interval=0.25,
            training_stations=[
                {
                    "id": "station_1",
                    "station_multiplier": 4.0,
                    "required_gate": 0,
                }
            ],
        )
        engine = SimulatorEngine(config=config)

        engine.click()
        self.assertEqual(engine.player.punch_power, 7.0)
        self.assertGreater(engine.player.level, 1)

        engine.player.pos_z = -548.0
        self.assertTrue(engine.start_training("station_1")["accepted"])
        engine.run_for(0.25)
        self.assertEqual(engine.player.training_power_gained, 4.0)

    def test_same_initial_configuration_and_actions_are_reproducible(self):
        config = SimulationConfig(auto_clicker_enabled=True, auto_clicker_interval=0.1)
        first = SimulatorEngine(dt=0.05, config=config)
        second = SimulatorEngine(dt=0.05, config=config)

        first.run_steps(4)
        second.run_steps(4)
        first.click()
        second.click()

        self.assertEqual(first.get_observation(), second.get_observation())
        self.assertEqual(first.get_telemetry_snapshot(), second.get_telemetry_snapshot())
        self.assertEqual(first.elapsed_time, 0.2)

    def test_run_steps_requires_a_non_negative_integer(self):
        engine = SimulatorEngine()
        self.assertEqual(engine.run_steps(0), [])
        with self.assertRaises(ValueError):
            engine.run_steps(-1)
        with self.assertRaises(ValueError):
            engine.run_steps(1.5)


if __name__ == "__main__":
    unittest.main()
