"""Thinness by dynamic programming over the types of the partial consistent solutions, with 64-bit words.

This is the algorithm of `thinness/dynamic_programming.py` (theorem
`fact:thinness-dp-algorithm` of the article), for graphs with at most 64 vertices,
which is far more than the DP can handle anyway.

A state is the set of placed vertices, the suffix neighbors of each class that has
some, and the number of classes without suffix neighbors, which accept any vertex.
A vertex can be appended to a class if the suffix neighbors of the class are
contained in those of the vertex. It is only put in a new class if every class has
suffix neighbors, as appending it to a class without them gives the same state with
one class less.

Instead of computing the states level by level up to an upper bound, the states are
explored in increasing number of classes: appending a vertex to a class keeps the
number of classes, and putting it in a new class adds one. All the states with k
classes are expanded before those with k + 1, so the first state that places every
vertex has the minimum number of classes. No upper bound is needed, and only the
states with at most thin(G) classes are visited, which is the bound of the theorem
with k = thin(G).

Two states with the same placed vertices and the same suffix neighbors of their
classes (the same key) only differ in the number of classes without suffix
neighbors, and the one with fewer classes dominates the other (Type Dominance
Lemma). The first time a key is expanded is with the fewest classes, so it is
enough to remember which keys were expanded, in the same table as the seen states of
the branch and bound.
"""
from libc.stdint cimport uint64_t
from libc.string cimport memcpy
from cysignals.memory cimport sig_free, sig_malloc, sig_realloc
from cysignals.signals cimport sig_check
from sage.graphs.graph import Graph

from thinness.seen_states cimport SeenStates

MAX_VERTICES = 64


cdef extern from *:
    int __builtin_ctzll(unsigned long long) nogil


def calculate_thinness_with_dynamic_programming(
    graph: Graph,
    upper_bound=None,
    count_states=False,
    max_states=None,
):
    """The thinness of `graph`, which must have at most 64 vertices.

    `upper_bound` is exclusive: if the thinness is at least `upper_bound`, returns
    `upper_bound`. With `count_states`, also returns the number of states expanded.
    Raises MemoryError if there is no memory for more states, or if more than
    `max_states` states would be expanded.
    """
    cdef _Context ctx = _Context(graph, max_states)
    cdef int bound = graph.order() + 1 if upper_bound is None else min(upper_bound, graph.order() + 1)
    thinness = _search(ctx, bound)
    if count_states:
        return thinness, ctx.seen_states.size
    return thinness


cdef class _Context:
    cdef int n
    cdef uint64_t all_vertices
    cdef uint64_t neighbors[64]
    # The keys of the states already expanded.
    cdef SeenStates seen_states
    # The states to expand with the current number of classes, and with one more.
    cdef _Stack current
    cdef _Stack next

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
        self.seen_states = SeenStates(1, max(n, 1), max_size)
        self.current = _Stack()
        self.next = _Stack()


