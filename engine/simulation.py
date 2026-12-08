import math
import random
from copy import deepcopy

from config.game_params import get_stage_reward
from config.map_layout import (
    LOBBY_POSITIONS,
    SPAWN_POSITION,
    TRAINING_BAG_POSITIONS,
)
from config.simulation_config import SimulationConfig
from config.wall_simulation import STAGE_COUNT
from engine.formulas import create_cost_formula
from engine.combat import WallCombat
from engine.economy import (
    collect_pending_wins,
    purchase_aura_orb,
    purchase_glove,
)
from engine.movement import advance_position
from engine.progression import add_punch_power, validate_progression_config
from engine.state import Activity, PlayerState
from engine.training import TrainingSystem


def _is_finite_number(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def _validate_simulation_config(config):
    validate_progression_config(config)
    if (
        not _is_finite_number(config.default_punch_power_multiplier)
        or config.default_punch_power_multiplier < 0
    ):
        raise ValueError("default_punch_power_multiplier must be finite and non-negative")
    if (
        not _is_finite_number(config.auto_clicker_interval)
        or config.auto_clicker_interval <= 0
    ):
        raise ValueError("auto_clicker_interval must be finite and positive")
    if (
        not _is_finite_number(config.manual_click_cooldown)
        or config.manual_click_cooldown < 0
    ):
        raise ValueError("manual_click_cooldown must be finite and non-negative")
    if not _is_finite_number(config.base_click_power) or config.base_click_power < 0:
        raise ValueError("base_click_power must be finite and non-negative")
    if (
        not _is_finite_number(config.interaction_distance)
        or config.interaction_distance < 0
    ):
        raise ValueError("interaction_distance must be finite and non-negative")
    if (
        not _is_finite_number(config.training_interaction_distance)
        or config.training_interaction_distance < 0
    ):
        raise ValueError(
            "training_interaction_distance must be finite and non-negative"
        )

    if not _is_finite_number(config.base_win_reward) or config.base_win_reward < 0:
        raise ValueError("base_win_reward must be finite and non-negative")
    if (
        not _is_finite_number(config.win_reward_exponent)
        or config.win_reward_exponent < 0
    ):
        raise ValueError("win_reward_exponent must be finite and non-negative")
    total_rewards = 0.0
    for stage in range(1, STAGE_COUNT + 1):
        try:
            reward = get_stage_reward(stage, config)
        except (ArithmeticError, TypeError) as error:
            raise ValueError("reward configuration must produce finite rewards") from error
        if not _is_finite_number(reward) or reward < 0:
            raise ValueError("reward configuration must produce finite non-negative rewards")
        total_rewards += reward
        if not _is_finite_number(total_rewards):
            raise ValueError("total course rewards must remain finite")

    formula = create_cost_formula(
        config.glove_cost_curve,
        base_cost=config.glove_cost_base_cost,
        increment=config.glove_cost_increment,
        ratio=config.glove_cost_ratio,
        exponent=config.glove_cost_exponent,
    )
    if not isinstance(config.glove_shop_items, (list, tuple)):
        raise ValueError("glove_shop_items must be a list or tuple")
    glove_ids = set()
    for item in config.glove_shop_items:
        if not isinstance(item, dict):
            raise ValueError("each glove shop item must be a mapping")
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id or item_id in glove_ids:
            raise ValueError("glove shop item ids must be unique non-empty strings")
        glove_ids.add(item_id)
        tier = item.get("tier")
        if isinstance(tier, bool) or not isinstance(tier, int) or tier < 1:
            raise ValueError("glove tier must be a positive integer")
        bonus = item.get("power_bonus_base")
        if not _is_finite_number(bonus) or bonus < 0:
            raise ValueError(
                "glove power_bonus_base must be finite and non-negative"
            )
        try:
            cost = formula(tier)
        except (ArithmeticError, TypeError) as error:
            raise ValueError(
                "glove cost configuration must support tier-based purchases"
            ) from error
        if not _is_finite_number(cost) or cost < 0:
            raise ValueError("glove costs must be finite and non-negative")

    if not isinstance(config.aura_orbs, dict):
        raise ValueError("aura_orbs must be a mapping")
    for orb_id, orb in config.aura_orbs.items():
        if not isinstance(orb, dict):
            raise ValueError("{} configuration must be a mapping".format(orb_id))
        cost = orb.get("base_cost")
        if not _is_finite_number(cost) or cost < 0:
            raise ValueError("{} base_cost must be finite and non-negative".format(orb_id))
        drops = orb.get("drops")
        if not isinstance(drops, (list, tuple)) or not drops:
            raise ValueError("{} must define at least one drop".format(orb_id))
        probability_total = 0.0
        for drop in drops:
            if not isinstance(drop, (list, tuple)) or len(drop) < 3:
                raise ValueError("{} drops must contain an id, multiplier, and probability".format(orb_id))
            aura_id, multiplier, probability = drop[:3]
            if not isinstance(aura_id, str) or not aura_id:
                raise ValueError("{} aura ids must be non-empty strings".format(orb_id))
            if not _is_finite_number(multiplier) or multiplier < 0:
                raise ValueError(
                    "{} aura multipliers must be finite and non-negative".format(orb_id)
                )
            if not _is_finite_number(multiplier * 2.0):
                raise ValueError(
                    "{} aura mastery multiplier must remain finite".format(orb_id)
                )
            if (
                not _is_finite_number(probability)
                or probability < 0
                or probability > 1
            ):
                raise ValueError(
                    "{} drop probabilities must be finite and between 0 and 1".format(
                        orb_id
                    )
                )
            probability_total += probability
        if not math.isclose(probability_total, 1.0, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("{} drop probabilities must sum to 1".format(orb_id))


class SimulatorEngine:
    def __init__(
        self,
        dt=0.05,
        default_punch_power_multiplier=None,
        auto_clicker_enabled=None,
        auto_clicker_interval=None,
        manual_click_cooldown=None,
        config=None,
        seed=None,
    ):
        if not math.isfinite(dt) or dt <= 0:
            raise ValueError("dt must be a finite positive number")
        self.config = deepcopy(config) if config is not None else SimulationConfig()
        overrides = {
            "default_punch_power_multiplier": default_punch_power_multiplier,
            "auto_clicker_enabled": auto_clicker_enabled,
            "auto_clicker_interval": auto_clicker_interval,
            "manual_click_cooldown": manual_click_cooldown,
        }
        for name, value in overrides.items():
            if value is not None:
                setattr(self.config, name, value)
        self.dt = dt
        self.seed = seed
        self.reset()

    def reset(self):
        _validate_simulation_config(self.config)
        training = TrainingSystem(config=self.config)
        player = PlayerState(config=self.config)
        combat = WallCombat(config=self.config)
        rng = random.Random(self.seed)
        self.rng = rng
        self.elapsed_time = 0.0
        self.player = player
        self.combat = combat
        self.training = training
        self.last_events = []
        return self.get_observation()

    @property
    def current_stage(self):
        return self.combat.stage

    @property
    def current_wall_index(self):
        return self.combat.first_surviving_wall()

    @property
    def active_wall_hp(self):
        wall = self.current_wall_index
        if wall is None:
            return 0.0
        return self.combat.walls[self.current_stage][wall - 1]

    def _activity_failure(self, allowed):
        if self.player.activity not in allowed:
            return {
                "accepted": False,
                "reason": "activity_busy",
                "activity": self.player.current_activity,
                "events": [],
            }
        return None

    def move_to(self, target_z):
        if not math.isfinite(target_z):
            raise ValueError("target_z must be finite")
        if self.player.activity not in (Activity.IDLE, Activity.TRAINING):
            return self._activity_failure((Activity.IDLE,))

        events = []
        if self.player.activity is Activity.TRAINING:
            stopped = self.training.stop(self.player)
            events.extend(stopped["events"])
        self.player.target_z = float(target_z)
        if self.player.pos_z == self.player.target_z:
            self.player.movement_status = "idle"
            self.player.activity = Activity.IDLE
        else:
            self.player.movement_status = "moving"
            self.player.activity = Activity.MOVING
        self.last_events = events
        return {
            "accepted": True,
            "target_z": self.player.target_z,
            "events": events,
        }

    def move_to_wall(self):
        target_z = self.combat.target_z()
        if target_z is None:
            return {"accepted": False, "reason": "no_reachable_wall", "events": []}
        return self.move_to(target_z)

    def move_to_stage(self, stage_number=None):
        stage_number = self.current_stage if stage_number is None else stage_number
        if stage_number != self.current_stage:
            return {
                "accepted": False,
                "reason": "must_follow_stage_order",
                "events": [],
            }
        return self.move_to_wall()

    def move_to_training_station(self, station_id="station_1"):
        if station_id not in self.training.stations:
            return {"accepted": False, "reason": "unknown_station", "events": []}
        station = self.training.stations[station_id]
        if self.player.completed_stages < station["required_gate"]:
            return {"accepted": False, "reason": "station_locked", "events": []}
        return self.move_to(TRAINING_BAG_POSITIONS[station_id]["z"])

    def start_training(self, station_id="station_1"):
        result = self.training.start(self.player, station_id)
        self.last_events = result["events"]
        return result

    def stop_training(self):
        result = self.training.stop(self.player)
        self.last_events = result["events"]
        return result

    def start_combat(self):
        if self.player.activity is not Activity.IDLE:
            return self._activity_failure((Activity.IDLE,))
        if self.combat.game_complete:
            return {"accepted": False, "reason": "game_complete", "events": []}
        target_z = self.combat.target_z()
        if (
            target_z is None
            or abs(self.player.pos_z - target_z) > self.config.interaction_distance
        ):
            return {"accepted": False, "reason": "out_of_range", "events": []}
        self.player.activity = Activity.COMBAT
        self.last_events = [{"type": "combat_started", "stage": self.current_stage}]
        return {"accepted": True, "events": list(self.last_events)}

    def stop_combat(self):
        if self.player.activity is not Activity.COMBAT:
            return {"accepted": False, "reason": "not_in_combat", "events": []}
        self.player.activity = Activity.IDLE
        self.last_events = [{"type": "combat_stopped"}]
        return {"accepted": True, "events": list(self.last_events)}

    def start_shopping(self, shop_id="glove_shop"):
        if self.player.activity is not Activity.IDLE:
            return self._activity_failure((Activity.IDLE,))
        if shop_id not in ("glove_shop", "aura_shop"):
            return {"accepted": False, "reason": "unknown_shop", "events": []}
        shop_position = LOBBY_POSITIONS[shop_id]
        if abs(self.player.pos_z - shop_position["z"]) > self.config.interaction_distance:
            return {"accepted": False, "reason": "out_of_range", "events": []}
        self.player.activity = Activity.SHOPPING
        self.player.active_shop = shop_id
        self.last_events = [{"type": "shopping_started", "shop_id": shop_id}]
        return {"accepted": True, "events": list(self.last_events)}

    def purchase(self, item_id):
        if self.player.activity is not Activity.SHOPPING:
            return self._activity_failure((Activity.SHOPPING,))
        if self.player.active_shop == "aura_shop":
            result = purchase_aura_orb(
                self.player,
                item_id,
                self.config.aura_orbs,
                self.rng,
            )
            self.last_events = result["events"]
            return result
        if self.player.active_shop != "glove_shop":
            return {
                "accepted": False,
                "reason": "purchase_mechanics_not_implemented",
                "item_id": item_id,
                "events": [],
            }
        result = purchase_glove(
            self.player,
            item_id,
            self.config.glove_shop_items,
            self.config,
        )
        self.last_events = result["events"]
        return result

    def stop_shopping(self):
        if self.player.activity is not Activity.SHOPPING:
            return {"accepted": False, "reason": "not_shopping", "events": []}
        shop_id = self.player.active_shop
        self.player.active_shop = None
        self.player.activity = Activity.IDLE
        self.last_events = [{"type": "shopping_stopped", "shop_id": shop_id}]
        return {"accepted": True, "events": list(self.last_events)}

    def equip_aura(self, aura_id):
        aura = self.player.aura_inventory.get(aura_id)
        if aura is None:
            return {
                "accepted": False,
                "reason": "aura_not_owned",
                "aura_id": aura_id,
                "events": [],
            }

        self.player.equipped_aura_id = aura_id
        self.player.aura_multiplier = aura["stat_multiplier"]
        self.last_events = [{
            "type": "aura_equipped",
            "aura_id": aura_id,
            "aura_multiplier": self.player.aura_multiplier,
        }]
        return {
            "accepted": True,
            "aura_id": aura_id,
            "aura_multiplier": self.player.aura_multiplier,
            "events": list(self.last_events),
        }

    def _finish_stage_if_needed(self, events):
        if not self.combat.stage_complete:
            return
        completed = self.combat.advance_stage(
            lambda stage: get_stage_reward(stage, self.config)
        )
        if completed is None:
            return
        stage, reward = completed
        self.player.completed_stages = stage
        self.player.pending_wins += reward
        self.player.activity = Activity.IDLE
        events.append({"type": "stage_reward_pending", "stage": stage, "amount": reward})
        if self.combat.game_complete:
            events.append({"type": "game_completed"})

    def _apply_combat_damage(self):
        if self.player.activity is not Activity.COMBAT:
            return []
        result = self.combat.apply_damage(
            self.player, self.config.interaction_distance
        )
        events = result["events"]
        if any(event["type"] == "stage_completed" for event in events):
            self._finish_stage_if_needed(events)
        return events

    def _generate_click_power(self, source):
        gain = (
            self.config.base_click_power
            * self.player.default_punch_power_multiplier
            * self.player.glove_multiplier
            * self.player.aura_multiplier
        )
        levels_gained = add_punch_power(self.player, gain, self.config)
        if source == "manual":
            self.player.manual_power_gained += gain
            self.player.manual_click_count += 1
            event_type = "manual_click"
        else:
            self.player.auto_clicker_power_gained += gain
            self.player.auto_clicker_event_count += 1
            event_type = "auto_clicker"
        events = [{
            "type": event_type,
            "power_gain": gain,
            "levels_gained": levels_gained,
        }]
        events.extend(self._apply_combat_damage())
        return events

    def click(self):
        if self.player.manual_click_timer + 1e-12 < self.player.manual_click_cooldown:
            return {
                "accepted": False,
                "reason": "cooldown",
                "events": [],
            }
        self.player.manual_click_timer = 0.0
        events = self._generate_click_power("manual")
        self.last_events = events
        return {"accepted": True, "events": events}

    def punch(self):
        """Compatibility alias for one manual click."""
        return self.click()

    def collect_rewards(self):
        if self.player.activity is not Activity.IDLE:
            return self._activity_failure((Activity.IDLE,))
        self.player.activity = Activity.COLLECTING_REWARD
        result = collect_pending_wins(self.player)
        if result["accepted"]:
            self.player.pos_z = SPAWN_POSITION["z"]
            self.player.target_z = None
            self.player.movement_status = "idle"
            self.player.active_training_station = None
            self.player.training_timer = 0.0
            self.player.active_shop = None
            result["events"].append({"type": "returned_to_lobby"})
        self.player.activity = Activity.IDLE
        self.last_events = result["events"]
        return result

    def _advance_movement(self, duration):
        if self.player.activity is not Activity.MOVING:
            return []
        new_z, _ = advance_position(
            self.player.pos_z,
            self.player.target_z,
            self.player.walkspeed,
            duration,
        )
        self.player.pos_z = new_z
        if new_z == self.player.target_z:
            self.player.target_z = None
            self.player.movement_status = "idle"
            self.player.activity = Activity.IDLE
            return [{"type": "movement_completed", "position_z": new_z}]
        self.player.movement_status = "moving"
        return []

    def step(self, duration=None, stop_at_policy_event=False):
        duration = self.dt if duration is None else duration
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("duration must be a finite positive number")

        events = []
        if self.player.activity is Activity.TRAINING:
            station_z = TRAINING_BAG_POSITIONS[
                self.player.active_training_station
            ]["z"]
            if (
                abs(self.player.pos_z - station_z)
                > self.config.training_interaction_distance
            ):
                stopped = self.training.stop(self.player)
                events.extend(stopped["events"])

        remaining = duration
        while remaining > 0.0:
            next_auto = (
                max(0.0, self.player.auto_clicker_interval - self.player.auto_clicker_timer)
                if self.player.auto_clicker_enabled
                else math.inf
            )
            manual_click_was_ready = (
                self.player.manual_click_timer + 1e-12
                >= self.player.manual_click_cooldown
            )
            next_manual_click = math.inf
            if (
                stop_at_policy_event
                and self.player.manual_click_cooldown > 0
                and not manual_click_was_ready
            ):
                next_manual_click = (
                    self.player.manual_click_cooldown
                    - self.player.manual_click_timer
                )
            next_training = (
                max(
                    0.0,
                    self.training.interval_for(self.player) - self.player.training_timer,
                )
                if self.player.activity is Activity.TRAINING
                else math.inf
            )
            next_movement = math.inf
            if self.player.activity is Activity.MOVING:
                distance = abs(self.player.target_z - self.player.pos_z)
                next_movement = distance / self.player.walkspeed
            interval = min(
                remaining,
                next_auto,
                next_manual_click,
                next_training,
                next_movement,
            )
            interval_events = []
            if interval > 0:
                movement_events = self._advance_movement(interval)
                events.extend(movement_events)
                interval_events.extend(movement_events)
                if self.player.auto_clicker_enabled:
                    self.player.auto_clicker_timer += interval
                if self.player.activity is Activity.TRAINING:
                    self.player.training_timer += interval
                self.player.manual_click_timer = min(
                    self.player.manual_click_cooldown,
                    self.player.manual_click_timer + interval,
                )
                remaining -= interval
                self.elapsed_time += interval

            auto_due = (
                self.player.auto_clicker_enabled
                and self.player.auto_clicker_timer + 1e-12
                >= self.player.auto_clicker_interval
            )
            training_due = (
                self.player.activity is Activity.TRAINING
                and self.player.training_timer + 1e-12
                >= self.training.interval_for(self.player)
            )
            if auto_due:
                self.player.auto_clicker_timer = max(
                    0.0,
                    self.player.auto_clicker_timer - self.player.auto_clicker_interval,
                )
                auto_events = self._generate_click_power("auto")
                events.extend(auto_events)
                interval_events.extend(auto_events)
            if training_due:
                training_events = self.training.advance(self.player, 0.0)
                events.extend(training_events)
                interval_events.extend(training_events)
            manual_click_became_ready = (
                stop_at_policy_event
                and not manual_click_was_ready
                and self.player.manual_click_timer + 1e-12
                >= self.player.manual_click_cooldown
            )
            if manual_click_became_ready:
                ready_event = {"type": "manual_click_ready"}
                events.append(ready_event)
                interval_events.append(ready_event)
            if stop_at_policy_event and any(
                event["type"] in (
                    "movement_completed",
                    "walls_destroyed",
                    "stage_completed",
                    "manual_click_ready",
                )
                for event in interval_events
            ):
                break
            if interval == 0 and not auto_due and not training_due:
                break

        self.last_events = events
        return self.get_observation()

    def run_for(self, duration):
        if not math.isfinite(duration) or duration < 0:
            raise ValueError("duration must be a finite non-negative number")
        end_time = self.elapsed_time + duration
        snapshots = []
        while self.elapsed_time < end_time:
            step_duration = min(self.dt, end_time - self.elapsed_time)
            snapshots.append(self.step(step_duration))
        return snapshots

    def run_steps(self, steps):
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0:
            raise ValueError("steps must be a non-negative integer")
        return [self.step() for _ in range(steps)]

    def run_to_completion(self, max_time=120.0):
        """Compatibility runner; advances time without choosing player actions."""
        if max_time < self.elapsed_time:
            return []
        return self.run_for(max_time - self.elapsed_time)

    def get_observation(self):
        return {
            "elapsed_time": self.elapsed_time,
            "player": {
                "punch_power": self.player.punch_power,
                "total_xp": self.player.total_xp,
                "level": self.player.level,
                "walkspeed": self.player.walkspeed,
                "wins": self.player.wins,
                "pending_wins": self.player.pending_wins,
                "rebirth_count": self.player.rebirth_count,
                "rebirth_multiplier": self.player.rebirth_multiplier,
                "aura_multiplier": self.player.aura_multiplier,
                "aura_inventory": deepcopy(self.player.aura_inventory),
                "equipped_aura_id": self.player.equipped_aura_id,
                "position": {"x": self.player.pos_x, "z": self.player.pos_z},
                "target_z": self.player.target_z,
                "movement_status": self.player.movement_status,
                "active_activity": self.player.current_activity,
                "active_training_station": self.player.active_training_station,
                "default_punch_power_multiplier": self.player.default_punch_power_multiplier,
                "training_multiplier": self.player.training_multiplier,
                "glove_multiplier": self.player.glove_multiplier,
                "equipped_glove_id": self.player.equipped_glove_id,
                "auto_clicker_enabled": self.player.auto_clicker_enabled,
                "auto_clicker_interval": self.player.auto_clicker_interval,
                "manual_click_cooldown": self.player.manual_click_cooldown,
                "manual_power_gained": self.player.manual_power_gained,
                "auto_clicker_power_gained": self.player.auto_clicker_power_gained,
                "training_power_gained": self.player.training_power_gained,
                "manual_click_count": self.player.manual_click_count,
                "auto_clicker_event_count": self.player.auto_clicker_event_count,
                "training_event_count": self.player.training_event_count,
            },
            "stage": self.current_stage,
            "wall": self.current_wall_index,
            "wall_health": self.active_wall_hp,
            "game_complete": self.combat.game_complete,
            "events": list(self.last_events),
        }

    def get_telemetry_snapshot(self):
        observation = self.get_observation()
        player = observation["player"]
        return {
            "elapsed_time": round(self.elapsed_time, 6),
            "level": player["level"],
            "wins": player["wins"],
            "pending_wins": player["pending_wins"],
            "aura_multiplier": player["aura_multiplier"],
            "aura_inventory": deepcopy(player["aura_inventory"]),
            "equipped_aura_id": player["equipped_aura_id"],
            "punch_power": player["punch_power"],
            "total_xp": player["total_xp"],
            "manual_power_gained": player["manual_power_gained"],
            "auto_clicker_power_gained": player["auto_clicker_power_gained"],
            "training_power_gained": player["training_power_gained"],
            "manual_click_count": player["manual_click_count"],
            "auto_clicker_event_count": player["auto_clicker_event_count"],
            "training_event_count": player["training_event_count"],
            "active_activity": player["active_activity"],
            "default_punch_power_multiplier": player["default_punch_power_multiplier"],
            "training_multiplier": player["training_multiplier"],
            "glove_multiplier": player["glove_multiplier"],
            "equipped_glove_id": player["equipped_glove_id"],
            "stage": self.current_stage,
            "wall": self.current_wall_index,
            "wall_hp_left": self.active_wall_hp,
            "walkspeed": player["walkspeed"],
            "position_z": player["position"]["z"],
            "movement_status": player["movement_status"],
            "events": list(self.last_events),
        }


TycoonSimulation = SimulatorEngine
