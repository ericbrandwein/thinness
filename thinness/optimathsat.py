"""Thinness and proper thinness with the OptiMathSAT optimization solver, on the same model as Z3.

    python -m thinness.optimathsat download [--directory DIRECTORY]

The model is the SMT formulation of `thinness/z3.pyx`, written as SMT-LIB 2 by Z3,
and solved by the `optimathsat` binary. Brito's thesis found OptiMathSAT much faster
than Z3 on this formulation.

OptiMathSAT is available for research and evaluation purposes only, so it isn't
part of the repository: `download` puts it in `tools/optimathsat`. The environment
variable OPTIMATHSAT can point to another binary.
"""
import argparse
import contextlib
import ctypes
import os
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import urllib.request

from sage.graphs.graph import Graph

from thinness.z3 import K_THIN_VAR_NAME, Z3ProperThinnessSolver, Z3ThinnessSolver

VERSION = '1.7.3'
URL = f'https://optimathsat.disi.unitn.it/releases/optimathsat-{VERSION}/optimathsat-{VERSION}-linux-64-bit.tar.gz'
DEFAULT_DIRECTORY = 'tools/optimathsat'
ENVIRONMENT_VARIABLE = 'OPTIMATHSAT'
OPTIONS = ['-optimization=true', '-model_generation=true']
# prctl option that sends a signal to the process when its parent dies (Linux).
_PR_SET_PDEATHSIG = 1
# What OptiMathSAT is told to print after the objective.
_END = 'end of the objectives'
_OBJECTIVE = re.compile(rf'\({K_THIN_VAR_NAME} (\d+)\)')


def binary_path() -> str:
    """The path of the `optimathsat` binary."""
    path = os.environ.get(ENVIRONMENT_VARIABLE) or os.path.join(DEFAULT_DIRECTORY, 'bin', 'optimathsat')
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f'OptiMathSAT not found at {path}: run `python -m thinness.optimathsat download`, '
            f'or set {ENVIRONMENT_VARIABLE} to its binary',
        )
    return path


def thinness_with_optimathsat(graph: Graph, statistics: dict | None = None) -> int:
    """The thinness of `graph`, whose vertices must be 0, ..., n - 1. For `statistics`, see `solve_smtlib`."""
    return solve_smtlib(Z3ThinnessSolver(graph.order()).smtlib(graph), statistics)


def proper_thinness_with_optimathsat(graph: Graph, statistics: dict | None = None) -> int:
    """The proper thinness of `graph`, whose vertices must be 0, ..., n - 1. For `statistics`, see `solve_smtlib`."""
    return solve_smtlib(Z3ProperThinnessSolver(graph.order()).smtlib(graph), statistics)


def solve_smtlib(script: str, statistics: dict | None = None) -> int:
    """The minimum of the objective of `script`, as OptiMathSAT finds it.

    If the process is interrupted, for example by an alarm, OptiMathSAT is killed,
    and it is also killed if this process dies, for example killed by the time limit of
    the experiments.

    If `statistics` is given, its `'solver_memory_mib'` is set to the peak resident
    memory of OptiMathSAT, even if it is interrupted.
    """
    output = ''
    finished = False
    with subprocess.Popen(
        [binary_path(), *OPTIONS],
        preexec_fn=_die_with_parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as process:
        try:
            with contextlib.suppress(BrokenPipeError):
                process.stdin.write(f'{script}(get-objectives)\n(echo "{_END}")\n')
                process.stdin.flush()
            for line in process.stdout:
                if line.strip().strip('"') == _END:
                    finished = True
                    break
                output += line
        finally:
            # It is still running, waiting for more input, so its peak memory can be read.
            if statistics is not None:
                statistics['solver_memory_mib'] = _peak_memory_mib(process.pid)
            process.kill()
            # Closing it writes what an interrupted write left, which nobody reads now.
            with contextlib.suppress(BrokenPipeError):
                process.stdin.close()
    if not finished or '(error' in output or not output.startswith('sat'):
        raise RuntimeError(f'OptiMathSAT failed with code {process.returncode}: {output.strip()}')
    match = _OBJECTIVE.search(output)
    if match is None:
        raise RuntimeError(f'OptiMathSAT found no optimum: {output.strip()}')
    return int(match.group(1))


def _peak_memory_mib(pid: int) -> float:
    """The peak resident memory of a process, or 0 if it has already finished."""
    with open(f'/proc/{pid}/status') as status:
        return next((int(line.split()[1]) / 1024 for line in status if line.startswith('VmHWM:')), 0)


def _die_with_parent():
    ctypes.CDLL(None, use_errno=True).prctl(_PR_SET_PDEATHSIG, signal.SIGKILL)


def download(directory: str = DEFAULT_DIRECTORY):
    """Downloads the Linux 64-bit release of OptiMathSAT into `directory`."""
    os.makedirs(directory, exist_ok=True)
    with urllib.request.urlopen(URL) as response, tempfile.TemporaryFile() as archive:
        shutil.copyfileobj(response, archive)
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode='r:gz') as tar:
            for member in tar.getmembers():
                # Drop the top directory, optimathsat-<version>-linux-64-bit.
                parts = member.name.split('/', 1)
                if len(parts) < 2 or not parts[1]:
                    continue
                member.name = parts[1]
                tar.extract(member, directory, filter='data')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['download'])
    parser.add_argument('--directory', default=DEFAULT_DIRECTORY)
    arguments = parser.parse_args()
    download(arguments.directory)
    print(f'OptiMathSAT {VERSION} in {arguments.directory}')