cdef int _search(_Context ctx, int upper_bound) except -1:
    """The minimum number of classes of a consistent solution, or `upper_bound` if it isn't less."""
    cdef uint64_t parts[65]
    cdef uint64_t remaining[65]
    cdef uint64_t new_parts[65]
    cdef uint64_t placed
    cdef uint64_t unplaced
    cdef uint64_t candidates
    cdef uint64_t bit
    cdef uint64_t vertex_suffix_neighbors
    cdef uint64_t part
    cdef uint64_t new_placed
    cdef int parts_used
    cdef int free_parts
    cdef int remaining_parts
    cdef int now_free_parts
    cdef int vertex
    cdef int classes = 0
    cdef int i
    cdef int j
    cdef bint repeated
    cdef size_t size_before
    cdef _Stack swap

    ctx.current.push_state(0, parts, 0, 0)
    while classes < upper_bound:
        while ctx.current.size > 0:
            sig_check()
            ctx.current.pop_state(&placed, parts, &parts_used, &free_parts)
            if placed == ctx.all_vertices:
                return classes
            size_before = ctx.seen_states.size
            if ctx.seen_states.contains_or_add_words(placed, parts, parts_used):
                continue
            if ctx.seen_states.size == size_before:
                raise MemoryError('No room for more states')

            unplaced = ctx.all_vertices & ~placed
            candidates = unplaced
            while candidates:
                vertex = __builtin_ctzll(candidates)
                bit = <uint64_t>1 << vertex
                candidates &= candidates - 1
                new_placed = placed | bit
                vertex_suffix_neighbors = ctx.neighbors[vertex] & unplaced & ~bit
                # The suffix neighbors of the classes once the vertex is placed. The
                # classes whose only suffix neighbor was the vertex no longer have any.
                remaining_parts = 0
                now_free_parts = free_parts
                for i in range(parts_used):
                    part = parts[i] & ~bit
                    if part:
                        remaining[remaining_parts] = part
                        remaining_parts += 1
                    else:
                        now_free_parts += 1

                # Append the vertex to a class without suffix neighbors, or else put it in a new class.
                remaining[remaining_parts] = vertex_suffix_neighbors
                if now_free_parts > 0:
                    _push(ctx, ctx.current, new_placed, remaining, remaining_parts, vertex_suffix_neighbors, now_free_parts - 1)
                elif classes + 1 < upper_bound:
                    _push(ctx, ctx.next, new_placed, remaining, remaining_parts, vertex_suffix_neighbors, 0)

                # Append the vertex to each class whose suffix neighbors are contained in its own.
                for i in range(remaining_parts):
                    part = remaining[i]
                    if part & ~vertex_suffix_neighbors:
                        continue
                    repeated = False
                    for j in range(i):
                        if remaining[j] == part:
                            repeated = True
                            break
                    if repeated:
                        continue
                    # The class now ends in the vertex, so its suffix neighbors are those of the vertex.
                    memcpy(new_parts, remaining, remaining_parts * sizeof(uint64_t))
                    new_parts[i] = new_parts[remaining_parts - 1]
                    new_parts[remaining_parts - 1] = vertex_suffix_neighbors
                    _push(ctx, ctx.current, new_placed, new_parts, remaining_parts - 1, vertex_suffix_neighbors, now_free_parts)

        swap = ctx.current
        ctx.current = ctx.next
        ctx.next = swap
        classes += 1
    return upper_bound


cdef inline int _push(
    _Context ctx,
    _Stack stack,
    uint64_t placed,
    uint64_t* parts,
    int parts_used,
    uint64_t last_part,
    int free_parts,
) except -1:
    """Pushes the state whose classes have the suffix neighbors `parts[:parts_used]`, the
    suffix neighbors `last_part` of the class of the vertex just placed, which must be
    in `parts[parts_used]`, and `free_parts` other classes without suffix neighbors.

    States whose key was already expanded are skipped.
    """
    if last_part:
        parts_used += 1
    else:
        free_parts += 1
    if not ctx.seen_states.contains_words(placed, parts, parts_used):
        stack.push_state(placed, parts, parts_used, free_parts)
    return 0


cdef class _Stack:
    """A stack of states. Each state is stored as the suffix neighbors of its classes
    with suffix neighbors, then its placed vertices, then the number of those classes
    and of the classes without suffix neighbors in one word."""
    cdef uint64_t* data
    cdef size_t size
    cdef size_t capacity

    def __cinit__(self):
        self.capacity = 1024
        self.size = 0
        self.data = <uint64_t*>sig_malloc(self.capacity * sizeof(uint64_t))
        if self.data == NULL:
            raise MemoryError

    def __dealloc__(self):
        sig_free(self.data)

    cdef inline int push_state(self, uint64_t placed, uint64_t* parts, int parts_used, int free_parts) except -1:
        cdef size_t words = parts_used + 2
        cdef uint64_t* new_data
        if self.size + words > self.capacity:
            new_data = <uint64_t*>sig_realloc(self.data, 2 * self.capacity * sizeof(uint64_t))
            if new_data == NULL:
                raise MemoryError('No room for more states')
            self.data = new_data
            self.capacity *= 2
        memcpy(self.data + self.size, parts, parts_used * sizeof(uint64_t))
        self.data[self.size + parts_used] = placed
        self.data[self.size + parts_used + 1] = <uint64_t>parts_used | (<uint64_t>free_parts << 8)
        self.size += words
        return 0

    cdef inline void pop_state(self, uint64_t* placed, uint64_t* parts, int* parts_used, int* free_parts) noexcept:
        cdef uint64_t header = self.data[self.size - 1]
        parts_used[0] = header & 0xFF
        free_parts[0] = header >> 8
        placed[0] = self.data[self.size - 2]
        self.size -= parts_used[0] + 2
        memcpy(parts, self.data + self.size, parts_used[0] * sizeof(uint64_t))
