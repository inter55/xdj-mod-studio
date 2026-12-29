/* bu.c -- BUILD UP: its own screen under PERFORM (2026-12-29; until then a hidden
 * "hold an effect button" in TOUCH FX). Pick a build (SWEEP ROLL RISER CHOP ECHO
 * WASH) and a length (2 4 8 16 bars), press START: the effect moves by itself on
 * the TRACK's own time and lets go exactly on the bar line; the screen is a ramp
 * of blocks that fills beat by beat and counts down to the drop. A touch stops it.
 *
 * Code + data are one piece of their own (build/touchfx/bu.bin at BU_BASE, behind
 * the instant doubles); tfx.c calls it only when the head word is there, so a deck
 * without it (updates flashed from a file) has TOUCH FX alone. A look draws this
 * screen itself (tools/viewengine/ve.c K_BU*) from the bu_* words below. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define RGB(r, g, b) (u16)((((r) >> 3) << 11) | (((g) >> 2) << 5) | ((b) >> 3))
#include "bu_glyphs.h"
typedef struct { int h, n, W; const char *cs; const u8 *w, *a; } tfont;
extern const tfont F_CAPS, F_TAB, F_LBL;
void fill(int x, int y, int w, int h, u16 c);
void frame(int x, int y, int w, int h, u16 c);
u16 mix(u16 fg, u16 bg, int a);
void text(const tfont *f, int x, int y, const char *s, u16 fg, u16 bg);
void ctext(const tfont *f, int x, int y, int w, int h, const char *s, u16 fg, u16 bg);
void section(int x0, int x1, int y, const char *s);
void pbtn(int x, int y, int w, int h, const char *s, int mode);
extern u16 *L; extern int S;
extern u32 tfx_mode, tfx_eff, tfx_x, tfx_y, tfx_depth, tfx_on, tfx_hold, tfx_touching, tfx_auto, tfx_engine, tfx_ver, tfx_drag;

#define MSCLK   0x0B704A80u
#define TRKMS   (R32(0xAC0E6D20u))            /* place in the track, ms */
#define NOPSITE 0x08D36B3Au
#define PLAYING (R8(0xAA8D0150u + 0x89u) & 0x40u)
#define C_BG    RGB(8, 8, 12)
#define C_WH    RGB(235, 238, 242)
#define C_LBL   RGB(107, 134, 156)
#define C_GO    RGB(24, 150, 74)
#define C_STOP  RGB(205, 40, 40)

u32 bu_sel = 1;                 /* build 0..5 */
u32 bu_len = 1;                 /* 2, 4, 8, 16 bars */
u32 bu_left, bu_total;          /* beats to the drop / of this run */
u32 bu_flash;                   /* ms clock of the drop (0 = over) */
u32 bu_runs, bu_drops;          /* diagnostics */
u32 bu_msg;                     /* why START did nothing: 1 not playing, 2 too close to the end */
static int s_ms, e_ms, lastp;   /* start, drop, last place seen (track ms; a loop moves the first two back) */
static u32 bms, grid, keep[5], trk, msg_t, still_t;
static const u8 EFF[6] = {0, 6, 5, 2, 3, 7};
static const char *const NAME[6] = {"SWEEP", "ROLL", "RISER", "CHOP", "ECHO", "WASH"};
static const char *const DESC[6] = {"THE FILTER CLOSES", "THE LOOP GETS SHORTER", "THE PITCH CLIMBS",
    "CUTS GET FASTER", "THE ECHO GROWS", "THE REVERB SWELLS"};
#define BARS (2u << bu_len)

int bu_ready(void) { return tfx_engine >= 2u && R16(NOPSITE) == 9u; }

