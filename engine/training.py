import math
from copy import deepcopy

from config.map_layout import TRAINING_BAG_POSITIONS
from config.simulation_config import SimulationConfig
from engine.progression import add_punch_power
from engine.state import Activity


def _is_finite_number(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def validate_training_config(config):
    interval = config.training_interval
    if not _is_finite_number(interval) or interval <= 0:
        raise ValueError("training_interval must be finite and positive")

    stations = config.training_stations
    if not isinstance(stations, (list, tuple)):
        raise ValueError("training_stations must be a list or tuple")

    seen_ids = set()
    for station in stations:
        if not isinstance(station, dict):
            raise ValueError("each training station must be a mapping")
        station_id = station.get("id")
        if not isinstance(station_id, str) or not station_id:
            raise ValueError("each training station must have a non-empty id")
        if station_id not in TRAINING_BAG_POSITIONS:
            raise ValueError(
                "training station has no configured position: {}".format(station_id)
            )
        if station_id in seen_ids:
            raise ValueError("training station ids must be unique")
        seen_ids.add(station_id)

        if "training_interval" in station:
            station_interval = station["training_interval"]
            if not _is_finite_number(station_interval) or station_interval <= 0:
                raise ValueError(
                    "{} training_interval must be finite and positive".format(
                        station_id
                    )
                )
        multiplier = station.get("station_multiplier")
        if not _is_finite_number(multiplier) or multiplier < 0:
            raise ValueError(
                "{} station_multiplier must be finite and non-negative".format(
                    station_id
                )
            )
        required_gate = station.get("required_gate")
        if (
            isinstance(required_gate, bool)
            or not isinstance(required_gate, int)
            or required_gate < 0
        ):
            raise ValueError(
                "{} required_gate must be a non-negative integer".format(station_id)
            )


class TrainingSystem:
    def __init__(self, config=None):
        self.config = SimulationConfig() if config is None else config
        validate_training_config(self.config)
        self.stations = {
            station["id"]: deepcopy(station)
            for station in self.config.training_stations
        }

    def start(self, player, station_id):
        station = self.stations.get(station_id)
        if station is None:
            return {"accepted": False, "reason": "unknown_station", "events": []}
        if player.activity is not Activity.IDLE:
            return {"accepted": False, "reason": "activity_busy", "events": []}
        if player.completed_stages < station["required_gate"]:
            return {"accepted": False, "reason": "station_locked", "events": []}
        station_z = TRAINING_BAG_POSITIONS[station_id]["z"]
        if abs(player.pos_z - station_z) > self.config.training_interaction_distance:
            return {"accepted": False, "reason": "out_of_range", "events": []}
        player.active_training_station = station_id
        player.training_timer = 0.0
        player.activity = Activity.TRAINING
        return {"accepted": True, "reason": None, "events": [
            {"type": "training_started", "station_id": station_id}
        ]}

    def stop(self, player):
        if player.activity is not Activity.TRAINING:
            return {"accepted": False, "reason": "not_training", "events": []}
        station_id = player.active_training_station
        player.active_training_station = None
        player.training_timer = 0.0
        player.activity = Activity.IDLE
        return {"accepted": True, "events": [
            {"type": "training_stopped", "station_id": station_id}
        ]}

    def interval_for(self, player):
        if player.active_training_station is None:
            interval = self.config.training_interval
        else:
            interval = self.stations[player.active_training_station].get(
                "training_interval", self.config.training_interval
            )
        if not _is_finite_number(interval) or interval <= 0:
            raise ValueError("training interval must be finite and positive")
        return interval

    def advance(self, player, duration):
        if player.activity is not Activity.TRAINING:
            return []
        player.training_timer += duration
        events = []
        station = self.stations[player.active_training_station]
        interval = self.interval_for(player)
        while player.training_timer + 1e-12 >= interval:
            player.training_timer = max(0.0, player.training_timer - interval)
            gain = (
                station["station_multiplier"]
                * player.training_multiplier
                * player.glove_multiplier
                * player.aura_multiplier
            )
            levels_gained = add_punch_power(player, gain, self.config)
            player.training_power_gained += gain
            player.training_event_count += 1
            events.append({
                "type": "training_gain",
                "station_id": station["id"],
                "power_gain": gain,
                "levels_gained": levels_gained,
            })
        return events
