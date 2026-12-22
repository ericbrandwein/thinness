import itertools
import unittest

from experiments import instances
from experiments.comparison import BRANCH_AND_BOUND, METHODS, OK, generate_cases, wrong_values
from experiments.instances import PROPER_THINNESS, THINNESS


class TestInstances(unittest.TestCase):
    def test_names_are_unique_and_sizes_increase(self):
        for name, family in instances.FAMILIES.items():
            with self.subTest(family=name):
                names = [instance.name for instance in family.instances]
                self.assertEqual(len(set(names)), len(names))
                sizes = [instance.generate().order() for instance in family.instances]
                self.assertEqual(sizes, sorted(sizes))

    def test_graphs_of_nested_families_are_induced_subgraphs_of_the_next_ones(self):
        for name, family in instances.FAMILIES.items():
            if not family.is_nested:
                continue
            for smaller, larger in itertools.pairwise(family.instances[:4]):
                with self.subTest(family=name, graph=larger.name):
                    self.assertIsNotNone(larger.generate().subgraph_search(smaller.generate(), induced=True))

    def test_named_graphs_are_connected_and_have_no_repeated_graphs(self):
        graphs = [instance.generate() for family in instances.FAMILIES.values() for instance in family.instances]
        self.assertTrue(all(graph.is_connected() for graph in graphs))
        canonical = [graph.canonical_label().graph6_string() for graph in graphs if graph.order() <= 62]
        repeated = {graph for graph in canonical if canonical.count(graph) > 1}
        # The 2x2 grid, the complement of 2K2 and the square Q2 are the cycle with 4 vertices, and the crown with 4 vertices per side is Q3.
        self.assertEqual({len(graph) for graph in repeated}, {2, 6})

    def test_branch_and_bound_finds_the_known_values(self):
        checked = 0
        for name, family in instances.FAMILIES.items():
            for instance in family.instances:
                graph = instance.generate().relabel(inplace=False)
                if graph.order() > 16:
                    continue
                for problem, known_value in instance.known_values.items():
                    with self.subTest(graph=instance.name, problem=problem):
                        self.assertEqual(METHODS[problem][BRANCH_AND_BOUND](graph, {}), known_value)
                    checked += 1
        self.assertGreater(checked, 20)

    def test_wrong_values_are_reported(self):
        def key_and_rows(name, value):
            return (THINNESS, instances.GRID, '', '9', name), {BRANCH_AND_BOUND: {'status': OK, 'value': value}}

        by_graph = dict([key_and_rows('3x3', '2'), key_and_rows('4x4', '2'), key_and_rows('9x9', '2')])
        self.assertEqual(
            [(key[4], value, known) for key, _, value, known in wrong_values(THINNESS, by_graph, list(by_graph))], [('4x4', 2, 3)],
        )

    def test_cases_have_the_names_of_the_instances(self):
        cases = list(generate_cases(PROPER_THINNESS, [instances.MYCIELSKI], 1, None, ''))
        self.assertEqual([(case.index, case.size) for case in cases], [('M3', 5), ('M4', 11), ('M5', 23), ('M6', 47)])
