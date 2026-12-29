"""Compares the exact methods for thinness and proper thinness on the same graphs.

    python -m experiments.comparison [--problems PROBLEM ...] [--methods METHOD ...]
        [--families FAMILY ...] [--graphs-per-size N] [--rome-per-size N] [--rome-max-size N]
        [--time-limit SECONDS] [--memory-limit GIB] [--jobs N] [--output FILE]
    python -m experiments.comparison --summary [--output FILE]

The methods are the branch and bound, the dynamic programming algorithm, the Z3
formulation solved by Z3 and by OptiMathSAT (`python -m thinness.optimathsat download`
first), and trying every order of the vertices as Bonomo and
de Estrada. Each one solves each graph, and each run is written as a row of the
output CSV file.

With --methods, `branch-and-bound-without-OPTIMIZATION` is the branch and bound without
one of its default optimizations. The summary compares it with the default on the same
graphs. `experiments/optimizations.py` does this for every optimization, but not on the
Rome graphs, and one run at a time.

The methods `vertex-separation` and `heuristic` are the upper bounds for the thinness and
the proper thinness, which can be larger than them. They also only run with --methods, and
`experiments/bounds.py` compares them with the values of the branch and bound.

The families are random graphs G(n, p), with p = 0.1, ..., 0.9, and the Rome graphs,
which must be downloaded first with `python -m experiments.datasets rome`. Each
random graph is generated with its own fixed seed, so the graphs are the same every
time, and the graph6 of every graph is in the output. With --rome-per-size, only
that many Rome graphs of each number of vertices are solved, chosen at random with
a fixed seed, and with --rome-max-size, only those with at most that many vertices.
The other families are single graphs, from `experiments/instances.py`: grids,
complements of matchings and Mycielski graphs, which have the instances of Brito's
thesis, crowns, hypercubes, and the named graphs of Sage. The values found are compared
with the known ones, for the graphs that have them.

Each run is done in its own process, which is killed if it doesn't finish within
the time limit. Runs shorter than a tenth of a second are repeated, and the
shortest time is recorded. On random graphs, once a method times out or runs out of
memory on at least half of the graphs of a size and density, it isn't run on the larger
ones of that density, which are recorded as skipped.
The same happens in the families where each graph is an induced subgraph of the next
ones, which are all those of single graphs but the grids and the named graphs, except
for the branch and bound. With --jobs,
that many runs are done at the same time. The times are only comparable between
runs done with the same number of jobs.

Each run can use at most --memory-limit GiB more memory than when it starts, and
a run that needs more is recorded as out of memory. The limit times --jobs must fit
in the memory of the machine: without a limit, the dynamic programming fills the
memory and swap of a 16 GB laptop in under a minute.

Besides the times, it records the nodes searched by the branch and bound and the most
states its table of seen states held, also for the runs that time out, and the states
of the dynamic programming in the column of the nodes. The peak memory is how much the
resident memory of the process grew during the run, plus that of OptiMathSAT. The
output has the settings of each run, and can't mix runs with different ones, except
for the time limit and the number of jobs.

Runs already in the output file are not repeated, so an interrupted experiment
resumes where it stopped. At the end, and with --summary, it prints for each
family, size and method how many graphs it solved and their average time, and the
graphs on which the methods disagree.
"""
import argparse
import collections
import csv
import dataclasses
import functools
import math
import multiprocessing
import multiprocessing.connection
import os
import random
import resource
import time
import zlib
from collections.abc import Callable, Iterable, Iterator

from cysignals.alarm import AlarmInterrupt, alarm, cancel_alarm
from sage.graphs.graph import Graph
from sage.graphs.graph_decompositions.vertex_separation import vertex_separation
from sage.graphs.graph_generators import graphs
from sage.misc.randstate import set_random_seed
from z3 import Z3Exception

