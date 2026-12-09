/* vt.c -- VIEW TEST 1 (first deck test of the 3000/1500X view modes).
 *
 * On the 700's normal main screen we redraw ONE element in the new style:
 * the big REMAIN time, in League Spartan Light (the free font the view modes
 * use), with the deck's own 4-level text smoothing. Live values: remaining =
 * track length - play position. Everything else stays stock.
 * Purpose: see on the real panel (a) how the new font reads at the deck's
 * resolution and colour depth, (b) whether redrawing every frame stutters.
 *
 * Hooked on the display flush (chained, like the title-bar key module):
 * gates = MODS on, main screen (MODEW 1), the full-screen UI layer list,
 * the stock time showing (its "REMAIN" label pixels lit). vt_mode 0 = off.
 * Writes go through the uncached P2 alias (the 2D engine reads RAM). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#include "vt_glyphs.h"

#define MODEW  0x0BA371D4u
#define POSMS  0x0C0E6D20u      /* play position, ms */
#define LEN150 0x0BA3C050u      /* track length, 1/150 s */
#ifndef MSOFF
#define MSOFF  0x081DBDF1u
#endif

#define CX0 286                 /* area we own (stock digits 293..470) */
#define CX1 486
#define CY0 354
#define CY1 397
#define TX  293                 /* text start, baseline row 392 */
#define BASEY 393

u32 vt_mode = 1;
u32 vt_draws;
u32 vt_last;                    /* last time drawn, ms */

static int gi(char c)
{
    for (int i = 0; g_chars[i]; i++) if (g_chars[i] == c) return i;
    return -1;
}

static inline u16 blend(u16 bg, int a)          /* a 0..3 towards white */
{
    if (a <= 0) return bg;
    if (a >= 3) return 0xFFFFu;
    u32 r = bg >> 11, g = (bg >> 5) & 63, b = bg & 31;
    r += ((31 - r) * a * 85) >> 8; g += ((63 - g) * a * 85) >> 8;   /* x a/3, no division */
    b += ((31 - b) * a * 85) >> 8;
    return (u16)(r << 11 | g << 5 | b);
}

static int glyph(u16 *lay, int stride, int x, char c, int big)
{
    int i = gi(c);
    if (i < 0) return x;
    int w = big ? B_w[i] : S_w[i], h = big ? B_H : S_H;
    const u8 *bits = big ? B_b : S_b;
    u32 off = big ? B_off[i] : S_off[i];
    int y0 = BASEY - h;
    for (int y = 0; y < h; y++) {
        u16 *row = lay + (y0 + y) * stride + x;
        for (int k = 0; k < w; k++) {
            u32 p = off + (u32)(y * w + k);
            int a = bits[p >> 2] >> ((p & 3) * 2) & 3;
            if (a) row[k] = blend(row[k], a);
        }
    }
    return x + w;
}

void vt_hook(u32 dev, u32 req)
{
    (void)dev;
    if (!vt_mode || R8(MSOFF) || R32(MODEW) != 1) return;
    const u32 *w = (const u32 *)R32(req);
    if (!w || w[13] != 0x4C || w[16] != 0x58) return;
    if ((w[27] >> 24) != 0x82 || w[29] != 0x032001E0u) return;
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    u32 la = w[14];
    if ((la & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    u16 *lay = (u16 *)UNCACHED(la);
    /* the stock "REMAIN" label must be up (white pixels in its row) */
    int lit = 0;
    for (int x = 296; x < 336; x++) if (lay[345 * stride + x] >= 0xC000u) lit++;
    if (lit < 3) return;
    u32 len = R32(UNCACHED(LEN150)), pos = R32(UNCACHED(POSMS));
    if (!len || len > 150u * 60u * 120u) return;
    u32 lms = len * 20u / 3u;                     /* 1/150 s -> ms */
    u32 rem = lms > pos ? lms - pos : 0;
    for (int y = CY0; y <= CY1; y++) {           /* clear (stock bg is black) */
        u16 *row = lay + y * stride;
        for (int x = CX0; x < CX1; x++) row[x] = 0;
    }
    u32 s = rem / 1000u, ms = rem % 1000u, mm = s / 60u;
    if (mm > 99) mm = 99;
    char t[6] = {(char)('0' + mm / 10), (char)('0' + mm % 10), ':',
                 (char)('0' + s % 60 / 10), (char)('0' + s % 10), 0};
    int x = TX;
    for (int i = 0; t[i]; i++) x = glyph(lay, stride, x, t[i], 1);
    x = glyph(lay, stride, x, '.', 0);
    x = glyph(lay, stride, x, (char)('0' + ms / 100), 0);
    x = glyph(lay, stride, x, (char)('0' + ms / 10 % 10), 0);
    glyph(lay, stride, x, (char)('0' + ms % 10), 0);
    vt_draws++;
    vt_last = rem;
}
