r"""Writes the plots and tables of the article from the CSV files of the experiments.

    python -m experiments.figures [--comparison FILE] [--rome FILE] [--optimizations FILE]
        [--seen-states FILE] [--minimal-graphs DIRECTORY] [--time-limit SECONDS] [--output DIRECTORY]

Each plot is a `tikzpicture` of pgfplots and each table a `tabular`, without a caption,
in its own file of the output directory. To use them in the article, add
`\input{experiments/setup}` to its preamble, and `\input` each file inside a `figure` or
a `table`. The output also has `preview.tex`, with all of them and their captions. From
the directory of the article:

    latexmk -pdf -outdir=out experiments/preview.tex

What an experiment didn't measure yet is left out: a missing CSV file, or a problem or a
configuration without rows. The files are written again from scratch each time, so don't
edit them.

A run that times out or runs out of memory has no time, so the averages are medians, in
which it counts as slower than every graph solved. A median is only shown if more than
half of the graphs were solved. The CSV files don't have the time limit, so it must be
given if it isn't the default.
"""
import argparse
import collections
import dataclasses
import math
import os
import statistics
from collections.abc import Callable, Iterable

from experiments import bounds, comparison, instances, optimizations, seen_states
from experiments.comparison import (
    BRANCH_AND_BOUND,
    DENSITIES,
    DYNAMIC_PROGRAMMING,
    MEMORY,
    METHODS,
    OK,
    OPTIMATHSAT,
    ORDER_ENUMERATION,
    PROPER_THINNESS,
    RANDOM,
    ROME,
    THINNESS,
    TIMEOUT,
    Z3,
)
from thinness import data

DEFAULT_OUTPUT = '../article/experiments'

# The connected graphs of each order up to isomorphism (https://oeis.org/A001349).
CONNECTED_GRAPHS = {
    1: 1, 2: 1, 3: 2, 4: 6, 5: 21, 6: 112, 7: 853, 8: 11_117, 9: 261_080, 10: 11_716_571, 11: 1_006_700_565,
}

METHOD_NAMES = {
    BRANCH_AND_BOUND: 'Branch and bound',
    DYNAMIC_PROGRAMMING: 'Dynamic programming',
    OPTIMATHSAT: 'OptiMathSAT',
    Z3: 'Z3',
    ORDER_ENUMERATION: 'Order enumeration',
}
# In the headers of the tables, where the names above don't fit.
SHORT_METHOD_NAMES = METHOD_NAMES | {BRANCH_AND_BOUND: r'B\&B', DYNAMIC_PROGRAMMING: 'DP', ORDER_ENUMERATION: 'Orders'}
PROBLEM_NAMES = {THINNESS: 'Thinness', PROPER_THINNESS: 'Proper thinness'}
# The rules are named after their lemmas in the article, for those that have one.
RULE_NAMES = {
    THINNESS: {
        'SEEN_STATES': 'seen states',
        'VERTEX_SEPARATION_BOUND': 'vertex separation bound',
        'COMPONENTS': 'connected components',
        'SYMMETRY': 'automorphisms',
        'GREEDY_EXISTING_PART': 'Greedy Placement',
        'PART_DOMINANCE': 'Class Dominance',
        'NEW_PART_ONLY_IF_NEEDED': 'New Class',
        'VERTEX_DOMINANCE': 'Vertex Dominance, existing class',
        'NEW_PART_DOMINANCE': 'Vertex Dominance, new class',
        'UNLOCKING': 'Unlocking',
    },
    PROPER_THINNESS: {
        'SEEN_STATES': 'seen states',
        'THINNESS_LOWER_BOUND': 'thinness lower bound',
        'HEURISTIC_UPPER_BOUND': 'heuristic upper bound',
        'COMPONENTS': 'connected components',
        'SYMMETRY': 'automorphisms',
        'GREEDY_EXISTING_PART': 'Strong Greedy Placement',
        'GREEDY_NEW_PART': 'Strong Greedy New Class',
        'PART_DOMINANCE': 'Strong Class Dominance',
        'NEW_PART_ONLY_IF_NEEDED': 'Strong New Class',
    },
}
FAMILY_NAMES = {
    'random': '$G(n, p)$',
    'random-3-regular': '3-regular',
    'tree': 'Trees',
    'cograph': 'Cographs',
    'complement-of-kK2': r'$\overline{kK_2}$',
    'crown': 'Crowns',
    'grid': 'Grids',
    'hypercube': 'Hypercubes',
    'mycielski': 'Mycielski',
    'named': 'Named graphs',
    'rome': 'Rome graphs',
}
# The headers of the bounds of `experiments/bounds.py`, which are in the order of `bounds.BOUNDS`.
BOUND_NAMES = ['Vertex separation, thinness', 'Thinness, proper thinness', 'Heuristic, proper thinness']

