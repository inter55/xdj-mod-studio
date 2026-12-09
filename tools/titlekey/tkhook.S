/* tkhook.S -- display-flush hook: tk_hook(dev, req) in C, then chain to the
 * pool's previous value (tk_prev, set by the installer). */
        .section .entry,"ax"
        .global _tk_entry
        .align 2
_tk_entry:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   .Lhook,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        mov.l   .Lprev,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
        .align 2
.Lhook: .long   _tk_hook
.Lprev: .long   _tk_prev

        .align 2
/* tk_touch_entry: hit-tester pool 0x08D5278C (down, x, y, r7). tk_touch
 * returns 2 = chain with the touch in tk_fwd (a press we inject), else
 * chain with the original arguments. */
        .global _tk_touch_entry
_tk_touch_entry:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   .Ltouch,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        cmp/eq  #2,r0
        bf      .Ltchain
        mov.l   .Lfwd,r1
        mov.l   @r1,r4
        mov.l   @(4,r1),r5
        mov.l   @(8,r1),r6
.Ltchain:
        lds.l   @r15+,pr
        mov.l   .Lptouch,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
        .align 2
.Ltouch:  .long   _tk_touch
.Lptouch: .long   _tk_prev_touch
.Lfwd:    .long   _tk_fwd

        .section .data
        .global _tk_prev_touch
        .align 2
_tk_prev_touch: .long 0x08DD0128 /* stock hit-tester; installer overwrites */
        .global _tk_prev
        .align 2
_tk_prev: .long 0x08E7D278      /* stock flush; installer overwrites */
