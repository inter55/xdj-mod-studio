/* mf.c -- XDJ-1000MK2 system font on the XDJ-700 (RAM mod).
 *
 * The 700's font engine draws every string through a font handle; tools/
 * mkfont.py points the Latin and Cyrillic language sets' descriptors
 * (RAM 0x0E73366C) at handle 9 with the MK2's 27-px cell and the
 * anti-alias flag, and puts these two wrappers in the engine's RAM copy of
 * the format-3 handler record (0x09D302F0: +0x10 metrics, +0x14 glyph).
 *
 * Handle 9, charsets 4..8 (and ASCII under 1 / 0xe): the MK2's own Latin
 * glyphs, read exactly like its handler FUN_09355d4a does -- a per-charset
 * table of 256 {width, offset} entries (MK2 image 0x095CA3D8, 5 x 0x800)
 * into its font 0 (image 0x0961232C, 0x1378E bytes): 27 rows x 7 bytes,
 * 2 bits per pixel, 0xC4 bytes copied. ASCII always from the English table
 * (the MK2's tables 1..4 leave it blank). Everything else (CJK, symbols,
 * browse brackets) goes to the 700's own handler as font 0 with the
 * anti-alias request cleared, and its 1-bit glyph is widened to 2 bits
 * (level 3) in place, because the engine draws a string at one depth.
 *
 * The pixel-writer getter (RAM 0x0A4EDFD4) gets a wrapper that hands out
 * mfentry.S's anti-aliasing writer for 2-bit text on the GUI surface (r5 =
 * log2 depth 1, r6 = format 9). Map: own decompiles of both firmwares; the
 * 700 EVO project's notes (GPL) were read for the facts, no code taken. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define FONT_LEN 0x1378Eu
#define CELL     0x1Bu
#define ROWB     7u
#define GLYPH_N  0xC4u

u8 mf_font[0x13790] __attribute__((aligned(4)));
u32 mf_tables[5 * 256 * 2];                    /* {width, offset} */
volatile u32 mf_on = 1;
u32 mf_prev_metrics, mf_prev_glyph, mf_prev_getter;
volatile u32 mf_calls[4];                      /* metrics, glyph, fallback, aa */

typedef int (*metrics_fn)(int, u32, u32 *, u32, u32, u32);
typedef int (*glyph_fn)(int, u32, u32 *, u32 *, u32, u32);
typedef u32 (*getter_fn)(u32, u32, u32);
extern void mf_aw(void);

/* -1 = not ours, else the table (0..4) the MK2 would use */
static int mk2_table(int slot, u32 code, u32 cs)
{
    if (slot != 9 || !mf_on || code > 0xFFu)
        return -1;
    cs &= 0xFFu;
    if (code < 0x80u && (cs == 1u || cs == 0xEu || (cs >= 4u && cs <= 8u)))
        return 0;
    if (cs >= 4u && cs <= 8u)
        return (int)(cs - 4u);
    return -1;
}

/* both handlers: (r4 slot, r5 -, r6 out, r7 -, @0 code, @4 charset) */
int mf_metrics(int slot, u32 r5, u32 *mo, u32 r7, u32 code, u32 cs)
{
    int t = mk2_table(slot, code, cs);
    mf_calls[0]++;
    if (t < 0)
        return ((metrics_fn)mf_prev_metrics)(slot == 9 ? 0 : slot, r5, mo, r7, code, cs);
    u32 w = mf_tables[(t * 256 + code) * 2];
    mo[0] = w; mo[1] = CELL; mo[2] = w; mo[3] = CELL;
    mo[4] = mo[5] = mo[6] = mo[7] = 0;
    return 0;
}

static u16 expand(u32 b)                       /* 8 x 1 bit -> 8 x 2 bits '11' */
{
    u16 r = 0;
    for (int i = 7; i >= 0; i--)
        r = (u16)(r << 2 | ((b >> i & 1u) ? 3u : 0u));
    return r;
}

int mf_glyph(int slot, u32 r5, u32 *g, u32 *mo, u32 code, u32 cs)
{
    int t = mk2_table(slot, code, cs);
    mf_calls[1]++;
    if (t >= 0) {
        u32 w = mf_tables[(t * 256 + code) * 2];
        u32 off = mf_tables[(t * 256 + code) * 2 + 1];
        if (off + GLYPH_N <= FONT_LEN && w <= 0x40u) {
            u8 *d = (u8 *)g[0];
            const u8 *s = mf_font + off;
            for (u32 i = 0; i < GLYPH_N; i++)
                d[i] = s[i];
            mo[0] = w; mo[1] = CELL; mo[2] = w; mo[3] = CELL;
            mo[4] = mo[5] = mo[6] = mo[7] = 0;
            g[5] = CELL; g[6] = ROWB; g[4] = w;
            g[2] = 0; g[3] = 0;
            return 0;
        }
    }
    if (slot != 9)
        return ((glyph_fn)mf_prev_glyph)(slot, r5, g, mo, code, cs);
    /* the 700's own glyph at 1 bit, widened to the string's 2 bits */
    mf_calls[2]++;
    u32 aa = g[7];
    g[7] = 0;
    int r = ((glyph_fn)mf_prev_glyph)(0, r5, g, mo, code, cs);
    g[7] = aa;
    if (r != 0 || g[6] == 0 || g[6] > 8u || g[5] > 40u)
        return r;
    u8 *buf = (u8 *)g[0];
    u32 rb = g[6], h = g[5];
    for (int y = (int)h - 1; y >= 0; y--)
        for (int k = (int)rb - 1; k >= 0; k--) {
            u16 e = expand(buf[y * rb + k]);
            buf[y * rb * 2 + k * 2] = (u8)(e >> 8);
            buf[y * rb * 2 + k * 2 + 1] = (u8)e;
        }
    g[6] = rb * 2;
    return 0;
}

u32 mf_getter(u32 a, u32 depth_log2, u32 fmt)
{
    if (mf_on && depth_log2 == 1u && fmt == 9u) {
        mf_calls[3]++;
        return (u32)mf_aw;
    }
    return ((getter_fn)mf_prev_getter)(a, depth_log2, fmt);
}
