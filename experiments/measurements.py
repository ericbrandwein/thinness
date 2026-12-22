"""What the experiment scripts measure and check besides the times."""
from collections.abc import Iterable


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
