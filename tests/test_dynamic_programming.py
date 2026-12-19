import unittest

from sage.graphs.graph import Graph
from sage.graphs.graph_generators import graphs
from sage.misc.randstate import set_random_seed

from thinness.branch_and_bound import calculate_thinness
from thinness.dynamic_programming import calculate_thinness_with_dynamic_programming
from thinness.dynamic_programming_64 import (
    calculate_thinness_with_dynamic_programming as calculate_thinness_with_dynamic_programming_64,
)
from thinness.z3 import Z3ThinnessSolver


class TestDynamicProgramming(unittest.TestCase):
    calculate = staticmethod(calculate_thinness_with_dynamic_programming)

    def _assert_thinness_of_graph(self, graph: Graph, expected_thinness: int):
        actual_thinness = self.calculate(graph)
        self.assertEqual(actual_thinness, expected_thinness)

    def test_K1(self):
        self._assert_thinness_of_graph(Graph(1), 1)

    def test_K2(self):
        self._assert_thinness_of_graph(graphs.CompleteGraph(2), 1)

    def test_thinness_of_independent_graph(self):
        self._assert_thinness_of_graph(Graph(5), 1)
        
    def test_thinness_of_K3(self):
        self._assert_thinness_of_graph(graphs.CompleteGraph(3), 1)
    
    def test_thinness_of_cycle(self):
        self._assert_thinness_of_graph(graphs.CycleGraph(4), 2)

    def test_thinness_of_random_graphs(self):
        set_random_seed(0)
        n = 5
        solver = Z3ThinnessSolver(n)
        for _ in range(100):
            graph = graphs.RandomGNP(n, 0.5)
            thinness = solver.solve(graph).thinness
            with self.subTest(graph=graph.graph6_string()):
                self._assert_thinness_of_graph(graph, thinness)


class TestDynamicProgramming64(TestDynamicProgramming):
    calculate = staticmethod(calculate_thinness_with_dynamic_programming_64)

    def test_same_as_branch_and_bound(self):
        set_random_seed(0)
        for n in [6, 8, 10, 12]:
            for density in [0.1, 0.3, 0.5, 0.7, 0.9]:
                for _ in range(5):
                    graph = graphs.RandomGNP(n, density)
                    with self.subTest(graph=graph.graph6_string()):
                        self._assert_thinness_of_graph(graph, calculate_thinness(graph))

    def test_same_as_python_dynamic_programming(self):
        set_random_seed(0)
        for density in [0.2, 0.5, 0.8]:
            for _ in range(5):
                graph = graphs.RandomGNP(8, density)
                with self.subTest(graph=graph.graph6_string()):
                    self._assert_thinness_of_graph(graph, calculate_thinness_with_dynamic_programming(graph))

    def test_vertex_labels(self):
        graph = graphs.CycleGraph(4)
        graph.relabel(['a', 'b', 'c', 'd'])
        self._assert_thinness_of_graph(graph, 2)

    def test_empty_graph(self):
        self._assert_thinness_of_graph(Graph(0), 0)

    def test_complement_of_matching(self):
        # The complement of tK2 has thinness t.
        for t in [2, 3, 4]:
            with self.subTest(t=t):
                self._assert_thinness_of_graph((graphs.CompleteGraph(2) * t).complement(), t)

    def test_upper_bound_is_exclusive(self):
        graph = (graphs.CompleteGraph(2) * 3).complement()
        self.assertEqual(self.calculate(graph, upper_bound=3), 3)
        self.assertEqual(self.calculate(graph, upper_bound=2), 2)
        self.assertEqual(self.calculate(graph, upper_bound=4), 3)

    def test_max_states(self):
        graph = (graphs.CompleteGraph(2) * 4).complement()
        with self.assertRaises(MemoryError):
            self.calculate(graph, max_states=10)

    def test_too_many_vertices(self):
        with self.assertRaises(ValueError):
            self.calculate(Graph(65))
