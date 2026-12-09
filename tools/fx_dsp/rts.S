/* rts.S -- the two prologue/epilogue helpers GCC calls at -Os on the C6x
 * (normally in libgcc, which this toolchain was built without).
 *
 * Calling convention, from the compiled code (objdump of fx.o):
 *   callp __c6xabi_push_rts, a3   -- save the callee-saved registers, return
 *                                    to a3
 *   callp __c6xabi_pop_rts, a3    -- restore them and return to the
 *                                    function's CALLER through the restored
 *                                    b3 (never returns to the call site)
 * Saved: B14 (data page), A10-A15, B10-B15, B3 (+B2 to keep the double-word
 * pairs aligned) = 56 bytes, B15 stays 8-aligned. The two routines are exact
 * mirrors (post-decrement stores, pre-increment loads), so the layout only
 * has to agree with itself; nothing reads these slots by offset.
 * Branch delay slots: 5 instructions after each branch are part of it. */
        .text
        .align  2
        .global __c6xabi_push_rts
        .type   __c6xabi_push_rts, @function
__c6xabi_push_rts:
        stw     .d2t2   b14, *b15--[2]
        stdw    .d2t1   a15:a14, *b15--
||      b       .s2x    a3
        stdw    .d2t2   b13:b12, *b15--
        stdw    .d2t1   a13:a12, *b15--
        stdw    .d2t2   b11:b10, *b15--
        stdw    .d2t1   a11:a10, *b15--
        stdw    .d2t2   b3:b2, *b15--

        .align  2
        .global __c6xabi_pop_rts
        .type   __c6xabi_pop_rts, @function
__c6xabi_pop_rts:
        lddw    .d2t2   *++b15, b3:b2
        lddw    .d2t1   *++b15, a11:a10
        lddw    .d2t2   *++b15, b11:b10
        lddw    .d2t1   *++b15, a13:a12
        lddw    .d2t2   *++b15, b13:b12
        lddw    .d2t1   *++b15, a15:a14
||      b       .s2     b3
        ldw     .d2t2   *++b15[2], b14
        nop     4
