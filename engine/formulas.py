# engine/formulas.py
import math


def create_cost_formula(curve_type="geometric", base_cost=50.0, **kwargs):
    """Create a cost function whose first upgrade level costs ``base_cost``."""
    if not math.isfinite(base_cost) or base_cost < 0:
        raise ValueError("base_cost must be finite and non-negative")

    def validate_level(level):
        if not math.isfinite(level) or level < 1:
            raise ValueError("level must be finite and at least 1")

    if curve_type in ["arithmetic", "sequential", "linear"]:
        increment = kwargs.get("increment", 25.0)
        if not math.isfinite(increment) or increment < 0:
            raise ValueError("increment must be finite and non-negative")

        def arithmetic_cost(level):
            validate_level(level)
            return base_cost + increment * (level - 1)

        return arithmetic_cost

    elif curve_type in ["geometric", "exponential"]:
        ratio = kwargs.get("ratio", 1.15)
        if not math.isfinite(ratio) or ratio < 1:
            raise ValueError("ratio must be finite and at least 1")

        def geometric_cost(level):
            validate_level(level)
            return base_cost * (ratio ** (level - 1))

        return geometric_cost

    elif curve_type == "polynomial":
        exponent = kwargs.get("exponent", 2.0)
        if not math.isfinite(exponent) or exponent <= 0:
            raise ValueError("exponent must be finite and positive")

        def polynomial_cost(level):
            validate_level(level)
            return base_cost * (level ** exponent)

        return polynomial_cost

    elif curve_type == "logarithmic":
        scale = kwargs.get("scale", 50.0)
        if not math.isfinite(scale) or scale < 0:
            raise ValueError("scale must be finite and non-negative")

        def logarithmic_cost(level):
            validate_level(level)
            return base_cost + scale * math.log(level)

        return logarithmic_cost

    elif curve_type == "multivariable":
        alpha = kwargs.get("alpha", 1.5)
        beta = kwargs.get("beta", 0.5)
        if not math.isfinite(alpha) or alpha < 0:
            raise ValueError("alpha must be finite and non-negative")
        if not math.isfinite(beta) or beta < 0:
            raise ValueError("beta must be finite and non-negative")

        def multivariable_cost(level, zone):
            validate_level(level)
            if not math.isfinite(zone) or zone <= 0:
                raise ValueError("zone must be finite and positive")
            return base_cost * (level ** alpha) * (max(1, zone) ** beta)

        return multivariable_cost

    raise ValueError("unknown cost curve: {}".format(curve_type))