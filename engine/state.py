from enum import Enum

from config.game_params import REBIRTH_BASE_MULTIPLIER
from config.simulation_config import SimulationConfig


class Activity(str, Enum):
    IDLE = "IDLE"
    MOVING = "MOVING"
    TRAINING = "TRAINING"
    COMBAT = "COMBAT"
    SHOPPING = "SHOPPING"
    COLLECTING_REWARD = "COLLECTING_REWARD"


class PlayerState:
    def __init__(
        self,
        default_punch_power_multiplier=None,
        auto_clicker_enabled=None,
        auto_clicker_interval=None,
        manual_click_cooldown=None,
        config=None,
    ):
        config = SimulationConfig() if config is None else config
        if default_punch_power_multiplier is None:
            default_punch_power_multiplier = config.default_punch_power_multiplier
        if auto_clicker_enabled is None:
            auto_clicker_enabled = config.auto_clicker_enabled
        if auto_clicker_interval is None:
            auto_clicker_interval = config.auto_clicker_interval
        if manual_click_cooldown is None:
            manual_click_cooldown = config.manual_click_cooldown

        self.punch_power = 1.0
        self.default_punch_power_multiplier = default_punch_power_multiplier
        self.total_xp = 0.0
        self.level = 1
        self.walkspeed = config.initial_walkspeed
        self.wins = 0.0
        self.pending_wins = 0.0
        self.rebirth_count = 0
        self.rebirth_multiplier = REBIRTH_BASE_MULTIPLIER
        self.training_multiplier = 1.0
        self.glove_multiplier = 1.0
        self.equipped_glove_id = None
        self.aura_multiplier = 1.0
        self.pos_x = -289.0
        self.pos_z = -566.849
        self.target_z = None
        self.movement_status = "idle"
        self.activity = Activity.IDLE
        self.active_training_station = None
        self.training_timer = 0.0
        self.auto_clicker_enabled = auto_clicker_enabled
        self.auto_clicker_interval = auto_clicker_interval
        self.auto_clicker_timer = 0.0
        self.manual_click_cooldown = manual_click_cooldown
        self.manual_click_timer = manual_click_cooldown
        self.manual_power_gained = 0.0
        self.auto_clicker_power_gained = 0.0
        self.training_power_gained = 0.0
        self.manual_click_count = 0
        self.auto_clicker_event_count = 0
        self.training_event_count = 0
        self.completed_stages = 0
        self.active_shop = None

        # Reserved for the future equipment and rebirth implementations.
        self.gear_level = 0
        self.aura_inventory = {}
        self.equipped_aura_id = None

    @property
    def current_activity(self):
        return self.activity.value

    @property
    def clicks(self):
        """Compatibility alias for older callers; XP is stored separately."""
        return self.total_xp

    @clicks.setter
    def clicks(self, value):
        self.total_xp = float(value)
