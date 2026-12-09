/* ldentry.S -- fixed header at LD_BASE: +0 "LDR2", +4 ld_open (what the
 * hooked open pool word 0x08DE39A4 points at), +8 ld_state, +12 ld_link
 * (what the LINK pool word 0x08D7A24C points at; 0 in loaders built
 * before 2026-12-02). */
        .section .entry,"ax"
        .global _ld_head
        .align 2
_ld_head:
        .long   0x3252444C
        .long   _ld_open
        .long   _ld_state
        .long   _ld_link

/* ld_link(r4 pl, r5 dev, r6 state): stands in for the mount-table state
 * setter 0x08CF4876 (docs/LINK_STICK_LOADER.md). The stock setter runs
 * FIRST with the caller's arguments, every time; then ld_link_c(pl, dev,
 * state) runs on the loader's private 8 KB stack; the setter's r0 is
 * returned. Only Tot_MainTASK calls this pool, never nested. */
        .text
        .global _ld_link
        .align 2
_ld_link:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   .Lsetter,r0
        jsr     @r0
        nop
        mov.l   r0,@-r15                /* setter result */
        mov.l   @(12,r15),r4
        mov.l   @(8,r15),r5
        mov.l   @(4,r15),r6
        mov     r15,r2
        mov.l   .Ltop,r15
        mov.l   r2,@-r15                /* caller's sp on the new stack */
        mov.l   .Lc,r0
        jsr     @r0
        nop
        mov.l   @r15,r15                /* back to the caller's stack */
        mov.l   @r15+,r0                /* setter result */
        add     #12,r15
        lds.l   @r15+,pr
        rts
        nop

        .align 2
.Lsetter: .long 0x08CF4876
.Lc:    .long   _ld_link_c
.Ltop:  .long   _ld_lstack + 8192
