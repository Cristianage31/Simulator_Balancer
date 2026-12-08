# config/shop_items.py
from config.aura_orbs import ORB_SHOP

# Gears (e.g., Weights, Swords, Dumbbells) that boost base training power
GLOVE_SHOP = [
    {"id": "tier_1_glove", "name": "glove 1", "tier": 1, "power_bonus_base": 2.0},
    {"id": "tier_2_glove", "name": "glove 2", "tier": 2, "power_bonus_base": 4.0},
    {"id": "tier_3_glove", "name": "glove 3", "tier": 3, "power_bonus_base": 8.0},
    {"id": "tier_4_glove", "name": "glove 4", "tier": 4, "power_bonus_base": 16.0},
    {"id": "tier_5_glove", "name": "glove 5", "tier": 5, "power_bonus_base": 32.0},
    {"id": "tier_6_glove", "name": "glove 6", "tier": 6, "power_bonus_base": 64.0},
    {"id": "tier_7_glove", "name": "glove 7", "tier": 7, "power_bonus_base": 128.0},
    {"id": "tier_8_glove", "name": "glove 8", "tier": 8, "power_bonus_base": 256.0},
    {"id": "tier_9_glove", "name": "glove 9", "tier": 9, "power_bonus_base": 512.0},
    {"id": "tier_10_glove", "name": "glove 10", "tier": 10, "power_bonus_base": 1024.0},
]

# Auras that grant multiplicative passive stat boosts
AURA_SHOP = [
    {
        "id": orb_id,
        "name": f"Orb {index}",
        "base_cost": ORB_SHOP[orb_id]["base_cost"],
    }
    for index, orb_id in enumerate(ORB_SHOP, start=1)
]