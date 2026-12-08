import math

from config.game_params import (
    INTIAL_WALKSPEED,
    PLAYER_BASE_LEVEL_XP_REQUIREMENT,
    PLAYER_LEVELS_THRESHOLD,
    PLAYER_LEVEL_BASE_XP_MULTIPLIER,
    PLAYER_LEVELS_XP_ADDITION,
    WALK_SPEED_ADDITION,
)


def _is_finite_number(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def _calculate_xp_requirement(level, base_requirement, base_multiplier,
                              level_addition, level_threshold):
    multiplier = (
        base_multiplier
        + level_addition * ((level - 1) // level_threshold)
    )
    if not _is_finite_number(multiplier) or multiplier <= 0:
        raise ValueError("calculated XP multiplier must be finite and positive")
    try:
        requirement = base_requirement * multiplier ** (level - 2)
    except OverflowError as error:
        raise ValueError(
            "calculated XP requirement must be finite and positive"
        ) from error
    if not _is_finite_number(requirement) or requirement <= 0:
        raise ValueError("calculated XP requirement must be finite and positive")
    return requirement


def validate_progression_config(config=None):
    initial_walkspeed = (
        INTIAL_WALKSPEED if config is None else config.initial_walkspeed
    )
    walk_speed_addition = (
        WALK_SPEED_ADDITION if config is None else config.walk_speed_addition
    )
    base_requirement = (
        PLAYER_BASE_LEVEL_XP_REQUIREMENT
        if config is None
        else config.player_base_level_xp_requirement
    )
    base_multiplier = (
        PLAYER_LEVEL_BASE_XP_MULTIPLIER
        if config is None
        else config.player_level_base_xp_multiplier
    )
    level_addition = (
        PLAYER_LEVELS_XP_ADDITION
        if config is None
        else config.player_levels_xp_addition
    )
    level_threshold = (
        PLAYER_LEVELS_THRESHOLD
        if config is None
        else config.player_levels_threshold
    )

    if not _is_finite_number(initial_walkspeed) or initial_walkspeed <= 0:
        raise ValueError("initial_walkspeed must be finite and positive")
    if not _is_finite_number(walk_speed_addition) or walk_speed_addition < 0:
        raise ValueError("walk_speed_addition must be finite and non-negative")
    if not _is_finite_number(initial_walkspeed + walk_speed_addition):
        raise ValueError(
            "initial_walkspeed and walk_speed_addition must produce finite walkspeed"
        )
    if not _is_finite_number(base_requirement) or base_requirement <= 0:
        raise ValueError(
            "player_base_level_xp_requirement must be finite and positive"
        )
    if (
        isinstance(level_threshold, bool)
        or not isinstance(level_threshold, int)
        or level_threshold <= 0
    ):
        raise ValueError("player_levels_threshold must be a positive integer")
    if not _is_finite_number(base_multiplier) or base_multiplier <= 0:
        raise ValueError(
            "player_level_base_xp_multiplier must be finite and positive"
        )
    if not _is_finite_number(level_addition) or level_addition < 0:
        raise ValueError(
            "player_levels_xp_addition must be finite and non-negative"
        )
    if base_multiplier == 1 and level_addition == 0:
        raise ValueError("XP progression must eventually increase")

    for level in {2, 3, level_threshold + 1}:
        _calculate_xp_requirement(
            level,
            base_requirement,
            base_multiplier,
            level_addition,
            level_threshold,
        )

    return base_requirement, base_multiplier, level_addition, level_threshold


def xp_required_for_level(level, config=None):
    """Return the cumulative XP threshold for reaching the given level."""
    if level <= 1:
        return 0.0
    base_requirement, base_multiplier, level_addition, level_threshold = (
        validate_progression_config(config)
    )
    return _calculate_xp_requirement(
        level,
        base_requirement,
        base_multiplier,
        level_addition,
        level_threshold,
    )


def add_xp(player, amount, config=None):
    validate_progression_config(config)
    if not _is_finite_number(amount):
        raise ValueError("XP gain must be finite")
    if amount < 0:
        raise ValueError("XP gain cannot be negative")
    total_xp = player.total_xp + amount
    if not _is_finite_number(total_xp) or total_xp < 0:
        raise ValueError("total XP must remain finite and non-negative")

    levels_gained = 0
    level = player.level
    while total_xp >= xp_required_for_level(level + 1, config):
        level += 1
        levels_gained += 1
    initial_walkspeed = (
        INTIAL_WALKSPEED if config is None else config.initial_walkspeed
    )
    walk_speed_addition = (
        WALK_SPEED_ADDITION if config is None else config.walk_speed_addition
    )
    walkspeed = initial_walkspeed + (level - 1) * walk_speed_addition
    if not _is_finite_number(walkspeed) or walkspeed <= 0:
        raise ValueError("calculated walkspeed must be finite and positive")
    player.total_xp = total_xp
    player.level = level
    player.walkspeed = walkspeed
    return levels_gained


def add_punch_power(player, amount, config=None):
    if not _is_finite_number(amount):
        raise ValueError("Punch Power gain must be finite")
    if amount < 0:
        raise ValueError("Punch Power gain cannot be negative")
    punch_power = player.punch_power + amount
    if not _is_finite_number(punch_power) or punch_power < 0:
        raise ValueError("Punch Power must remain finite and non-negative")
    levels_gained = add_xp(player, amount, config)
    player.punch_power = punch_power
    return levels_gained
