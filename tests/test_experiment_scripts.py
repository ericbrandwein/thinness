import csv
import os
import tempfile
import unittest
from unittest import mock

from sage.graphs.graph_generators import graphs

import thinness.verify
from experiments import bounds, certificates, instances, seen_states
from experiments.comparison import BRANCH_AND_BOUND, HEURISTIC, METHODS, PROPER_THINNESS, THINNESS, VERTEX_SEPARATION, read_rows
from experiments.figures import BOUND_NAMES, bound_figures, seen_states_figures
from thinness.consistent_solution import ConsistentSolution


class TestBounds(unittest.TestCase):
    ROWS = [
        {'problem': problem, 'family': 'random', 'series': '0.1', 'index': index, 'graph6': index, 'method': method, 'status': status, 'value': value}
        for index, problem, method, status, value in [
            ('0', THINNESS, BRANCH_AND_BOUND, 'ok', '2'),
            ('0', THINNESS, VERTEX_SEPARATION, 'ok', '5'),
            ('0', PROPER_THINNESS, BRANCH_AND_BOUND, 'ok', '3'),
            ('0', PROPER_THINNESS, HEURISTIC, 'ok', '3'),
            ('1', THINNESS, BRANCH_AND_BOUND, 'ok', '2'),
            ('1', THINNESS, VERTEX_SEPARATION, 'ok', '2'),
            ('1', PROPER_THINNESS, BRANCH_AND_BOUND, 'timeout', ''),
            ('1', PROPER_THINNESS, HEURISTIC, 'ok', '4'),
        ]
    ]

    def test_gaps(self):
        gaps = bounds.gaps_by_group(self.ROWS)['random', '0.1']
        self.assertEqual([gaps[name].differences for name in bounds.BOUNDS], [[3, 0], [1], [0]])
        first = gaps['vertex separation, thinness']
        self.assertEqual((first.equal_percentage, first.average), (50, 1.5))

    def test_table(self):
        self.assertEqual(len(BOUND_NAMES), len(bounds.BOUNDS))
        table, = bound_figures(self.ROWS)
        self.assertIn(r'$G(n, p)$, $p = 0.1$ & 2 & 50 & 1.50 & 3 & 1 & 0 & 1.00 & 1 & 1 & 100 & 0.00 & 0 \\', table.content)
        only_exact = [row for row in self.ROWS if row['method'] == BRANCH_AND_BOUND]
        self.assertEqual(bound_figures(only_exact), [])


class TestCertificates(unittest.TestCase):
    def _run(self, rows: list[dict], directory: str) -> list[dict]:
        source, output = os.path.join(directory, 'input.csv'), os.path.join(directory, 'output.csv')
        with open(source, 'w', newline='') as file:
            writer = csv.DictWriter(file, rows[0])
            writer.writeheader()
            writer.writerows(rows)
        certificates.run([source], 30, 1, 1, output)
        return read_rows(output)

    def test_checks_the_graphs_solved_and_their_values(self):
        grid = graphs.Grid2dGraph(3, 3).relabel(inplace=False).graph6_string()
        row = {'problem': THINNESS, 'family': 'grid', 'series': '', 'index': '3x3', 'n': '9', 'graph6': grid, 'method': BRANCH_AND_BOUND}
        cycle = graphs.CycleGraph(5).graph6_string()
        rows = [
            {**row, 'status': 'ok', 'value': '2'},
            {**row, 'status': 'ok', 'value': '3', 'problem': PROPER_THINNESS},
            {**row, 'status': 'ok', 'value': '7', 'graph6': cycle, 'n': '5'},
            {**row, 'status': 'timeout', 'value': '', 'graph6': graphs.PathGraph(4).graph6_string()},
            {**row, 'status': 'ok', 'value': '2', 'graph6': graphs.PathGraph(5).graph6_string(), 'method': 'z3'},
        ]
        with tempfile.TemporaryDirectory() as directory:
            checked = self._run(rows, directory)
            self.assertEqual([(row['expected'], row['value']) for row in checked], [('2', '2'), ('3', '3'), ('7', '2')])
            self.assertEqual(certificates.summarize(os.path.join(directory, 'output.csv')), 1)
            # Nothing is checked twice.
            self.assertEqual(len(self._run(rows, directory)), 3)

    def test_rejects_an_invalid_solution(self):
        def everything_in_one_class(graph, certificate):
            return ConsistentSolution(list(graph), [set(graph)])

        solve = certificates.certified(everything_in_one_class, thinness.verify.verify_solution)
        self.assertEqual(solve(graphs.CompleteGraph(4), {}), 1)
        with self.assertRaises(certificates.InvalidSolution):
            solve(graphs.CycleGraph(5), {})


class TestSeenStates(unittest.TestCase):
    def test_graphs_exist(self):
        for problem, names in seen_states.GRAPHS.items():
            self.assertIn(problem, METHODS)
            for family, name in names:
                self.assertEqual(instances.find(family, name).name, name)

    def test_run_and_resume(self):
        small = {THINNESS: [(instances.GRID, '4x5')], PROPER_THINNESS: [(instances.GRID, '4x4')]}
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(seen_states, 'GRAPHS', small):
            output = os.path.join(directory, 'seen_states.csv')
            for _ in range(2):
                seen_states.run(30, 1, output)
                rows = read_rows(output)
                self.assertEqual(len(rows), 2 * len(seen_states.CONFIGURATIONS))
            self.assertEqual({(row['problem'], row['value']) for row in rows}, {(THINNESS, '3'), (PROPER_THINNESS, '3')})
            table, = seen_states_figures(rows)
            self.assertIn(r'16\,000\,000 & 1 & 1 & 1.00 & 1.00 & ', table.content)

    def test_smaller_tables_store_fewer_states(self):
        graph = instances.find(instances.GRID, '7x7').generate().relabel(inplace=False)
        nodes = []
        for entries in (1_000_000, 100):
            statistics = {}
            self.assertEqual(seen_states._solve(graph, statistics, THINNESS, entries, 1.0), 4)
            self.assertLessEqual(statistics['seen_states'], entries)
            nodes.append(statistics['nodes'])
        self.assertLess(*nodes)
