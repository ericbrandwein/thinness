import itertools
import unittest

from sage.graphs.graph import Graph
from sage.graphs.graph_generators import graphs
from sage.misc.prandom import shuffle
from sage.misc.randstate import set_random_seed

from proper_thinness.branch_and_bound import calculate_proper_thinness
from thinness.branch_and_bound import calculate_thinness
from thinness.order import thinness_of_order
from thinness.order_enumeration import (
    classes_for_order,
    proper_thinness_by_order_enumeration,
    thinness_by_order_enumeration,
)


class TestOrderEnumeration(unittest.TestCase):
    def test_classes_for_order_is_the_thinness_of_the_order(self):
        set_random_seed(0)
        for n in [5, 7, 9]:
            for density in [0.3, 0.5, 0.8]:
                for _ in range(10):
                    graph = graphs.RandomGNP(n, density)
                    order = list(graph)
                    shuffle(order)
                    with self.subTest(graph=graph.graph6_string(), order=order):
                        self.assertEqual(classes_for_order(graph, order), thinness_of_order(graph, order))

    def test_classes_for_order_is_the_chromatic_number_of_the_conflicts(self):
        set_random_seed(0)
        for n in [5, 7]:
            for density in [0.3, 0.5, 0.8]:
                for _ in range(10):
                    graph = graphs.RandomGNP(n, density)
                    order = list(graph)
                    shuffle(order)
                    for proper in [False, True]:
                        with self.subTest(graph=graph.graph6_string(), order=order, proper=proper):
                            self.assertEqual(
                                classes_for_order(graph, order, proper),
                                _chromatic_number(n, _conflicts(graph, order, proper)),
                            )

    def test_thinness_of_small_graphs(self):
        self.assertEqual(thinness_by_order_enumeration(Graph(1)), 1)
        # Thinness 1 means interval graphs, and C4 is not one.
        self.assertEqual(thinness_by_order_enumeration(graphs.CycleGraph(4)), 2)
        self.assertEqual(thinness_by_order_enumeration(graphs.PathGraph(5)), 1)
        self.assertEqual(proper_thinness_by_order_enumeration(graphs.CycleGraph(4)), 2)
        self.assertEqual(proper_thinness_by_order_enumeration(graphs.ClawGraph()), 2)
        # The complement of 3K2 has thinness 3.
        self.assertEqual(thinness_by_order_enumeration((graphs.CompleteGraph(2) * 3).complement()), 3)

    def test_same_as_branch_and_bound(self):
        set_random_seed(0)
        for n in [5, 6, 7, 8]:
            for density in [0.3, 0.5, 0.8]:
                for _ in range(5):
                    graph = graphs.RandomGNP(n, density)
                    with self.subTest(graph=graph.graph6_string()):
                        self.assertEqual(thinness_by_order_enumeration(graph), calculate_thinness(graph))
                        self.assertEqual(proper_thinness_by_order_enumeration(graph), calculate_proper_thinness(graph))


def _conflicts(graph: Graph, order: list, proper: bool) -> set[frozenset]:
    """The pairs of vertices that can't be in the same class, checked triple by triple."""
    conflicts = set()
    for u, v, w in itertools.combinations(order, 3):
        if graph.has_edge(u, w) and not graph.has_edge(v, w):
            conflicts.add(frozenset((u, v)))
        if proper and graph.has_edge(u, w) and not graph.has_edge(u, v):
            conflicts.add(frozenset((v, w)))
    return conflicts


def _chromatic_number(n: int, conflicts: set[frozenset]) -> int:
    vertices = list(range(n))

    def can_color(colors: dict, index: int, k: int) -> bool:
        if index == len(vertices):
            return True
        vertex = vertices[index]
        for color in range(k):
            if all(colors.get(other) != color for other in vertices[:index] if frozenset((vertex, other)) in conflicts):
                colors[vertex] = color
                if can_color(colors, index + 1, k):
                    return True
                del colors[vertex]
        return False

    return next(k for k in range(1, n + 1) if can_color({}, 0, k))