/* first beat after ms (the grid as adjusted on the deck) */
static u32 beat_after(u32 ms)
{
    u32 n = R32(0x0BA3C05Cu), lo = 0, hi = n;
    int g = (short)R16(0xABA3C054u);
    while (lo < hi) { u32 m = (lo + hi) / 2; if ((int)R32(0x0BA3C060u + 8u * m) + g <= (int)ms) lo = m + 1; else hi = m; }
    return lo;
}
static void over(int drop)
{
    tfx_auto = tfx_touching = 0;
    tfx_eff = keep[0]; tfx_x = keep[1]; tfx_y = keep[2]; tfx_on = keep[3]; tfx_depth = keep[4];
    bu_left = 0;
    bu_flash = drop ? R32(MSCLK) | 1u : 0;
    bu_drops += (u32)drop;
    tfx_ver++;
}
static void say(u32 m) { bu_msg = m; msg_t = R32(MSCLK); tfx_ver++; }
static void start(void)
{
    u32 pos = TRKMS, n = R32(0x0BA3C05Cu), i, d, b = 4u * BARS, bpm = R16(0xA9D24692u);
    if (!bu_ready() || tfx_auto) return;
    if (!PLAYING) { say(1); return; }
    s_ms = lastp = (int)pos; grid = 0; still_t = R32(MSCLK); trk = R32(0x09D246D0u);
    bms = bpm > 3000u && bpm < 30000u ? 6000000u / bpm : 470u;      /* no beat grid: by the BPM alone */
    bu_total = b; e_ms = (int)(pos + b * bms);
    if (n >= 20u && n <= 20000u) {
        i = beat_after(pos);
        for (d = i + b - 4u; d < n && R32(0x0BA3C064u + 8u * d) != 1u; d++) ;      /* the bar line that ends it */
        if (d >= n) { say(2); return; }                   /* the track is over before that */
        grid = 1; e_ms = (int)R32(0x0BA3C060u + 8u * d) + (short)R16(0xABA3C054u);
        bu_total = d - i + 1u;
    } else if ((u32)e_ms / 20u > R32(0xABA3C050u) / 3u) { say(2); return; }        /* (length in 1/150 s) */
    bu_left = bu_total;
    keep[0] = tfx_eff; keep[1] = tfx_x; keep[2] = tfx_y; keep[3] = tfx_on; keep[4] = tfx_depth;
    tfx_eff = EFF[bu_sel]; tfx_depth = 255u;
    tfx_auto = tfx_touching = tfx_on = 1; tfx_hold = 0; tfx_ver++;
    bu_flash = bu_msg = 0; bu_runs++;
}
/* every panel frame */
void bu_step(int here)
{
    static const u8 RC[8] = { 4, 4, 3, 3, 2, 2, 1, 0 };      /* ROLL: 1, 1/2, 1/4, 1/8, 1/16 beat */
    u32 now = R32(MSCLK), f, x = tfx_x, y = tfx_y, l;
    int pos = (int)TRKMS, back;
    if (bu_flash && (int)(now - bu_flash) > 700) { bu_flash = 0; tfx_ver++; }
    if (bu_msg && (int)(now - msg_t) > 2500) { bu_msg = 0; tfx_ver++; }
    if (!tfx_auto) return;
    if (!here || R32(0x09D246D0u) != trk) { over(0); return; }
    if (PLAYING) still_t = now;
    else if ((int)(now - still_t) > 1500) { over(0); return; }      /* paused (a jump drops the flag for a moment) */
    back = lastp - pos;
    lastp = pos;
    if (back > 60) {                                      /* a loop went round, or a jump back: the drop comes after the
                                                           * same time HEARD, so start and drop move back with it */
        s_ms -= back; e_ms -= back;
        if (grid) {                                       /* back onto the beat it belongs to: no drift over many rounds */
            u32 k = beat_after((u32)(e_ms > 70 ? e_ms - 70 : 0));
            int g = k < R32(0x0BA3C05Cu) ? (int)R32(0x0BA3C060u + 8u * k) + (short)R16(0xABA3C054u) - e_ms : 1000;
            if (g > -70 && g < 70) { e_ms += g; s_ms += g; }
        }
    }
    if (pos >= e_ms) { over(pos - e_ms < 400); return; }
    if (pos - s_ms < -100) { over(0); return; }
    f = pos < s_ms ? 0 : (u32)(pos - s_ms) * 255u / (u32)(e_ms - s_ms);
    switch (bu_sel) {
    case 0: x = 225u - f * 3u / 4u; y = 110; break;
    case 1: x = (u32)RC[f >> 5] * 256u / 6u + 20u; y = 230; break;
    case 2: x = 128u + f * 122u / 255u; break;
    case 3: x = (f >> 6) * 64u + 32u; y = 215; break;
    case 4: x = 107; y = 90u + f / 2u; break;
    default: x = 110u + f / 2u; y = 110u + f / 2u; break;
    }
    tfx_x = x; tfx_y = y;
    l = grid ? beat_after((u32)(e_ms + 20)) - beat_after((u32)pos) : (u32)(e_ms - pos) / bms + 1u;
    if (l && l != bu_left && l <= bu_total) bu_left = l;
}

