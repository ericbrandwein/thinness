import lzma
import os
import tempfile
import unittest

from experiments.comparison import BRANCH_AND_BOUND, DYNAMIC_PROGRAMMING, METHODS, RANDOM, ROME
from experiments.figures import (
    METHOD_NAMES,
    RULE_NAMES,
    _quartiles,
    instance_figures,
    minimal_graph_figures,
    median_seconds,
    optimization_figures,
    random_graph_figures,
    rome_figures,
    write_figures,
)
from experiments.optimizations import DEFAULT, OPTIMIZATIONS, configurations, mean_ratio


def solved(seconds: float, **columns) -> dict:
    return {
        'status': 'ok', 'seconds': str(seconds), 'nodes': '10', 'thinness_nodes': '', 'seen_states': '5',
        'thinness_seen_states': '', 'peak_memory_mib': '1.5', **columns,
    }


def not_solved(status: str = 'timeout', **columns) -> dict:
    return {**solved(1, **columns), 'status': status, 'seconds': '', 'nodes': '', 'peak_memory_mib': ''}


class TestMeasures(unittest.TestCase):
    def test_median_counts_graphs_not_solved_as_the_slowest(self):
        self.assertEqual(median_seconds([solved(1), solved(3), not_solved()]), 3)
        self.assertEqual(median_seconds([not_solved('memory'), solved(1), solved(2), solved(4), not_solved('skipped')]), 4)

    def test_no_median_if_at_most_half_are_solved(self):
        self.assertIsNone(median_seconds([]))
        self.assertIsNone(median_seconds([solved(1), not_solved()]))

    def test_quartiles(self):
        self.assertEqual(_quartiles([5, 1, 4, 2, 3]), [1, 2, 3, 4, 5])

    def test_mean_ratio_only_uses_graphs_both_solve(self):
        graphs = [
            {'a': solved(2), 'b': solved(1)},
            {'a': solved(8), 'b': solved(1)},
            {'a': solved(100), 'b': not_solved()},
            {'a': solved(0.002), 'b': solved(0.001)},
            {'b': solved(1)},
        ]
        self.assertAlmostEqual(mean_ratio(graphs, 'a', 'b', lambda row: float(row['seconds']), 0.01), 4)
        self.assertIsNone(mean_ratio(graphs, 'a', 'c', lambda row: float(row['seconds']), 0.01))


class TestFigures(unittest.TestCase):
    def test_every_method_and_rule_has_a_name(self):
        for problem in METHODS:
            self.assertCountEqual(METHOD_NAMES, METHODS[problem])
            self.assertCountEqual(RULE_NAMES[problem], [rule.name for rule in OPTIMIZATIONS[problem].Optimization])

    def test_no_figures_without_rows(self):
        self.assertEqual(random_graph_figures([], 60) + instance_figures([], 60) + rome_figures([], 60) + optimization_figures([]), [])

    def test_random_graphs(self):
        rows = [
            {**row, 'problem': 'thinness', 'family': RANDOM, 'series': str(density / 10), 'size': str(size), 'index': '0', 'method': method}
            for density in range(1, 10)
            for size in (6, 8)
            for method, row in ((BRANCH_AND_BOUND, solved(0.5)), (DYNAMIC_PROGRAMMING, solved(2) if size == 6 else not_solved('memory')))
        ]
        figures = {figure.name: figure.content for figure in random_graph_figures(rows, 60)}
        self.assertIn('8 & 100 & 0.500 & 0 & -- ', figures['thinness-methods-table'])
        self.assertIn('(6,2) (8,nan)', figures['thinness-time-by-size'])
        self.assertIn('$n = 6$', figures['thinness-time-by-density'])
        self.assertIn('Thinness, $n = 8$', figures['branch-and-bound-time-by-density'])

    def test_rules_one_at_a_time_need_every_step(self):
        rows = [
            {**solved(1), 'problem': 'thinness', 'family': 'grid', 'series': '', 'size': '4', 'index': '0', 'configuration': name}
            for name, _ in configurations('thinness')
        ]
        name = 'thinness-rules-one-at-a-time-table'
        self.assertIn(name, [figure.name for figure in optimization_figures(rows)])
        incomplete = [row for row in rows if row['configuration'] != 'up to SEEN_STATES']
        self.assertNotIn(name, [figure.name for figure in optimization_figures(incomplete)])
        self.assertIn(DEFAULT, [row['configuration'] for row in incomplete])

    def test_instances(self):
        def row(family, name, method, result):
            return {**result, 'problem': 'thinness', 'family': family, 'series': '', 'index': name, 'n': '36', 'm': '60', 'value': '4', 'method': method}

        figures = {figure.name: figure.content for figure in instance_figures([
            row('grid', '6x6', BRANCH_AND_BOUND, solved(0.5)),
            row('grid', '6x6', DYNAMIC_PROGRAMMING, not_solved('memory')),
            row('grid', '7x7', DYNAMIC_PROGRAMMING, not_solved('skipped')),
            row('named', 'WellsGraph', BRANCH_AND_BOUND, not_solved()),
        ], 60)}
        table = figures['thinness-instances-table']
        self.assertIn(r'$6 \times 6$ grid & 36 & 60 & 4 & 0.500 & MO & 3\,647.89 & 244.20 \\', table)
        self.assertIn(r'$7 \times 7$ grid & 36 & 60 & -- & -- & -- &  &  \\', table)
        self.assertIn(r'Wells & 36 & 60 & -- & TO \\', figures['named-graphs-table-1'])

    def test_minimal_graphs(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(minimal_graph_figures(directory), [])
            # The cycle with 4 vertices, and the claw and two graphs with 5 vertices, one of the lists compressed.
            with open(os.path.join(directory, 'thinness-2.csv'), 'w') as file:
                file.write('graph6\nC]\n')
            with lzma.open(os.path.join(directory, 'proper-thinness-2.csv.xz'), 'wt') as file:
                file.write('graph6\nCF\nDUW\nDDW\n')
            table, = minimal_graph_figures(directory)
        self.assertIn(r'4 & 6 & 1 & 1 \\', table.content)
        self.assertIn(r'5 & 21 & 0 & 2 \\', table.content)
        self.assertIn(r'Total &  & 1 & 3 \\', table.content)

    def test_write_figures(self):
        rows = [
            {**row, 'problem': 'thinness', 'family': ROME, 'series': '', 'size': '10', 'n': '10', 'm': str(m), 'index': str(m),
             'graph6': str(m), 'method': BRANCH_AND_BOUND}
            for m, row in ((9, solved(1)), (12, solved(2)), (15, not_solved()))
        ]
        with tempfile.TemporaryDirectory() as directory:
            write_figures(rome_figures(rows, 60), directory)
            self.assertCountEqual(
                os.listdir(directory), ['setup.tex', 'preview.tex', 'rome-table.tex', 'rome-times.tex'],
            )
            with open(os.path.join(directory, 'rome-table.tex')) as file:
                self.assertIn(r'10--19 & 3 & 2 & 67 & 2.0 \\', file.read())
