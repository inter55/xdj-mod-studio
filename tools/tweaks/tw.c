/* tw.c -- small engine tweaks for the XDJ-700 (RAM mod).
 *
 * QUANTIZE BEAT VALUE (1 / 1/2 / 1/4 / 1/8 beat), like the XDJ-1000MK2's
 * UTILITY row. The 700 quantizes hot cues, beat loops and loop moves to the
 * beat: when it decides to WAIT for a beat it hands that beat's time (ms) to
 * the convert FUN_08C1F6C2 through a pool word per site. tw_qconv sits on
 * those pool words; here the target moves to the nearest sub-beat on the
 * same side, computed from the caller's own frame (previous beat, next
 * beat, position) -- the MK2's rule, in integers (sub = 2 / 4 / 8 exact).
 * Only with QUANTIZE on (0x0C0E6B5C != 0), a known
 * return address, a beat value != 1 and a sane beat pair; anything else is
 * the stock call untouched. Sites: own disassembly of the 700 image (map
 * credit: the 700 EVO project's notes, GPL -- facts only, no code). REV's
 * two sites are not covered yet (stock there). */
typedef unsigned int u32;
typedef unsigned char u8;
#define R32(a) (*(volatile u32 *)(a))

#define QGUI     0x0C0E6B5Cu         /* deck QUANTIZE state: 0 = off (toggles with
                                        the QUANTIZE button, measured) */

volatile u32 tw_qv;                  /* 0 = 1 beat, 1 = 1/2, 2 = 1/4, 3 = 1/8 */
volatile u32 tw_csp, tw_cret;        /* caller frame / return (set by entry) */
volatile u32 tw_calls[4];            /* calls, moved, gated off, unknown site */

struct site { u32 ret; u8 prev, next, pos, mode; u8 dir; };   /* dir 1 next, 0 prev */
static const struct site SITES[] = {
    {0x08C0B022u, 0x18, 0x2C, 0x7C, 0xB8, 1},   /* hot cue: wait for the next beat */
    {0x08C0B05Au, 0x18, 0x2C, 0x7C, 0xB8, 0},   /* hot cue: back to the previous */
    {0x08C0E4A0u, 0x30, 0x44, 0xC0, 0x00, 1},   /* loop handler (1/2X, 2X, exit) */
    {0x08C09FBCu, 0x18, 0x2C, 0x60, 0x00, 1},   /* beat loop (old map; the BEAT
        LOOP pad itself goes through 0x08C0F714 with a grid entry and an
        anchor we have not decoded -- left stock) */
};

u32 tw_qbeat(u32 ms)
{
    tw_calls[0]++;
    u32 q = tw_qv;
    if (q == 0 || q > 3 || R32(QGUI) == 0u) {
        tw_calls[2]++;
        return ms;
    }
    const struct site *s = 0;
    for (u32 i = 0; i < sizeof SITES / sizeof SITES[0]; i++)
        if (SITES[i].ret == tw_cret) { s = &SITES[i]; break; }
    if (!s) { tw_calls[3]++; return ms; }
    u32 sp = tw_csp;
    if (s->mode && R32(sp + s->mode) != 2u)       /* mode 1 = jump at once: stock */
        return ms;
    u32 prev = R32(sp + s->prev), next = R32(sp + s->next), pos = R32(sp + s->pos);
    if (next <= prev || next - prev > 10000u)     /* no sane beat (bpm < 6) */
        return ms;
    u32 L = next - prev, sh = q;                   /* sub = 1 << q */
    u32 sub = 1u << sh, t;
    if (s->dir) {                                  /* next sub-beat after pos */
        if (pos > next) return ms;
        u32 p = pos > prev ? pos : prev;
        u32 k = ((p - prev) << sh) / L + 1u;
        t = k < sub ? prev + ((k * L) >> sh) : next;
    } else {                                       /* previous sub-beat before pos */
        if (pos < prev) return ms;
        u32 p = pos < next ? pos : next;
        u32 j = ((p - prev) << sh) / L;
        t = j ? prev + ((j * L) >> sh) : prev;
    }
    if (t != ms) tw_calls[1]++;
    return t;
}
