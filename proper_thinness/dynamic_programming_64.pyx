"""Proper thinness by dynamic programming over the types of the partial strongly consistent solutions.

This is the algorithm of theorem `fact:proper-thinness-dp-algorithm` of the article,
for graphs with at most 64 vertices.

Each class of a state has a next vertex: the unplaced vertex that will come right
after its greatest vertex x, or none if the class is closed. The next vertices of
the classes are all different. A state is the set of placed vertices, the suffix
neighbors and the next vertex of each open class, and the number of closed classes,
whose suffix neighbors don't matter anymore.

From a state, either the next vertex w of an open class is appended to it, if every
suffix neighbor of x after w is a neighbor of w, or an unplaced vertex that is no
class's next vertex is put in a new class. Then the class of the vertex v just
placed is closed, or its next vertex is chosen among the unplaced vertices that are
no other class's next vertex and that are not forbidden: adjacent to some placed
vertex before v that isn't adjacent to v.

As in `thinness/dynamic_programming_64.pyx`, the states are explored in increasing
number of classes, so the first state that places every vertex has the minimum
number of classes, and the states are remembered by their key, without the number
of closed classes, in the table of the seen states of the branch and bound. The
first time a key is expanded is with the fewest closed classes, and the states with
the same key and more closed classes are dominated
(Partial Strongly Consistent Solution Equivalence).
"""
from libc.stdint cimport uint64_t
from cysignals.signals cimport sig_check
from sage.graphs.graph import Graph

from thinness.seen_states cimport SeenStates
from thinness.state_stack cimport StateStack

MAX_VERTICES = 64


cdef extern from *:
    int __builtin_ctzll(unsigned long long) nogil


def calculate_proper_thinness_with_dynamic_programming(
    graph: Graph,
    upper_bound=None,
    count_states=False,
    max_states=None,
):
    """The proper thinness of `graph`, which must have at most 64 vertices.

    `upper_bound` is exclusive: if the proper thinness is at least `upper_bound`,
    returns `upper_bound`. With `count_states`, also returns the number of states
    expanded. Raises MemoryError if there is no memory for more states, or if more
    than `max_states` states would be expanded.
    """
    cdef _Context ctx = _Context(graph, max_states)
    cdef int bound = graph.order() + 1 if upper_bound is None else min(upper_bound, graph.order() + 1)
    proper_thinness = _search(ctx, bound)
    if count_states:
        return proper_thinness, ctx.seen_states.size
    return proper_thinness


cdef class _Context:
    cdef int n
    cdef uint64_t all_vertices
    cdef uint64_t neighbors[64]
    # The keys of the states already expanded.
    cdef SeenStates seen_states
    # The states to expand with the current number of classes, and with one more.
    cdef StateStack current
    cdef StateStack next

    def __cinit__(self, graph: Graph, max_states):
        cdef int n = graph.order()
        if n > MAX_VERTICES:
            raise ValueError(f'Graphs must have at most {MAX_VERTICES} vertices')
        self.n = n
        self.all_vertices = (<uint64_t>1 << n) - 1 if n < 64 else ~<uint64_t>0
        labels = {vertex: i for i, vertex in enumerate(graph.vertex_iterator())}
        cdef int i
        for i in range(64):
            self.neighbors[i] = 0
        for u, v in graph.edge_iterator(labels=False):
            if u != v:
                self.neighbors[labels[u]] |= <uint64_t>1 << labels[v]
                self.neighbors[labels[v]] |= <uint64_t>1 << labels[u]
        cdef size_t max_size = <size_t>-1
        if max_states is not None:
            max_size = max_states
        # Each open class is stored as its suffix neighbors and its next vertex, as a set of one vertex.
        self.seen_states = SeenStates(1, max(n, 1), max_size, sets_per_part=2)
        self.current = StateStack(2)
        self.next = StateStack(2)


