/* mw.c -- READ-ONLY watch on a range of the XDJ-700 audio chip's memory.
 * (2026-12-22: is 0xC1F40000..0xC2000000 really unused on the deck?)
 *
 * On every display flush it reads 1024 words (4 pages of 1 KB) through the
 * host port, in 16 short interrupt-off pieces with the port's address saved
 * and restored, and keeps one checksum per page. The first pass is the
 * reference; a page whose checksum differs from its LAST value counts as a
 * change. Pages are judged by "did it change", never by "is it zero".
 * Two extra pages are read each pass as controls:
 *   page NP    256 words spread over the chip's whole audio buffer (it is
 *              refilled in bursts at a moving place) -> must change
 *   page NP+1  0xC0000000 = the chip's program       -> must not change
 * Writes nothing to the chip. */
typedef unsigned int u32; typedef unsigned char u8; typedef unsigned short u16;
#define POOL_FLUSH 0x08C92E20u
#define HPIA_P2    0xB8040000u
#define HPID_P2    0xB80C0000u
#define MODE       0x0B6C4264u
#define R32(a) (*(volatile u32 *)(a))
#define NP   768u
#define NALL (NP + 2u)
#define PW   256u                    /* words per page */
#define EV   24u
#define RSTEP 125568u                /* 256 of these = the 6692-block buffer */

extern void mw_entry(void);
u32 mw_flag __attribute__((section(".data"))) = 0;
u32 mw_base __attribute__((section(".data"))) = 0xC1F40000u;
u32 mw_state, mw_pass, mw_page, mw_busy, mw_frames, mw_changes, mw_nev;
u32 mw_ev[EV * 2];                   /* {page | mode<<16, pass} */
u32 mw_sum[NALL];
u8  mw_cnt[NALL];                    /* changes seen, stops at 255 */
u8  mw_kind[NALL];                   /* first pass: 1 = page was all zero */
u32 mw_end;

static u32 get_sr(void) { u32 v; __asm__ volatile("stc sr,%0" : "=r"(v)); return v; }
static void set_sr(u32 v) { __asm__ volatile("ldc %0,sr" : : "r"(v) : "memory"); }

static int hpi_dma_busy(void)
{
    static const u32 base[2] = { 0xFE008000u, 0xFDC08000u };
    static const u32 off[6] = { 0x20, 0x30, 0x40, 0x50, 0x70, 0x80 };
    for (int b = 0; b < 2; b++)
        for (int c = 0; c < 6; c++) {
            u32 r = base[b] + off[c];
            if ((R32(r + 0xC) & 3u) != 1u) continue;
            u32 s = R32(r) & 0x1FFFFFFFu, d = R32(r + 4) & 0x1FFFFFFFu;
            if ((s >> 26) == 6u || (d >> 26) == 6u) return 1;
        }
    return 0;
}

/* 64 words; 0 = port busy, nothing read */
static int get64(u32 a, u32 step, u32 *w)
{
    u32 sr = get_sr();
    set_sr(sr | 0xF0u);
    if (hpi_dma_busy()) { set_sr(sr); return 0; }
    u32 keep = R32(HPIA_P2);
    for (u32 i = 0; i < 64; i++) {
        R32(HPIA_P2) = a + i * step;
        w[i] = R32(HPID_P2);
    }
    R32(HPIA_P2) = keep;
    set_sr(sr);
    return 1;
}

void mw_hook(void)
{
    static u32 h, any, piece;
    u32 w[64];
    if (mw_flag == 0x4D575331u) {                  /* 'MWS1' = start */
        mw_state = 1; mw_pass = mw_page = mw_busy = mw_frames = 0;
        mw_changes = mw_nev = 0; piece = 0;
        mw_flag = 0;
    }
    if (mw_state != 1) return;
    mw_frames++;
    for (u32 n = 0; n < 16; n++) {
        u32 p = mw_page;
        u32 step = p == NP ? RSTEP : 4u;
        u32 a = p < NP ? mw_base + p * 1024u : p == NP ? 0xC0090000u : 0xC0000000u;
        if (piece == 0) { h = 0x811C9DC5u; any = 0; }
        if (!get64(a + piece * 64u * step, step, w)) { mw_busy++; return; }
        for (u32 i = 0; i < 64; i++) { h = (h ^ w[i]) * 0x01000193u; h ^= h >> 15; any |= w[i]; }
        if (++piece < 4) continue;
        piece = 0;
        if (mw_pass == 0) { mw_kind[p] = any == 0; mw_cnt[p] = 0; }
        else if (h != mw_sum[p]) {
            if (mw_cnt[p] != 255) mw_cnt[p]++;
            if (p < NP) {
                mw_changes++;
                if (mw_nev < EV) {
                    mw_ev[mw_nev * 2] = p | (R32(MODE) & 0xFFu) << 16;
                    mw_ev[mw_nev * 2 + 1] = mw_pass;
                    mw_nev++;
                }
            }
        }
        mw_sum[p] = h;
        if (++mw_page == NALL) { mw_page = 0; mw_pass++; }
    }
}
