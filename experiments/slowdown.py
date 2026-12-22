"""Measures how much running several methods at the same time slows each one down.

    python -m experiments.slowdown [--jobs N] [--time-limit SECONDS] [--memory-limit GIB] [--output FILE]
    python -m experiments.slowdown --summary [--output FILE]

This decides whether E1 of `experiments/PLAN.md` can run with several jobs: it can if
every method slows down by a similar amount. It takes about an hour.

1. Calibration: with one job, each method solves the first random graph of E1 of each
   size, with densities 0.2, 0.5 and 0.8, by increasing size, until a run takes more
   than MAX_SECONDS or doesn't finish. The runs that took from MIN_SECONDS to
   MAX_SECONDS are selected, as shorter runs are mostly noise.
2. Sequential: each selected run is done again with one job.
3. Parallel: the selected runs are done with --jobs jobs, in a random order so that the
   methods are mixed as in E1. Copies of them keep the other jobs busy until the last
   one finishes, so every measured run has --jobs - 1 others next to it. The copies
   aren't recorded.

Each run is a row of the output CSV file, with its phase. The summary gives, for each
method, the median and the range of the parallel time over the sequential time, both
of the wall time and of the CPU time. An interrupted measurement resumes where it
stopped, but the parallel phase must be done whole, so it starts over if it was
interrupted.

With --jobs jobs, each one can use --memory-limit GiB, so their product must fit in
the free memory of the machine. The same applies to E1.
"""
import argparse
import collections
import csv
import os
import random
import statistics

from experiments.comparison import (
    DEFAULT_MEMORY_LIMIT_GIB,
    METHODS,
    OK,
    RANDOM,
    RANDOM_SIZES,
    Case,
    Run,
    _series_key,
    execute,
    generate_cases,
    print_result,
)

CALIBRATION = 'calibration'
SEQUENTIAL = 'sequential'
PARALLEL = 'parallel'
DENSITIES = [0.2, 0.5, 0.8]
MIN_SECONDS = 0.5
MAX_SECONDS = 20
DEFAULT_TIME_LIMIT = 30
DEFAULT_JOBS = 6
DEFAULT_OUTPUT = 'experiments/slowdown.csv'
COLUMNS = ['phase', 'problem', 'series', 'size', 'n', 'm', 'graph6', 'method', 'status', 'value', 'seconds', 'cpu_seconds', 'error']


def measure(time_limit: float, jobs: int, memory_limit_gib: float, output: str):
    rows = _read_rows(output)
    is_new_file = not os.path.exists(output)
    with open(output, 'a', newline='') as file:
        writer = csv.DictWriter(file, COLUMNS, extrasaction='ignore')
        if is_new_file:
            writer.writeheader()

        def recorder(phase: str):
            def finish(run: Run, result: dict):
                row = _row(phase, run, result)
                rows.append(row)
                writer.writerow(row)
                file.flush()
                print(f'{phase}: ', end='')
                print_result(run, result)
            return finish

        # 1. Calibration, one size at a time, stopping each series at its first long run.
        cases = _cases()
        for problem in METHODS:
            for method in METHODS[problem]:
                for density in DENSITIES:
                    for case in cases[problem][density]:
                        previous = _find(rows, CALIBRATION, problem, method, case)
                        if previous is None:
                            execute([Run(problem, method, case)], time_limit, 1, memory_limit_gib, recorder(CALIBRATION))
                            previous = rows[-1]
                        if previous['status'] != OK or float(previous['seconds']) > MAX_SECONDS:
                            break

        selected = [
            Run(row['problem'], row['method'], _case_of(cases, row))
            for row in rows
            if row['phase'] == CALIBRATION and row['status'] == OK and MIN_SECONDS <= float(row['seconds']) <= MAX_SECONDS
        ]
        print(f'{len(selected)} runs selected', flush=True)

        # 2. Sequential.
        to_do = [run for run in selected if _find(rows, SEQUENTIAL, run.problem, run.method, run.case) is None]
        execute(to_do, time_limit, 1, memory_limit_gib, recorder(SEQUENTIAL))

        # 3. Parallel, with copies of the runs keeping every job busy until the measured ones finish.
        if not all(_find(rows, PARALLEL, run.problem, run.method, run.case) for run in selected):
            rows[:] = [row for row in rows if row['phase'] != PARALLEL]
            _rewrite(output, rows)
            file.seek(0, os.SEEK_END)
            order = random.Random(0)
            measured = selected[:]
            order.shuffle(measured)
            fillers = []
            for _ in range(jobs):
                copies = selected[:]
                order.shuffle(copies)
                fillers += copies
            remaining = {id(run) for run in measured}
            finish_parallel = recorder(PARALLEL)

            def finish(run: Run, result: dict):
                if id(run) in remaining:
                    remaining.discard(id(run))
                    finish_parallel(run, result)

            execute(measured + fillers, time_limit, jobs, memory_limit_gib, finish, stop=lambda: not remaining)
    summarize(output)