# The order of the colors keeps consecutive methods apart for colorblind readers. Each
# method also has its own mark, for those who print in black and white.
SETUP = r"""\usepackage{booktabs}
\usepackage{pgfplots}
\pgfplotsset{compat=1.18}
\usepgfplotslibrary{groupplots,statistics}
\pgfplotsset{
    experiment/.style={
        scale only axis,
        axis line style={black!40},
        tick style={black!40},
        grid=major,
        major grid style={black!10, line width=0.4pt},
        label style={font=\small},
        tick label style={font=\footnotesize},
        title style={font=\small, yshift=-1ex},
        legend style={draw=none, font=\small, /tikz/every even column/.append style={column sep=1em}},
        legend cell align=left,
        log basis y=10,
        unbounded coords=jump,
    },
    method/.style={line width=1pt, mark size=1.7pt, line join=round, mark options={solid, draw=white, line width=0.3pt}},
    branch-and-bound/.style={method, color=T-Q-V1, mark=*},
    dynamic-programming/.style={method, color=T-Q-V4, mark=square*},
    optimathsat/.style={method, color=T-Q-V3, mark=triangle*, mark size=2.2pt},
    z3/.style={method, color=T-Q-V5, mark=diamond*, mark size=2.2pt},
    order-enumeration/.style={
        method, color=T-Q-V2, mark=triangle*, mark size=2.2pt, mark options={solid, draw=white, line width=0.3pt, rotate=180},
    },
    time limit/.style={black!60, dashed, line width=0.8pt, mark=none, forget plot},
    sparse graphs/.style={method, color=T-Q-V1!45, mark=*},
    medium graphs/.style={method, color=T-Q-V1, mark=square*},
    dense graphs/.style={method, color=T-Q-V1!45!black, mark=triangle*, mark size=2.2pt},
}
"""

# The sizes of each plot, in a grid of three columns and in one of two.
SMALL_PLOT = ['width=0.26\\textwidth', 'height=0.2\\textwidth']
WIDE_PLOT = ['width=0.36\\textwidth', 'height=0.25\\textwidth']
# Each point of the curves of the Rome graphs has the graphs of this many consecutive
# numbers of vertices, and there must be enough of them.
ROME_CURVE_STEP = 5
ROME_CURVE_MIN_GRAPHS = 5
# Longer tables are split so that they fit in a page.
MAX_TABLE_ROWS = 40


@dataclasses.dataclass
class Figure:
    """A plot or a table: the name of its file, its LaTeX, and its caption in the preview."""
    name: str
    content: str
    caption: str
    is_table: bool = False


def random_graph_figures(rows: list[dict], time_limit: float) -> list[Figure]:
    """The comparison of the methods on the random graphs (E1)."""
    figures = []
    boxes = []
    for problem in METHODS:
        problem_rows = [
            row for row in rows if row['problem'] == problem and row['family'] == RANDOM and row['method'] in METHOD_NAMES
        ]
        if not problem_rows:
            continue
        # The rows of each method, density and size.
        groups = _group(problem_rows, lambda row: (row['method'], float(row['series']), int(row['size'])))
        methods = [method for method in METHOD_NAMES if any(key[0] == method for key in groups)]
        sizes = sorted({size for _, _, size in groups})
        name = PROBLEM_NAMES[problem].lower()
        medians = {key: median_seconds(group) for key, group in groups.items()}
        y_range = _time_range(medians.values(), time_limit)

        panels = [
            (f'$p = {density}$', {
                method: [(size, medians.get((method, density, size))) for size in sizes]
                for method in methods
            })
            for density in DENSITIES
        ]
        figures.append(Figure(
            f'{problem}-time-by-size',
            _method_plots(panels, methods, 'Vertices', (min(sizes) - 2, max(sizes) + 2), y_range, time_limit),
            f'Median time of each method for computing the {name} of random graphs $G(n, p)$, for each density $p$. '
            'A curve ends where the method solves at most half of the graphs. '
            f'The dashed line is the time limit of {time_limit:g} seconds.',
        ))

        frontiers = {method: _largest_solved_size(method, medians, sizes) for method in methods}
        panels = [
            (f'$n = {size}$', {
                method: [(density, medians.get((method, density, size))) for density in DENSITIES]
                for method in methods
            })
            for size in sorted({size for size in frontiers.values() if size is not None})
        ]
        if panels:
            figures.append(Figure(
                f'{problem}-time-by-density',
                _method_plots(panels, methods, 'Density', (0.05, 0.95), y_range, time_limit),
                f'Median time of each method for computing the {name} of random graphs $G(n, p)$ against the density $p$. '
                'Each plot has the largest size for which one of the methods solves more than half of the graphs of every density.',
            ))
        size = frontiers.get(BRANCH_AND_BOUND)
        if size is not None:
            boxes.append((f'{PROBLEM_NAMES[problem]}, $n = {size}$', {
                density: [_seconds_or_infinity(row) for row in groups[BRANCH_AND_BOUND, density, size]] for density in DENSITIES
                if (BRANCH_AND_BOUND, density, size) in groups
            }))

        figures.append(_methods_table(problem, problem_rows, methods, sizes))
        states_table = _states_table(problem, problem_rows, sizes)
        if states_table:
            figures.append(states_table)
    if boxes:
        figures.append(Figure(
            'branch-and-bound-time-by-density',
            _box_plots(boxes, time_limit),
            'Time of the branch and bound algorithms on random graphs $G(n, p)$ of the largest size for which they solve '
            'more than half of the graphs of every density. The boxes have the quartiles, and the whiskers the minimum and the '
            'maximum. A graph that is not solved counts as taking the time limit, which is the dashed line.',
        ))
    return figures


def _methods_table(problem: str, rows: list[dict], methods: list[str], sizes: list[int]) -> Figure:
    groups = _group(rows, lambda row: (row['method'], int(row['size'])))
    lines = []
    for size in sizes:
        cells = [str(size)]
        for method in methods:
            group = groups.get((method, size), [])
            cells += [_percentage(sum(map(_is_solved, group)), len(group)), _format_seconds(median_seconds(group))]
        lines.append(cells)
    return Figure(
        f'{problem}-methods-table',
        _tabular(
            'r' + 'rr' * len(methods),
            [
                ['', *(rf'\multicolumn{{2}}{{c}}{{{SHORT_METHOD_NAMES[method]}}}' for method in methods)],
                ['$n$', *(r'\%', 'Time') * len(methods)],
            ],
            lines,
            rules=[(2 * i + 2, 2 * i + 3) for i in range(len(methods))],
        ),
        f'Graphs for which each method computes the {PROBLEM_NAMES[problem].lower()} within the limits of time and memory, '
        'and its median time in seconds, on the random graphs of every density. Once a method fails on at least half of the '
        'graphs of a size and density, the larger ones of that density count as not solved. The methods are the branch and bound (B\\&B), the '
        'dynamic programming (DP), the SMT formulation with each solver, and trying every order of the vertices (Orders).',
        is_table=True,
    )


