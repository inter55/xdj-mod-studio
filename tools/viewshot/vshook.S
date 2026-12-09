/* vshook.S -- display-flush entry for the view screen.
 *
 * The flush hook is a tail-jump chain (the stock handler never returns to
 * its caller), so the entry calls the C side and then jumps to the previous
 * value, exactly like tools/titlekey. vs_prev is set by the installer
 * (stock = 0x08E7D278). Returning to the caller here froze the UI's input
 * handling in the emulator, so do not "call prev then rts" again. */
        .section .entry,"ax"
        .global _vs_entry
        .align 2
_vs_entry:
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
.Lhook: .long   _vs_hook
.Lprev: .long   _vs_prev

        .section .data
        .global _vs_prev
        .align 2
_vs_prev: .long 0x08E7D278      /* stock flush; installer overwrites */