from experiments import datasets, instances
from experiments.instances import PROPER_THINNESS, THINNESS
from experiments.measurements import PeakMemory, UnsolvedSizes, check_same_columns, check_same_settings, resident_memory_mib
from proper_thinness import optimizations as proper_thinness_optimizations
from proper_thinness.branch_and_bound import calculate_proper_thinness
from proper_thinness.dynamic_programming_64 import calculate_proper_thinness_with_dynamic_programming
from proper_thinness.heuristic import heuristic_solution
from thinness import optimizations as thinness_optimizations
from thinness.branch_and_bound import DEFAULT_MAX_SEEN_ENTRIES, calculate_thinness
from thinness.dynamic_programming_64 import calculate_thinness_with_dynamic_programming
from thinness.optimathsat import proper_thinness_with_optimathsat, thinness_with_optimathsat
from thinness.order_enumeration import proper_thinness_by_order_enumeration, thinness_by_order_enumeration
from thinness.z3 import Z3ProperThinnessSolver, Z3ThinnessSolver

BRANCH_AND_BOUND = 'branch-and-bound'
DYNAMIC_PROGRAMMING = 'dynamic-programming'
Z3 = 'z3'
OPTIMATHSAT = 'optimathsat'
ORDER_ENUMERATION = 'order-enumeration'
VERTEX_SEPARATION = 'vertex-separation'
HEURISTIC = 'heuristic'

OK = 'ok'
TIMEOUT = 'timeout'
MEMORY = 'memory'
SKIPPED = 'skipped'
ERROR = 'error'
DEFAULT_OUTPUT = 'experiments/comparison.csv'
# The Rome graphs run with a lower memory limit, and a file can't mix memory limits.
ROME_OUTPUT = 'experiments/rome.csv'
DEFAULT_TIME_LIMIT = 60
DEFAULT_MEMORY_LIMIT_GIB = 2
DEFAULT_GRAPHS_PER_SIZE = 10
# Runs shorter than this are repeated up to MAX_REPETITIONS times in total.
MIN_MEASURED_SECONDS = 0.1
MAX_REPETITIONS = 10
# Graphs that both a variant and the default solve faster than this are left out of the time ratios.
MIN_SECONDS_FOR_RATIOS = 0.01
# A run that doesn't stop this long after the time limit is killed.
KILL_GRACE_SECONDS = 5
COLUMNS = [
    'problem', 'family', 'series', 'size', 'index', 'n', 'm', 'graph6',
    'method', 'status', 'value', 'seconds', 'cpu_seconds', 'nodes', 'thinness_nodes',
    'seen_states', 'thinness_seen_states', 'peak_memory_mib', 'max_seen_entries', 'memory_limit_gib', 'error',
]
STATISTICS = ['nodes', 'thinness_nodes', 'seen_states', 'thinness_seen_states']


def _branch_and_bound_thinness(
    graph: Graph, statistics: dict, optimizations: int = thinness_optimizations.DEFAULT_OPTIMIZATIONS,
) -> int:
    return calculate_thinness(
        graph, max_seen_entries=DEFAULT_MAX_SEEN_ENTRIES, optimizations=optimizations, statistics=statistics,
    )


def _branch_and_bound_proper_thinness(
    graph: Graph, statistics: dict, optimizations: int = proper_thinness_optimizations.DEFAULT_OPTIMIZATIONS,
) -> int:
    return calculate_proper_thinness(
        graph, max_seen_entries=DEFAULT_MAX_SEEN_ENTRIES, optimizations=optimizations, statistics=statistics,
    )


def _dynamic_programming(graph: Graph, statistics: dict) -> int:
    thinness, statistics['nodes'] = calculate_thinness_with_dynamic_programming(graph, count_states=True)
    return thinness


def _dynamic_programming_proper_thinness(graph: Graph, statistics: dict) -> int:
    proper_thinness, statistics['nodes'] = calculate_proper_thinness_with_dynamic_programming(graph, count_states=True)
    return proper_thinness


