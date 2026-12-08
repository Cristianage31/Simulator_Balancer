# config/training_stations.py
TRAINING_INTERVAL = 0.5
COOLDOWN = TRAINING_INTERVAL
TRAINING_STATIONS = [
    {
        "id": "station_1",
        "name": "bag 1",
        "pos_x": 0.0,
        "pos_y": 0.0,
        "station_multiplier": 1.0,
        "required_gate": 0 # Unlocked from start
    },
    {
        "id": "station_2",
        "name": "bag 2",
        "pos_x": 120.0,
        "pos_y": 80.0,
        "station_multiplier": 2.5,
        "required_gate": 1
    },
    {
        "id": "station_3",
        "name": "bag 3",
        "pos_x": 350.0,
        "pos_y": 250.0,
        "station_multiplier": 6,
        "required_gate": 3
    },
    {
            "id": "station_4",
            "name": "bag 4",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 15,
            "required_gate": 6
        },
    {
            "id": "station_5",
            "name": "bag 5",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 35,
            "required_gate": 10
        },
    {
            "id": "station_6",
            "name": "bag 6",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 80,
            "required_gate": 15
        },
    {
            "id": "station_7",
            "name": "bag 7",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 180,
            "required_gate": 22
        },
    {
            "id": "station_8",
            "name": "bag 8",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 400,
            "required_gate": 30
        },
    {
            "id": "station_9",
            "name": "bag 9",
            "pos_x": 350.0,
            "pos_y": 250.0,
            "station_multiplier": 1000,
            "required_gate": 45
        },
]