cdef int _search(_Context ctx, int upper_bound) except -1:
    """The minimum number of classes of a strongly consistent solution, or `upper_bound` if it isn't less."""
    cdef uint64_t parts[130]
    cdef uint64_t remaining[130]
    cdef uint64_t placed
    cdef uint64_t unplaced
    cdef uint64_t next_vertices
    cdef uint64_t candidates
    cdef uint64_t bit
    cdef uint64_t after
    cdef int open_parts
    cdef int closed_parts
    cdef int remaining_parts
    cdef int vertex
    cdef int classes = 0
    cdef int i
    cdef int j
    cdef size_t size_before
    cdef StateStack swap

    ctx.current.push_state(0, parts, 0, 0)
    while classes < upper_bound:
        while ctx.current.size > 0:
            sig_check()
            ctx.current.pop_state(&placed, parts, &open_parts, &closed_parts)
            if placed == ctx.all_vertices:
                return classes
            size_before = ctx.seen_states.size
            if ctx.seen_states.contains_or_add_words(placed, parts, open_parts):
                continue
            if ctx.seen_states.size == size_before:
                raise MemoryError('No room for more states')

            unplaced = ctx.all_vertices & ~placed
            next_vertices = 0
            for i in range(open_parts):
                next_vertices |= parts[2 * i + 1]

            # Append the next vertex of each open class to it.
            for i in range(open_parts):
                bit = parts[2 * i + 1]
                vertex = __builtin_ctzll(bit)
                after = unplaced & ~bit
                if parts[2 * i] & after & ~ctx.neighbors[vertex]:
                    continue
                remaining_parts = 0
                for j in range(open_parts):
                    if j != i:
                        remaining[2 * remaining_parts] = parts[2 * j] & after
                        remaining[2 * remaining_parts + 1] = parts[2 * j + 1]
                        remaining_parts += 1
                _place(ctx, ctx.current, placed, vertex, remaining, remaining_parts, next_vertices & ~bit, closed_parts)

            # Put each vertex that is no class's next vertex in a new class.
            if classes + 1 < upper_bound:
                candidates = unplaced & ~next_vertices
                while candidates:
                    vertex = __builtin_ctzll(candidates)
                    bit = <uint64_t>1 << vertex
                    candidates &= candidates - 1
                    after = unplaced & ~bit
                    for j in range(open_parts):
                        remaining[2 * j] = parts[2 * j] & after
                        remaining[2 * j + 1] = parts[2 * j + 1]
                    _place(ctx, ctx.next, placed, vertex, remaining, open_parts, next_vertices, closed_parts)

        swap = ctx.current
        ctx.current = ctx.next
        ctx.next = swap
        classes += 1
    return upper_bound


cdef int _place(
    _Context ctx,
    StateStack stack,
    uint64_t placed,
    int vertex,
    uint64_t* parts,
    int parts_used,
    uint64_t next_vertices,
    int closed_parts,
) except -1:
    """Pushes the states where `vertex` is placed after `placed`, and its class is closed
    or gets a next vertex. The other open classes are `parts[:2 * parts_used]`, already
    without `vertex` in their suffix neighbors, and their next vertices are `next_vertices`.
    `parts` must have room for one more class.
    """
    cdef uint64_t bit = <uint64_t>1 << vertex
    cdef uint64_t new_placed = placed | bit
    cdef uint64_t unplaced = ctx.all_vertices & ~new_placed
    cdef uint64_t non_neighbors = placed & ~ctx.neighbors[vertex]
    cdef uint64_t forbidden = 0
    cdef uint64_t candidates
    cdef uint64_t next_bit
    while non_neighbors:
        forbidden |= ctx.neighbors[__builtin_ctzll(non_neighbors)]
        non_neighbors &= non_neighbors - 1

    _push(ctx, stack, new_placed, parts, parts_used, closed_parts + 1)
    parts[2 * parts_used] = ctx.neighbors[vertex] & unplaced
    candidates = unplaced & ~next_vertices & ~forbidden
    while candidates:
        next_bit = candidates & (~candidates + 1)
        candidates &= candidates - 1
        parts[2 * parts_used + 1] = next_bit
        _push(ctx, stack, new_placed, parts, parts_used + 1, closed_parts)
    return 0


cdef inline int _push(
    _Context ctx,
    StateStack stack,
    uint64_t placed,
    uint64_t* parts,
    int parts_used,
    int closed_parts,
) except -1:
    """Pushes the state, unless its key was already expanded."""
    if not ctx.seen_states.contains_words(placed, parts, parts_used):
        stack.push_state(placed, parts, parts_used, closed_parts)
    return 0