def _states_table(problem: str, rows: list[dict], sizes: list[int]) -> Figure | None:
    """The work of the branch and bound and of the dynamic programming, on the graphs both solve."""
    by_graph = collections.defaultdict(dict)
    for row in rows:
        if _is_solved(row):
            by_graph[int(row['size']), row['series'], row['index']][row['method']] = row
    lines = []
    for size in sizes:
        pairs = [
            (methods[BRANCH_AND_BOUND], methods[DYNAMIC_PROGRAMMING])
            for (graph_size, _, _), methods in by_graph.items()
            if graph_size == size and BRANCH_AND_BOUND in methods and DYNAMIC_PROGRAMMING in methods
        ]
        if not pairs:
            continue
        measures = [
            [optimizations.nodes_of(row) for row, _ in pairs],
            [int(row['seen_states'] or 0) + int(row['thinness_seen_states'] or 0) for row, _ in pairs],
            [int(row['nodes']) for _, row in pairs],
        ]
        memory = [[float(pair[i]['peak_memory_mib']) for pair in pairs] for i in range(2)]
        lines.append([
            str(size), str(len(pairs)),
            *(_format_count(statistics.median(values)) for values in measures[:2]), _format_mebibytes(statistics.median(memory[0])),
            _format_count(statistics.median(measures[2])), _format_mebibytes(statistics.median(memory[1])),
        ])
    if not lines:
        return None
    note = ' The branch and bound includes the computation of the thinness as a lower bound.' if problem == PROPER_THINNESS else ''
    return Figure(
        f'{problem}-states-table',
        _tabular(
            'rrrrrrr',
            [
                ['', '', r'\multicolumn{3}{c}{B\&B}', r'\multicolumn{2}{c}{DP}'],
                ['$n$', 'Graphs', 'Nodes', 'States', 'MiB', 'States', 'MiB'],
            ],
            lines,
            rules=[(3, 5), (6, 7)],
        ),
        f'Median work and memory of the branch and bound (B\\&B) and the dynamic programming (DP) for computing the '
        f'{PROBLEM_NAMES[problem].lower()} of the random graphs that both solve: '
        'nodes searched, states stored, and growth of the memory during the run.' + note,
        is_table=True,
    )


