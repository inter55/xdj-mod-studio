/* ksrhook.S -- one-shot live DSP patch (no reset) on the display-flush hook
 * (pool 0x08C92E20). Calls ksr_hook() in C, then chains to whatever the
 * pool held before (ksr_prev, set by the installer) with the original
 * arguments. ks_dsp = the DSP-side key-shift code (tools/keyshift_dsp/ks.c),
 * appended to the DSP program copy by ksr_hook. */
        .section .entry,"ax"
        .global _ksh_entry
        .align 2
_ksh_entry:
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
.Lhook: .long   _ksh_hook
.Lprev: .long   _ksh_prev

        .section .data
        .global _ksh_prev, _ksh_flag, _ksh_status, _ks_dsp, _ks_dsp_end
        .align 2
_ksh_prev:   .long 0x08E7D278    /* stock flush; installer overwrites */
_ksh_flag:   .long 0             /* installer writes 'KSH1'/'KSH0'/'KSHP' */
_ksh_status: .long 0             /* see ksh.c                          */
        .global _ksh_tries
_ksh_tries:  .long 0
#ifdef KSHBOOT
        .global _ksh_eng
_ksh_eng:    .long 0             /* &tfx_engine, set to 2 when it is in */
#endif
        .global _ksh_dbg
_ksh_dbg:    .long 0,0,0,0,0,0,0,0	/* diagnostic snapshots, see ksh.c  */
             .long 0,0,0,0,0,0,0,0             /* 16 words total          */
        .align 3
_ks_dsp:     .incbin "ks.bin"
_ks_dsp_end:
#ifdef TOP
/* the big engine (tools/fx_big): its code for the chip's top memory */
        .global _ks_top, _ks_top_end
        .align 3
_ks_top:     .incbin "top.bin"
_ks_top_end:
#endif
