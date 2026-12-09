/* vthook.S -- display-flush hook: vt_hook(dev, req) in C, then chain to the
 * pool's previous value (vt_prev, set by the installer). */
        .section .entry,"ax"
        .global _vt_entry
        .align 2
_vt_entry:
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
.Lhook: .long   _vt_hook
.Lprev: .long   _vt_prev

        .section .data
        .global _vt_prev
        .align 2
_vt_prev: .long 0x08E7D278      /* stock flush; installer overwrites */
