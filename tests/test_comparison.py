import os
import signal
import time
import unittest

from cysignals.alarm import AlarmInterrupt
from sage.graphs.graph_generators import graphs
from z3 import Z3Exception

from experiments.comparison import (
    BOUNDS,
    BRANCH_AND_BOUND,
    ERROR,
    MEMORY,
    METHODS,
    PROPER_THINNESS,
    RANDOM,
    THINNESS,
    TIMEOUT,
    VARIANTS,
    Case,
    Run,
    execute,
    solve,
)
from proper_thinness.branch_and_bound import calculate_proper_thinness
from proper_thinness.optimizations import DEFAULT_OPTIMIZATIONS, Optimization


class TestVariants(unittest.TestCase):
    def test_variants_only_run_when_asked(self):
        for problem in METHODS:
            self.assertFalse(METHODS[problem].keys() & VARIANTS[problem].keys())

    def test_only_the_default_optimizations_have_variants(self):
        self.assertIn(f'{BRANCH_AND_BOUND}-without-SEEN_STATES', VARIANTS[THINNESS])
        self.assertNotIn(f'{BRANCH_AND_BOUND}-without-VERTEX_SEPARATION_BOUND', VARIANTS[THINNESS])

    def test_same_value_as_the_default(self):
        graph = graphs.Grid2dGraph(3, 4).relabel(inplace=False)
        for problem in METHODS:
            expected = METHODS[problem][BRANCH_AND_BOUND](graph, {})
            for name, solve in VARIANTS[problem].items():
                with self.subTest(problem=problem, variant=name):
                    self.assertEqual(solve(graph, {}), expected)

    def test_variant_disables_its_optimization(self):
        graph = graphs.Grid2dGraph(3, 4).relabel(inplace=False)
        for optimization in Optimization:
            with self.subTest(optimization=optimization.name):
                expected, actual = {}, {}
                calculate_proper_thinness(graph, optimizations=DEFAULT_OPTIMIZATIONS & ~optimization, statistics=expected)
                VARIANTS[PROPER_THINNESS][f'{BRANCH_AND_BOUND}-without-{optimization.name}'](graph, actual)
                self.assertEqual(actual, expected)


class TestSolve(unittest.TestCase):
    def test_alarm_wrapped_in_another_exception_is_a_timeout(self):
        def wrap_alarm(graph, statistics):
            try:
                while True:
                    pass
            except AlarmInterrupt as interrupt:
                raise ValueError('wrapped') from interrupt

        self.assertEqual(solve(wrap_alarm, graphs.PetersenGraph(), 0.1)['status'], TIMEOUT)

    def test_other_exceptions_are_not_timeouts(self):
        def fail(graph, statistics):
            raise ValueError('failed')

        with self.assertRaises(ValueError):
            solve(fail, graphs.PetersenGraph(), 10)


    def test_z3_without_memory(self):
        def fail(graph, statistics):
            raise Z3Exception(b'out of memory')

        self.assertEqual(solve(fail, graphs.PetersenGraph(), 10)['status'], MEMORY)


class TestExecute(unittest.TestCase):
    def test_crash_after_the_time_limit_is_a_timeout(self):
        def crash_when_interrupted(graph, statistics):
            try:
                while True:
                    time.sleep(0.01)
            except AlarmInterrupt:
                os.kill(os.getpid(), signal.SIGKILL)

        result = self._execute(crash_when_interrupted, 0.2)
        self.assertEqual(result['status'], TIMEOUT)
        self.assertIn('exited with code', result['error'])

    def test_crash_before_the_time_limit_is_an_error(self):
        result = self._execute(lambda graph, statistics: os.kill(os.getpid(), signal.SIGKILL), 60)
        self.assertEqual(result['status'], ERROR)

    @staticmethod
    def _execute(solver, time_limit: float) -> dict:
        case = Case(RANDOM, 0.5, 10, 0, graphs.PetersenGraph())
        results = []
        execute([Run(THINNESS, BRANCH_AND_BOUND, case, solver)], time_limit, 1, 1, lambda run, result: results.append(result))
        [result] = results
        return result


class TestBounds(unittest.TestCase):
    def test_bounds(self):
        disconnected = (graphs.CycleGraph(5) + graphs.PathGraph(3) + graphs.CompleteGraph(1)).relabel(inplace=False)
        for graph in [graphs.PetersenGraph(), graphs.CompleteBipartiteGraph(3, 4), disconnected, graphs.EmptyGraph() + graphs.CompleteGraph(1)]:
            for problem, bounds in BOUNDS.items():
                value = METHODS[problem][BRANCH_AND_BOUND](graph, {})
                for name, bound in bounds.items():
                    with self.subTest(graph=graph, bound=name):
                        self.assertGreaterEqual(bound(graph, {}), value)
