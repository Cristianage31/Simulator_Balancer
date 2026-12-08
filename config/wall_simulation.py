from config.game_params import (
    calculate_ind_wall_health,
    get_wall_delay,
    get_wall_health,
)

STAGE_COUNT = 30
WALLS_PER_STAGE = 10
WALL_X = -289.0
WALL_Y = 16.75
FIRST_WALL_Z = -452.8
STAGE_Z_SPACING = 144.0
WALL_Z_SPACING = 8.0


def get_wall_position(stage_number: int, wall_number: int):
    if not 1 <= stage_number <= STAGE_COUNT:
        raise ValueError("stage_number must be between 1 and 30")
    if not 1 <= wall_number <= WALLS_PER_STAGE:
        raise ValueError("wall_number must be between 1 and 10")
    return {
        "x": WALL_X,
        "y": WALL_Y,
        "z": FIRST_WALL_Z
        + STAGE_Z_SPACING * (stage_number - 1)
        + WALL_Z_SPACING * (wall_number - 1),
    }