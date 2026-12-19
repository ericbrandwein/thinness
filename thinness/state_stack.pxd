cimport cython
from libc.stdint cimport uint64_t


@cython.final
cdef class StateStack:
    cdef int words_per_part
    cdef uint64_t* data
    cdef size_t size
    cdef size_t capacity

    cdef int push_state(self, uint64_t placed, uint64_t* parts, int parts_used, int other_parts) except -1
    cdef void pop_state(self, uint64_t* placed, uint64_t* parts, int* parts_used, int* other_parts) noexcept
