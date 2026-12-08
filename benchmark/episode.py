"""Repeatable benchmark episode for the implemented 30-stage wall course."""

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import List, Optional

from config.simulation_config import SimulationConfig
from config.map_layout import LOBBY_POSITIONS
from config.wall_simulation import STAGE_COUNT, WALLS_PER_STAGE, get_wall_position
from engine.economy import calculate_glove_cost
from engine.simulation import SimulatorEngine


class EpisodeStatus(str, Enum):
    COMPLETED = "completed"
    TIMEOUT = "timeout"
    FAILED = "failed"


@dataclass(frozen=True)
class BaselinePolicyConfig:
    initial_training_duration: float = 5.0
    training_station_id: str = "station_1"


@dataclass
class BenchmarkResult:
    status: EpisodeStatus
    simulated_time: float
    steps: int
    final_stage: Optional[int]
    final_wall: Optional[int]
    final_punch_power: Optional[float]
    player_level: Optional[int]
    wins_earned: float = 0.0
    wins_spent: float = 0.0
    gloves_purchased: List[str] = field(default_factory=list)
    auras_hatched: List[str] = field(default_factory=list)
    equipped_aura_id: Optional[str] = None
    timeout_reason: Optional[str] = None
    failure_reason: Optional[str] = None


class _EpisodeFailure(Exception):
    pass


