/* the first word of BUILD UP's own piece of code (bu.c): tfx.c looks for it */
        .section .c2,"ax"
        .global _bu_head
        .align 2
_bu_head: .long 0x31505542             /* "BUP1" */
