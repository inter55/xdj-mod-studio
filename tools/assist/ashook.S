/* ashook.S -- display-flush hook: as_hook(dev, req) in C, then chain to the
 * pool's previous value (as_prev, set by the installer). */
        .section .entry,"ax"
        .global _as_entry
        .align 2
_as_entry:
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
.Lhook: .long   _as_hook
.Lprev: .long   _as_prev

        .align 2
/* as_touch_entry: hit-tester pool 0x08D5278C (down, x, y, r7). as_touch
 * returns 2 = chain with the touch in as_fwd (a press we inject), else
 * chain with the original arguments. */
        .global _as_touch_entry
_as_touch_entry:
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
.Ltouch:  .long   _as_touch
.Lptouch: .long   _as_prev_touch
.Lfwd:    .long   _as_fwd

        .org 0x78
        .global _as_opts, _as_msg
_as_opts: .long 31              /* 1 end warning, 2 safety loop, 4 set time, 8 mix out, 16 phrase colours */
_as_msg:  .long 0               /* what the screen should say, 0 = nothing */

        .section .data
        .global _as_prev_touch
        .align 2
_as_prev_touch: .long 0x08DD0128 /* stock hit-tester; installer overwrites */
        .global _as_prev
        .align 2
_as_prev: .long 0x08E7D278      /* stock flush; installer overwrites */
