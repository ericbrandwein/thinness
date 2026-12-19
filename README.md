# Graph Thinness algorithms

Calculate the thinness and proper thinness of a graph, and obtain an optimal (strongly) consistent solution.

Includes two exact algorithms:
- One is a branch and bound algorithm with some greedy optimizations.
- The other one uses the Z3 SMT solver to obtain a solution from an integer constraints formulation.

Both calculate the thinness and the proper thinness. The B&B algorithm is much faster than the other one.

## Classification of small graphs
The minimal graphs for each thinness and proper thinness value for graphs with up to 11 vertices are published in Zenodo: <!-- TODO: DOI -->. A graph is minimal if every proper induced subgraph has a smaller value.

They are generated with [minimal_graphs](minimal_graphs/):

```bash
pipenv run python -m minimal_graphs.generate 11
```

It writes the lists to `data/generated/`, as CSV files with the graph6 of each graph. As both parameters are hereditary, a graph is minimal if its value is larger than the values of the graphs obtained by removing one of its vertices, which are looked up in tables of the smaller orders. The tables also keep an optimal order of each graph for the proper thinness, so the proper thinness of most graphs is found by inserting a vertex in the order of a graph without it. The graphs with 10 vertices take about 40 CPU minutes, and the ones with 11 vertices about 79 CPU hours. It needs the nauty library, see [Requirements](#requirements).

[thinness/data.py](thinness/data.py) reads the lists, either the generated ones or the ones from Zenodo, compressed with xz or not. By default, they are read from `data/generated/`:

```python
from thinness.data import load_graphs_by_thinness, load_graphs_by_proper_thinness

# For each value, the minimal graphs with up to 9 vertices, as Sage graphs.
graphs_by_thinness = load_graphs_by_thinness(9)
graphs_by_proper_thinness = load_graphs_by_proper_thinness(9, directory='path/to/the/lists')
```

Removing a vertex lowers the thinness by at most one, but it can lower the proper thinness by two: `I?BvUqw]?` and `IUZurzmmo` have proper thinness 5, and removing any of their vertices leaves a graph with proper thinness 3. With 11 vertices, `JEnfnZ{}r}?`, `JEnfnZ{}rv?` and `JUZurzm}t}?` have proper thinness 6, and removing any of their vertices leaves a graph with proper thinness at most 4. They are the only such graphs with up to 11 vertices.

## Requirements
- Python >=3.11, <3.15
- pipenv
- A C compiler
- Only to generate the minimal graphs: the nauty library, with its headers in `/usr/include/nauty`. In Arch Linux, it's the `nauty` package.
- Only to compare with OptiMathSAT in the experiments: the OptiMathSAT binary, which `pipenv run python -m thinness.optimathsat download` puts in `tools/optimathsat/` (Linux x86-64). It is available for research and evaluation purposes only, so it isn't part of the repository. The environment variable `OPTIMATHSAT` can point to another binary.

SageMath doesn't need to be installed. pipenv installs the parts of it that are used from [passagemath](https://github.com/passagemath/passagemath), which splits SageMath into packages that can be installed with pip.

## Setting up the environment
1. Run `pipenv install`
2. Run `pipenv run build` to compile the `.pyx` files

Without the nauty library, `minimal_graphs/classify.pyx` doesn't compile, so the build ends with an error after compiling the rest of the files. To compile only the algorithms, run `pipenv run cythonize -i thinness/*.pyx proper_thinness/*.pyx` instead.

Done! Now you can import the algorithms in any Python script in this directory and run it. For example:

```bash
pipenv run python example.py
```

This should print all graphs of up to 8 vertices as [graph6 strings](https://users.cecs.anu.edu.au/~bdm/data/formats.txt) with their corresponding thinness.

## Running the tests

After setting up the environment, run:

```bash
pipenv run test
```

Without the nauty library, `tests/minimal_graphs/test_generate.py` fails to import `minimal_graphs.classify`, and the rest of the tests run as usual.
Without OptiMathSAT, its tests are skipped.

## Using Docker

If you cannot install the dependencies for some reason, you can use the provided Dockerfile to build a container with all of them, nauty included. You will need to have Docker and `docker-buildx` installed. In Debian/Ubuntu:

```
sudo snap install docker
```

In Arch Linux:

```
pacman -Sy docker docker-buildx
```

In the root directory of the project, run:

```bash
sudo docker build -t thinness_sage . # This can take a while, took 8 minutes last time I ran it.
```
This will build the image with the name `thinness_sage`. You can then run the container with:

```bash
sudo docker run -p 8080:8080 --mount type=bind,source=.,target=/thinness-sage -it thinness_sage
```

Once inside the container, run `pipenv run build` and done! You have a working environment where you can run your scripts. Inside the container try

```bash
pipenv run python example.py
```
