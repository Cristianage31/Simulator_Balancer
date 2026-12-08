import unittest

from config.map_layout import (
    LOBBY_POSITIONS,
    SPAWN_POSITION,
    TRAINING_BAG_POSITIONS,
)
from config.wall_simulation import get_wall_position
from engine.rng.aura_system import record_aura_hatch
from engine.simulation import SimulatorEngine
from engine.state import Activity


class GenerationAndActivityTests(unittest.TestCase):
    def make_engine(self, **kwargs):
        kwargs.setdefault("auto_clicker_enabled", False)
        return SimulatorEngine(
            dt=0.05,
            **kwargs,
        )

    @staticmethod
    def travel_to(engine, z):
        engine.move_to(z)
        distance = abs(z - engine.player.pos_z)
        engine.run_for(distance / engine.player.walkspeed)

    def ready_at_wall(self, **kwargs):
        engine = self.make_engine(**kwargs)
        self.travel_to(engine, get_wall_position(1, 1)["z"])
        self.assertTrue(engine.start_combat()["accepted"])
        return engine

    def ready_at_training_bag(self, **kwargs):
        engine = self.make_engine(**kwargs)
        self.travel_to(engine, TRAINING_BAG_POSITIONS["station_1"]["z"])
        self.assertTrue(engine.start_training("station_1")["accepted"])
        return engine

    def ready_at_shop(self, **kwargs):
        engine = self.make_engine(**kwargs)
        self.travel_to(engine, LOBBY_POSITIONS["glove_shop"]["z"])
        self.assertTrue(engine.start_shopping("glove_shop")["accepted"])
        return engine

    def equip_test_aura(self, engine, multiplier):
        record_aura_hatch(engine.player, "TestAura", multiplier)
        self.assertTrue(engine.equip_aura("TestAura")["accepted"])

    def test_manual_click_uses_default_multiplier(self):
        engine = self.make_engine(default_punch_power_multiplier=2.5)
        result = engine.click()
        self.assertTrue(result["accepted"])
        self.assertEqual(engine.player.punch_power, 3.5)
        self.assertEqual(engine.player.manual_power_gained, 2.5)
        self.assertEqual(engine.player.manual_click_count, 1)

    def test_equipped_aura_scales_manual_gain_and_matching_player_xp_once(self):
        engine = self.make_engine()
        engine.config.player_base_level_xp_requirement = 100
        self.equip_test_aura(engine, 3.0)

        result = engine.click()

        self.assertEqual(result["events"][0]["power_gain"], 3.0)
        self.assertEqual(engine.player.punch_power, 4.0)
        self.assertEqual(engine.player.total_xp, 3.0)
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_xp"], 0)
        self.assertEqual(engine.player.level, 1)
        self.assertEqual(engine.player.walkspeed, engine.config.initial_walkspeed)

    def test_equipped_aura_scales_auto_click_gain_and_player_xp_once(self):
        engine = self.make_engine(auto_clicker_enabled=True, auto_clicker_interval=0.1)
        engine.config.player_base_level_xp_requirement = 100
        self.equip_test_aura(engine, 2.0)

        engine.run_for(0.1)

        self.assertEqual(engine.player.auto_clicker_power_gained, 2.0)
        self.assertEqual(engine.player.punch_power, 3.0)
        self.assertEqual(engine.player.total_xp, 2.0)
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_xp"], 0)

    def test_equipped_aura_scales_training_gain_and_player_xp_once(self):
        engine = self.ready_at_training_bag()
        engine.config.player_base_level_xp_requirement = 100
        self.equip_test_aura(engine, 3.0)

        engine.run_for(0.5)

        self.assertEqual(engine.player.training_power_gained, 3.0)
        self.assertEqual(engine.player.punch_power, 4.0)
        self.assertEqual(engine.player.total_xp, 3.0)
        self.assertEqual(engine.player.aura_inventory["TestAura"]["mastery_xp"], 0)

    def test_manual_click_works_while_moving(self):
        engine = self.make_engine(default_punch_power_multiplier=2)
        engine.move_to(-500)
        result = engine.click()
        self.assertTrue(result["accepted"])
        self.assertEqual(engine.player.current_activity, Activity.MOVING.value)
        self.assertEqual(engine.player.manual_power_gained, 2)

    def test_manual_click_works_during_combat_and_applies_updated_power(self):
        engine = self.ready_at_wall(default_punch_power_multiplier=2)
        initial_health = engine.active_wall_hp
        result = engine.click()
        self.assertTrue(result["accepted"])
        self.assertEqual(engine.player.punch_power, 3)
        self.assertEqual(initial_health - engine.active_wall_hp, 3)
        self.assertEqual(engine.player.current_activity, Activity.COMBAT.value)

    def test_auto_click_combat_uses_updated_accumulated_punch_power(self):
        auto_engine = self.ready_at_wall(default_punch_power_multiplier=2)
        auto_engine.combat.walls[1][0] = 100.0
        initial_auto_health = auto_engine.active_wall_hp
        auto_engine.player.auto_clicker_enabled = True
        auto_engine.player.auto_clicker_interval = 0.1

        auto_engine.run_for(0.1)

        auto_click_event = next(
            event for event in auto_engine.last_events
            if event["type"] == "auto_clicker"
        )
        wall_damage_event = next(
            event
            for event in auto_engine.last_events
            if event["type"] == "wall_damage"
        )
        auto_damage = wall_damage_event["damage"]
        self.assertEqual(auto_engine.player.auto_clicker_event_count, 1)
        self.assertEqual(auto_engine.player.auto_clicker_power_gained, 2.0)
        self.assertEqual(auto_engine.player.punch_power, 3.0)
        self.assertEqual(auto_click_event["power_gain"], 2.0)
        self.assertLess(
            auto_engine.last_events.index(auto_click_event),
            auto_engine.last_events.index(wall_damage_event),
        )
        self.assertEqual(wall_damage_event["punch_power"], 3.0)
        self.assertEqual(auto_damage, 3.0)
        self.assertEqual(initial_auto_health - auto_engine.active_wall_hp, 3.0)

        manual_engine = self.ready_at_wall(default_punch_power_multiplier=2)
        manual_engine.combat.walls[1][0] = 100.0
        manual_result = manual_engine.click()
        manual_damage = next(
            event["damage"]
            for event in manual_result["events"]
            if event["type"] == "wall_damage"
        )
        self.assertEqual(auto_damage, manual_damage)

    def test_repeated_combat_clicks_use_updated_accumulated_punch_power(self):
        engine = self.ready_at_wall()
        engine.combat.walls[1][0] = 100

        first = engine.click()
        engine.run_for(engine.player.manual_click_cooldown)
        second = engine.click()

        first_damage = next(
            event["damage"] for event in first["events"]
            if event["type"] == "wall_damage"
        )
        second_damage = next(
            event["damage"] for event in second["events"]
            if event["type"] == "wall_damage"
        )
        self.assertEqual((first_damage, second_damage), (2, 3))
        self.assertEqual(engine.combat.walls[1][0], 95)

    def test_manual_click_works_during_training(self):
        engine = self.ready_at_training_bag(default_punch_power_multiplier=2)
        self.assertTrue(engine.click()["accepted"])
        self.assertEqual(engine.player.manual_power_gained, 2)
        self.assertEqual(engine.player.current_activity, Activity.TRAINING.value)

    def test_manual_click_works_during_shopping(self):
        engine = self.ready_at_shop(default_punch_power_multiplier=2)
        self.assertTrue(engine.click()["accepted"])
        self.assertEqual(engine.player.manual_power_gained, 2)
        self.assertEqual(engine.player.current_activity, Activity.SHOPPING.value)

    def test_auto_clicker_generates_during_supported_activities(self):
        cases = [
            lambda: self.make_engine(),
            lambda: self._moving_engine(),
            lambda: self.ready_at_wall(),
            lambda: self.ready_at_training_bag(),
            lambda: self.ready_at_shop(),
        ]
        for create_engine in cases:
            with self.subTest(activity=create_engine):
                engine = create_engine()
                engine.player.auto_clicker_enabled = True
                engine.player.auto_clicker_interval = 0.1
                before = engine.player.auto_clicker_event_count
                engine.run_for(0.2)
                self.assertEqual(engine.player.auto_clicker_event_count - before, 2)

    def _moving_engine(self):
        engine = self.make_engine()
        engine.move_to(-500)
        return engine

    def test_auto_clicker_uses_default_multiplier_not_training_multiplier(self):
        engine = self.make_engine(
            default_punch_power_multiplier=3,
            auto_clicker_enabled=True,
            auto_clicker_interval=0.1,
        )
        engine.player.training_multiplier = 9
        engine.run_for(0.1)
        self.assertEqual(engine.player.auto_clicker_power_gained, 3)
        self.assertEqual(engine.player.punch_power, 4)

    def test_training_uses_station_multiplier_and_not_default_multiplier(self):
        engine = self.ready_at_training_bag(
            default_punch_power_multiplier=4,
        )
        engine.player.training_multiplier = 2
        default_multiplier = engine.player.default_punch_power_multiplier
        engine.run_for(0.5)
        self.assertEqual(engine.player.training_power_gained, 2)
        self.assertEqual(engine.player.default_punch_power_multiplier, default_multiplier)
        self.assertEqual(engine.player.punch_power, 3)

    def test_training_does_not_overlap_combat_or_shopping(self):
        training_engine = self.ready_at_training_bag()
        self.assertEqual(
            training_engine.start_combat()["reason"],
            "activity_busy",
        )
        self.assertEqual(
            training_engine.start_shopping()["reason"],
            "activity_busy",
        )

        combat_engine = self.ready_at_wall()
        self.assertEqual(
            combat_engine.start_training()["reason"],
            "activity_busy",
        )

        shopping_engine = self.ready_at_shop()
        self.assertEqual(
            shopping_engine.start_training()["reason"],
            "activity_busy",
        )

    def test_purchases_are_rejected_during_combat_and_training(self):
        combat_engine = self.ready_at_wall()
        self.assertEqual(combat_engine.purchase("tier_1_glove")["reason"], "activity_busy")
        training_engine = self.ready_at_training_bag()
        self.assertEqual(training_engine.purchase("tier_1_glove")["reason"], "activity_busy")

    def test_training_stops_when_player_leaves_station(self):
        engine = self.ready_at_training_bag()
        engine.run_for(0.5)
        self.assertEqual(engine.player.training_event_count, 1)
        engine.move_to(SPAWN_POSITION["z"])
        self.assertEqual(engine.player.current_activity, Activity.MOVING.value)
        self.assertIsNone(engine.player.active_training_station)
        engine.run_for(1)
        self.assertEqual(engine.player.training_event_count, 1)

    def test_auto_and_manual_click_events_are_distinct(self):
        engine = self.make_engine(
            auto_clicker_enabled=True,
            auto_clicker_interval=0.1,
            manual_click_cooldown=0.12,
        )
        self.assertTrue(engine.click()["accepted"])
        engine.run_for(0.2)
        self.assertEqual(engine.player.manual_click_count, 1)
        self.assertEqual(engine.player.auto_clicker_event_count, 2)
        self.assertEqual(engine.player.manual_power_gained, 1)
        self.assertEqual(engine.player.auto_clicker_power_gained, 2)

    def test_larger_steps_process_every_auto_and_training_event(self):
        engine = self.ready_at_training_bag()
        engine.player.auto_clicker_enabled = True
        engine.player.auto_clicker_interval = 0.1
        engine.run_for(1.05)
        self.assertEqual(engine.player.auto_clicker_event_count, 10)
        self.assertEqual(engine.player.training_event_count, 2)
        self.assertEqual(engine.player.auto_clicker_power_gained, 10)
        self.assertEqual(engine.player.training_power_gained, 2)

    def test_policy_event_steps_keep_manual_clicks_on_cooldown_across_dt(self):
        cooldown = 0.12
        for dt in (0.025, 0.05, 0.1, 0.2):
            with self.subTest(dt=dt):
                engine = self.make_engine(
                    auto_clicker_enabled=False,
                    manual_click_cooldown=cooldown,
                )
                self.assertTrue(engine.click()["accepted"])
                click_times = [engine.elapsed_time]

                while engine.elapsed_time < 0.6 - 1e-12:
                    duration = min(dt, 0.6 - engine.elapsed_time)
                    engine.step(duration, stop_at_policy_event=True)
                    result = engine.click()
                    if result["accepted"]:
                        click_times.append(engine.elapsed_time)
                    else:
                        self.assertEqual(result["reason"], "cooldown")

                self.assertEqual(len(click_times), 6)
                for start, end in zip(click_times, click_times[1:]):
                    self.assertGreaterEqual(end - start, cooldown - 1e-12)
                    self.assertAlmostEqual(end - start, cooldown, places=10)

    def test_simultaneous_events_are_processed_before_manual_click_readiness(self):
        engine = self.ready_at_training_bag(
            auto_clicker_enabled=True,
            auto_clicker_interval=0.5,
            manual_click_cooldown=0.5,
        )
        engine.player.auto_clicker_timer = 0.0
        engine.player.training_timer = 0.0
        engine.player.manual_click_timer = 0.5
        self.assertTrue(engine.click()["accepted"])
        auto_events_before = engine.player.auto_clicker_event_count
        training_events_before = engine.player.training_event_count

        engine.step(0.5, stop_at_policy_event=True)

        event_types = [event["type"] for event in engine.last_events]
        self.assertEqual(
            event_types,
            ["auto_clicker", "training_gain", "manual_click_ready"],
        )
        self.assertEqual(
            engine.player.auto_clicker_event_count - auto_events_before,
            1,
        )
        self.assertEqual(
            engine.player.training_event_count - training_events_before,
            1,
        )
        self.assertTrue(engine.click()["accepted"])

    def test_policy_event_steps_preserve_auto_and_training_event_counts(self):
        for dt in (0.025, 0.1, 0.2):
            with self.subTest(dt=dt):
                engine = self.ready_at_training_bag(
                    auto_clicker_enabled=True,
                    auto_clicker_interval=0.1,
                )
                engine.player.auto_clicker_timer = 0.0
                auto_events_before = engine.player.auto_clicker_event_count
                training_events_before = engine.player.training_event_count
                end_time = engine.elapsed_time + 1.05

                while engine.elapsed_time < end_time:
                    duration = min(dt, end_time - engine.elapsed_time)
                    engine.step(duration, stop_at_policy_event=True)

                self.assertEqual(
                    engine.player.auto_clicker_event_count - auto_events_before,
                    10,
                )
                self.assertEqual(
                    engine.player.training_event_count - training_events_before,
                    2,
                )

    def test_movement_integrates_walkspeed_changes_at_event_times(self):
        parameters = {
            "default_punch_power_multiplier": 25,
            "auto_clicker_enabled": True,
            "auto_clicker_interval": 0.1,
        }
        large_step = SimulatorEngine(dt=0.5, **parameters)
        small_steps = SimulatorEngine(dt=0.1, **parameters)
        large_step.move_to(-350)
        small_steps.move_to(-350)

        large_step.run_for(0.5)
        small_steps.run_for(0.5)

        self.assertEqual(large_step.player.level, small_steps.player.level)
        self.assertEqual(large_step.player.walkspeed, small_steps.player.walkspeed)
        self.assertEqual(
            large_step.player.auto_clicker_event_count,
            small_steps.player.auto_clicker_event_count,
        )
        self.assertAlmostEqual(large_step.player.pos_z, small_steps.player.pos_z)

    def test_telemetry_reports_generation_sources_activity_and_multipliers(self):
        engine = self.ready_at_training_bag(
            default_punch_power_multiplier=2,
        )
        engine.player.auto_clicker_enabled = True
        engine.player.auto_clicker_interval = 0.1
        engine.click()
        engine.run_for(0.5)
        telemetry = engine.get_telemetry_snapshot()
        self.assertEqual(telemetry["manual_click_count"], 1)
        self.assertEqual(telemetry["auto_clicker_event_count"], 5)
        self.assertEqual(telemetry["training_event_count"], 1)
        self.assertEqual(telemetry["manual_power_gained"], 2)
        self.assertEqual(telemetry["auto_clicker_power_gained"], 10)
        self.assertEqual(telemetry["training_power_gained"], 1)
        self.assertEqual(telemetry["active_activity"], Activity.TRAINING.value)
        self.assertEqual(telemetry["default_punch_power_multiplier"], 2)
        self.assertEqual(telemetry["training_multiplier"], 1)
        self.assertEqual(
            telemetry["punch_power"],
            1 + telemetry["manual_power_gained"]
            + telemetry["auto_clicker_power_gained"]
            + telemetry["training_power_gained"],
        )

    def test_combat_damage_never_overflows_into_next_stage(self):
        engine = self.ready_at_wall()
        engine.combat.walls[1] = [1] * 10
        engine.player.punch_power = 100
        next_stage = list(engine.combat.walls[2])
        engine.click()
        self.assertEqual(engine.current_stage, 2)
        self.assertEqual(engine.combat.walls[2], next_stage)
        self.assertEqual(engine.player.pending_wins, 1)

    def test_glove_purchase_requires_sufficient_collected_wins(self):
        engine = self.ready_at_shop()
        engine.player.pending_wins = 5
        result = engine.purchase("tier_1_glove")
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "insufficient_wins")
        self.assertEqual(engine.player.pending_wins, 5)
        self.assertEqual(engine.player.wins, 0)
        self.assertEqual(engine.player.current_activity, Activity.SHOPPING.value)


if __name__ == "__main__":
    unittest.main()
