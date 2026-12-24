/* mwhook.S -- memory watch on the display-flush hook (pool 0x08C92E20): calls
 * mw_hook(), then chains to whatever the pool held (mw_prev). */
        .section .entry,"ax"
        .global _mw_entry
        .align 2
_mw_entry:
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
.Lhook: .long   _mw_hook
.Lprev: .long   _mw_prev

        .section .data
        .global _mw_prev
        .align 2
_mw_prev:   .long 0x08E7D278
