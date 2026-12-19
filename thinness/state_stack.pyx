from libc.string cimport memcpy
from cysignals.memory cimport sig_free, sig_malloc, sig_realloc


cdef class StateStack:
    """A stack of states of the dynamic programming algorithms, for graphs with at most 64 vertices.

    A state is its placed vertices, `words_per_part` words for each of `parts_used`
    parts, and a number `other_parts` of parts that aren't stored, such as the
    classes without suffix neighbors. Each state is stored as the words of its parts,
    then its placed vertices, then `parts_used` and `other_parts` in one word, so that
    it can be popped from the end.
    """

    def __cinit__(self, int words_per_part):
        self.words_per_part = words_per_part
        self.capacity = 1024
        self.size = 0
        self.data = <uint64_t*>sig_malloc(self.capacity * sizeof(uint64_t))
        if self.data == NULL:
            raise MemoryError

    def __dealloc__(self):
        sig_free(self.data)

    cdef int push_state(self, uint64_t placed, uint64_t* parts, int parts_used, int other_parts) except -1:
        cdef size_t part_words = parts_used * self.words_per_part
        cdef uint64_t* new_data
        while self.size + part_words + 2 > self.capacity:
            new_data = <uint64_t*>sig_realloc(self.data, 2 * self.capacity * sizeof(uint64_t))
            if new_data == NULL:
                raise MemoryError('No room for more states')
            self.data = new_data
            self.capacity *= 2
        memcpy(self.data + self.size, parts, part_words * sizeof(uint64_t))
        self.data[self.size + part_words] = placed
        self.data[self.size + part_words + 1] = <uint64_t>parts_used | (<uint64_t>other_parts << 8)
        self.size += part_words + 2
        return 0

    cdef void pop_state(self, uint64_t* placed, uint64_t* parts, int* parts_used, int* other_parts) noexcept:
        cdef uint64_t header = self.data[self.size - 1]
        parts_used[0] = header & 0xFF
        other_parts[0] = header >> 8
        placed[0] = self.data[self.size - 2]
        cdef size_t part_words = parts_used[0] * self.words_per_part
        self.size -= part_words + 2
        memcpy(parts, self.data + self.size, part_words * sizeof(uint64_t))