def _z3_thinness(graph: Graph, statistics: dict) -> int:
    return Z3ThinnessSolver(graph.order()).solve(graph).thinness


def _z3_proper_thinness(graph: Graph, statistics: dict) -> int:
    return Z3ProperThinnessSolver(graph.order()).solve(graph).thinness


def _vertex_separation_bound(graph: Graph, statistics: dict) -> int:
    """The upper bound for the thinness from the vertex separation, which is 0 only for the graphs without edges."""
    return max(1, *(int(vertex_separation(component)[0]) for component in _components(graph)))


def _heuristic_bound(graph: Graph, statistics: dict) -> int:
    """The upper bound of the branch and bound for the proper thinness, which also tries the order of the thinness solution."""
    return max(
        heuristic_solution(component, [calculate_thinness(component, certificate=True).order]).thinness
        for component in _components(graph)
    )


def _components(graph: Graph) -> list[Graph]:
    components = [graph.subgraph(component, immutable=False) for component in graph.connected_components(sort=False)]
    for component in components:
        component.relabel()
    return components


def _order_enumeration_thinness(graph: Graph, statistics: dict) -> int:
    return thinness_by_order_enumeration(graph)


def _order_enumeration_proper_thinness(graph: Graph, statistics: dict) -> int:
    return proper_thinness_by_order_enumeration(graph)


# Each method takes a graph with vertices 0, ..., n-1, and returns the value. It writes the statistics of
# the search in the dictionary, even if it is interrupted, except for the states of the dynamic programming.
METHODS: dict[str, dict[str, Callable[[Graph, dict], int]]] = {
    THINNESS: {
        BRANCH_AND_BOUND: _branch_and_bound_thinness,
        DYNAMIC_PROGRAMMING: _dynamic_programming,
        Z3: _z3_thinness,
        OPTIMATHSAT: thinness_with_optimathsat,
        ORDER_ENUMERATION: _order_enumeration_thinness,
    },
    PROPER_THINNESS: {
        BRANCH_AND_BOUND: _branch_and_bound_proper_thinness,
        DYNAMIC_PROGRAMMING: _dynamic_programming_proper_thinness,
        Z3: _z3_proper_thinness,
        OPTIMATHSAT: proper_thinness_with_optimathsat,
        ORDER_ENUMERATION: _order_enumeration_proper_thinness,
    },
}



def _branch_and_bound_variants(solve: Callable, optimizations) -> dict[str, Callable[[Graph, dict], int]]:
    default = optimizations.DEFAULT_OPTIMIZATIONS
    return {
        f'{BRANCH_AND_BOUND}-without-{optimization.name}': functools.partial(solve, optimizations=default & ~optimization)
        for optimization in optimizations.Optimization
        if default & optimization
    }


# The branch and bound without each one of its default optimizations. They only run if --methods has them.
VARIANTS = {
    THINNESS: _branch_and_bound_variants(_branch_and_bound_thinness, thinness_optimizations),
    PROPER_THINNESS: _branch_and_bound_variants(_branch_and_bound_proper_thinness, proper_thinness_optimizations),
}

# Upper bounds that aren't always the exact value, to measure how good they are. They only run if --methods has them.
BOUNDS = {
    THINNESS: {VERTEX_SEPARATION: _vertex_separation_bound},
    PROPER_THINNESS: {HEURISTIC: _heuristic_bound},
}

# Every method, including those that only run if --methods has them.
ALL_METHODS = {problem: METHODS[problem] | VARIANTS[problem] | BOUNDS[problem] for problem in METHODS}

RANDOM = 'random'
ROME = 'rome'
FAMILIES = [RANDOM, ROME, *instances.FAMILIES]
DENSITIES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
RANDOM_SIZES = {
    THINNESS: [6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 44, 48],
    PROPER_THINNESS: [6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32],
}


