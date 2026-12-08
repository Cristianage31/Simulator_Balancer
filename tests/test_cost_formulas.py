import unittest

from engine.formulas import create_cost_formula


class CostFormulaTests(unittest.TestCase):
    def test_linear_costs_start_at_base_and_add_a_fixed_increment(self):
        cost = create_cost_formula(
            "arithmetic",
            base_cost=5.0,
            increment=10.0,
        )

        self.assertEqual([cost(level) for level in (1, 2, 3)], [5.0, 15.0, 25.0])

    def test_geometric_costs_preserve_existing_glove_prices(self):
        cost = create_cost_formula(
            "geometric",
            base_cost=5.0,
            ratio=5.0,
        )

        self.assertEqual([cost(level) for level in (1, 2, 3)], [5.0, 25.0, 125.0])

    def test_polynomial_costs_scale_from_the_base_at_level_one(self):
        cost = create_cost_formula(
            "polynomial",
            base_cost=5.0,
            exponent=2.0,
        )

        self.assertEqual([cost(level) for level in (1, 2, 3)], [5.0, 20.0, 45.0])

    def test_invalid_curve_and_level_are_reported(self):
        with self.assertRaises(ValueError):
            create_cost_formula("unsupported")
        with self.assertRaises(ValueError):
            create_cost_formula("geometric", base_cost=5.0)(0)


if __name__ == "__main__":
    unittest.main()
