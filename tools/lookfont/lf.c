/* lf.c -- the look's own font in the deck's lists (BROWSE, INFO, UTILITY...).
 *
 * The 700's font engine asks two handlers for every letter (metrics, glyph);
 * they sit in a RAM record. lf_set(1) puts ours in front, points the Latin
 * and Cyrillic descriptors at handle 9 with a 27-px smoothed cell, and
 * lf_set(0) puts every word back. Same hook points as tools/mkfont (own
 * decompiles, emulator-tested); the letters here are rendered from each
 * look's open-licensed font (tools/fonts) by tools/viewengine/lookfont.py.
 * Letters the font has not got come from the deck, widened to 2 bits.
 * Data at LF_DATA: "LFD1", u16 index[3][256] (charsets 4, 5, 8; 0xFFFF =
 * none), then records {u8 w, y0, h, rowbytes, bits}; index = offset / 4. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define CELL 27u
#define ROWB 7u
#define REC_M  0x09D30300u
#define REC_G  0x09D30304u
#define ST_M   0x08C28296u
#define ST_G   0x08C2841Cu
#define GET_P  0x0A4EDFD4u
#define GET_L  0x08C2F92Cu
#define ST_GET 0x08C2F68Cu
#define DESC   0x0E73366Cu
#define NDESC  18u

typedef int (*metrics_fn)(int, u32, u32 *, u32, u32, u32);
typedef int (*glyph_fn)(int, u32, u32 *, u32 *, u32, u32);
typedef u32 (*getter_fn)(u32, u32, u32);
extern void lf_aw(void);
u32 lf_on, lf_bad, lf_calls[3];             /* state; not stock: left alone; glyph / deck's own / brackets */
static u32 dsave[NDESC * 4];

#ifdef LF_LOG
u32 lf_log[64], lf_logn;
#endif

/* the look's letter, 0 = not in the font, 1 = draw nothing */
static u32 rec(int slot, u32 code, u32 cs)
{
    if (slot != 9) return 0;
    cs &= 0xFFu;
#ifdef LF_LOG
    { u32 k = cs << 16 | code, i; for (i = 0; i < lf_logn && lf_log[i] != k; i++) ; if (i == lf_logn && i < 64 && (code > 127 || cs > 8)) lf_log[lf_logn++] = k; }
#endif
    if ((cs == 0xFu && (code == 0xA1BCu || code == 0xA1BDu)) || (cs == 0xDu && (code == 0x215Au || code == 0x215Bu)))
        return 1;                                   /* the list's black brackets */
    if (code > 0xFFu) return 0;
    int t = code < 0x80u && (cs == 1u || cs == 0xEu || (cs >= 4u && cs <= 8u)) ? 0 : cs == 4u ? 0 : cs == 5u ? 1 : cs == 8u ? 2 : -1;
    if (t < 0) return 0;
    u32 i = R16(LF_DATA + 4u + 512u * (u32)t + 2u * code);
    return i == 0xFFFFu ? 0 : LF_DATA + 4u * i;
}

static void put(u32 *mo, u32 w)
{
    mo[0] = w; mo[1] = CELL; mo[2] = w; mo[3] = CELL;
    mo[4] = mo[5] = mo[6] = mo[7] = 0;
}

int lf_metrics(int slot, u32 r5, u32 *mo, u32 r7, u32 code, u32 cs)
{
    u32 r = rec(slot, code, cs);
    if (!r) return ((metrics_fn)ST_M)(slot == 9 ? 0 : slot, r5, mo, r7, code, cs);
    put(mo, r == 1u ? 1u : R8(r));
    return 0;
}

static u16 expand(u32 b)
{
    u16 r = 0;
    for (int i = 7; i >= 0; i--) r = (u16)(r << 2 | ((b >> i & 1u) ? 3u : 0u));
    return r;
}

int lf_glyph(int slot, u32 r5, u32 *g, u32 *mo, u32 code, u32 cs)
{
    u32 r = rec(slot, code, cs);
    if (r) {
        u8 *d = (u8 *)g[0];
        u32 w = 1;
        for (u32 i = 0; i < CELL * ROWB; i++) d[i] = 0;
        if (r == 1u) lf_calls[2]++;
        else {
            lf_calls[0]++;
            w = R8(r);
            u32 y0 = R8(r + 1), h = R8(r + 2), rb = R8(r + 3);
            const u8 *s = (const u8 *)(r + 4);
            if (rb <= ROWB && y0 + h <= CELL)
                for (u32 y = 0; y < h; y++)
                    for (u32 k = 0; k < rb; k++) d[(y0 + y) * ROWB + k] = *s++;
        }
        put(mo, w);
        g[5] = CELL; g[6] = ROWB; g[4] = w; g[2] = 0; g[3] = 0;
        return 0;
    }
    if (slot != 9) return ((glyph_fn)ST_G)(slot, r5, g, mo, code, cs);
    lf_calls[1]++;
    u32 aa = g[7];
    g[7] = 0;
    int q = ((glyph_fn)ST_G)(0, r5, g, mo, code, cs);
    g[7] = aa;
    if (q != 0 || g[6] == 0 || g[6] > 8u || g[5] > 40u) return q;
    u8 *buf = (u8 *)g[0];
    u32 rb = g[6], h = g[5];
    for (int y = (int)h - 1; y >= 0; y--)
        for (int k = (int)rb - 1; k >= 0; k--) {
            u16 e = expand(buf[y * (int)rb + k]);
            buf[y * (int)rb * 2 + k * 2] = (u8)(e >> 8);
            buf[y * (int)rb * 2 + k * 2 + 1] = (u8)e;
        }
    g[6] = rb * 2;
    return 0;
}

u32 lf_getter(u32 a, u32 d, u32 fmt)
{
    return d == 1u && fmt == 9u ? (u32)lf_aw : ((getter_fn)ST_GET)(a, d, fmt);
}

/* called by the view engine before every picture; cheap when nothing changes */
void lf_set(int on)
{
    if (R32(LF_DATA) != 0x3144464Cu) on = 0;
    if (on == (int)lf_on || lf_bad) return;
    if (on) {
        if (R32(REC_M) != ST_M || R32(REC_G) != ST_G || R32(GET_P) != ST_GET || R32(GET_L) != ST_GET) { lf_bad = 1; return; }
        for (u32 i = 0; i < NDESC * 4u; i++) dsave[i] = R32(DESC + 4u * i);
        R32(GET_P) = R32(GET_L) = (u32)lf_getter;
        R32(REC_M) = (u32)lf_metrics; R32(REC_G) = (u32)lf_glyph;
        for (u32 i = 0; i < NDESC; i++) {
            u32 a = DESC + 16u * i;
            if (R8(a + 5) != 4u && R8(a + 5) != 6u) continue;
            R8(a) = R8(a + 1) = CELL; R8(a + 6) = 1; R32(a + 12) = 9;
        }
    } else {
        for (u32 i = 0; i < NDESC * 4u; i++) R32(DESC + 4u * i) = dsave[i];
        R32(REC_M) = ST_M; R32(REC_G) = ST_G;
        R32(GET_P) = R32(GET_L) = ST_GET;
    }
    lf_on = (u32)on;
}
