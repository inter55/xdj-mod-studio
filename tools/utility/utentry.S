/* utentry.S -- fixed header at UT_BASE: +0 "UTIL" magic, +4 ut_tab
 * (the extended UTILITY row table), +8 number of our rows. */
        .section .entry,"ax"
        .global _ut_head
        .align 2
_ut_head:
        .long   0x4C495455
        .long   _ut_tab
#ifndef UT_LINK
#define UT_LINK 0
#endif
        .long   16 + UT_LINK
#if UT_LINK
        .long   _ls_prev
#else
        .long   0
#endif                /* +12: what our tick runs after itself */

/* LINK SETTINGS tick: pool 0x08D79160 of the screen task's loop (one call a
 * pass, its only user). r4..r7 kept, then the deck's own function. */
#if UT_LINK
        .text
        .global _ut_tick
        .align 2
_ut_tick:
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
        mov.l   2f,r0
        mov.l   @r0,r0
        lds.l   @r15+,pr
        jmp     @r0
        nop
        .align 2
1:      .long   _ls_tick
2:      .long   _ls_prev
#endif

/* look_call(r4 fn, r5 stack top): file work on our own stack (the deck's
 * task stacks are small). Delay slots: register moves / nop only. */
        .text
        .global _look_call
        .align 2
_look_call:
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