@dataclasses.dataclass
class Case:
    family: str
    series: object
    size: int
    # The number of a random graph, or the name of a graph of the other families.
    index: int | str
    graph: Graph

    def key(self) -> tuple[str, str, str, str]:
        return self.family, _series_key(self.series), str(self.size), str(self.index)


def generate_cases(
    problem: str,
    families: list[str],
    graphs_per_size: int,
    rome_per_size: int | None,
    rome_directory: str,
    rome_max_size: float = math.inf,
) -> Iterator[Case]:
    """The graphs of each family, by increasing size."""
    for family in families:
        if family == RANDOM:
            for density in DENSITIES:
                for n in RANDOM_SIZES[problem]:
                    for index in range(graphs_per_size):
                        set_random_seed(zlib.crc32(f'{RANDOM}/{density}/{n}/{index}'.encode()))
                        yield Case(RANDOM, density, n, index, graphs.RandomGNP(n, density).relabel(inplace=False))
        elif family == ROME:
            files_by_size = collections.defaultdict(list)
            for n, graph_id, path in datasets.rome_graph_files(rome_directory):
                files_by_size[n].append((graph_id, path))
            for n, files in sorted(files_by_size.items()):
                if n > rome_max_size:
                    break
                if rome_per_size is not None:
                    files = sorted(random.Random(n).sample(files, min(rome_per_size, len(files))))
                for graph_id, path in files:
                    yield Case(ROME, None, n, graph_id, datasets.read_graphml(path))
        else:
            for instance in instances.FAMILIES[family].instances:
                graph = instance.generate().relabel(inplace=False)
                yield Case(family, None, graph.order(), instance.name, graph)


@dataclasses.dataclass
class Run:
    problem: str
    method: str
    case: Case
    # What to run, if it isn't the method with that name.
    solver: Callable[[Graph, dict], int] | None = None

    def key(self) -> tuple[str, ...]:
        return self.problem, *self.case.key(), self.method

    def series_key(self) -> tuple[str, str, str, str]:
        return self.problem, self.case.family, _series_key(self.case.series), self.method


def solve(solver: Callable[[Graph, dict], int], graph: Graph, time_limit: float) -> dict:
    """The status, the value found, the seconds and CPU seconds taken, and the statistics of the search.

    A run shorter than MIN_MEASURED_SECONDS is repeated, and the shortest is kept.
    """
    result = _solve_once(solver, graph, time_limit)
    total_seconds = result['seconds']
    repetitions = 1
    while result['status'] == OK and total_seconds < MIN_MEASURED_SECONDS and repetitions < MAX_REPETITIONS:
        repetition = _solve_once(solver, graph, time_limit)
        total_seconds += repetition['seconds']
        repetitions += 1
        if repetition['seconds'] < result['seconds']:
            result = repetition
    return result


def _solve_once(solver: Callable[[Graph, dict], int], graph: Graph, time_limit: float) -> dict:
    value = ''
    statistics = {}
    memory = PeakMemory()
    start, cpu_start = time.perf_counter(), _cpu_seconds()
    alarm(time_limit)
    try:
        value = solver(graph, statistics)
        status = OK
    except AlarmInterrupt:
        status = TIMEOUT
    except MemoryError:
        status = MEMORY
    except Exception as error:
        if isinstance(error, Z3Exception) and 'out of memory' in str(error):
            status = MEMORY
        # ctypes raises its own exception if the alarm interrupts it while Z3 builds the formula.
        elif time.perf_counter() - start >= time_limit:
            status = TIMEOUT
        else:
            raise
    finally:
        cancel_alarm()
    return {
        'status': status,
        'value': value,
        'seconds': time.perf_counter() - start,
        'cpu_seconds': _cpu_seconds() - cpu_start,
        'peak_memory_mib': round(memory.growth_mib() + statistics.get('solver_memory_mib', 0), 1),
        **{name: statistics.get(name, '') for name in STATISTICS},
    }


