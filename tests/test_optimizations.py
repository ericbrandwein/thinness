import unittest

from experiments.optimizations import (
    ARTICLE_ORDER,
    DEFAULT,
    NONE,
    OPTIMIZATIONS,
    configurations,
    cumulative_configurations,
)


class TestConfigurations(unittest.TestCase):
    def test_article_order_has_every_optimization_once(self):
        for problem, order in ARTICLE_ORDER.items():
            names = [optimization.name for optimization in OPTIMIZATIONS[problem].Optimization]
            self.assertCountEqual(order, names)

    def test_cumulative_configurations(self):
        for problem in OPTIMIZATIONS:
            with self.subTest(problem=problem):
                cumulative = cumulative_configurations(problem)
                self.assertEqual(cumulative[0][1], NONE)
                self.assertEqual(cumulative[-1][1], DEFAULT)
                for (_, _, previous), (_, _, current) in zip(cumulative, cumulative[1:]):
                    self.assertEqual(previous & current, previous)
                    self.assertEqual((current & ~previous).bit_count(), 1)

    def test_each_combination_of_optimizations_has_one_name(self):
        for problem in OPTIMIZATIONS:
            with self.subTest(problem=problem):
                flags = dict(configurations(problem))
                self.assertEqual(len(flags), len(configurations(problem)))
                self.assertEqual(len(set(map(int, flags.values()))), len(flags))
                for _, name, optimizations in cumulative_configurations(problem):
                    self.assertEqual(int(flags[name]), int(optimizations))
