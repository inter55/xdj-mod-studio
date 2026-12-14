/* lfentry.S -- header, then the smoothed pixel writer (see tools/mkfont/mfentry.S) */
        .section .entry,"ax"
        .global _lf_head
        .align 2
_lf_head:
        .long   0x31464B4C              /* "LKF1" */
        .long   _lf_set
        .long   _lf_on
        .long   0

        .text
        .global _lf_aw
        .align 2
_lf_aw:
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