def _cpu_seconds() -> float:
    """The CPU time of this process and of its finished children, such as the OptiMathSAT processes."""
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + children.ru_utime + children.ru_stime


def _solve_in_child(connection, run: Run, time_limit: float, memory_limit_gib: float):
    _limit_memory(memory_limit_gib)
    # Z3 crashes when it runs out of memory. Without this, the crash handler runs gdb and writes a log.
    os.environ['CYSIGNALS_CRASH_QUIET'] = 'yes'
    try:
        result = solve(run.solver or ALL_METHODS[run.problem][run.method], run.case.graph, time_limit)
    except MemoryError:
        # There can be too little memory left even to measure the run.
        result = {'status': MEMORY}
    except Exception as error:
        result = {'status': ERROR, 'error': repr(error)}
    connection.send(result)
    connection.close()


def _limit_memory(memory_limit_gib: float):
    """Lets this process allocate at most `memory_limit_gib` GiB more, after which malloc fails."""
    with open('/proc/self/status') as status:
        data_kib = next(int(line.split()[1]) for line in status if line.startswith('VmData:'))
    limit = data_kib * 1024 + int(memory_limit_gib * 2**30)
    resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))


@dataclasses.dataclass
class _RunningProcess:
    run: Run
    process: multiprocessing.Process
    connection: multiprocessing.connection.Connection
    start: float
    start_memory_mib: float


def run(
    problems: list[str],
    methods: list[str] | None,
    families: list[str],
    graphs_per_size: int,
    rome_per_size: int | None,
    rome_directory: str,
    time_limit: float,
    jobs: int,
    output: str,
    memory_limit_gib: float = DEFAULT_MEMORY_LIMIT_GIB,
    rome_max_size: float = math.inf,
):
    check_same_columns(output, COLUMNS)
    rows = read_rows(output)
    check_same_settings(output, rows, {'max_seen_entries': DEFAULT_MAX_SEEN_ENTRIES, 'memory_limit_gib': memory_limit_gib})
    done = {_row_key(row) for row in rows}
    runs = [
        Run(problem, method, case)
        for problem in problems
        for case in generate_cases(problem, families, graphs_per_size, rome_per_size, rome_directory, rome_max_size)
        for method in (METHODS[problem] if methods is None else ALL_METHODS[problem])
        if methods is None or method in methods
    ]
    unsolved_sizes = UnsolvedSizes((run.series_key(), run.case.size) for run in runs)

    def record_if_unsolved(row: dict):
        if row['status'] in (TIMEOUT, MEMORY):
            unsolved_sizes.record((row['problem'], row['family'], row['series'], row['method']), int(row['size']))

    for row in rows:
        record_if_unsolved(row)
    pending = [run for run in runs if run.key() not in done]
    print(f'{len(pending)} runs to do', flush=True)

    is_new_file = not os.path.exists(output)
    with open(output, 'a', newline='') as file:
        writer = csv.DictWriter(file, COLUMNS)
        if is_new_file:
            writer.writeheader()

        def skip(run: Run) -> bool:
            return _skips_larger_graphs(run.case.family, run.method) and unsolved_sizes.is_skipped(run.series_key(), run.case.size)

        def finish(run: Run, result: dict):
            row = _row(run, result)
            row['memory_limit_gib'] = memory_limit_gib
            if run.method.startswith(BRANCH_AND_BOUND):
                row['max_seen_entries'] = DEFAULT_MAX_SEEN_ENTRIES
            record_if_unsolved(row)
            writer.writerow(row)
            file.flush()
            print_result(run, result)

        execute(pending, time_limit, jobs, memory_limit_gib, finish, skip)
    summarize(output)


