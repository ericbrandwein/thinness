import unittest

from sage.graphs.graph import Graph

from thinness.branch_and_bound import calculate_thinness
from thinness.z3_backtracking import CONNECTED_GRAPHS_BY_ORDER, solve_graphs


class TestZ3Backtracking(unittest.TestCase):
    def test_each_graph_is_solved_once(self):
        solved_graphs = [graph for graph in solve_graphs(4) if graph.thinness is not None]
        self.assertEqual(len(solved_graphs), CONNECTED_GRAPHS_BY_ORDER[4])
        for solved_graph in solved_graphs:
            with self.subTest(graph=solved_graph.canonical_label):
                self.assertEqual(calculate_thinness(Graph(solved_graph.canonical_label)), solved_graph.thinness)
