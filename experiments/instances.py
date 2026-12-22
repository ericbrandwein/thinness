"""The single graphs of the experiments: those of Brito's thesis, families with known thinness, and named graphs.

The instances of Brito are the grids up to 6x6, T4 to T12 and M3 to M5, from chapter 7 of
*Sobre la thinness en un grafo* (FCEN-UBA, 2020), with the values and the seconds of its
tables 7.1 to 7.4. He used Z3 4.8.7 and OptiMathSAT 1.6.3 on a 3.2 GHz Core i5 with 16 GB.
"""
import dataclasses
from collections.abc import Callable, Iterable

from sage.graphs.graph import Graph
from sage.graphs.graph_generators import graphs

THINNESS = 'thinness'
PROPER_THINNESS = 'proper-thinness'


@dataclasses.dataclass
class Instance:
    """A graph, with its name in LaTeX, and its thinness and proper thinness if they are known, by problem.

    `brito_seconds` has the times of Brito for Z3 and OptiMathSAT, by problem. A time is
    None if the solver didn't finish.
    """
    name: str
    generate: Callable[[], Graph]
    latex_name: str
    known_values: dict[str, int] = dataclasses.field(default_factory=dict)
    brito_seconds: dict[str, tuple[float | None, float | None]] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Family:
    """The instances of a family, by increasing number of vertices.

    If the family is nested, each graph is an induced subgraph of the next ones, so its
    thinness and proper thinness are at most theirs. A method other than the branch and
    bound that doesn't solve a graph isn't run on the larger ones.
    """
    instances: list[Instance]
    is_nested: bool


def crown_graph(vertices_per_side: int) -> Graph:
    """The complete bipartite graph without a perfect matching."""
    graph = graphs.CompleteBipartiteGraph(vertices_per_side, vertices_per_side)
    graph.delete_edges((i, vertices_per_side + i) for i in range(vertices_per_side))
    return graph


def complement_of_matching(edges: int) -> Graph:
    return (graphs.CompleteGraph(2) * edges).complement()


# For each grid of Brito, its thinness and proper thinness, each with the seconds of Z3 and OptiMathSAT.
_BRITO_GRIDS = {
    (2, 2): ((2, 0.01, 0.01), (2, 0.01, 0.01)),
    (3, 3): ((2, 0.06, 0.09), (3, 0.06, 0.10)),
    (4, 4): ((3, 1.30, 0.88), (3, 1.10, 1.04)),
    (4, 5): ((3, 4.22, 2.02), (3, 7.12, 2.41)),
    (3, 7): ((2, 1.66, 2.21), (3, 5.44, 2.94)),
    (4, 6): ((3, 19.49, 3.32), (3, 27.98, 5.42)),
    (5, 5): ((3, 38.34, 5.67), (4, 67.13, 9.61)),
    (4, 7): ((3, 82.53, 7.19), (3, 98.19, 8.67)),
    (5, 6): ((3, 219.73, 10.09), (4, 227.57, 17.23)),
    (4, 8): ((3, 230.28, 12.80), (3, 333.96, 16.06)),
    (5, 7): ((3, 1207.05, 29.65), (4, 523.71, 37.15)),
    (6, 6): ((4, 3647.89, 244.20), (4, None, 55.20)),
}
_LARGER_GRIDS = [(7, 7), (8, 8), (9, 9)]
# By number of edges of the matching, the seconds of Z3 and OptiMathSAT.
_BRITO_COMPLEMENTS_OF_MATCHINGS = {2: (0.01, 0.01), 3: (0.02, 0.01), 4: (0.12, 0.10), 5: (4.12, 1.73), 6: (951.93, 184.25)}
# The thinness, and the seconds of Z3 and OptiMathSAT.
_BRITO_MYCIELSKI = {3: (2, 0.01, 0.01), 4: (4, 1.45, 0.01), 5: (5, 2251.18, 620.13)}


def _grids() -> Iterable[Instance]:
    for rows, columns in [*_BRITO_GRIDS, *_LARGER_GRIDS]:
        results = dict(zip((THINNESS, PROPER_THINNESS), _BRITO_GRIDS.get((rows, columns), ())))
        yield Instance(
            f'{rows}x{columns}',
            lambda rows=rows, columns=columns: graphs.Grid2dGraph(rows, columns),
            rf'${rows} \times {columns}$ grid',
            {problem: value for problem, (value, _, _) in results.items()},
            {problem: (z3, optimathsat) for problem, (_, z3, optimathsat) in results.items()},
        )


def _complements_of_matchings() -> Iterable[Instance]:
    for edges in [2, 3, 4, 5, 6, 7, 8, 10, 12, 14]:
        brito_seconds = _BRITO_COMPLEMENTS_OF_MATCHINGS.get(edges)
        yield Instance(
            f'T{2 * edges}',
            lambda edges=edges: complement_of_matching(edges),
            rf'$\overline{{{edges}K_2}}$',
            # With a class for each pair of non-adjacent vertices, every order is strongly consistent.
            {THINNESS: edges, PROPER_THINNESS: edges},
            {} if brito_seconds is None else {THINNESS: brito_seconds},
        )


