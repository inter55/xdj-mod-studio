/* vehook.S -- view engine entries.
 * ve_head: table the installer reads.
 * ve_entry: display-flush hook: ve_flush(dev, req) in C, then the pool's
 *   previous value (ve_prev).
 * ve_txt: the firmware's per-pixel text blender (pool words 0x08C2F8FC /
 *   0x08C31FC4, FUN_08C2F5C2(en, dst, ...)): ve_txt_c(dst) says 1 = the
 *   pixel is on our screen design -> return without drawing; else jump to
 *   ve_tprev (stock or the light-mode wrapper) with every register intact. */
        .section .entry,"ax"
        .global _ve_head
        .align 2
_ve_head:
        .long   0x31304556              /* "VE01" */
        .long   _ve_entry
        .long   _ve_txt
        .long   _ve_prev
        .long   _ve_tprev
        .long   _ve_on
        .long   _ve_blob
        .long   _ve_lz                  /* +28: UTILITY > SCREEN LOOK (tools/utility) */
        .long   _ve_lz_bad
        .long   _ve_name                /* +36: the look in memory, 16 letters */
        .long   _ve_camelot             /* +40: 1 = keys as 8A / 11B */

        .global _ve_entry
        .align 2
_ve_entry:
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

        .global _ve_txt
        .align 2
_ve_txt:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov     r5,r4
        mov.l   @(20,r15),r5            /* the colour {R,G,B,A} (caller stack) */
        mov.l   .Ltxt,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        tst     r0,r0
        bt      .Lpass
        cmp/eq  #2,r0
        bt      .Lrecol
        rts
        nop
.Lrecol:                                /* the same pixel in our colour */
        sts.l   pr,@-r15
        add     #-4,r15
        mov.l   .Ltxtcol,r0
        mov.l   @r0,r0
        mov.l   r0,@r15
        mov.l   .Ltprev,r0
        mov.l   @r0,r0
        jsr     @r0
        nop
        add     #4,r15
        lds.l   @r15+,pr
        rts
        nop
.Lpass: mov.l   .Ltprev,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
/* ve_needle: needle-search touches on a moved overview. The stock handler
 * (0x08DD08C2) measures the touch from the left of the needle spot and
 * clamps it to 0..500 px (the stock overview width); ve_needle_c turns the
 * touch x on the design's overview into that range, then the stock
 * handler runs with every other register intact. */
        .global _ve_needle
        .align 2
_ve_needle:
        sts.l   pr,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   .Lneedle,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        lds.l   @r15+,pr
        mov     r0,r4
        mov.l   .Lnprev,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
/* ve_touch: hit-tester pool 0x08D5278C (down, x, y, r7): ve_touch_c says
 * 1 = consumed (return to the caller), 0 = on to ve_ttprev unchanged. */
        .global _ve_touch
        .align 2
_ve_touch:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   .Ltouchc,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        tst     r0,r0
        bt      .Ltchain
        cmp/eq  #2,r0
        bt      .Ltfwd
        rts
        nop
.Ltfwd: mov.l   .Lfwd,r1                /* on as a touch somewhere else */
        mov.l   @r1,r4
        mov.l   @(4,r1),r5
        mov.l   @(8,r1),r6
.Ltchain:
        mov.l   .Lttprev,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
/* ve_paint: centre painter pool 0x08DC4A6C: ve_paint_c says 1 = skipped */
        .global _ve_paint
        .align 2
_ve_paint:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   .Lpaintc,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        tst     r0,r0
        bt      .Lpstock
        rts
        nop
.Lpstock:
        mov.l   .Lpainter,r0
        jmp     @r0
        nop
/* ve_artid: pool 0x08B801A0, stock 0x08B96BBE(rmif, row, ?, ?, [sp] = key out):
 * call it with the same stack argument, then ve_artid_c(row, key) */
        .global _ve_artid
        .align 2
_ve_artid:
        sts.l   pr,@-r15
        mov.l   r5,@-r15
        mov.l   @(8,r15),r0
        mov.l   r0,@-r15
        mov.l   .Lartstock,r0
        jsr     @r0
        nop
        add     #4,r15
        mov.l   @r15+,r4
        mov.l   @(4,r15),r5
        mov.l   r0,@-r15
        mov.l   .Lartc,r1
        jsr     @r1
        nop
        mov.l   @r15+,r0
        lds.l   @r15+,pr
        rts
        nop
        .align 2
.Lartstock: .long 0x08B96BBE
.Lartc: .long   _ve_artid_c
.Lfwd:  .long   _ve_fwd
.Lpaintc: .long _ve_paint_c
.Lpainter: .long 0x08DC39B6
.Ltouchc: .long _ve_touch_c
.Lttprev: .long _ve_ttprev
.Lneedle: .long _ve_needle_c
.Lnprev: .long  _ve_nprev
.Lhook: .long   _ve_flush
.Lprev: .long   _ve_prev
.Ltxt:  .long   _ve_txt_c
.Ltprev: .long  _ve_tprev
.Ltxtcol: .long _ve_txtcol

        .section .data
        .global _ve_prev, _ve_tprev
        .align 2
_ve_prev:  .long 0x08E7D278     /* stock flush; installer overwrites */
_ve_tprev: .long 0x08C2F5C2     /* stock text blender; installer overwrites */
        .global _ve_nprev, _ve_ttprev
_ve_ttprev: .long 0x08DD0128    /* stock hit tester; installer overwrites */
_ve_nprev: .long 0x08DD08C2     /* stock needle handler; zones() saves the live one */
