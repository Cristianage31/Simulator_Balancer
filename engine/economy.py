from engine.rng.aura_system import AuraOrbSystem, record_aura_hatch
from engine.formulas import create_cost_formula
from config.simulation_config import SimulationConfig


def collect_pending_wins(player):
    if player.pending_wins <= 0:
        return {
            "accepted": False,
            "amount": 0.0,
            "events": [],
        }
    amount = player.pending_wins
    player.wins += amount
    player.pending_wins = 0.0
    return {
        "accepted": True,
        "amount": amount,
        "events": [{"type": "wins_collected", "amount": amount}],
    }


def calculate_glove_cost(item, config):
    cost_for_tier = create_cost_formula(
        config.glove_cost_curve,
        base_cost=config.glove_cost_base_cost,
        increment=config.glove_cost_increment,
        ratio=config.glove_cost_ratio,
        exponent=config.glove_cost_exponent,
    )
    return cost_for_tier(item["tier"])


def purchase_glove(player, item_id, glove_items, config=None):
    config = SimulationConfig() if config is None else config
    item = next((item for item in glove_items if item["id"] == item_id), None)
    if item is None:
        return {
            "accepted": False,
            "reason": "unknown_item",
            "item_id": item_id,
            "events": [],
        }

    current_item = next(
        (
            owned_item
            for owned_item in glove_items
            if owned_item["id"] == player.equipped_glove_id
        ),
        None,
    )
    if current_item is not None and item["tier"] <= current_item["tier"]:
        return {
            "accepted": False,
            "reason": "not_an_upgrade",
            "item_id": item_id,
            "events": [],
        }

    cost = calculate_glove_cost(item, config)
    if player.wins < cost:
        return {
            "accepted": False,
            "reason": "insufficient_wins",
            "item_id": item_id,
            "events": [],
        }

    player.wins -= cost
    player.equipped_glove_id = item_id
    # Placeholder: treat power_bonus_base as a multiplicative gain factor.
    player.glove_multiplier = item["power_bonus_base"]
    return {
        "accepted": True,
        "item_id": item_id,
        "cost": cost,
        "remaining_wins": player.wins,
        "events": [{
            "type": "glove_purchased",
            "item_id": item_id,
            "cost": cost,
            "remaining_wins": player.wins,
            "glove_multiplier": player.glove_multiplier,
        }],
    }


def purchase_aura_orb(player, orb_id, orb_configs, rng):
    if orb_id not in orb_configs:
        return {
            "accepted": False,
            "reason": "unknown_item",
            "item_id": orb_id,
            "events": [],
        }

    orb = AuraOrbSystem(orb_id, orb_configs=orb_configs, rng=rng)
    aura_id, base_multiplier, success = orb.roll_hatch(player.wins)
    if not success:
        return {
            "accepted": False,
            "reason": "insufficient_wins",
            "item_id": orb_id,
            "events": [],
        }

    player.wins -= orb.cost
    mastery = record_aura_hatch(player, aura_id, base_multiplier)
    if player.equipped_aura_id == aura_id:
        player.aura_multiplier = mastery["stat_multiplier"]
    event = {
        "type": "aura_hatched",
        "orb_id": orb_id,
        "aura_id": aura_id,
        "base_multiplier": base_multiplier,
        "duplicate": mastery["duplicate"],
        "mastery_xp": mastery["mastery_xp"],
        "mastery_level": mastery["mastery_level"],
        "mastery_multiplier": mastery["mastery_multiplier"],
        "stat_multiplier": mastery["stat_multiplier"],
        "cost": orb.cost,
        "remaining_wins": player.wins,
    }
    return {
        "accepted": True,
        "item_id": orb_id,
        "aura_id": aura_id,
        "remaining_wins": player.wins,
        "duplicate": mastery["duplicate"],
        "mastery_level": mastery["mastery_level"],
        "stat_multiplier": mastery["stat_multiplier"],
        "events": [event],
    }