def _mycielski_graphs() -> Iterable[Instance]:
    for k in [3, 4, 5, 6]:
        value, *brito_seconds = _BRITO_MYCIELSKI.get(k, (None,))
        yield Instance(
            f'M{k}',
            lambda k=k: graphs.MycielskiGraph(k),
            f'$M_{k}$',
            {} if value is None else {THINNESS: value},
            {} if value is None else {THINNESS: tuple(brito_seconds)},
        )


def _crowns() -> Iterable[Instance]:
    for k in range(3, 14):
        yield Instance(f'crown-{k}', lambda k=k: crown_graph(k), rf'$K_{{{k},{k}}} - {k}K_2$', {THINNESS: k - 1})


def _hypercubes() -> Iterable[Instance]:
    for dimension in range(2, 7):
        yield Instance(f'Q{dimension}', lambda dimension=dimension: graphs.CubeGraph(dimension), f'$Q_{dimension}$')


# The generators of Sage for the connected named graphs with 8 to 70 vertices, and their names.
# Those that are in the other families, that aren't simple to name, or that need optional
# packages are left out.
_NAMED_GRAPHS = {
    'WagnerGraph': 'Wagner',
    'MurtyGraph': 'Murty',
    'PetersenGraph': 'Petersen',
    'KrackhardtKiteGraph': 'Krackhardt kite',
    'HerschelGraph': 'Herschel',
    'GoldnerHararyGraph': 'Goldner--Harary',
    'BidiakisCube': 'Bidiakis cube',
    'CubeplexGraph': 'Cubeplex',
    'DurerGraph': r'D\"urer',
    'FranklinGraph': 'Franklin',
    'FruchtGraph': 'Frucht',
    'TietzeGraph': 'Tietze',
    'TruncatedTetrahedralGraph': 'Truncated tetrahedron',
    'TwinplexGraph': 'Twinplex',
    'ChvatalGraph': r"Chv\'atal",
    'HeawoodGraph': 'Heawood',
    'PoussinGraph': 'Poussin',
    'MoebiusKantorGraph': r'M\"obius--Kantor',
    'SousselierGraph': 'Sousselier',
    'HoffmanGraph': 'Hoffman',
    'ClebschGraph': 'Clebsch',
    'ShrikhandeGraph': 'Shrikhande',
    'ErreraGraph': 'Errera',
    'BlanusaFirstSnarkGraph': r'First Blanu\v{s}a snark',
    'BlanusaSecondSnarkGraph': r'Second Blanu\v{s}a snark',
    'PappusGraph': 'Pappus',
    'RobertsonGraph': 'Robertson',
    'DesarguesGraph': 'Desargues',
    'FlowerSnark': 'Flower snark',
    'FolkmanGraph': 'Folkman',
    'BrinkmannGraph': 'Brinkmann',
    'KittellGraph': 'Kittell',
    'MarkstroemGraph': r'Markstr\"om',
    'McGeeGraph': 'McGee',
    'NauruGraph': 'Nauru',
    'Klein7RegularGraph': 'Klein 7-regular',
    'F26AGraph': 'F26A',
    'HoltGraph': 'Holt',
    'SchlaefliGraph': r'Schl\"afli',
    'CoxeterGraph': 'Coxeter',
    'DoubleStarSnark': 'Double-star snark',
    'TutteCoxeterGraph': 'Tutte--Coxeter',
    'DyckGraph': 'Dyck',
    'WellsGraph': 'Wells',
    'SylvesterGraph': 'Sylvester',
    'WienerArayaGraph': 'Wiener--Araya',
    'TutteGraph': 'Tutte',
    'SzekeresSnarkGraph': 'Szekeres snark',
    'WatkinsSnarkGraph': 'Watkins snark',
    'HoffmanSingletonGraph': 'Hoffman--Singleton',
    'HarborthGraph': 'Harborth',
    'EllinghamHorton54Graph': 'Ellingham--Horton 54',
    'GrayGraph': 'Gray',
    'Klein3RegularGraph': 'Klein 3-regular',
    'SimsGewirtzGraph': 'Sims--Gewirtz',
    'GossetGraph': 'Gosset',
    'PerkelGraph': 'Perkel',
    'BuckyBall': 'Buckyball',
    'Balaban10Cage': 'Balaban 10-cage',
    'HarriesGraph': 'Harries',
    'HarriesWongGraph': 'Harries--Wong',
    'MeredithGraph': 'Meredith',
}

GRID = 'grid'
COMPLEMENT_OF_MATCHING = 'complement-of-kK2'
MYCIELSKI = 'mycielski'
CROWN = 'crown'
HYPERCUBE = 'hypercube'
NAMED = 'named'
FAMILIES = {
    GRID: Family(list(_grids()), is_nested=False),
    COMPLEMENT_OF_MATCHING: Family(list(_complements_of_matchings()), is_nested=True),
    MYCIELSKI: Family(list(_mycielski_graphs()), is_nested=True),
    CROWN: Family(list(_crowns()), is_nested=True),
    HYPERCUBE: Family(list(_hypercubes()), is_nested=True),
    NAMED: Family([Instance(name, getattr(graphs, name), latex_name) for name, latex_name in _NAMED_GRAPHS.items()], is_nested=False),
}


def find(family: str, name: str) -> Instance:
    return next(instance for instance in FAMILIES[family].instances if instance.name == name)