def print_result(run: Run, result: dict):
    seconds = f" {result['seconds']:.3f}s" if 'seconds' in result else ''
    nodes = f" {result['nodes']} nodes" if result.get('nodes', '') != '' else ''
    error = f" {result['error']}" if 'error' in result else ''
    print(
        f"{run.problem} {run.case.family} {run.case.series} {run.case.size} #{run.case.index} {run.method}: "
        f"{result['status']} {result.get('value', '')}{seconds}{nodes}{error}",
        flush=True,
    )


def execute(
    runs: Iterable[Run],
    time_limit: float,
    jobs: int,
    memory_limit_gib: float,
    finish: Callable[[Run, dict], None],
    skip: Callable[[Run], bool] | None = None,
    stop: Callable[[], bool] | None = None,
):
    """Does the runs in order, `jobs` at a time, each in its own process, and calls `finish` with each result.

    A run for which `skip` is true when its turn comes is finished as skipped. Once
    `stop` is true, the runs still going are killed without calling `finish`, and the
    rest aren't done.
    """
    pending = collections.deque(runs)
    context = multiprocessing.get_context('fork')
    running: list[_RunningProcess] = []
    try:
        while (pending or running) and not (stop and stop()):
            while pending and len(running) < jobs:
                next_run = pending.popleft()
                if skip and skip(next_run):
                    finish(next_run, {'status': SKIPPED})
                    continue
                receiving, sending = context.Pipe(duplex=False)
                process = context.Process(
                    target=_solve_in_child,
                    args=(sending, next_run, time_limit, memory_limit_gib),
                )
                process.start()
                sending.close()
                running.append(_RunningProcess(next_run, process, receiving, time.perf_counter(), resident_memory_mib(pid=process.pid) or 0))
            if not running:
                continue

            multiprocessing.connection.wait([running_process.connection for running_process in running], timeout=1)
            still_running = []
            for running_process in running:
                result = None
                if running_process.connection.poll():
                    try:
                        result = running_process.connection.recv()
                    except EOFError:
                        running_process.process.join()
                        result = _result_of_crash(running_process, time_limit)
                elif not running_process.process.is_alive():
                    result = _result_of_crash(running_process, time_limit)
                elif time.perf_counter() - running_process.start > time_limit + KILL_GRACE_SECONDS:
                    peak_memory_mib = resident_memory_mib('VmHWM', running_process.process.pid) or 0
                    running_process.process.kill()
                    result = {
                        'status': TIMEOUT,
                        'seconds': time.perf_counter() - running_process.start,
                        'peak_memory_mib': round(max(peak_memory_mib - running_process.start_memory_mib, 0), 1),
                    }
                if result is None:
                    still_running.append(running_process)
                else:
                    running_process.process.join()
                    running_process.connection.close()
                    finish(running_process.run, result)
            running = still_running
    finally:
        for running_process in running:
            running_process.process.kill()
            running_process.process.join()
            running_process.connection.close()


def _result_of_crash(running_process: _RunningProcess, time_limit: float) -> dict:
    """The result of a run whose process exited without sending one, which is a timeout if its time was over.

    The alarm can interrupt the vertex separation of Sage while it changes a Python set,
    which can crash the process. The proper thinness heuristic uses it.
    """
    seconds = time.perf_counter() - running_process.start
    error = f'the process exited with code {running_process.process.exitcode}'
    if seconds >= time_limit:
        return {'status': TIMEOUT, 'seconds': seconds, 'error': error}
    return {'status': ERROR, 'error': error}


def _skips_larger_graphs(family: str, method: str) -> bool:
    """Whether a method that doesn't solve a graph of the family isn't run on its larger ones.

    The branch and bound sometimes solves a graph faster than a smaller one of the same
    family, so it only skips random graphs.
    """
    if family == RANDOM:
        return True
    return family in instances.FAMILIES and instances.FAMILIES[family].is_nested and not method.startswith(BRANCH_AND_BOUND)


