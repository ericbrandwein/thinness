import multiprocessing
import os
import random
import tempfile
import unittest

from cysignals.alarm import AlarmInterrupt, alarm, cancel_alarm
from sage.graphs.graph_generators import graphs
from sage.misc.randstate import set_random_seed

from experiments.comparison import _limit_memory
from experiments.measurements import UnsolvedSizes, check_same_columns, check_same_settings
from proper_thinness.branch_and_bound import calculate_proper_thinness
from proper_thinness.optimizations import DEFAULT_OPTIMIZATIONS, Optimization
from thinness.branch_and_bound import calculate_thinness


def _search_with_little_memory(connection):
    """Sends the statistics of two seconds of a search that needs millions of states, with room for about 200,000."""
    _limit_memory(0.05)
    statistics = {}
    try:
        alarm(2)
        calculate_thinness(graphs.CubeGraph(5), statistics=statistics)
    except AlarmInterrupt:
        pass
    connection.send(statistics)


def _interrupt_many_searches():
    """Interrupts searches at many different points while their table of seen states grows."""
    # Without this, the crash handler runs gdb and writes a log.
    os.environ['CYSIGNALS_CRASH_QUIET'] = 'yes'
    delays = random.Random(0)
    set_random_seed(3)
    graph = graphs.RandomGNP(26, 0.3)
    # Without the bounds, it starts filling the table right away.
    optimizations = DEFAULT_OPTIMIZATIONS & ~Optimization.HEURISTIC_UPPER_BOUND & ~Optimization.THINNESS_LOWER_BOUND
    for _ in range(400):
        try:
            alarm(delays.uniform(0.001, 0.03))
            calculate_proper_thinness(graph, optimizations=optimizations)
        except AlarmInterrupt:
            pass
        cancel_alarm()


class TestStatistics(unittest.TestCase):
    def test_seen_states(self):
        statistics = {}
        calculate_proper_thinness(graphs.Grid2dGraph(4, 4), statistics=statistics)
        self.assertGreater(statistics['seen_states'], 0)
        self.assertGreater(statistics['thinness_seen_states'], 0)

    def test_seen_states_are_at_most_the_maximum(self):
        for calculate in [calculate_thinness, calculate_proper_thinness]:
            statistics = {}
            calculate(graphs.Grid2dGraph(4, 4), max_seen_entries=50, statistics=statistics)
            self.assertEqual(statistics['seen_states'], 50)
            # The maximum also applies to the search of the thinness.
            self.assertLessEqual(statistics.get('thinness_seen_states', 0), 50)

    def test_statistics_of_an_interrupted_search(self):
        for calculate, nodes in [(calculate_thinness, 'nodes'), (calculate_proper_thinness, 'thinness_nodes')]:
            statistics = {}
            with self.assertRaises(AlarmInterrupt):
                alarm(0.5)
                calculate(graphs.CubeGraph(6), statistics=statistics)
            cancel_alarm()
            self.assertGreater(statistics[nodes], 1000)

    def test_interrupting_a_search_while_its_table_grows(self):
        process = multiprocessing.get_context('fork').Process(target=_interrupt_many_searches)
        process.start()
        process.join()
        self.assertEqual(process.exitcode, 0)

    def test_search_goes_on_without_memory_for_more_states(self):
        context = multiprocessing.get_context('fork')
        receiving, sending = context.Pipe(duplex=False)
        process = context.Process(target=_search_with_little_memory, args=(sending,))
        process.start()
        sending.close()
        statistics = receiving.recv()
        process.join()
        self.assertLess(statistics['seen_states'], 500_000)
        # It only searches this many nodes if it stops trying to get memory for each new state.
        self.assertGreater(statistics['nodes'], 5 * statistics['seen_states'])


class TestUnsolvedSizes(unittest.TestCase):
    def setUp(self):
        self.runs = [(series, size) for series in ['first', 'second'] for size in [6, 8, 10] for _ in range(3)]
        self.unsolved_sizes = UnsolvedSizes(self.runs)

    def _skipped(self) -> set:
        return {run for run in self.runs if self.unsolved_sizes.is_skipped(*run)}

    def test_a_few_hard_graphs_do_not_skip_the_larger_sizes(self):
        self.unsolved_sizes.record('first', 6)
        self.unsolved_sizes.record('first', 8)
        self.assertEqual(self._skipped(), set())

    def test_half_of_the_graphs_skip_the_larger_sizes_of_the_same_series(self):
        self.unsolved_sizes.record('first', 8)
        self.unsolved_sizes.record('first', 8)
        self.assertEqual(self._skipped(), {('first', 10)})


class TestOutputChecks(unittest.TestCase):
    def test_other_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'output.csv')
            check_same_columns(path, ['a', 'b'])
            with open(path, 'w', newline='') as file:
                file.write('a,b\r\n1,2\r\n')
            check_same_columns(path, ['a', 'b'])
            with self.assertRaises(SystemExit):
                check_same_columns(path, ['a', 'b', 'c'])

    def test_other_settings(self):
        rows = [{'limit': '2'}, {'limit': ''}, {'limit': '2.0'}]
        check_same_settings('output.csv', rows, {'limit': 2})
        with self.assertRaises(SystemExit):
            check_same_settings('output.csv', rows, {'limit': 1.5})
