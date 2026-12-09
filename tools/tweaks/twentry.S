/* twentry.S -- small engine tweaks (QUANTIZE beat value, ...).
 *
 * tw_qconv sits on the five pool words that hand a quantized beat time to
 * the ms -> sample-position convert FUN_08C1F6C2(r4 ms, r5 &hi, r6 &lo).
 * At entry r15 is still the CALLER's frame and pr its return address: both
 * are parked for tw_qbeat(), which may move r4 to a sub-beat; then the stock
 * convert runs with r5/r6 untouched. */
        .section .entry,"ax"
        .global _tw_head
        .align 2
_tw_head:
        .long   0x4B455754              /* "TWEK" */
        .long   _tw_qconv
        .long   _tw_qv
        .long   _tw_calls
        .long   0

        .text
        .global _tw_qconv
        .align 2
_tw_qconv:
        mov.l   .Lsp,r0
        mov.l   r15,@r0                 /* caller frame */
        mov.l   .Lret,r0
        sts     pr,r1
        mov.l   r1,@r0                  /* caller return address */
        sts.l   pr,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   .Lq,r0
        jsr     @r0                     /* r0 = tw_qbeat(r4 ms) */
        nop
        mov     r0,r4
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        lds.l   @r15+,pr
        mov.l   .Lconv,r0
        jmp     @r0                     /* stock convert, returns to caller */
        nop
        .align 2
.Lsp:   .long   _tw_csp
.Lret:  .long   _tw_cret
.Lq:    .long   _tw_qbeat
.Lconv: .long   0x08C1F6C2
