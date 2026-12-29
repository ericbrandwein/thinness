"""Checks the solutions of the branch and bound on the graphs it solved in the other experiments.

    python -m experiments.certificates [--inputs FILE ...] [--time-limit SECONDS]
        [--memory-limit GIB] [--jobs N] [--output FILE]

The other experiments only record the values. This solves again each graph that the branch
and bound solved in the input files, which are outputs of `experiments/comparison.py` and
`experiments/optimizations.py`, now asking for the order and the partition. It checks that
they are consistent, or strongly consistent for the proper thinness, and that they have as
many classes as the value recorded. This proves that the value is an upper bound. That
there is no better solution is only supported by the agreement with the other methods.

The times aren't recorded, so it can run with several --jobs. The limit of time is longer
than that of the experiments for that reason. Graphs already in the output are not checked
again, except for those that weren't solved this time.
"""
import argparse
import csv
import os
from collections.abc import Callable, Iterable

from sage.graphs.graph import Graph

import proper_thinness.verify
import thinness.verify
from experiments import comparison, optimizations
from experiments.comparison import BRANCH_AND_BOUND, OK, PROPER_THINNESS, THINNESS, Case, Run, execute, read_rows
from proper_thinness.branch_and_bound import calculate_proper_thinness
from thinness.branch_and_bound import calculate_thinness

DEFAULT_OUTPUT = 'experiments/certificates.csv'
DEFAULT_TIME_LIMIT = 180
DEFAULT_JOBS = 4
COLUMNS = ['problem', 'family', 'series', 'index', 'n', 'graph6', 'expected', 'value', 'status', 'error']


class InvalidSolution(Exception):
    pass


def certified(calculate: Callable, verify: Callable) -> Callable[[Graph, dict], int]:
    """A method that returns the number of classes of the solution of `calculate`, if `verify` accepts it."""
    def solve(graph: Graph, statistics: dict) -> int:
        solution = calculate(graph, certificate=True)
        if not verify(graph, solution):
            raise InvalidSolution(str(solution))
        return len(solution.partition)
    return solve


SOLVERS = {
    THINNESS: certified(calculate_thinness, thinness.verify.verify_solution),
    PROPER_THINNESS: certified(calculate_proper_thinness, proper_thinness.verify.verify_solution),
}


def solved_graphs(rows: Iterable[dict]) -> dict[tuple[str, str], dict]:
    """The first row of each problem and graph that the default branch and bound solved."""
    solved = {}
    for row in rows:
        is_default = row.get('method') == BRANCH_AND_BOUND or row.get('configuration') == optimizations.DEFAULT
        if is_default and row['status'] == OK:
            solved.setdefault((row['problem'], row['graph6']), row)
    return solved


def run(inputs: list[str], time_limit: float, memory_limit_gib: float, jobs: int, output: str):
    expected = solved_graphs(row for path in inputs for row in read_rows(path))
    checked = {(row['problem'], row['graph6']) for row in read_rows(output) if row['status'] == OK}
    runs = [
        Run(problem, 'certificate', Case(row['family'], row['series'], int(row['n']), row['index'], Graph(graph6)), SOLVERS[problem])
        for (problem, graph6), row in expected.items()
        if (problem, graph6) not in checked
    ]
    print(f'{len(expected)} graphs solved, {len(runs)} to check', flush=True)

    is_new_file = not os.path.exists(output)
    with open(output, 'a', newline='') as file:
        writer = csv.DictWriter(file, COLUMNS)
        if is_new_file:
            writer.writeheader()

        def finish(finished: Run, result: dict):
            graph6 = finished.case.graph.graph6_string()
            row = expected[finished.problem, graph6]
            writer.writerow({
                **{column: row[column] for column in ('problem', 'family', 'series', 'index', 'n', 'graph6')},
                'expected': row['value'],
                **{column: result.get(column, '') for column in ('value', 'status', 'error')},
            })
            file.flush()

        execute(runs, time_limit, jobs, memory_limit_gib, finish)
    summarize(output)


def summarize(output: str) -> int:
    """Prints the graphs with a wrong solution, and returns how many there are."""
    # The last time that each graph was checked.
    rows = {(row['problem'], row['graph6']): row for row in read_rows(output)}.values()
    wrong = [row for row in rows if row['status'] == OK and row['value'] != row['expected'] or 'InvalidSolution' in row['error']]
    not_solved = [row for row in rows if row['status'] != OK and row not in wrong]
    print(f'{len(rows) - len(wrong) - len(not_solved)} correct solutions, {len(wrong)} wrong, {len(not_solved)} not solved this time')
    for row in [*wrong, *not_solved]:
        print(f"  {row['problem']} {row['family']} {row['series']} {row['index']} n={row['n']}: expected {row['expected']}, "
              f"{row['status']} {row['value']} {row['error']}")
    return len(wrong)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--inputs', nargs='+', default=[optimizations.DEFAULT_OUTPUT, comparison.DEFAULT_OUTPUT, comparison.ROME_OUTPUT])
    parser.add_argument('--time-limit', type=float, default=DEFAULT_TIME_LIMIT)
    parser.add_argument('--memory-limit', type=float, default=comparison.DEFAULT_MEMORY_LIMIT_GIB, help='GiB that each run can allocate')
    parser.add_argument('--jobs', type=int, default=DEFAULT_JOBS)
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    run(arguments.inputs, arguments.time_limit, arguments.memory_limit, arguments.jobs, arguments.output)