def _row(run: Run, result: dict) -> dict:
    return {
        'problem': run.problem,
        'family': run.case.family,
        'series': _series_key(run.case.series),
        'size': run.case.size,
        'index': run.case.index,
        'n': run.case.graph.order(),
        'm': run.case.graph.size(),
        'graph6': run.case.graph.graph6_string(),
        'method': run.method,
        **result,
    }


def summarize(output: str):
    """For each family, size and method, the graphs solved and their average time, and the graphs where the methods disagree."""
    rows = read_rows(output)
    by_graph = collections.defaultdict(dict)
    for row in rows:
        by_graph[row['problem'], row['family'], row['series'], row['size'], row['index']][row['method']] = row

    for problem in METHODS:
        graph_keys = [key for key in by_graph if key[0] == problem]
        if not graph_keys:
            continue
        mismatches = [
            key for key in graph_keys
            if len({row['value'] for method, row in by_graph[key].items() if method not in BOUNDS[problem] and row['status'] == OK}) > 1
        ]
        print(f'\n{problem}: {len(graph_keys)} graphs, {len(mismatches)} where the methods disagree')
        for key in mismatches:
            values = {method: row['value'] for method, row in by_graph[key].items() if row['status'] == OK}
            print(f'  {key}: {values}')
        for key, method, value, known_value in wrong_values(problem, by_graph, graph_keys):
            print(f'  {key}: {method} gives {value}, but the known value is {known_value}')

        methods = [method for method in ALL_METHODS[problem] if any(method in by_graph[key] for key in graph_keys)]
        groups = collections.defaultdict(list)
        for key in graph_keys:
            _, family, series, size, _ = key
            groups[family, series, size_group_of(family, int(size))].append(key)
        print('\nGraphs solved out of those run, and their average seconds:')
        print('\t'.join(['family', 'series', 'size', *methods]))
        for family, series, size_group in sorted(groups, key=lambda group: (group[0], group[1], group[2][0])):
            cells = []
            for method in methods:
                method_rows = [by_graph[key][method] for key in groups[family, series, size_group] if method in by_graph[key]]
                solved = [row for row in method_rows if row['status'] == OK]
                if not method_rows:
                    cells.append('-')
                    continue
                average = f' {sum(float(row["seconds"]) for row in solved) / len(solved):.3f}s' if solved else ''
                cells.append(f'{len(solved)}/{len(method_rows)}{average}')
            print('\t'.join([family, series, _format_size_group(size_group), *cells]))
        _summarize_variants(problem, by_graph, graph_keys)


def wrong_values(problem: str, by_graph: dict, graph_keys: list) -> Iterator[tuple[tuple, str, int, int]]:
    """The key, the method and the value of each run that gives a value other than the known one, which goes last."""
    for key in graph_keys:
        _, family, _, _, index = key
        if family not in instances.FAMILIES:
            continue
        known_value = instances.find(family, index).known_values.get(problem)
        for method, row in by_graph[key].items():
            if known_value is not None and method not in BOUNDS[problem] and row['status'] == OK and int(row['value']) != known_value:
                yield key, method, int(row['value']), known_value


