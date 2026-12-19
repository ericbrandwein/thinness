import os
import unittest

from sage.graphs.graph_generators import graphs
from sage.misc.randstate import set_random_seed

from proper_thinness.branch_and_bound import calculate_proper_thinness
from thinness.branch_and_bound import calculate_thinness
from thinness.optimathsat import binary_path, proper_thinness_with_optimathsat, thinness_with_optimathsat


def _has_optimathsat() -> bool:
    try:
        binary_path()
        return True
    except FileNotFoundError:
        return False


@unittest.skipUnless(_has_optimathsat(), 'OptiMathSAT is not installed: python -m thinness.optimathsat download')
class TestOptiMathSAT(unittest.TestCase):
    def test_small_graphs(self):
        self.assertEqual(thinness_with_optimathsat(graphs.PathGraph(5)), 1)
        self.assertEqual(thinness_with_optimathsat(graphs.CycleGraph(4)), 2)
        self.assertEqual(thinness_with_optimathsat((graphs.CompleteGraph(2) * 3).complement()), 3)
        self.assertEqual(proper_thinness_with_optimathsat(graphs.ClawGraph()), 2)
        self.assertEqual(proper_thinness_with_optimathsat(graphs.Grid2dGraph(3, 3).relabel(inplace=False)), 3)

    def test_same_as_branch_and_bound(self):
        set_random_seed(0)
        for n in [5, 7]:
            for density in [0.3, 0.6]:
                for _ in range(3):
                    graph = graphs.RandomGNP(n, density)
                    with self.subTest(graph=graph.graph6_string()):
                        self.assertEqual(thinness_with_optimathsat(graph), calculate_thinness(graph))
                        self.assertEqual(proper_thinness_with_optimathsat(graph), calculate_proper_thinness(graph))
