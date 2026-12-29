/* srhook.S -- set recorder: the two entries (sr.c), each chains to what was there */
        .macro  CHAIN fn prev
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        mov.l   2f,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
        .align 2
1:      .long   \fn
2:      .long   \prev
        .endm

        .section .entry,"ax"
        .global _sr_touch_entry, _sr_tick_entry
        .align 2
_sr_touch_entry:                /* hit-tester pool 0x08D5278C */
        CHAIN   _sr_touch _sr_prev_touch
        .align 2
_sr_tick_entry:                 /* screen task's loop, pool 0x08D79160 */
        CHAIN   _sr_tick _sr_prev_tick

        .org 0x78
        .global _sr_on, _sr_state
_sr_on:    .long 0              /* off until UTILITY > SET RECORDER */
_sr_state: .long 0

/* sr_call(r4 fn, r5 stack top): file work needs more stack than the task has */
        .text
        .global _sr_call
        .align 2
_sr_call:
        sts.l   pr,@-r15
        mov     r15,r2
        mov     r5,r15
        mov.l   r2,@-r15
        jsr     @r4
        nop
        mov.l   @r15,r15
        lds.l   @r15+,pr
        rts
        nop

        .section .data
        .align 2
        .global _sr_prev_touch, _sr_prev_tick
_sr_prev_touch: .long 0x08DD0128        /* stock; the installer overwrites both */
_sr_prev_tick:  .long 0x08DB5E6A