class _BaselinePlayerPolicy:
    def __init__(self, config):
        self.config = config
        self.phase = (
            "training"
            if config.initial_training_duration > 0
            else "combat"
        )
        self.training_travel_started = False
        self.training_started = False
        self.training_deadline = None
        self.pending_glove_purchase_id = None
        self.wins_spent = 0.0
        self.gloves_purchased = []

    def _best_affordable_glove(self, engine):
        items = engine.config.glove_shop_items
        equipped_item = next(
            (
                item
                for item in items
                if item["id"] == engine.player.equipped_glove_id
            ),
            None,
        )
        current_tier = 0 if equipped_item is None else equipped_item["tier"]
        available_wins = engine.player.wins + engine.player.pending_wins
        affordable = [
            item
            for item in items
            if item["tier"] > current_tier
            and calculate_glove_cost(item, engine.config) <= available_wins
        ]
        return max(affordable, key=lambda item: item["tier"]) if affordable else None

    @staticmethod
    def _require_accepted(result, action):
        if not result["accepted"]:
            raise _EpisodeFailure(
                "{} rejected: {}".format(action, result.get("reason", "unknown"))
            )

    @staticmethod
    def _click_if_ready(engine):
        click = engine.click()
        if not click["accepted"] and click.get("reason") != "cooldown":
            raise _EpisodeFailure(
                "click rejected: {}".format(click.get("reason", "unknown"))
            )
        return any(
            event["type"] == "walls_destroyed"
            for event in click.get("events", [])
        )

    def advance_one_step(self, engine, maximum_duration):
        while True:
            observation = engine.get_observation()
            if observation["game_complete"]:
                return

            if self.phase == "training":
                activity = observation["player"]["active_activity"]
                if not self.training_travel_started:
                    result = engine.move_to_training_station(
                        self.config.training_station_id
                    )
                    self._require_accepted(result, "move_to_training_station")
                    self.training_travel_started = True
                    continue
                if activity == "MOVING":
                    self._click_if_ready(engine)
                    break
                if not self.training_started:
                    result = engine.start_training(
                        self.config.training_station_id
                    )
                    self._require_accepted(result, "start_training")
                    self.training_started = True
                    self.training_deadline = (
                        engine.elapsed_time + self.config.initial_training_duration
                    )
                    continue
                if activity == "TRAINING":
                    remaining_training = self.training_deadline - engine.elapsed_time
                    if remaining_training <= 1e-12:
                        self._require_accepted(
                            engine.stop_training(),
                            "stop_training",
                        )
                        self.phase = "combat"
                        continue
                    maximum_duration = min(maximum_duration, remaining_training)
                    self._click_if_ready(engine)
                    break
                raise _EpisodeFailure(
                    "unexpected activity during training: {}".format(activity)
                )

            if self.phase != "combat":
                raise _EpisodeFailure("unknown policy phase: {}".format(self.phase))

            if self.pending_glove_purchase_id is None:
                affordable_glove = self._best_affordable_glove(engine)
                if affordable_glove is not None:
                    self.pending_glove_purchase_id = affordable_glove["id"]

            if self.pending_glove_purchase_id is not None:
                activity = observation["player"]["active_activity"]
                if engine.player.pending_wins > 0:
                    self._require_accepted(
                        engine.collect_rewards(),
                        "collect_rewards",
                    )
                    continue
                if activity == "MOVING":
                    self._click_if_ready(engine)
                    break
                if activity == "IDLE":
                    shop_z = LOBBY_POSITIONS["glove_shop"]["z"]
                    if (
                        abs(observation["player"]["position"]["z"] - shop_z)
                        > engine.config.interaction_distance
                    ):
                        self._require_accepted(
                            engine.move_to(shop_z),
                            "move_to_glove_shop",
                        )
                        continue
                    self._require_accepted(
                        engine.start_shopping("glove_shop"),
                        "start_shopping",
                    )
                    continue
                if activity == "SHOPPING":
                    result = engine.purchase(self.pending_glove_purchase_id)
                    self._require_accepted(
                        result,
                        "purchase_glove",
                    )
                    self.wins_spent += result["cost"]
                    self.gloves_purchased.append(self.pending_glove_purchase_id)
                    self._require_accepted(
                        engine.stop_shopping(),
                        "stop_shopping",
                    )
                    self.pending_glove_purchase_id = None
                    continue
                raise _EpisodeFailure(
                    "unexpected activity while purchasing a glove: {}".format(activity)
                )

            stage = observation["stage"]
            wall = observation["wall"]
            if wall is None:
                raise _EpisodeFailure("no active wall before game completion")
            target_z = get_wall_position(stage, wall)["z"]
            player = observation["player"]
            distance = abs(player["position"]["z"] - target_z)
            activity = player["active_activity"]

            if activity == "MOVING":
                self._click_if_ready(engine)
                break
            if activity == "COMBAT" and distance > engine.config.interaction_distance:
                self._require_accepted(engine.stop_combat(), "stop_combat")
                continue
            if activity == "IDLE" and distance > engine.config.interaction_distance:
                self._require_accepted(engine.move_to_wall(), "move_to_wall")
                continue
            if activity == "IDLE":
                self._require_accepted(engine.start_combat(), "start_combat")
                continue
            if activity != "COMBAT":
                raise _EpisodeFailure(
                    "unexpected activity during wall progression: {}".format(activity)
                )

            if self._click_if_ready(engine):
                continue
            break

        engine.step(maximum_duration, stop_at_policy_event=True)


