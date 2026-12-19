import unittest

from sage.graphs.graph import Graph
from sage.graphs.graph_generators import graphs
from sage.misc.randstate import set_random_seed

from proper_thinness.branch_and_bound import calculate_proper_thinness
from proper_thinness.dynamic_programming_64 import calculate_proper_thinness_with_dynamic_programming
from thinness.order_enumeration import proper_thinness_by_order_enumeration


class TestDynamicProgramming(unittest.TestCase):
    def _assert_proper_thinness(self, graph: Graph, expected: int):
        self.assertEqual(calculate_proper_thinness_with_dynamic_programming(graph), expected)

    def test_small_graphs(self):
        self._assert_proper_thinness(Graph(0), 0)
        self._assert_proper_thinness(Graph(1), 1)
        self._assert_proper_thinness(Graph(5), 1)
        self._assert_proper_thinness(graphs.CompleteGraph(4), 1)
        self._assert_proper_thinness(graphs.PathGraph(5), 1)
        self._assert_proper_thinness(graphs.CycleGraph(4), 2)
        # The claw is an interval graph, but not a proper interval graph.
        self._assert_proper_thinness(graphs.ClawGraph(), 2)
        # Its thinness is 2.
        self._assert_proper_thinness(graphs.Grid2dGraph(3, 3), 3)

    def test_vertex_labels(self):
        graph = graphs.ClawGraph()
        graph.relabel(['a', 'b', 'c', 'd'])
        self._assert_proper_thinness(graph, 2)

    def test_same_as_order_enumeration(self):
        set_random_seed(0)
        for n in [5, 6, 7]:
            for density in [0.2, 0.5, 0.8]:
                for _ in range(10):
                    graph = graphs.RandomGNP(n, density)
                    with self.subTest(graph=graph.graph6_string()):
                        self._assert_proper_thinness(graph, proper_thinness_by_order_enumeration(graph))

    def test_same_as_branch_and_bound(self):
        set_random_seed(0)
        for n in [8, 10, 11]:
            for density in [0.1, 0.3, 0.5, 0.7, 0.9]:
                for _ in range(5):
                    graph = graphs.RandomGNP(n, density)
                    with self.subTest(graph=graph.graph6_string()):
                        self._assert_proper_thinness(graph, calculate_proper_thinness(graph))

    def test_upper_bound_is_exclusive(self):
        graph = graphs.ClawGraph()
        self.assertEqual(calculate_proper_thinness_with_dynamic_programming(graph, upper_bound=2), 2)
        self.assertEqual(calculate_proper_thinness_with_dynamic_programming(graph, upper_bound=3), 2)

    def test_max_states(self):
        with self.assertRaises(MemoryError):
            calculate_proper_thinness_with_dynamic_programming(graphs.Grid2dGraph(3, 3), max_states=10)

    def test_too_many_vertices(self):
        with self.assertRaises(ValueError):
            calculate_proper_thinness_with_dynamic_programming(Graph(65))
