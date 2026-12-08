import math


def advance_position(current_z, target_z, speed, duration):
    if target_z is None or current_z == target_z or duration == 0:
        return current_z, 0.0
    travel = speed * duration
    distance = abs(target_z - current_z)
    if travel >= distance or math.isclose(
        travel,
        distance,
        rel_tol=1e-12,
        abs_tol=1e-9,
    ):
        return target_z, distance / speed
    direction = 1.0 if target_z > current_z else -1.0
    return current_z + direction * travel, duration


def time_within_radius(start_z, end_z, duration, center_z, radius):
    if duration <= 0:
        return 0.0
    velocity = (end_z - start_z) / duration
    if velocity == 0:
        return duration if abs(start_z - center_z) <= radius else 0.0
    first = (center_z - radius - start_z) / velocity
    second = (center_z + radius - start_z) / velocity
    enter = max(0.0, min(first, second))
    leave = min(duration, max(first, second))
    return max(0.0, leave - enter)