def rome_figures(rows: list[dict], time_limit: float) -> list[Figure]:
    """The branch and bound on the Rome graphs (E3)."""
    rows = [row for row in rows if row['family'] == ROME and row['method'] == BRANCH_AND_BOUND]
    if not rows:
        return []
    problems = [problem for problem in METHODS if any(row['problem'] == problem for row in rows)]
    groups = _group(rows, lambda row: (row['problem'], comparison.size_group_of(ROME, int(row['size']))))
    lines = []
    for size_group in sorted({size_group for _, size_group in groups}):
        cells = [rf'{size_group[0]}--{size_group[1]}']
        for problem in problems:
            group = groups.get((problem, size_group), [])
            solved = sum(map(_is_solved, group))
            cells += [_format_count(len(group)), _format_count(solved), _percentage(solved, len(group)), _format_seconds(median_seconds(group))]
        lines.append(cells)
    totals = ['Total']
    for problem in problems:
        group = [row for row in rows if row['problem'] == problem]
        solved = sum(map(_is_solved, group))
        totals += [_format_count(len(group)), _format_count(solved), _percentage(solved, len(group)), _format_seconds(median_seconds(group))]
    table = Figure(
        'rome-table',
        _tabular(
            'l' + 'rrrr' * len(problems),
            [
                ['', *(rf'\multicolumn{{4}}{{c}}{{{PROBLEM_NAMES[problem]}}}' for problem in problems)],
                ['$n$', *('Graphs', 'Solved', r'\%', 'Time') * len(problems)],
            ],
            [*lines, None, totals],
            rules=[(4 * i + 2, 4 * i + 5) for i in range(len(problems))],
        ),
        f'Rome graphs solved by the branch and bound algorithms within {time_limit:g} seconds, by number of vertices, '
        'and their median time in seconds.',
        is_table=True,
    )

    # Three groups of about the same number of graphs, by edges per vertex.
    edges_per_vertex = sorted({row['graph6']: int(row['m']) / int(row['n']) for row in rows}.values())
    low, high = (edges_per_vertex[len(edges_per_vertex) * i // 3] for i in (1, 2))
    styles = {
        'sparse graphs': (f'$m/n < {low:.2f}$', lambda ratio: ratio < low),
        'medium graphs': (f'${low:.2f} \\leq m/n < {high:.2f}$', lambda ratio: low <= ratio < high),
        'dense graphs': (f'$m/n \\geq {high:.2f}$', lambda ratio: ratio >= high),
    }
    x_range = min(int(row['n']) for row in rows), max(int(row['n']) for row in rows)
    curves = {}
    for problem in problems:
        for style, (_, has_style) in styles.items():
            by_size = _group(
                (row for row in rows if row['problem'] == problem and has_style(int(row['m']) / int(row['n']))),
                lambda row: int(row['n']) // ROME_CURVE_STEP,
            )
            curves[problem, style] = [
                ((i + 0.5) * ROME_CURVE_STEP - 0.5, 100 * sum(map(_is_solved, group)) / len(group), median_seconds(group))
                for i, group in sorted(by_size.items())
                if len(group) >= ROME_CURVE_MIN_GRAPHS
            ]
    y_range = _time_range([seconds for points in curves.values() for _, _, seconds in points], time_limit)
    axes = []
    for problem in problems:
        solved = [f'title={{{PROBLEM_NAMES[problem]}}}', 'xlabel={Vertices}', 'ylabel={Solved (\\%)}', *_limits(*x_range), 'ymin=-3', 'ymax=103']
        times = [f'title={{{PROBLEM_NAMES[problem]}}}', 'xlabel={Vertices}', 'ylabel={Seconds}', *_limits(*x_range), *_time_axis(y_range)]
        solved_plots, time_plots = [], [_limit_line(*x_range, time_limit)]
        for style, (legend, _) in styles.items():
            solved_plots.append(_plot(style, [(size, percentage) for size, percentage, _ in curves[problem, style]]))
            if not axes:
                solved_plots.append(rf'\addlegendentry{{{legend}}}')
            time_plots.append(_plot(style, [(size, seconds) for size, _, seconds in curves[problem, style]]))
        if not axes:
            solved += ['legend to name=rome-legend', 'legend columns=-1']
        axes += [_axis(solved, solved_plots), _axis(times, time_plots)]
    plot = Figure(
        'rome-times',
        _group_plot(axes, 2, 'rome-legend', WIDE_PLOT, 'vertical sep=4.5em, horizontal sep=4.5em'),
        'Rome graphs solved by the branch and bound algorithms, and their median time, against the number of vertices. The '
        'curves are three groups of about the same number of graphs, by edges per vertex, and each point has the graphs of '
        f'{ROME_CURVE_STEP} consecutive numbers of vertices. The times end where at most half of the graphs are solved, and the '
        f'dashed line is the time limit of {time_limit:g} seconds.',
    )
    return [table, plot]


def instance_figures(rows: list[dict], time_limit: float) -> list[Figure]:
    """A row for each single graph (E3): every method on the families of known thinness, and the branch and bound on the named graphs."""
    by_graph = collections.defaultdict(dict)
    for row in rows:
        if row['family'] in instances.FAMILIES and row['method'] in METHOD_NAMES:
            by_graph[row['problem'], row['family'], row['index']][row['method']] = row

    figures = []
    for problem in METHODS:
        methods = [method for method in METHOD_NAMES if any(
            key[0] == problem and key[1] != instances.NAMED and method in by_method for key, by_method in by_graph.items()
        )]
        lines = []
        for family_name, family in instances.FAMILIES.items():
            family_lines = []
            for instance in family.instances:
                by_method = by_graph.get((problem, family_name, instance.name))
                if family_name == instances.NAMED or not by_method:
                    continue
                times = [_time_or_status(by_method.get(method)) for method in methods]
                brito_times = [
                    'TO' if seconds is None else _format_brito_seconds(seconds) for seconds in instance.brito_seconds.get(problem, ())
                ] or ['', '']
                family_lines.append([instance.latex_name, *_size_and_value(by_method), *times, *brito_times])
            if lines and family_lines:
                lines.append(None)
            lines += family_lines
        if not lines:
            continue
        # After the columns of the graph, its size and its value.
        first = 5
        last = first + len(methods) - 1
        figures.append(Figure(
            f'{problem}-instances-table',
            _tabular(
                'lrrr' + 'r' * (len(methods) + 2),
                [
                    ['', '', '', '', rf'\multicolumn{{{len(methods)}}}{{c}}{{Our times}}', r"\multicolumn{2}{c}{Brito's times}"],
                    ['Graph', '$n$', '$m$', 'Value', *(SHORT_METHOD_NAMES[method] for method in methods), 'Z3', 'OptiMathSAT'],
                ],
                lines,
                rules=[(first, last), (last + 1, last + 2)],
            ),
            f'The {PROBLEM_NAMES[problem].lower()} of some families of graphs, and the seconds that each method takes to compute it. '
            f'TO and MO are the runs that exceed the time limit of {time_limit:g} seconds and the memory limit, and the runs marked -- '
            'were not done, as the method did not solve a smaller graph of the family, or it only takes graphs with at most 64 '
            'vertices. The last columns are the times that Brito '
            'reports for the same formulation, on another computer and with older versions of the solvers, where TO is a run that did not finish.',
            is_table=True,
        ))

    problems = [problem for problem in METHODS if any(key[:2] == (problem, instances.NAMED) for key in by_graph)]
    lines = []
    for instance in instances.FAMILIES[instances.NAMED].instances:
        # The rows of each problem.
        measured = [by_graph.get((problem, instances.NAMED, instance.name), {}).get(BRANCH_AND_BOUND) for problem in problems]
        if not any(measured):
            continue
        row = next(row for row in measured if row)
        lines.append([
            instance.latex_name, row['n'], row['m'],
            *(cell for row in measured for cell in (row['value'] if row and _is_solved(row) else '--', _time_or_status(row))),
        ])
    parts = [lines[i:i + MAX_TABLE_ROWS] for i in range(0, len(lines), MAX_TABLE_ROWS)]
    for i, part in enumerate(parts, start=1):
        figures.append(Figure(
            f'named-graphs-table-{i}',
            _tabular(
                'lrr' + 'rr' * len(problems),
                [
                    ['', '', '', *(rf'\multicolumn{{2}}{{c}}{{{PROBLEM_NAMES[problem]}}}' for problem in problems)],
                    ['Graph', '$n$', '$m$', *('Value', 'Time') * len(problems)],
                ],
                part,
                rules=[(2 * i + 4, 2 * i + 5) for i in range(len(problems))],
            ),
            'The thinness and proper thinness of the named graphs of SageMath, and the seconds that the branch and bound algorithms '
            f'take to compute them, with a time limit of {time_limit:g} seconds (part {i} of {len(parts)}).',
            is_table=True,
        ))
    return figures


def _size_and_value(by_method: dict[str, dict]) -> list[str]:
    """The vertices, the edges, and the value found by any method, which is the same for all of them."""
    row = next(iter(by_method.values()))
    values = [row['value'] for row in by_method.values() if _is_solved(row)]
    return [row['n'], row['m'], values[0] if values else '--']


def _time_or_status(row: dict | None) -> str:
    if row is None:
        return '--'
    if _is_solved(row):
        return _format_seconds(float(row['seconds']))
    return {TIMEOUT: 'TO', MEMORY: 'MO'}.get(row['status'], '--')


def bound_figures(rows: list[dict]) -> list[Figure]:
    """How close the bounds are to the exact values (E5)."""
    gaps_by_group = bounds.gaps_by_group(rows)
    # Without the separate bounds, the thinness alone isn't worth a table.
    if not any(len(by_bound) == len(bounds.BOUNDS) for by_bound in gaps_by_group.values()):
        return []
    lines = []
    for family in FAMILY_NAMES:
        for (group_family, series), by_bound in sorted(gaps_by_group.items()):
            if group_family != family:
                continue
            cells = []
            for bound in bounds.BOUNDS:
                gaps = by_bound.get(bound)
                cells += ['--'] * 4 if gaps is None else [
                    _format_count(len(gaps.differences)), _percentage(gaps.differences.count(0), len(gaps.differences)),
                    f'{gaps.average:.2f}', str(max(gaps.differences)),
                ]
            lines.append([FAMILY_NAMES[family] + (f', $p = {series}$' if family == RANDOM else ''), *cells])
    return [Figure(
        'bounds-table',
        _tabular(
            'l' + 'rrrr' * len(bounds.BOUNDS),
            [
                ['', *(rf'\multicolumn{{4}}{{c}}{{{name}}}' for name in BOUND_NAMES)],
                ['', *('Graphs', r'$=$ (\%)', 'Avg.', 'Max.') * len(bounds.BOUNDS)],
            ],
            lines,
            rules=[(4 * i + 2, 4 * i + 5) for i in range(len(bounds.BOUNDS))],
        ),
        'How close the bounds of the branch and bound algorithms are: the vertex separation and the heuristic are upper bounds, and '
        'the thinness is a lower bound for the proper thinness. For each one, the graphs for which both the bound and the exact '
        'value were computed, the percentage of them for which they are equal, and their average and maximum difference.',
        is_table=True,
    )]


def seen_states_figures(rows: list[dict]) -> list[Figure]:
    """The time of the branch and bound with smaller tables of seen states (E4)."""
    problems = [problem for problem in seen_states.GRAPHS if any(row['problem'] == problem for row in rows)]
    if not problems:
        return []
    default = seen_states.configuration_name(*seen_states.CONFIGURATIONS[0])
    lines = []
    for max_seen_entries, prefix_fraction in seen_states.CONFIGURATIONS:
        name = seen_states.configuration_name(max_seen_entries, prefix_fraction)
        cells = [_format_count(max_seen_entries), f'{prefix_fraction:g}']
        for problem in problems:
            graphs = seen_states.rows_by_graph(rows, problem)
            solved = [graph[name] for graph in graphs if name in graph and _is_solved(graph[name])]
            cells += [
                str(len(solved)),
                *(
                    _format_ratio(optimizations.mean_ratio(graphs, name, default, measure, 0))
                    for measure in (optimizations.seconds_of, optimizations.nodes_of)
                ),
                _format_mebibytes(max(float(row['peak_memory_mib']) for row in solved)) if solved else '--',
            ]
        if prefix_fraction < 1 and lines[-1] is not None and lines[-1][1] == '1':
            lines.append(None)
        lines.append(cells)
    return [Figure(
        'seen-states-table',
        _tabular(
            'rr' + 'rrrr' * len(problems),
            [
                ['', '', *(rf'\multicolumn{{4}}{{c}}{{{PROBLEM_NAMES[problem]}}}' for problem in problems)],
                ['States', 'Prefix', *('Solved', 'Time', 'Nodes', 'MiB') * len(problems)],
            ],
            lines,
            rules=[(4 * i + 3, 4 * i + 6) for i in range(len(problems))],
        ),
        'The branch and bound algorithms with at most the given number of seen states, and storing only the prefixes with at most the '
        f'given fraction of the vertices, on {len(seen_states.GRAPHS[problems[0]])} graphs for each problem. The time and the nodes are '
        'relative to those of the first row, as the geometric mean over the graphs that both solve. The memory is the maximum over '
        'the graphs solved.',
        is_table=True,
    )]


def optimization_figures(rows: list[dict]) -> list[Figure]:
    """The contribution of each rule of the branch and bound (E2)."""
    figures = []
    for problem in RULE_NAMES:
        by_graph = collections.defaultdict(dict)
        for row in rows:
            if row['problem'] == problem:
                by_graph[row['family'], row['series'], row['size'], row['index']][row['configuration']] = row
        if not by_graph:
            continue
        name = PROBLEM_NAMES[problem].lower()
        measured = {configuration for by_configuration in by_graph.values() for configuration in by_configuration}
        rules = RULE_NAMES[problem]

        steps = optimizations.cumulative_configurations(problem)
        missing = [label for label, configuration, _ in steps if configuration not in measured]
        if missing:
            print(f'{problem}: no table of the rules one at a time, as these steps have no runs: {", ".join(missing)}')
        else:
            lines = []
            previous = None
            for label, configuration, _ in steps:
                solved = sum(configuration in rows and _is_solved(rows[configuration]) for rows in by_graph.values())
                ratios = [
                    optimizations.mean_ratio(by_graph.values(), configuration, previous, measure, minimum) if previous else None
                    for measure, minimum in (
                        (optimizations.seconds_of, optimizations.MIN_SECONDS_FOR_RATIOS), (optimizations.nodes_of, 0),
                    )
                ]
                name_in_table = 'No rules' if previous is None else f'+ {rules[label.removeprefix("+ ")]}'
                lines.append([name_in_table, str(solved), *map(_format_ratio, ratios)])
                previous = configuration
            figures.append(Figure(
                f'{problem}-rules-one-at-a-time-table',
                _tabular('lrrr', [['Rules', 'Solved', 'Time', 'Nodes']], lines),
                f'The branch and bound for {name} as its rules are added one at a time, so the last row has all of them, on '
                f'{len(by_graph)} graphs. The time and the nodes searched are relative to those of the previous row, as the geometric '
                'mean over the graphs that both solve. Once some rules fail on at least half of the graphs of a size, the larger ones of '
                'that family count as not solved. The time leaves out the graphs that both solve in less than '
                f'{optimizations.MIN_SECONDS_FOR_RATIOS:g} seconds.',
                is_table=True,
            ))

        families = [family for family in FAMILY_NAMES if any(key[0] == family for key in by_graph)]
        configurations = [
            (f'{kind.capitalize()} {rules[rule]}', f'{kind} {rule}')
            for kind in ('without', 'with')
            for rule in optimizations.ARTICLE_ORDER[problem]
        ] + [('No rules', optimizations.NONE)]
        lines = [
            [label, *(
                _ratio_and_solved(
                    [by_configuration for key, by_configuration in by_graph.items() if family in (None, key[0])], configuration,
                )
                for family in [*families, None]
            )]
            for label, configuration in configurations
            if configuration in measured
        ]
        if configurations[-1][1] in measured:
            lines.insert(-1, None)
        figures.append(Figure(
            f'{problem}-rules-table',
            _tabular('l' + 'r' * (len(families) + 1), [['', *(FAMILY_NAMES[family] for family in families), 'All']], lines),
            f'Time of the branch and bound for {name} without each one of its rules, and with each rule that it does not use, relative '
            'to its time, as the geometric mean over the graphs that both solve, without those that both solve in less than '
            f'{optimizations.MIN_SECONDS_FOR_RATIOS:g} seconds. The subscript is how many more or fewer graphs it solves.',
            is_table=True,
        ))
    return figures


def _ratio_and_solved(graphs: list[dict[str, dict]], configuration: str) -> str:
    """The time of a configuration relative to the default, and how many more graphs it solves as a subscript."""
    ratio = optimizations.mean_ratio(
        graphs, configuration, optimizations.DEFAULT, optimizations.seconds_of, optimizations.MIN_SECONDS_FOR_RATIOS,
    )
    both_run = [rows for rows in graphs if configuration in rows and optimizations.DEFAULT in rows]
    difference = sum(_is_solved(rows[configuration]) - _is_solved(rows[optimizations.DEFAULT]) for rows in both_run)
    return _format_ratio(ratio) + (f'$_{{{difference:+d}}}$' if difference else '')


def minimal_graph_figures(directory: str) -> list[Figure]:
    """The number of minimal graphs of each order and value (E6), from the lists of `minimal_graphs/generate.py`."""
    counts = {problem: data.count_minimal_graphs(problem, directory) for problem in PROBLEM_NAMES}
    if not all(counts.values()):
        return []
    values = {problem: sorted({value for value, _ in counts[problem]}) for problem in counts}
    orders = sorted({order for problem in counts for _, order in counts[problem]})
    columns = [(problem, value) for problem in counts for value in values[problem]]
    lines = [
        [str(order), _format_count(CONNECTED_GRAPHS[order]), *(_format_count(counts[problem][value, order]) for problem, value in columns)]
        for order in orders
    ]
    totals = [sum(counts[problem][value, order] for order in orders) for problem, value in columns]
    rules = []
    for problem in counts:
        first = 3 if not rules else rules[-1][1] + 1
        rules.append((first, first + len(values[problem]) - 1))
    return [Figure(
        'minimal-graphs-table',
        _tabular(
            'rr' + 'r' * len(columns),
            [
                ['', '', *(rf'\multicolumn{{{len(values[problem])}}}{{c}}{{{PROBLEM_NAMES[problem]}}}' for problem in counts)],
                ['$n$', 'Connected graphs', *(f'${value}$' for _, value in columns)],
            ],
            [*lines, None, ['Total', '', *map(_format_count, totals)]],
            rules=rules,
        ),
        f'Minimal graphs with $n \\leq {orders[-1]}$ vertices for each value of the thinness and the proper thinness, up to isomorphism. '
        'A graph is minimal for a value if it has that value and all its proper induced subgraphs have a smaller one. Minimal graphs '
        'are connected, so the number of connected graphs is given as a reference. The only minimal graph of value $1$ is $K_1$.',
        is_table=True,
    )]


def median_seconds(rows: list[dict]) -> float | None:
    """The median time, with the graphs not solved as the slowest. None if at most half of them were solved."""
    if not rows:
        return None
    median = statistics.median(map(_seconds_or_infinity, rows))
    return median if math.isfinite(median) else None


def _seconds_or_infinity(row: dict) -> float:
    return float(row['seconds']) if _is_solved(row) else math.inf


def _is_solved(row: dict) -> bool:
    return row['status'] == OK


def _largest_solved_size(method: str, medians: dict, sizes: list[int]) -> int | None:
    """The largest size for which a method solves more than half of the graphs of every density."""
    solved = [size for size in sizes if all(medians.get((method, density, size)) for density in DENSITIES)]
    return max(solved, default=None)


def _group(rows: Iterable[dict], key: Callable[[dict], tuple]) -> dict[tuple, list[dict]]:
    groups = collections.defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def _method_plots(
    panels: list[tuple[str, dict[str, list[tuple[float, float | None]]]]],
    methods: list[str],
    x_label: str,
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    time_limit: float,
) -> str:
    """A plot for each panel, given by its title and the points of each method, with the same axes and legend."""
    columns = 3
    # Each plot needs its own name for the legend.
    legend = f'methods-legend-{x_label.lower()}-{len(panels)}-{x_range[1]:g}'
    axes = []
    for i, (title, points) in enumerate(panels):
        options = [f'title={{{title}}}', *_limits(*x_range, margin=0), *_time_axis(y_range)]
        if i % columns == 0:
            options.append('ylabel={Seconds}')
        else:
            options.append('yticklabels={}')
        if i + columns >= len(panels):
            options.append(f'xlabel={{{x_label}}}')
        else:
            options.append('xticklabels={}')
        if x_label == 'Vertices':
            # Without ticks at the ends, as their labels would touch the ones of the next plot.
            options.append('xtick distance=10')
        plots = [_limit_line(*x_range, time_limit)]
        for method in methods:
            plots.append(_plot(method, points[method]))
            if i == 0:
                plots.append(rf'\addlegendentry{{{METHOD_NAMES[method]}}}')
        if i == 0:
            options += [f'legend to name={legend}', 'legend columns=3']
        axes.append(_axis(options, plots))
    return _group_plot(axes, columns, legend, SMALL_PLOT, 'vertical sep=2.2em, horizontal sep=1em')


def _box_plots(panels: list[tuple[str, dict[float, list[float]]]], time_limit: float) -> str:
    all_seconds = [seconds for _, by_density in panels for values in by_density.values() for seconds in values]
    y_range = _time_range(all_seconds, time_limit)
    axes = []
    for i, (title, by_density) in enumerate(panels):
        plots = [_limit_line(0, 1, time_limit)]
        for density, seconds in by_density.items():
            quartiles = [min(value, time_limit) for value in _quartiles(seconds)]
            names = ['lower whisker', 'lower quartile', 'median', 'upper quartile', 'upper whisker']
            prepared = ', '.join(f'{name}={value:.4g}' for name, value in zip(names, quartiles))
            plots.append(
                rf'\addplot[boxplot prepared={{draw position={density}, box extend=0.05, {prepared}}}, '
                r'color=T-Q-V1!80!black, fill=T-Q-V1!25, solid] coordinates {};'
            )
        options = [
            f'title={{{title}}}', 'xlabel={Density}', 'boxplot/draw direction=y', *_limits(0, 1, margin=0),
            *_time_axis(y_range), 'xtick={0.1,0.3,...,0.9}',
        ]
        if i == 0:
            options.append('ylabel={Seconds}')
        axes.append(_axis(options, plots))
    return _group_plot(axes, 2, None, WIDE_PLOT, 'horizontal sep=3.5em')


def _quartiles(values: list[float]) -> list[float]:
    """The minimum, the quartiles and the maximum. The quartiles are values of the list, as some can be infinite."""
    ordered = sorted(values)
    return [ordered[round((len(ordered) - 1) * i / 4)] for i in range(5)]


def _group_plot(axes: list[str], columns: int, legend: str | None, size: list[str], separation: str) -> str:
    rows = math.ceil(len(axes) / columns)
    options = ['experiment', *size, f'group style={{group size={columns} by {rows}, {separation}}}']
    lines = [r'\begin{tikzpicture}', rf'\begin{{groupplot}}[{", ".join(options)}]', *axes, r'\end{groupplot}', r'\end{tikzpicture}']
    if legend:
        lines += ['', rf'\pgfplotslegendfromname{{{legend}}}']
    return '\n'.join(lines) + '\n'


def _axis(options: list[str], plots: list[str]) -> str:
    return '\n'.join([rf'\nextgroupplot[{", ".join(options)}]', *plots])


def _plot(style: str, points: list[tuple[float, float | None]]) -> str:
    """A curve, which is cut at the points without a value.

    Without any values it is still there, outside of the plot, so that the legend has every style.
    """
    if all(y is None for _, y in points):
        points = [(-1, 1)]
    coordinates = ' '.join(f'({x:g},{"nan" if y is None else format(y, ".3g")})' for x, y in points)
    return rf'\addplot[{style}] coordinates {{{coordinates}}};'


def _limit_line(x_min: float, x_max: float, time_limit: float) -> str:
    margin = x_max - x_min
    return rf'\addplot[time limit] coordinates {{({x_min - margin:g},{time_limit:g}) ({x_max + margin:g},{time_limit:g})}};'


def _time_axis(y_range: tuple[float, float]) -> list[str]:
    exponents = range(math.ceil(math.log10(y_range[0])), math.floor(math.log10(y_range[1])) + 1)
    ticks = ','.join(f'1e{exponent}' for exponent in exponents)
    return ['ymode=log', f'ymin={y_range[0]:g}', f'ymax={y_range[1]:g}', f'ytick={{{ticks}}}']


def _limits(minimum: float, maximum: float, margin: float = 0.03) -> list[str]:
    space = (maximum - minimum) * margin
    return [f'xmin={minimum - space:g}', f'xmax={maximum + space:g}']


def _time_range(seconds: Iterable[float | None], time_limit: float) -> tuple[float, float]:
    """The range of the axis of the times, from the power of ten below the fastest one to a bit over the time limit."""
    fastest = min((value for value in seconds if value and math.isfinite(value)), default=time_limit)
    return 10 ** math.floor(math.log10(fastest)), time_limit * 2


def _tabular(
    columns: str,
    header: list[list[str]],
    lines: list[list[str] | None],
    rules: list[tuple[int, int]] = (),
) -> str:
    """A table with a rule below each group of columns of the first row of the header. A line that is None is a rule."""
    text = [rf'\begin{{tabular}}{{@{{}}{columns}@{{}}}}', r'\toprule']
    for i, cells in enumerate(header):
        text.append(' & '.join(cells) + r' \\')
        if i == 0 and rules:
            text.append(' '.join(rf'\cmidrule(lr){{{first}-{last}}}' for first, last in rules))
    text.append(r'\midrule')
    text += [r'\midrule' if cells is None else ' & '.join(cells) + r' \\' for cells in lines]
    return '\n'.join([*text, r'\bottomrule', r'\end{tabular}']) + '\n'


def _percentage(count: int, total: int) -> str:
    """Rounded, but only 100 if they are all solved, and only 0 if none is."""
    if not total:
        return '--'
    percentage = 100 * count / total
    if 0 < count < total:
        percentage = min(max(percentage, 1), 99)
    return f'{percentage:.0f}'


def _format_seconds(seconds: float | None) -> str:
    if seconds is None:
        return '--'
    if seconds < 0.001:
        return '$<$0.001'
    if seconds < 1:
        return f'{seconds:.3f}'
    return f'{seconds:.1f}' if seconds < 100 else _format_count(seconds)


def _format_brito_seconds(seconds: float) -> str:
    """With the two decimals of his tables."""
    return f'{seconds:,.2f}'.replace(',', r'\,')


def _format_ratio(ratio: float | None) -> str:
    if ratio is None:
        return '--'
    if ratio < 0.1:
        return f'{ratio:.3f}'
    return f'{ratio:.2f}' if ratio < 10 else _format_count(ratio)


def _format_count(count: float) -> str:
    return f'{count:,.0f}'.replace(',', r'\,')


def _format_mebibytes(mebibytes: float) -> str:
    return '$<$1' if mebibytes < 1 else _format_count(mebibytes)


def _preview(figures: list[Figure], directory: str) -> str:
    lines = [r'\documentclass{article}', r'\input{preamble}', rf'\input{{{directory}/setup}}', r'\begin{document}']
    for figure in figures:
        environment = 'table' if figure.is_table else 'figure'
        content = rf'\input{{{directory}/{figure.name}}}'
        if figure.is_table:
            # The widest tables are shrunk to the width of the page.
            content = rf'\footnotesize\setlength{{\tabcolsep}}{{4pt}}\resizebox{{\ifdim\width>\textwidth\textwidth\else\width\fi}}{{!}}{{{content}}}'
        lines += [
            rf'\begin{{{environment}}}[htbp]', r'\centering',
            *([rf'\caption{{{figure.caption}}}', content] if figure.is_table else [content, rf'\caption{{{figure.caption}}}']),
            rf'\end{{{environment}}}', r'\clearpage' if not figure.is_table else '',
        ]
    return '\n'.join([*lines, r'\end{document}']) + '\n'


def write_figures(figures: list[Figure], output: str):
    os.makedirs(output, exist_ok=True)
    files = {'setup': SETUP, 'preview': _preview(figures, os.path.basename(os.path.normpath(output)))}
    files |= {figure.name: figure.content for figure in figures}
    for name, content in files.items():
        with open(os.path.join(output, f'{name}.tex'), 'w') as file:
            file.write('% Written by experiments/figures.py, do not edit.\n' + content)
    for figure in figures:
        print(f'{figure.name}.tex')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--comparison', default=comparison.DEFAULT_OUTPUT, help='the comparison of the methods, on every family but the Rome graphs')
    parser.add_argument('--rome', default=comparison.ROME_OUTPUT, help='the branch and bound on the Rome graphs')
    parser.add_argument('--optimizations', default=optimizations.DEFAULT_OUTPUT)
    parser.add_argument('--seen-states', default=seen_states.DEFAULT_OUTPUT)
    parser.add_argument('--minimal-graphs', default=data.DATA_DIR, help='the directory of the lists of minimal graphs')
    parser.add_argument('--time-limit', type=float, default=comparison.DEFAULT_TIME_LIMIT)
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    for path in sorted({arguments.comparison, arguments.rome, arguments.optimizations, arguments.seen_states}):
        if not os.path.exists(path):
            print(f'{path} does not exist, so its plots and tables are left out')
    comparison_rows = comparison.read_rows(arguments.comparison)
    write_figures(
        random_graph_figures(comparison_rows, arguments.time_limit)
        + instance_figures(comparison_rows, arguments.time_limit)
        + rome_figures(comparison.read_rows(arguments.rome), arguments.time_limit)
        + optimization_figures(optimizations.read_rows(arguments.optimizations))
        + seen_states_figures(comparison.read_rows(arguments.seen_states))
        + bound_figures(comparison_rows + ([] if arguments.rome == arguments.comparison else comparison.read_rows(arguments.rome)))
        + minimal_graph_figures(arguments.minimal_graphs),
        arguments.output,
    )