class BenchmarkEpisode:
    """Run a fresh deterministic baseline episode against the current simulator."""

    def __init__(
        self,
        simulation_config=None,
        policy_config=None,
        seed=None,
        max_duration=3600.0,
        max_steps=1000000,
        dt=0.05,
    ):
        self.simulation_config = simulation_config
        self.policy_config = (
            BaselinePolicyConfig() if policy_config is None else policy_config
        )
        self.seed = seed
        self.max_duration = max_duration
        self.max_steps = max_steps
        self.dt = dt

    def _validate(self):
        if self.simulation_config is not None and not isinstance(
            self.simulation_config, SimulationConfig
        ):
            raise ValueError("simulation_config must be a SimulationConfig")
        if not isinstance(self.policy_config, BaselinePolicyConfig):
            raise ValueError("policy_config must be a BaselinePolicyConfig")
        if (
            not math.isfinite(self.policy_config.initial_training_duration)
            or self.policy_config.initial_training_duration < 0
        ):
            raise ValueError("initial_training_duration must be finite and non-negative")
        if self.max_duration is None and self.max_steps is None:
            raise ValueError("provide a maximum duration or step limit")
        if self.max_duration is not None and (
            not math.isfinite(self.max_duration) or self.max_duration <= 0
        ):
            raise ValueError("max_duration must be finite and positive")
        if self.max_steps is not None and (
            isinstance(self.max_steps, bool)
            or not isinstance(self.max_steps, int)
            or self.max_steps <= 0
        ):
            raise ValueError("max_steps must be a positive integer")
        if not math.isfinite(self.dt) or self.dt <= 0:
            raise ValueError("dt must be finite and positive")

    @staticmethod
    def _empty_failure(reason):
        return BenchmarkResult(
            status=EpisodeStatus.FAILED,
            simulated_time=0.0,
            steps=0,
            final_stage=None,
            final_wall=None,
            final_punch_power=None,
            player_level=None,
            failure_reason=reason,
        )

    def _result(
        self,
        engine,
        status,
        steps,
        policy=None,
        timeout_reason=None,
        failure_reason=None,
    ):
        observation = engine.get_observation()
        completed = status is EpisodeStatus.COMPLETED
        wins_spent = 0.0 if policy is None else policy.wins_spent
        return BenchmarkResult(
            status=status,
            simulated_time=engine.elapsed_time,
            steps=steps,
            final_stage=STAGE_COUNT if completed else observation["stage"],
            final_wall=WALLS_PER_STAGE if completed else observation["wall"],
            final_punch_power=observation["player"]["punch_power"],
            player_level=observation["player"]["level"],
            wins_earned=(
                observation["player"]["wins"]
                + observation["player"]["pending_wins"]
                + wins_spent
            ),
            wins_spent=wins_spent,
            gloves_purchased=(
                [] if policy is None else list(policy.gloves_purchased)
            ),
            auras_hatched=[],
            equipped_aura_id=observation["player"]["equipped_aura_id"],
            timeout_reason=timeout_reason,
            failure_reason=failure_reason,
        )

    def run(self):
        try:
            self._validate()
            engine = SimulatorEngine(
                dt=self.dt,
                config=self.simulation_config,
                seed=self.seed,
            )
        except (TypeError, ValueError) as error:
            return self._empty_failure("invalid episode configuration: {}".format(error))

        policy = _BaselinePlayerPolicy(self.policy_config)
        steps = 0
        while True:
            if engine.get_observation()["game_complete"]:
                return self._result(
                    engine,
                    EpisodeStatus.COMPLETED,
                    steps,
                    policy=policy,
                )
            if self.max_duration is not None and engine.elapsed_time >= self.max_duration:
                return self._result(
                    engine,
                    EpisodeStatus.TIMEOUT,
                    steps,
                    policy=policy,
                    timeout_reason="max_duration",
                )
            if self.max_steps is not None and steps >= self.max_steps:
                return self._result(
                    engine,
                    EpisodeStatus.TIMEOUT,
                    steps,
                    policy=policy,
                    timeout_reason="max_steps",
                )

            duration = engine.dt
            if self.max_duration is not None:
                duration = min(duration, self.max_duration - engine.elapsed_time)
            try:
                policy.advance_one_step(engine, duration)
            except _EpisodeFailure as error:
                return self._result(
                    engine,
                    EpisodeStatus.FAILED,
                    steps,
                    policy=policy,
                    failure_reason=str(error),
                )
            steps += 1


def run_benchmark(
    simulation_config=None,
    policy_config=None,
    seed=None,
    max_duration=3600.0,
    max_steps=1000000,
    dt=0.05,
):
    """Create and run an isolated benchmark episode."""
    return BenchmarkEpisode(
        simulation_config=simulation_config,
        policy_config=policy_config,
        seed=seed,
        max_duration=max_duration,
        max_steps=max_steps,
        dt=dt,
    ).run()
