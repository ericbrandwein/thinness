"""What the experiment scripts measure and check besides the times, and which runs they skip."""
import collections
import math
from collections.abc import Hashable, Iterable


def resident_memory_mib(field: str = 'VmRSS', pid: int | str = 'self') -> float | None:
    """The resident memory of a process now (`VmRSS`) or its peak (`VmHWM`), in MiB, or None if it has finished."""
    try:
        with open(f'/proc/{pid}/status') as status:
            return next((int(line.split()[1]) / 1024 for line in status if line.startswith(f'{field}:')), None)
    except (FileNotFoundError, ProcessLookupError):
        return None


class PeakMemory:
    """How much the resident memory of this process grows, at its peak, from when this is created."""

    def __init__(self):
        # Sets the peak to the memory used now (Linux).
        with open('/proc/self/clear_refs', 'w') as clear_refs:
            clear_refs.write('5')
        self.start = resident_memory_mib()

    def growth_mib(self) -> float:
        return max(resident_memory_mib('VmHWM') - self.start, 0)


class UnsolvedSizes:
    """The sizes from which a series of graphs that grow isn't run, as it takes too long.

    A series has several graphs of each size. Once at least half of the graphs of a size
    aren't solved, the larger ones are skipped, so that a few hard graphs don't leave out
    the larger sizes. There is no median time from that size on, as it needs more than half
    of them solved.
    """

    def __init__(self, runs: Iterable[tuple[Hashable, int]]):
        """`runs` has the series and the size of every run of the experiment, including those already done."""
        self._graphs = collections.Counter(runs)
        self._unsolved = collections.Counter()
        self._stops_at = {}

    def record(self, series: Hashable, size: int):
        """Takes into account a graph that was run and not solved."""
        self._unsolved[series, size] += 1
        if 2 * self._unsolved[series, size] >= self._graphs[series, size]:
            self._stops_at[series] = min(self._stops_at.get(series, math.inf), size)

    def is_skipped(self, series: Hashable, size: int) -> bool:
        return size > self._stops_at.get(series, math.inf)


def check_same_columns(output: str, columns: list[str]):
    """Stops if the CSV file `output` has other columns, as new rows would be misaligned with them."""
    try:
        with open(output, newline='') as file:
            header = file.readline().rstrip('\r\n')
    except FileNotFoundError:
        return
    if header and header != ','.join(columns):
        raise SystemExit(f'{output} has other columns than the current ones: use another --output, or add the missing columns')


def check_same_settings(output: str, rows: Iterable[dict], settings: dict[str, object]):
    """Stops if some row was done with other settings, as its measures aren't comparable with the new ones."""
    for row in rows:
        for column, value in settings.items():
            if row[column] != '' and float(row[column]) != float(value):
                raise SystemExit(f'{output} has runs with {column} = {row[column]}, not {value}: use another --output')
