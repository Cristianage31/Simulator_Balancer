import math

from config.game_params import get_wall_health
from config.wall_simulation import (
    STAGE_COUNT,
    WALLS_PER_STAGE,
    calculate_ind_wall_health,
    get_wall_position,
)


def _is_finite_number(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def _validate_wall_config(config):
    if config is None:
        return

    if not _is_finite_number(config.first_wall_health) or config.first_wall_health <= 0:
        raise ValueError("first_wall_health must be finite and positive")
    if not _is_finite_number(config.base_wall_health_multiplier):
        raise ValueError("base_wall_health_multiplier must be finite")
    if not _is_finite_number(config.wall_health_multiplier_increase):
        raise ValueError("wall_health_multiplier_increase must be finite")
    if not _is_finite_number(config.wall_exponent):
        raise ValueError("wall_exponent must be finite")
    if not isinstance(config.wall_health_distribution, dict):
        raise ValueError("wall_health_distribution must be a mapping")

    distribution = []
    for wall_index in range(1, WALLS_PER_STAGE + 1):
        share = config.wall_health_distribution.get(wall_index, 0.0)
        if not _is_finite_number(share) or share < 0:
            raise ValueError(
                "wall health distribution values must be finite and non-negative"
            )
        distribution.append(share)
    if not any(share > 0 for share in distribution):
        raise ValueError("wall_health_distribution must assign health to a wall")

    try:
        for stage in range(1, STAGE_COUNT + 1):
            multiplier = (
                config.base_wall_health_multiplier
                + config.wall_health_multiplier_increase * (stage - 1)
            )
            if not _is_finite_number(multiplier) or multiplier <= 0:
                raise ValueError("wall health multiplier must be finite and positive")
            total_health = get_wall_health(stage, config)
            if not _is_finite_number(total_health) or total_health <= 0:
                raise ValueError("calculated wall health must be finite and positive")
            wall_health = [total_health * share for share in distribution]
            if any(
                not _is_finite_number(health) or health < 0
                for health in wall_health
            ):
                raise ValueError(
                    "individual wall health must be finite and non-negative"
                )
            if not any(health > 0 for health in wall_health):
                raise ValueError("each stage must contain a wall with positive health")
            if not _is_finite_number(sum(wall_health)):
                raise ValueError("total stage health must remain finite")
    except (ArithmeticError, TypeError) as error:
        raise ValueError("wall configuration must produce finite positive health") from error


class WallCombat:
    def __init__(self, config=None):
        self.config = config
        _validate_wall_config(self.config)
        self.stage = 1
        self.walls = {
            stage: [
                calculate_ind_wall_health(stage, wall, self.config)
                for wall in range(1, WALLS_PER_STAGE + 1)
            ]
            for stage in range(1, STAGE_COUNT + 1)
        }
        self.stage_complete = False
        self.game_complete = False

    def first_surviving_wall(self):
        if self.game_complete:
            return None
        for index, health in enumerate(self.walls[self.stage], 1):
            if health > 0:
                return index
        return None

    def target_z(self):
        wall = self.first_surviving_wall()
        return None if wall is None else get_wall_position(self.stage, wall)["z"]

    def apply_damage(self, player, interaction_distance):
        events = []
        if self.game_complete or self.stage_complete:
            return {"accepted": False, "reason": "stage_complete", "events": events}

        wall_index = self.first_surviving_wall()
        target_z = self.target_z()
        if abs(player.pos_z - target_z) > interaction_distance:
            return {"accepted": False, "reason": "out_of_range", "events": events}
        remaining_damage = player.punch_power
        damage_dealt = 0.0
        destroyed = []
        stage_walls = self.walls[self.stage]
        for index in range(wall_index - 1, WALLS_PER_STAGE):
            health = stage_walls[index]
            if health <= 0 or remaining_damage <= 0:
                continue
            damage = min(health, remaining_damage)
            stage_walls[index] -= damage
            remaining_damage -= damage
            damage_dealt += damage
            if stage_walls[index] <= 0:
                destroyed.append(index + 1)
            else:
                break

        if destroyed:
            events.append({
                "type": "walls_destroyed",
                "stage": self.stage,
                "walls": destroyed,
                "damage": damage_dealt,
            })
        events.append({
            "type": "wall_damage",
            "stage": self.stage,
            "wall": wall_index,
            "damage": damage_dealt,
            "punch_power": player.punch_power,
        })

        if all(health <= 0 for health in stage_walls):
            self.stage_complete = True
            events.append({"type": "stage_completed", "stage": self.stage})
        return {"accepted": True, "damage": damage_dealt, "events": events}

    def advance_stage(self, reward):
        if not self.stage_complete:
            return None
        completed_stage = self.stage
        self.stage_complete = False
        if completed_stage == STAGE_COUNT:
            self.game_complete = True
        else:
            self.stage += 1
        return completed_stage, reward(completed_stage)

    def reset_run(self):
        self.__init__(self.config)