/* ------------------------------------------------- Classic: the screen -- */
#define RX0 116
#define RX1 616
#define RY0 70
#define RY1 224
#define CY  232
#define CH  63
#define GX  642
static int blocks(void) { u32 b = 4u * BARS; return b > 32u ? 32 : (int)b; }
static u16 ramp(int i, int n)                     /* the deck's own blue, orange, red */
{
    static const u16 K[4] = {RGB(0, 96, 255), RGB(0, 96, 255), RGB(255, 128, 0), RGB(255, 24, 24)};
    return K[i * 4 / n];
}
static u32 drawn[2];                              /* per layer: beats left as drawn */
static void ramp_draw(u32 left, int all, u32 was)
{
    int n = blocks(), i;
    for (i = 0; i < n; i++) {
        int x = RX0 + 2 + i * (RX1 - RX0 - 3) / n, x2 = RX0 + 2 + (i + 1) * (RX1 - RX0 - 3) / n - (n > 16 ? 2 : 4);
        int h = 20 + (RY1 - RY0 - 24) * (i + 1) / n;
        int on = tfx_auto && (u32)i * bu_total < (bu_total - left + 1u) * (u32)n;
        int bef = !all && (u32)i * bu_total < (bu_total - was + 1u) * (u32)n;
        u16 c = ramp(i, n);
        if (!all && on == bef) continue;
        if (bu_flash) c = 0xFFFF;
        else if (!on) c = RGB(32, 40, 52);
        fill(x, RY1 - 2 - h, x2 - x, h, c);
    }
}
static void digits(u32 v)
{
    char t[3];
    int k = 0, w = 0, i, x, a, b;
    if (v > 99u) v = 99u;
    if (v > 9u) t[k++] = (char)(v / 10u);
    t[k++] = (char)(v % 10u);
    for (i = 0; i < k; i++) w += BD_w[(int)t[i]] + 2;
    fill(14, 92, 97, BD_H, C_BG);
    x = 62 - w / 2;
    for (i = 0; i < k; i++) {
        const u8 *g = BD_a + BD_o[(int)t[i]];
        int gw = BD_w[(int)t[i]], rb = (gw + 3) / 4;
        for (b = 0; b < BD_H; b++) for (a = 0; a < gw; a++) {
            int al = g[b * rb + a / 4] >> (6 - 2 * (a & 3)) & 3;
            if (al) fill(x + a, 92 + b, 1, 1, al == 3 ? C_WH : mix(C_WH, C_BG, al * 11));
        }
        x += gw + 2;
    }
}
/* k = layer, all = everything, else only what the last beat changed */
void bu_draw(int k, int all)
{
    static const char *const LB[4] = {"2", "4", "8", "16"};
    int i;
    if (!all) {
        if (!tfx_auto || drawn[k] == bu_left) return;
        ramp_draw(bu_left, 0, drawn[k]);
        digits(bu_left);
        drawn[k] = bu_left;
        return;
    }
    drawn[k] = bu_left;
    fill(12, 66, 776, 151, C_BG);                 /* (the pads' tabs stay: x 14..111 from 217) */
    fill(112, 217, 676, 94, C_BG);
    fill(12, 217, 2, 94, C_BG);
    section(14, 110, 72, tfx_auto ? "DROP IN" : bu_flash ? "" : "LENGTH");
    if (bu_flash) ctext(&F_CAPS, 14, 104, 96, 20, "DROP", 0xFFFF, C_BG);
    else digits(tfx_auto ? bu_left : BARS);
    ctext(&F_LBL, 14, 150, 96, 9, tfx_auto ? "BEATS" : bu_flash ? "" : "BARS", C_LBL, C_BG);
    frame(RX0, RY0, RX1 - RX0, RY1 - RY0, RGB(58, 77, 99));
    ramp_draw(bu_left, 1, 0);
    text(&F_CAPS, 126, 80, NAME[bu_sel], C_WH, C_BG);
    text(&F_LBL, 126, 98, !bu_ready() ? "FX ENGINE NOT INSTALLED" : bu_msg == 1u ? "PRESS PLAY FIRST" : bu_msg ? "TOO CLOSE TO THE END" : DESC[bu_sel], C_LBL, C_BG);
    for (i = 0; i < 6; i++) pbtn(RX0 + 84 * i, CY, 80, CH, NAME[i], (u32)i == bu_sel ? 2 : 0);
    section(GX, 782, 72, "BARS");
    for (i = 0; i < 4; i++) pbtn(GX + (i & 1) * 72, 88 + (i >> 1) * 34, 68, 30, LB[i], (u32)i == bu_len ? 2 : 0);
    {
        u16 c = tfx_auto ? C_STOP : PLAYING && bu_ready() ? C_GO : RGB(38, 44, 54);
        fill(GX, 164, 140, 131, c);
        frame(GX, 164, 140, 131, mix(0xFFFF, c, 10));
        ctext(&F_CAPS, GX, 164, 140, 131, tfx_auto ? "STOP" : "START", 0xFFFF, c);
    }
}
static int in(int x, int y, int x0, int y0, int w, int h) { return x >= x0 && x < x0 + w && y >= y0 && y < y0 + h; }
/* a new press inside the screen */
void bu_press(int x, int y)
{
    int i;
    if (tfx_auto) { over(0); return; }                    /* any touch = stop */
    for (i = 0; i < 6; i++) if (in(x, y, RX0 + 84 * i, CY, 82, CH)) { bu_sel = (u32)i; tfx_ver++; return; }
    for (i = 0; i < 4; i++) if (in(x, y, GX + (i & 1) * 72, 88 + (i >> 1) * 34, 70, 32)) { bu_len = (u32)i; tfx_ver++; return; }
    if (in(x, y, GX, 160, 142, 136)) start();
}
u32 bu_seen_play;                                 /* START follows PLAY / PAUSE */
void bu_look(void) { u32 p = PLAYING && bu_ready(); if (p != bu_seen_play) { bu_seen_play = p; tfx_ver++; } }
