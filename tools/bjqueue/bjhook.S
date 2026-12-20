/* bjhook.S -- beat-jump retry (GitHub #20).
 * bj_entry: touch hook (hit-tester pool 0x08D5278C, called every panel frame,
 * r4 = finger down) -> bj_hook(r4) in C, then chain (bj_prev) with the
 * original arguments. Key bits set here reach the deck's snapshot (bits set
 * at display-flush time are overwritten first).
 * bj_r0 / bj_r1: stand-ins for the two "how far can I jump" calls inside the
 * deck's beat-jump handler (pools 0x08D43440 / 0x08D43444). They call the
 * original, then bj_check(avail, action) with the handler's action in r14
 * (callee-saved, so still the handler's), and return bj_check's answer: the
 * original's, or -1 = "no room" while a jump is still in flight (queued). */
        .section .entry,"ax"
        .global _bj_entry
        .align 2
_bj_entry:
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
.Lhook: .long   _bj_hook
.Lprev: .long   _bj_prev

        .global _bj_r0
        .align 2
_bj_r0:
        mov.l   .Lo0,r0
        bra     .Lcommon
        mov.l   @r0,r0
        .global _bj_r1
        .align 2
_bj_r1:
        mov.l   .Lo1,r0
        mov.l   @r0,r0
.Lcommon:
        sts.l   pr,@-r15
        mov.l   r8,@-r15
        jsr     @r0             /* original(r4..r7 untouched) */
        nop
        mov     r0,r8
        mov     r0,r4
        mov     r14,r5
        mov.l   .Lchk,r0
        jsr     @r0             /* r0 = what the handler gets */
        nop
        mov.l   @r15+,r8
        lds.l   @r15+,pr
        rts
        nop
        .align 2
.Lo0:   .long   _bj_orig0
.Lo1:   .long   _bj_orig1
.Lchk:  .long   _bj_check

        .section .data
        .align 2
        .global _bj_prev
_bj_prev:  .long 0x08DD0128     /* stock hit-tester; installer overwrites */
        .global _bj_orig0
_bj_orig0: .long 0x08D2E876     /* stock pool values (fixed) */
        .global _bj_orig1
_bj_orig1: .long 0x08D2E856
