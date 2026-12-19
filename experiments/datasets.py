"""Downloads and reads the graph datasets of the experiments.

    python -m experiments.datasets rome [--directory DIRECTORY]

The Rome graphs are 11,534 graphs with 10 to 110 vertices, from
http://graphdrawing.org/data/, one GraphML file per graph, named
`grafo<id>.<number of vertices>.graphml`.
"""
import argparse
import os
import re
import shutil
import tarfile
import tempfile
import urllib.request
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator

from sage.graphs.graph import Graph

ROME_URL = 'http://graphdrawing.org/data/rome-graphml.tgz'
DEFAULT_ROME_DIRECTORY = 'data/rome'
_ROME_FILE_NAME = re.compile(r'grafo(\d+)\.(\d+)\.graphml')


def download_rome(directory: str = DEFAULT_ROME_DIRECTORY):
    """Downloads the Rome graphs into `directory`."""
    os.makedirs(directory, exist_ok=True)
    with urllib.request.urlopen(ROME_URL) as response, tempfile.TemporaryFile() as archive:
        shutil.copyfileobj(response, archive)
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode='r:gz') as tar:
            for member in tar.getmembers():
                if member.isfile() and _ROME_FILE_NAME.fullmatch(os.path.basename(member.name)):
                    member.name = os.path.basename(member.name)
                    tar.extract(member, directory, filter='data')


def rome_graph_files(directory: str = DEFAULT_ROME_DIRECTORY) -> list[tuple[int, int, str]]:
    """The number of vertices, the id and the path of each Rome graph, sorted by number of vertices and id."""
    if not os.path.isdir(directory):
        raise FileNotFoundError(f'No Rome graphs in {directory}, download them with `python -m experiments.datasets rome`')
    files = []
    for name in os.listdir(directory):
        match = _ROME_FILE_NAME.fullmatch(name)
        if match:
            files.append((int(match[2]), int(match[1]), os.path.join(directory, name)))
    return sorted(files)


def read_graphml(path: str) -> Graph:
    """The undirected graph of a GraphML file, with its vertices relabelled 0, ..., n-1 in the order of the file.

    Loops and repeated edges are ignored.
    """
    root = ElementTree.parse(path).getroot()
    namespace = root.tag[:root.tag.index('}') + 1] if root.tag.startswith('{') else ''
    graph_element = root.find(f'{namespace}graph')
    labels = {}
    for node in graph_element.iter(f'{namespace}node'):
        labels[node.get('id')] = len(labels)
    graph = Graph(len(labels))
    for edge in graph_element.iter(f'{namespace}edge'):
        u, v = labels[edge.get('source')], labels[edge.get('target')]
        if u != v:
            graph.add_edge(u, v)
    return graph


def rome_graphs(directory: str = DEFAULT_ROME_DIRECTORY) -> Iterator[tuple[int, Graph]]:
    """The id and the graph of each Rome graph, by number of vertices and id."""
    for _, graph_id, path in rome_graph_files(directory):
        yield graph_id, read_graphml(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('dataset', choices=['rome'])
    parser.add_argument('--directory', default=DEFAULT_ROME_DIRECTORY)
    arguments = parser.parse_args()
    download_rome(arguments.directory)
    print(f'{len(rome_graph_files(arguments.directory))} Rome graphs in {arguments.directory}')
