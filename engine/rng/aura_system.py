# rng/aura_system.py
import random
from .drop_tables import ORB_SHOP


class AuraOrbSystem:
    def __init__(self, orb_key="aura_orb_1", orb_configs=None, rng=None, seed=None):
        if rng is not None and seed is not None:
            raise ValueError("Provide either rng or seed, not both")
        orb_configs = ORB_SHOP if orb_configs is None else orb_configs
        config = orb_configs.get(orb_key, orb_configs["aura_orb_1"])
        self.cost = config["base_cost"]
        self.drop_table = config["drops"]
        self.position = config["position"]
        self.rng = rng if rng is not None else random.Random(seed)

    def roll_hatch(self, player_cash):
        """
        Attempts to roll an aura from the orb shop if the player has enough cash.
        Returns: (item_name, multiplier, success_bool)
        """
        if player_cash < self.cost:
            return None, 0.0, False
            
        roll = self.rng.random()
        cumulative = 0.0
        
        for drop in self.drop_table:
            name = drop[0]
            mult = drop[1]
            prob = drop[2]
            # drop[3] could be an extra tuning parameter (e.g. rarity scale) if present
            
            cumulative += prob
            if roll <= cumulative:
                return name, mult, True
                
        # Fallback to the first drop item if float rounding issues occur
        fallback = self.drop_table[0]
        return fallback[0], fallback[1], True


def record_aura_hatch(player, aura_id, base_multiplier):
    entry = player.aura_inventory.get(aura_id)
    duplicate = entry is not None
    if entry is None:
        entry = {
            "base_multiplier": base_multiplier,
            "mastery_xp": 0,
            "mastery_level": 1,
        }
        player.aura_inventory[aura_id] = entry
    else:
        entry["mastery_xp"] += 1

    level = 1
    remaining_xp = entry["mastery_xp"]
    while level < 10 and remaining_xp >= level:
        remaining_xp -= level
        level += 1

    # Balancing approximation: linear 1x-to-2x stat growth over levels 1-10.
    mastery_multiplier = 1.0 + (level - 1) / 9
    entry["mastery_level"] = level
    entry["mastery_multiplier"] = mastery_multiplier
    entry["stat_multiplier"] = entry["base_multiplier"] * mastery_multiplier
    return {
        "duplicate": duplicate,
        "mastery_xp": entry["mastery_xp"],
        "mastery_level": level,
        "mastery_multiplier": mastery_multiplier,
        "stat_multiplier": entry["stat_multiplier"],
    }