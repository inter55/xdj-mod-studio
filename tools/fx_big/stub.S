/* the old engine's spot (0xC005F4C0): a jump into the top memory. The hook
 * at 0xC0008D64 is a +-4 MB branch and cannot reach it. b31 is caller-saved
 * and the caller has just called a function, so it is free here. */
        .text
        .global stub
stub:   mvkl    .s2     TARGET, b31
        mvkh    .s2     TARGET, b31
        b       .s2     b31
        nop     5
        nop     1
        nop     1
        nop     1
        nop     1
        .global stub2
stub2:     mvkl    .s2     TARGET2, b31
        mvkh    .s2     TARGET2, b31
        b       .s2     b31
        nop     5
        nop     1
        nop     1
        nop     1
        nop     1
