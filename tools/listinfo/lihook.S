/* lihook.S -- BPM + key in the track list (li.c).
 * li_entry: display-flush pool 0x08C92E20: li_flush(dev, req), then the
 *   pool's previous value (li_prev) with the original arguments.
 * li_col: pool word 0x08CE0E24, the DB task's "give me this column of this
 *   record" call for the rows of a list page (FUN_08C248FA(kind, id, &out,
 *   x), one user 0x08CE0BBA): stock call first, then li_row(kind, id). */
        .section .entry,"ax"
        .global _li_entry, _li_col
        .align 2
_li_entry:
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
_li_col:
        sts.l   pr,@-r15
        mov.l   r5,@-r15
        mov.l   r4,@-r15
        mov.l   .Lstock,r0
        jsr     @r0
        nop
        mov.l   @r15+,r4
        mov.l   @r15+,r5
        mov.l   r0,@-r15
        mov.l   .Lrow,r0
        jsr     @r0
        nop
        mov.l   @r15+,r0
        lds.l   @r15+,pr
        rts
        nop
        .align 2
.Lhook: .long   _li_flush
.Lprev: .long   _li_prev
.Lstock: .long  0x08C248FA
.Lrow:  .long   _li_row

        .section .data
        .global _li_prev
        .align 2
_li_prev: .long 0x08E7D278
