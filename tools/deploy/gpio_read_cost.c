// Offline only. No MMIO addresses, output operations, application or link step.
typedef unsigned u32;
typedef struct { u32 before, input, latch, after; } Sample;
_Static_assert(sizeof(Sample)==16,"slot");
static inline __attribute__((always_inline)) u32 cycles(void) {
    u32 c;
    __asm__ volatile("rsr.ccount %0" : "=a"(c) :: "memory");
    return c;
}
void observe_pair(volatile const u32 *in, volatile const u32 *out, Sample *dst) {
    u32 a=cycles();
    u32 i=*in;
    u32 o=*out;
    u32 b=cycles();
    *dst=(Sample){a,i,o,b};
}
