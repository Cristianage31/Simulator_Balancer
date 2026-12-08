from copy import deepcopy
from dataclasses import dataclass, field

from config.game_params import (
    AUTO_CLICKER_ENABLED,
    AUTO_CLICKER_INTERVAL,
    BASE_CLICK_POWER,
    BASE_WALL_HEALTH_MULTI,
    DEFAULT_PUNCH_POWER_MULTIPLIER,
    FIRST_WALL_HEALTH,
    INTIAL_WALKSPEED,
    NORMAL_PUNCH_COOLDOWN,
    PLAYER_BASE_LEVEL_XP_REQUIREMENT,
    PLAYER_LEVELS_THRESHOLD,
    PLAYER_LEVEL_BASE_XP_MULTIPLIER,
    PLAYER_LEVELS_XP_ADDITION,
    WALK_SPEED_ADDITION,
    BASE_WIN_REWARD,
    WIN_REWARD_EXPO,
    WALL_EXPONENT,
    WALL_HEALTH_DISTRUBTION,
    WALL_HEALTH_MULTI_INCREASE,
)
from config.map_layout import INTERACTION_DISTANCE, TRAINING_INTERACTION_DISTANCE
from config.aura_orbs import ORB_SHOP
from config.shop_items import GLOVE_SHOP
from config.training_stations import TRAINING_INTERVAL, TRAINING_STATIONS


@dataclass
class SimulationConfig:
    base_click_power: float = BASE_CLICK_POWER
    default_punch_power_multiplier: float = DEFAULT_PUNCH_POWER_MULTIPLIER
    auto_clicker_enabled: bool = AUTO_CLICKER_ENABLED
    auto_clicker_interval: float = AUTO_CLICKER_INTERVAL
    manual_click_cooldown: float = NORMAL_PUNCH_COOLDOWN

    initial_walkspeed: float = INTIAL_WALKSPEED
    walk_speed_addition: float = WALK_SPEED_ADDITION
    player_base_level_xp_requirement: float = PLAYER_BASE_LEVEL_XP_REQUIREMENT
    player_levels_threshold: int = PLAYER_LEVELS_THRESHOLD
    player_level_base_xp_multiplier: float = PLAYER_LEVEL_BASE_XP_MULTIPLIER
    player_levels_xp_addition: float = PLAYER_LEVELS_XP_ADDITION
    base_win_reward: float = BASE_WIN_REWARD
    win_reward_exponent: float = WIN_REWARD_EXPO

    first_wall_health: float = FIRST_WALL_HEALTH
    base_wall_health_multiplier: float = BASE_WALL_HEALTH_MULTI
    wall_health_multiplier_increase: float = WALL_HEALTH_MULTI_INCREASE
    wall_exponent: float = WALL_EXPONENT
    wall_health_distribution: dict = field(
        default_factory=lambda: deepcopy(WALL_HEALTH_DISTRUBTION)
    )

    training_interval: float = TRAINING_INTERVAL
    training_stations: list = field(
        default_factory=lambda: deepcopy(TRAINING_STATIONS)
    )
    glove_shop_items: list = field(default_factory=lambda: deepcopy(GLOVE_SHOP))
    glove_cost_curve: str = "geometric"
    glove_cost_base_cost: float = 5.0
    glove_cost_increment: float = 25.0
    glove_cost_ratio: float = 5.0
    glove_cost_exponent: float = 2.0
    aura_orbs: dict = field(default_factory=lambda: deepcopy(ORB_SHOP))
    interaction_distance: float = INTERACTION_DISTANCE
    training_interaction_distance: float = TRAINING_INTERACTION_DISTANCE
