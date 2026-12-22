"""Measures how the size of the table of seen states changes the time of the branch and bound (E4).

    python -m experiments.seen_states [--time-limit SECONDS] [--memory-limit GIB] [--output FILE]
    python -m experiments.seen_states --summary [--output FILE]

A few graphs that take the default branch and bound from about one to ten seconds, and
fill up to millions of states, are solved with:

- tables of at most 1000 to 16 million states, storing prefixes of every length. Once the
  table is full, it keeps the states it has and doesn't store new ones.
- the default table, but storing only the prefixes with at most a quarter, a half or three
  quarters of the vertices. For the proper thinness, the search of the thinness that gives
  the lower bound stores every length.

Runs are done one at a time, and those already in the output file are not repeated.
"""
import argparse
import collections
import csv
import functools
import os

from sage.graphs.graph import Graph

from experiments import instances
from experiments.comparison import (
    OK,
    PROPER_THINNESS,
    STATISTICS,
    THINNESS,
    Case,
    Run,
    execute,
    print_result,
    read_rows,
)
from experiments.measurements import check_same_columns, check_same_settings
from experiments.optimizations import mean_ratio, nodes_of, seconds_of
from proper_thinness.branch_and_bound import calculate_proper_thinness
from thinness.branch_and_bound import DEFAULT_MAX_SEEN_ENTRIES, calculate_thinness

DEFAULT_OUTPUT = 'experiments/seen_states.csv'
DEFAULT_TIME_LIMIT = 60
DEFAULT_MEMORY_LIMIT_GIB = 6
COLUMNS = [
    'problem', 'family', 'index', 'n', 'm', 'graph6', 'max_seen_entries', 'prefix_fraction',
    'status', 'value', 'seconds', 'cpu_seconds', *STATISTICS, 'peak_memory_mib', 'memory_limit_gib', 'error',
]
SOLVERS = {THINNESS: calculate_thinness, PROPER_THINNESS: calculate_proper_thinness}
# The family and the name in `experiments/instances.py`.
GRAPHS = {
    THINNESS: [
        (instances.GRID, '9x9'),
        (instances.HYPERCUBE, 'Q5'),
        (instances.CROWN, 'crown-13'),
        (instances.NAMED, 'Klein7RegularGraph'),
        (instances.NAMED, 'EllinghamHorton54Graph'),
        (instances.NAMED, 'BuckyBall'),
    ],
    PROPER_THINNESS: [
        (instances.GRID, '6x6'),
        (instances.NAMED, 'ClebschGraph'),
        (instances.NAMED, 'PappusGraph'),
        (instances.NAMED, 'RobertsonGraph'),
        (instances.NAMED, 'DesarguesGraph'),
        (instances.NAMED, 'FlowerSnark'),
    ],
}
# The most states in the table, and the fraction of the vertices that the longest prefix stored has. The first is the default.
CONFIGURATIONS = [
    (DEFAULT_MAX_SEEN_ENTRIES, 1.0),
    *((entries, 1.0) for entries in (4_000_000, 1_000_000, 100_000, 10_000, 1_000)),
    *((DEFAULT_MAX_SEEN_ENTRIES, fraction) for fraction in (0.75, 0.5, 0.25)),
]


def _solve(graph: Graph, statistics: dict, problem: str, max_seen_entries: int, prefix_fraction: float) -> int:
    return SOLVERS[problem](
        graph,
        max_seen_entries=max_seen_entries,
        max_prefix_length=int(graph.order() * prefix_fraction),
        statistics=statistics,
    )


def configuration_name(max_seen_entries: int, prefix_fraction: float) -> str:
    return f'{max_seen_entries} states, {prefix_fraction:g} of the vertices'


def run(time_limit: float, memory_limit_gib: float, output: str):
    check_same_columns(output, COLUMNS)
    rows = read_rows(output)
    check_same_settings(output, rows, {'memory_limit_gib': memory_limit_gib})
    done = {(row['problem'], row['index'], _configuration(row)) for row in rows}
    is_new_file = not os.path.exists(output)
    with open(output, 'a', newline='') as file:
        writer = csv.DictWriter(file, COLUMNS)
        if is_new_file:
            writer.writeheader()
        for problem, names in GRAPHS.items():
            for family, name in names:
                graph = instances.find(family, name).generate().relabel(inplace=False)
                for max_seen_entries, prefix_fraction in CONFIGURATIONS:
                    if (problem, name, (max_seen_entries, prefix_fraction)) in done:
                        continue

                    def finish(finished: Run, result: dict):
                        writer.writerow({
                            'problem': problem, 'family': family, 'index': name, 'n': graph.order(), 'm': graph.size(),
                            'graph6': graph.graph6_string(), 'max_seen_entries': max_seen_entries,
                            'prefix_fraction': prefix_fraction, 'memory_limit_gib': memory_limit_gib,
                            **result,
                        })
                        file.flush()
                        print_result(finished, result)

                    solver = functools.partial(
                        _solve, problem=problem, max_seen_entries=max_seen_entries, prefix_fraction=prefix_fraction,
                    )
                    case = Case(family, None, graph.order(), name, graph)
                    to_do = Run(problem, configuration_name(max_seen_entries, prefix_fraction), case, solver)
                    execute([to_do], time_limit, 1, memory_limit_gib, finish)
    summarize(output)


def rows_by_graph(rows: list[dict], problem: str) -> list[dict[str, dict]]:
    """For each graph, its row for each configuration, by the name of the configuration."""
    by_graph = collections.defaultdict(dict)
    for row in rows:
        if row['problem'] == problem:
            by_graph[row['index']][configuration_name(*_configuration(row))] = row
    return list(by_graph.values())


def summarize(output: str):
    rows = read_rows(output)
    default = configuration_name(*CONFIGURATIONS[0])
    for problem in GRAPHS:
        by_configuration = rows_by_graph(rows, problem)
        if not by_configuration:
            continue
        different = [
            graph for graph in by_configuration if len({row['value'] for row in graph.values() if row['status'] == OK}) > 1
        ]
        print(f'\n{problem}: {len(by_configuration)} graphs, {len(different)} with different values')
        print('Relative to the default, on the graphs both solve:')
        print('\t'.join(['configuration', 'solved', 'time', 'nodes']))
        for configuration in CONFIGURATIONS:
            name = configuration_name(*configuration)
            ratios = [mean_ratio(by_configuration, name, default, measure, 0) for measure in (seconds_of, nodes_of)]
            solved = sum(name in graph and graph[name]['status'] == OK for graph in by_configuration)
            print('\t'.join([name, str(solved), *('-' if ratio is None else f'{ratio:.2f}x' for ratio in ratios)]))


def _configuration(row: dict) -> tuple[int, float]:
    return int(row['max_seen_entries']), float(row['prefix_fraction'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--time-limit', type=float, default=DEFAULT_TIME_LIMIT)
    parser.add_argument('--memory-limit', type=float, default=DEFAULT_MEMORY_LIMIT_GIB, help='GiB that each run can allocate')
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    parser.add_argument('--summary', action='store_true', help='only print the summary of the output file')
    arguments = parser.parse_args()
    if arguments.summary:
        summarize(arguments.output)
    else:
        run(arguments.time_limit, arguments.memory_limit, arguments.output)
