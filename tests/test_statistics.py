import multiprocessing
import os
import tempfile
import unittest

from cysignals.alarm import AlarmInterrupt, alarm, cancel_alarm
from sage.graphs.graph_generators import graphs

from experiments.comparison import _limit_memory
from experiments.measurements import check_same_columns, check_same_settings
from proper_thinness.branch_and_bound import calculate_proper_thinness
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
