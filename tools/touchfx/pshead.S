/* the first word of the preset row (ps.c): tfx.c looks for it */
        .section .c3,"ax"
        .global _ps_head
        .align 2
_ps_head: .long 0x31455250             /* "PRE1" */
