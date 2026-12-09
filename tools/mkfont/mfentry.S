/* mfentry.S -- XDJ-1000MK2 system font on the XDJ-700 (RAM mod).
 *
 * Header (read by tools/mkfont.py), then the anti-aliased pixel writer.
 * The writer is called per glyph pixel as (r4 level, r5 dst RGB565,
 * @(0,r15) colour {R,G,B,A}); the 700's own writer only knows on/off.
 * For 2-bit text we pass level 1..3 on as alpha A*level/3 on a COPY of the
 * colour (the render loop reuses its copy for every pixel), and call the
 * writer that is installed right now ([0x08C2F8FC]: stock or light mode). */
        .section .entry,"ax"
        .global _mf_head
        .align 2
_mf_head:
        .long   0x544E464D              /* "MFNT" */
        .long   _mf_metrics
        .long   _mf_glyph
        .long   _mf_getter
        .long   _mf_on
        .long   _mf_prev_metrics
        .long   _mf_prev_glyph
        .long   _mf_prev_getter
        .long   _mf_font
        .long   _mf_tables
        .long   _mf_calls
        .long   0

        .text
        .global _mf_aw
        .align 2
_mf_aw:
        extu.b  r4,r4                   /* level is a byte (as stock) */
        tst     r4,r4
        bt      .Lzero                  /* level 0: nothing drawn */
        mov     #3,r0
        cmp/hs  r0,r4
        bt      .Lfull                  /* level >= 3: the colour as is */
        mov.l   @r15,r1                 /* colour R G B A (A = top byte) */
        mov     r1,r2
        shlr16  r2
        shlr8   r2                      /* r2 = A */
        mulu.w  r2,r4                   /* macl = A * level */
        sts     macl,r2
        mov.l   .Lthird,r3              /* /3 as *0x5556 >> 16 */
        mulu.w  r2,r3
        sts     macl,r2
        shlr16  r2
        shll16  r1
        shlr16  r1                      /* keep R, G */
        mov.l   @r15,r3
        mov.l   .Lbmask,r0
        and     r0,r3                   /* B byte */
        or      r3,r1
        shll16  r2
        shll8   r2
        or      r2,r1                   /* new A */
        sts.l   pr,@-r15
        add     #-4,r15
        mov.l   r1,@r15                 /* colour copy for the writer */
        mov     #1,r4
        mov.l   .Lwr,r0
        mov.l   @r0,r0
        jsr     @r0
        nop
        add     #4,r15
        lds.l   @r15+,pr
        rts
        nop
.Lfull:
        mov     #1,r4
        mov.l   .Lwr,r0
        mov.l   @r0,r0
        jmp     @r0                     /* tail call: colour arg untouched */
        nop
.Lzero:
        rts
        mov     #0,r0
        .align 2
.Lthird: .long  0x5556
.Lbmask: .long  0x00FF0000
.Lwr:    .long  0x08C2F8FC              /* writer literal (stock / light) */
