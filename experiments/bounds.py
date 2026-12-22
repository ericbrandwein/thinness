"""How close the bounds of the branch and bound are to the thinness and the proper thinness.

    python -m experiments.bounds [--input FILE]

It reads the output of `experiments/comparison.py`, which must have the branch and bound
on both problems, and the methods `vertex-separation` and `heuristic`, on the same graphs:

    python -m experiments.comparison --methods vertex-separation heuristic --families ...

The bounds are the vertex separation, over the thinness; the thinness, under the proper
thinness; and the heuristic, over the proper thinness. For each group of graphs, it prints
on how many graphs both the bound and the exact value are known, the percentage of them
where they are equal, and their average and largest difference.

The graphs whose exact value isn't known are left out, so this says nothing about the
hardest ones.
"""
import argparse
import collections
import dataclasses

from experiments.comparison import (
    BRANCH_AND_BOUND,
    DEFAULT_OUTPUT,
    HEURISTIC,
    OK,
    PROPER_THINNESS,
    THINNESS,
    VERTEX_SEPARATION,
    read_rows,
)

# For each bound, the problem and method that compute it, and the problem whose value it bounds.
BOUNDS = {
    'vertex separation, thinness': ((THINNESS, VERTEX_SEPARATION), THINNESS),
    'thinness, proper thinness': ((THINNESS, BRANCH_AND_BOUND), PROPER_THINNESS),
    'heuristic, proper thinness': ((PROPER_THINNESS, HEURISTIC), PROPER_THINNESS),
}


@dataclasses.dataclass
class Gaps:
    """The differences between a bound and the exact value, on each graph of a group."""
    differences: list[int]

    @property
    def equal_percentage(self) -> float:
        return 100 * self.differences.count(0) / len(self.differences)

    @property
    def average(self) -> float:
        return sum(self.differences) / len(self.differences)


def gaps_by_group(rows: list[dict]) -> dict[tuple[str, str], dict[str, Gaps]]:
    """For each family and series, and each bound with some graph where it can be compared, the differences."""
    # A graph can be in several families, but it is only once in each group.
    values = collections.defaultdict(dict)
    for row in rows:
        if row['status'] == OK:
            values[row['family'], row['series'], row['graph6'], row['index']][row['problem'], row['method']] = int(row['value'])

    differences = collections.defaultdict(lambda: collections.defaultdict(list))
    for (family, series, _, _), by_method in values.items():
        for name, (bound, problem) in BOUNDS.items():
            exact = by_method.get((problem, BRANCH_AND_BOUND))
            if bound in by_method and exact is not None:
                differences[family, series][name].append(abs(by_method[bound] - exact))
    return {
        group: {name: Gaps(by_bound[name]) for name in BOUNDS if name in by_bound}
        for group, by_bound in differences.items()
    }


def summarize(rows: list[dict]):
    for name in BOUNDS:
        print(f'\n{name}:')
        print('\t'.join(['family', 'series', 'graphs', 'equal', 'average difference', 'largest difference']))
        for (family, series), by_bound in gaps_by_group(rows).items():
            if name in by_bound:
                gaps = by_bound[name]
                print('\t'.join([
                    family, series, str(len(gaps.differences)), f'{gaps.equal_percentage:.0f}%', f'{gaps.average:.2f}',
                    str(max(gaps.differences)),
                ]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input', default=DEFAULT_OUTPUT)
    summarize(read_rows(parser.parse_args().input))