def _summarize_variants(problem: str, by_graph: dict, graph_keys: list):
    """For each variant of the branch and bound and family, how it compares with the default on the graphs both ran on."""
    lines = []
    for variant in VARIANTS[problem]:
        for family in FAMILIES:
            pairs = [
                (by_graph[key][BRANCH_AND_BOUND], by_graph[key][variant])
                for key in graph_keys
                if key[1] == family and BRANCH_AND_BOUND in by_graph[key] and variant in by_graph[key]
            ]
            if not pairs:
                continue
            both = [(default, row) for default, row in pairs if default['status'] == OK and row['status'] == OK]
            only_default = sum(default['status'] == OK and row['status'] != OK for default, row in pairs)
            only_variant = sum(default['status'] != OK and row['status'] == OK for default, row in pairs)
            ratios = [
                float(row['seconds']) / float(default['seconds'])
                for default, row in both
                if max(float(row['seconds']), float(default['seconds'])) >= MIN_SECONDS_FOR_RATIOS
            ]
            time_ratio = '-'
            if ratios:
                mean = math.exp(sum(map(math.log, ratios)) / len(ratios))
                time_ratio = f'{mean:.2f}x [{min(ratios):.2f}, {max(ratios):.2f}] ({len(ratios)})'
            total = sum(float(row['seconds']) for _, row in both), sum(float(default['seconds']) for default, _ in both)
            lines.append([
                variant, family, str(len(pairs)), str(len(both)), str(only_default), str(only_variant),
                time_ratio, f'{total[0]:.1f}s / {total[1]:.1f}s',
            ])
    if lines:
        print(
            '\nVariants against the default branch and bound, on the same graphs. The time ratio is the geometric mean '
            f'[min, max] over the graphs both solve that take one of them at least {MIN_SECONDS_FOR_RATIOS}s (how many):'
        )
        print('\t'.join([
            'variant', 'family', 'graphs', 'solved by both', 'only by the default', 'only by the variant',
            'time ratio', 'total time of those solved by both',
        ]))
        for line in lines:
            print('\t'.join(line))


def size_group_of(family: str, size: int) -> tuple[int, int]:
    """The sizes grouped in a row of the summary: each size on its own, and the Rome graphs by tens of vertices."""
    if family == ROME:
        return size // 10 * 10, size // 10 * 10 + 9
    return size, size


def _format_size_group(size_group: tuple[int, int]) -> str:
    return str(size_group[0]) if size_group[0] == size_group[1] else f'{size_group[0]}-{size_group[1]}'


def read_rows(output: str) -> list[dict]:
    if not os.path.exists(output):
        return []
    with open(output, newline='') as file:
        return list(csv.DictReader(file))


def _series_key(series) -> str:
    """The series as it is written in the output file, where None is empty."""
    return '' if series is None else str(series)


def _row_key(row: dict) -> tuple[str, ...]:
    return row['problem'], row['family'], row['series'], row['size'], row['index'], row['method']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--problems', nargs='+', choices=list(METHODS), default=list(METHODS))
    parser.add_argument(
        '--methods', nargs='+', metavar='METHOD',
        choices=sorted({method for methods in ALL_METHODS.values() for method in methods}),
        help=f'{", ".join(METHODS[THINNESS])}, by default; also {BRANCH_AND_BOUND}-without-OPTIMIZATION, {VERTEX_SEPARATION} and {HEURISTIC}',
    )
    parser.add_argument('--families', nargs='+', choices=FAMILIES, default=[RANDOM])
    parser.add_argument('--graphs-per-size', type=int, default=DEFAULT_GRAPHS_PER_SIZE, help='random graphs for each size and density')
    parser.add_argument('--rome-per-size', type=int, help='Rome graphs for each number of vertices, all of them by default')
    parser.add_argument('--rome-max-size', type=int, default=math.inf, help='the most vertices of the Rome graphs, no limit by default')
    parser.add_argument('--rome-directory', default=datasets.DEFAULT_ROME_DIRECTORY)
    parser.add_argument('--time-limit', type=float, default=DEFAULT_TIME_LIMIT)
    parser.add_argument(
        '--memory-limit', type=float, default=DEFAULT_MEMORY_LIMIT_GIB,
        help='GiB that each run can allocate; times --jobs, it must fit in memory',
    )
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    parser.add_argument('--summary', action='store_true', help='only print the summary of the output file')
    arguments = parser.parse_args()
    if arguments.summary:
        summarize(arguments.output)
    else:
        run(
            arguments.problems,
            arguments.methods,
            arguments.families,
            arguments.graphs_per_size,
            arguments.rome_per_size,
            arguments.rome_directory,
            arguments.time_limit,
            arguments.jobs,
            arguments.output,
            arguments.memory_limit,
            arguments.rome_max_size,
        )