def summarize(output: str):
    rows = _read_rows(output)
    by_run = collections.defaultdict(dict)
    for row in rows:
        by_run[row['problem'], row['method'], row['series'], row['size']][row['phase']] = row
    print('\nParallel time over sequential time, median [min, max], of the runs solved in both:')
    print('\t'.join(['problem', 'method', 'runs', 'wall', 'cpu', 'not solved in parallel']))
    for problem in METHODS:
        for method in METHODS[problem]:
            pairs = [
                (phases[SEQUENTIAL], phases[PARALLEL])
                for (run_problem, run_method, _, _), phases in by_run.items()
                if (run_problem, run_method) == (problem, method) and SEQUENTIAL in phases and PARALLEL in phases
            ]
            if not pairs:
                continue
            solved = [(sequential, parallel) for sequential, parallel in pairs if sequential['status'] == OK and parallel['status'] == OK]
            cells = [problem, method, str(len(pairs))]
            for column in ['seconds', 'cpu_seconds']:
                ratios = [float(parallel[column]) / float(sequential[column]) for sequential, parallel in solved]
                cells.append(f'{statistics.median(ratios):.2f}x [{min(ratios):.2f}, {max(ratios):.2f}]' if ratios else '-')
            cells.append(str(len(pairs) - len(solved)))
            print('\t'.join(cells))


def _cases() -> dict[str, dict[float, list[Case]]]:
    """The first random graph of each size of E1, for each problem and density of the calibration."""
    cases = {}
    for problem in METHODS:
        cases[problem] = collections.defaultdict(list)
        for case in generate_cases(problem, [RANDOM], 1, None, ''):
            if case.series in DENSITIES:
                cases[problem][case.series].append(case)
    return cases


def _case_of(cases: dict, row: dict) -> Case:
    density = float(row['series'])
    return next(case for case in cases[row['problem']][density] if str(case.size) == row['size'])


def _find(rows: list[dict], phase: str, problem: str, method: str, case: Case) -> dict | None:
    for row in rows:
        if (row['phase'], row['problem'], row['method'], row['series'], row['size']) == (
            phase, problem, method, _series_key(case.series), str(case.size),
        ):
            return row
    return None


def _row(phase: str, run: Run, result: dict) -> dict:
    return {
        'phase': phase,
        'problem': run.problem,
        'series': _series_key(run.case.series),
        # As text, like the rows read from the file.
        'size': str(run.case.size),
        'n': run.case.graph.order(),
        'm': run.case.graph.size(),
        'graph6': run.case.graph.graph6_string(),
        'method': run.method,
        **result,
    }


def _read_rows(output: str) -> list[dict]:
    if not os.path.exists(output):
        return []
    with open(output, newline='') as file:
        return list(csv.DictReader(file))


def _rewrite(output: str, rows: list[dict]):
    with open(output, 'w', newline='') as file:
        writer = csv.DictWriter(file, COLUMNS, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--jobs', type=int, default=DEFAULT_JOBS)
    parser.add_argument('--time-limit', type=float, default=DEFAULT_TIME_LIMIT)
    parser.add_argument('--memory-limit', type=float, default=DEFAULT_MEMORY_LIMIT_GIB)
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    parser.add_argument('--summary', action='store_true', help='only print the summary of the output file')
    arguments = parser.parse_args()
    if arguments.summary:
        summarize(arguments.output)
    else:
        measure(arguments.time_limit, arguments.jobs, arguments.memory_limit, arguments.output)
