SPAWN_POSITION = {"x": -289.0, "z": -566.849}

# Lobby points are estimates; the lane and wall coordinates are audited values.
LOBBY_POSITIONS = {
    "spawn": SPAWN_POSITION,
    "training_bags": {"x": -289.0, "z": -548.0},
    "glove_shop": {"x": -289.0, "z": -558.0},
    "aura_shop": {"x": -289.0, "z": -554.0},
    "lane_entrance": {"x": -289.0, "z": -520.0},
    "reward_return": {"x": -289.0, "z": -566.849},
}

TRAINING_BAG_POSITIONS = {
    "station_1": LOBBY_POSITIONS["training_bags"],
    "station_2": LOBBY_POSITIONS["training_bags"],
    "station_3": LOBBY_POSITIONS["training_bags"],
    "station_4": LOBBY_POSITIONS["training_bags"],
    "station_5": LOBBY_POSITIONS["training_bags"],
    "station_6": LOBBY_POSITIONS["training_bags"],
    "station_7": LOBBY_POSITIONS["training_bags"],
    "station_8": LOBBY_POSITIONS["training_bags"],
    "station_9": LOBBY_POSITIONS["training_bags"],
}

INTERACTION_DISTANCE = 6.0
TRAINING_INTERACTION_DISTANCE = 6.0

SIMULATOR_GATES = [
    {
        "zone_id": "zone_2",
        "position_x": 400.0,
        "position_y": 200.0,
        "required_stat": "speed",
        "stat_threshold": 250.0,
        "unlock_cost": 1000.0,
    },
    {
        "zone_id": "zone_3",
        "position_x": 900.0,
        "position_y": 600.0,
        "required_stat": "speed",
        "stat_threshold": 1200.0,
        "unlock_cost": 15000.0,
    },
]
