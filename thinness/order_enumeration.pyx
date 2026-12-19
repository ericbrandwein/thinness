"""Thinness and proper thinness by trying every order of the vertices, as in Bonomo and de Estrada.

For a fixed order, two vertices u < v conflict if they can't be in the same class:
for thinness, if some w > v is adjacent to u and not to v, and for proper thinness,
also if some w < u is adjacent to v and not to u. A partition is consistent with
the order if and only if no class has two conflicting vertices.

If u < v < x, u doesn't conflict with v and v doesn't conflict with x, then u
doesn't conflict with x. So the pairs that don't conflict, ordered by the order,
form a partial order, whose chains are the classes of the consistent partitions.
The minimum number of classes is the minimum number of chains that cover it, which
is n minus a maximum matching of the bipartite graph with an edge from u to v for
each such pair u < v (Fulkerson's proof of Dilworth's theorem).

Graphs must have at most 64 vertices, which is far more than the n! orders allow.
"""
from libc.stdint cimport uint64_t
from cysignals.memory cimport sig_calloc, sig_free
from cysignals.signals cimport sig_check
from sage.graphs.graph import Graph

MAX_VERTICES = 64


cdef extern from *:
    int __builtin_ctzll(unsigned long long) nogil


def thinness_by_order_enumeration(graph: Graph, int lower_bound=1) -> int:
    """The thinness of `graph`, as the minimum over every order of its vertices.

    Stops as soon as an order needs at most `lower_bound` classes.
    """
    return _minimum_over_orders(graph, lower_bound, proper=False)


def proper_thinness_by_order_enumeration(graph: Graph, int lower_bound=1) -> int:
    """The proper thinness of `graph`, as the minimum over every order of its vertices.

    Stops as soon as an order needs at most `lower_bound` classes.
    """
    return _minimum_over_orders(graph, lower_bound, proper=True)


def classes_for_order(graph: Graph, order: list, bint proper=False) -> int:
    """The minimum number of classes of a partition (strongly, if `proper`) consistent with `order`."""
    cdef _Context ctx = _Context(graph)
    labels = {vertex: i for i, vertex in enumerate(graph.vertex_iterator())}
    cdef int i
    for i in range(ctx.n):
        ctx.order[i] = labels[order[i]]
    return _classes_for_order(ctx, proper)


cdef int _minimum_over_orders(graph: Graph, int lower_bound, bint proper) except -1:
    cdef _Context ctx = _Context(graph)
    if ctx.n == 0:
        return 0
    cdef int i
    for i in range(ctx.n):
        ctx.order[i] = i
    cdef int best = ctx.n
    cdef int classes
    while True:
        sig_check()
        classes = _classes_for_order(ctx, proper)
        if classes < best:
            best = classes
            if best <= lower_bound:
                return best
        if not _next_permutation(ctx.order, ctx.n):
            return best


cdef class _Context:
    """The graph, as the neighbors of each vertex, and the scratch arrays for one order."""
    cdef int n
    cdef uint64_t* neighbors
    cdef int* order
    # The vertices after and before each position of the order.
    cdef uint64_t* after
    cdef uint64_t* before
    # The positions after each position whose vertex doesn't conflict with its vertex.
    cdef uint64_t* successors
    # The position matched to each position, as the end of an edge, or -1.
    cdef int* matched_to

    def __cinit__(self, graph: Graph):
        cdef int n = graph.order()
        if n > MAX_VERTICES:
            raise ValueError(f'Graphs must have at most {MAX_VERTICES} vertices')
        self.n = n
        # At least one of each, so that they are not NULL for the empty graph.
        self.neighbors = <uint64_t*>sig_calloc(n + 1, sizeof(uint64_t))
        self.order = <int*>sig_calloc(n + 1, sizeof(int))
        self.after = <uint64_t*>sig_calloc(n + 1, sizeof(uint64_t))
        self.before = <uint64_t*>sig_calloc(n + 1, sizeof(uint64_t))
        self.successors = <uint64_t*>sig_calloc(n + 1, sizeof(uint64_t))
        self.matched_to = <int*>sig_calloc(n + 1, sizeof(int))
        if (
            self.neighbors == NULL or self.order == NULL or self.after == NULL
            or self.before == NULL or self.successors == NULL or self.matched_to == NULL
        ):
            raise MemoryError
        labels = {vertex: i for i, vertex in enumerate(graph.vertex_iterator())}
        for u, v in graph.edge_iterator(labels=False):
            if u != v:
                self.neighbors[labels[u]] |= _bit(labels[v])
                self.neighbors[labels[v]] |= _bit(labels[u])

    def __dealloc__(self):
        sig_free(self.neighbors)
        sig_free(self.order)
        sig_free(self.after)
        sig_free(self.before)
        sig_free(self.successors)
        sig_free(self.matched_to)


cdef inline uint64_t _bit(int i) noexcept:
    return (<uint64_t>1) << i


cdef int _classes_for_order(_Context ctx, bint proper) noexcept:
    """The minimum number of classes of a partition consistent with `ctx.order`."""
    cdef int n = ctx.n
    cdef int* order = ctx.order
    cdef uint64_t* neighbors = ctx.neighbors
    cdef int i, j
    cdef uint64_t vertices = 0
    for i in range(n):
        ctx.before[i] = vertices
        vertices |= _bit(order[i])
    vertices = 0
    for i in range(n - 1, -1, -1):
        ctx.after[i] = vertices
        vertices |= _bit(order[i])

    cdef int u, v
    cdef bint conflict
    for i in range(n):
        u = order[i]
        ctx.successors[i] = 0
        for j in range(i + 1, n):
            v = order[j]
            conflict = neighbors[u] & ~neighbors[v] & ctx.after[j] != 0
            if proper and not conflict:
                conflict = neighbors[v] & ~neighbors[u] & ctx.before[i] != 0
            if not conflict:
                ctx.successors[i] |= _bit(j)

    for j in range(n):
        ctx.matched_to[j] = -1
    cdef int matching = 0
    cdef uint64_t visited
    for i in range(n):
        visited = 0
        if _augment(ctx, i, &visited):
            matching += 1
    return n - matching


cdef bint _augment(_Context ctx, int i, uint64_t* visited) noexcept:
    """Whether the matching can be augmented with a path from the position `i`, as in Kuhn's algorithm."""
    cdef uint64_t candidates = ctx.successors[i]
    cdef int j
    while candidates != 0:
        j = __builtin_ctzll(candidates)
        candidates &= candidates - 1
        if visited[0] & _bit(j):
            continue
        visited[0] |= _bit(j)
        if ctx.matched_to[j] == -1 or _augment(ctx, ctx.matched_to[j], visited):
            ctx.matched_to[j] = i
            return True
    return False


cdef bint _next_permutation(int* elements, int n) noexcept:
    """Rearrange `elements` into the next permutation in lexicographic order, or return False if it is the last one."""
    cdef int i = n - 2
    while i >= 0 and elements[i] >= elements[i + 1]:
        i -= 1
    if i < 0:
        return False
    cdef int j = n - 1
    while elements[j] <= elements[i]:
        j -= 1
    elements[i], elements[j] = elements[j], elements[i]
    j = n - 1
    i += 1
    while i < j:
        elements[i], elements[j] = elements[j], elements[i]
        i += 1
        j -= 1
    return True
