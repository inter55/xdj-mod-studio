/* ve.c -- view engine: the deck draws a screen someone designed in Studio.
 * docs/VIEW_ENGINE.md has the plan; tools/viewengine/compile.py makes the
 * blob this reads (layout documented there).
 *
 * Main screen only (MODEW 1), MODS on, ve_on != 0, a valid blob:
 *  - every draw command in the UI-layer lists becomes a NOP (the TOUCH FX
 *    technique) and the CPU text drawer is skipped for pixels on the UI
 *    layer, so the firmware never paints over the design;
 *  - the background picture is painted once per UI-layer buffer (the deck
 *    double-buffers it), then only fields whose value changed are redrawn:
 *    their box is restored from the background, then the text is drawn;
 *  - the stock centre-waveform and overview layers are moved and scaled
 *    into the design's waveform / overview boxes (milestone 1). */
#define COLD __attribute__((section(".c2"), optimize("Os", "no-tree-loop-distribute-patterns")))       /* text, touches, menus: small, not fast */
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)

#define MODEW  0x0BA371D4u
#ifndef MSOFF
#define MSOFF  0x081DBDF1u
#endif
#define POSMS  0x0C0E6D20u      /* play position, ms */
#define LEN150 0x0BA3C050u      /* track length, 1/150 s */
#define BPM100 0x09D24692u      /* track BPM x100 */
#define TEMPO  0x0B6C4088u      /* s16 tempo, 0.01 % = the fader (deck-probed 2026-12-08) */
#define TEMPOS 0x0B6C3ED0u      /* s16 tempo while SYNC is on (the fader is then ignored) */
#define SYNCW  0x0B6C4010u      /* != 0 = SYNC (LINK status builder 0x08DA029C, display 0x08D4E0B0) (2.1.1) */
#define BEATN  0x0C0E6D2Cu      /* beat counter */
#define BEATB  0x0C0E6D3Cu      /* beat in bar 1..4 */
#define TITLE  0x09D283E0u      /* UTF-16 */
#define ARTIST 0x09D285E0u
#define KEYSTR 0x09D30430u      /* shared title-widget buffer: strict parse */
#define MTW    0x0B6C4308u      /* MASTER TEMPO, 1 = on */
#define BEATCNT 0x0BA3C05Cu     /* the player's beat grid: count ... */
#define BEATTAB 0x0BA3C060u     /*   {u32 ms, u32 bar 1..4} x count */
/* the deck's own GRID ADJUST (hold the knob, turn it): it leaves the table alone and
 * adds this many ms when it draws; the engine has its own copy (0x09D246F4) */
#define GOFF ((int)(s16)R16(UNCACHED(0x0BA3C054u)))
#define GRIDON 0x0C0E6BC4u      /* 1 = the knob is on GRID, not ZOOM */
#define PREVIEW 0x0BA3BCCCu     /* loaded track's PWAV: 400 (height, whiteness) bytes pairs */
#define CTX_TAB 0x09826BE4u     /* ANLZ cache of this deck's own stick */
#define IDX_OFF 0x13B8u
#define PWAV_OFF 0xD9Cu
#define TAG_PWAV 0x56415750u
#define TAG_PWV6 0x36565750u
#define TAG_PWV7 0x37565750u
#define TAG_PWV5 0x35565750u
#define TAG_PWV4 0x34565750u
/* our own memory (emulator-checked; NOT deck-surveyed -- VIEW_ENGINE.md M4) */
#ifndef VE_RING
#define VE_RING 0x09A40000u     /* centre waveform ring, 2*w*h px, max 0x140000 B */
#endif
#define VE_RING_MAX 0xA0000u       /* the PERFORM design sits at 0x09AE0000 */
#define VE_MK   0x09B60000u     /* cue-marker layer, rebuilt unstretched: (w+16)*60 px, max 0x20000 B */
#define VE_MK_MAX 0x20000u
#define VE_S7   0x09B80000u     /* PWV7 copy, max 0x40000 B */
#define VE_S7_MAX 0x40000u
#define VE_S6   0x09BC0000u     /* PWV6 (or PWV4) copy, max 0x2000 B */
#define VE_S6_MAX 0x2000u          /* PWV4 = 7,224 B; the cover copy follows */

u32 ve_on = 1;
/* wall clock: the installer writes the Mac's time of day (seconds) and the
 * deck's 1 ms clock at that moment; 0xFFFFFFFF = not set (clock left blank) */
u32 ve_clk_s = 0xFFFFFFFFu, ve_clk_sys;
/* where the deck keeps tempo range / player / track number (deck-probed;
 * 0 = unknown: the field stays blank). Layout: address | width<<28 */
u32 ve_a_range = 0x2B6C4014u, ve_a_player = 0x4A8BE5E8u, ve_a_trackno = 0x49D246D4u;
#define MTAP_FN COLD
#include "../phasemeter/mtap.h"

#ifdef VE_DBG
u32 ve_dbg[64];
#endif
u32 ve_blob, ve_blob7, ve_blob8; /* compiled designs: player, PERFORM, menu pages */
static u32 cb;                  /* the one showing (only the display flush changes it) */
u32 ve_draws, ve_full, ve_fields, ve_stripped, ve_moved, ve_txtskip, ve_bad;

/* --------------------------------------------------------- the blob -- */
#define HDR(i) R32(cb + 4u * (i))
#define VE_OWN7  0x09A0BFF8u      /* "VE07" while our PERFORM screen shows, "VE01" = player screen */
#define CUESLOT  0x0B6C4118u
#define PMODE    (PST + 2u)
#define HCPAGE   (PMASK + 2u)
#define STEMSOK  (PMASK + 3u)
#define H_MAGIC 0
#define H_TOTAL 2
#define H_BG 3
#define H_NF 4
#define H_FIELDS 5
#define H_NA 6
#define H_ATL 7
#define H_WAVE 8
#define H_OV 9
#define H_BG565 10               /* low half; high half = the skin's accent colour */
#define ACC ((u16)(HDR(H_BG565) >> 16))
#define H_CTL 11
#define H_MISC 12
#define H_PANEL 13               /* PERFORM: tabs + pads (0 = none) */
#define ZONES 0x080D5D38u       /* touch zones, 0x14 B {x, y, w, h, handler} */
#define OB(o) (cb + HDR(H_OV) + (o))
/* overview style byte (blob ov +9): bit0 the CDJ previews' band weights
 * (mids x0.35, highs x0.2), bit1 the CDJ-3000 look (red/white played line,
 * long minute ticks, orange triangle), bit2 the CDJ-1500X look (white
 * baseline, playhead from above the box, white triangle) */
#define OVF() (HDR(H_OV) ? R8(OB(9)) : 0u)
#define OVWM() ((OVF() & 1u) ? 90u : 115u)
#define OVWH() ((OVF() & 1u) ? 51u : 64u)

typedef struct {
    u8 kind, ax, nseg, tab;
    s16 x, y, bx0, by0, bx1, by1;
    struct { u8 src, atlas; u16 col, wcol; } __attribute__((packed)) seg[3];
    u8 pad[2];
} __attribute__((packed)) field_t;

static int blob_ok(void)
{
    if (!cb || (cb & 3) || R32(cb) != 0x31304556u) return 0;   /* "VE01" */
    u32 tot = HDR(H_TOTAL);
    if (tot < 64 || tot > 0x80000u) return 0;
    if (HDR(H_NF) > 64 || HDR(H_NA) > 32) return 0;
    return 1;
}

/* ------------------------------------------------------- the layer -- */
static u16 *L;
static int S;                   /* stride, pixels */

/* ------------------------------------------------------ menu pages -- *
 * BROWSE, TAG LIST, INFO, UTILITY (and the MENU pop-up on the player screen):
 * our frame around the deck's own content box. The box keeps working exactly
 * as stock (lists, search, sorting, pop-ups); only its few big pictures
 * become flat colours of the look. Page block = header word 1 (> 64):
 * s16 x0 y0 x1 y1, u16 bg sep head cur curink ink pop pad. 2026-12-13 */
#define PG (HDR(1) > 64u ? cb + HDR(1) : 0u)
#define PGC(i) R16(PG + 8u + 2u * (i))
enum { C_BG, C_SEP, C_HEAD, C_CUR, C_CURINK, C_INK, C_POP };
static int pg_x0, pg_y0, pg_x1, pg_y1;      /* the box now; x1 = 0: no page up */
#define SKIN 0x09A3D000u
static u32 pg_cover;                        /* lines the TRACK FILTER screen covers */
static u32 pop_bg, pop_btn;
#define KBUP   R32(MODEW + 0x48u)           /* the deck's keyboard: 1 SEARCH, 2 HISTORY NAME */
#define KBKEY  R32(MODEW + 0x4Cu)           /* u16 page (1 = numbers), u16 key held (0xFFFF none) */
static u32 kb, kb_st[2];                    /* its block in the design while it is up; as drawn, per layer */
static u32 pg_pop;                          /* MENU pop-up over the player: screens to go */
u32 ve_pgmap, ve_pgmiss;                    /* pictures replaced / left stock (diag) */
COLD static void pg_set(void)
{
    u32 p = PG;
    pg_x1 = 0;
    if (!p) return;
    pg_x0 = (s16)R16(p); pg_y0 = (s16)R16(p + 2); pg_y1 = (s16)R16(p + 6);
    if (R32(MODEW) == 1u || R32(MODEW) == 7u) pg_x0 = 429;     /* only the pop-up is the deck's */
    pg_x1 = (s16)R16(p + 4);
}
static int in_page(int x, int y, int x1, int y1)
{
    return pg_x1 && x >= pg_x0 && x1 <= pg_x1 && y >= pg_y0 && y1 <= pg_y1;
}
/* one picture inside the box -> a fill, made from the deck's own fill command
 * (pg_a0, pg_a1 = its first two words; it comes in a list of its own). Small
 * icons are remembered: black ones turn light on a dark row (pg_icons). */
static u32 pg_a0, pg_a1, pg_ni;
static s16 pg_ic[24][2];
static void pg_pic(volatile u32 *q)
{
    int x = (s16)(q[4] >> 16), y = (s16)(q[4] & 0xFFFF);
    int w = (s16)(q[6] >> 16) - x, h = (s16)(q[6] & 0xFFFF) - y;       /* size - 1 */
    int c;
    if (w == 23 && h == 23 && pg_ni < 24) { pg_ic[pg_ni][0] = (s16)x; pg_ic[pg_ni++][1] = (s16)y; }
    if (w < 250 || !pg_a0) return;                      /* icons, covers: stock */
    if (h >= 230) c = x > 300 ? C_POP : C_BG;
    else if (h >= 150) c = C_POP;                       /* the white info cards */
    else if (h >= 20 && h <= 40) c = y <= pg_y0 + 2 ? C_HEAD : C_CUR;
    else { ve_pgmiss++; return; }
    u32 col = PGC(c);
    if (x + w >= pg_x1 || x + w >= 785) w = pg_x1 - 1 - x;
    q[0] = pg_a0; q[1] = pg_a1; q[2] = col;
    q[3] = (u32)w; q[4] = (u32)h; q[5] = (u32)x << 16 | (u32)y;
    q[6] = q[7] = 0x08000000u;
    ve_pgmap++;
}
static int dark(u16 c) { return (c >> 11) < 14u && (c >> 6 & 31u) < 14u && (c & 31u) < 20u; }
COLD static void pg_icons(void)
{
    for (u32 i = 0; i < pg_ni; i++) {
        int x0 = pg_ic[i][0], y0 = pg_ic[i][1];
        u16 b = L[y0 * S + x0 + 23], k = b == PGC(C_CUR) ? PGC(C_CURINK) : PGC(C_INK);
        if ((b != PGC(C_CUR) && b != PGC(C_POP) && b != PGC(C_BG) && b != PGC(C_HEAD))) continue;
        int nb = 0;                                     /* black pixels: white icons stay */
        for (int y = y0; y < y0 + 24; y += 2)
            for (int x = x0; x < x0 + 24; x++) { u16 c = L[y * S + x]; nb += c != b && (c >> 11) < 6u && (c >> 6 & 31u) < 6u && (c & 31u) < 6u; }
        if (dark(k)) {                                  /* a white icon on a light highlight / page */
            if (nb < 8)
                for (int y = y0; y < y0 + 24; y++)
                    for (int x = x0; x < x0 + 24; x++) { u16 *p = L + y * S + x; if (*p != b && (*p >> 11) > 24u && (*p >> 6 & 31u) > 24u && (*p & 31u) > 24u) *p = k; }
            continue;
        }
        if (nb < 8) continue;
        for (int y = y0; y < y0 + 24; y++)
            for (int x = x0; x < x0 + 24; x++) {
                u16 *p = L + y * S + x, c = *p;
                if (c == b) continue;
                if ((c >> 11) < 6u && (c >> 6 & 31u) < 6u && (c & 31u) < 6u) *p = k;
                else if (c == 0xFFFFu) *p = b;
            }
    }
    pg_ni = 0;
}
/* lines between the rows: only where the plain list colour shows */
static void pg_lines(void)
{
    u16 bg = PGC(C_BG), sp = PGC(C_SEP);
    if (bg == sp || pg_x0 > 300) return;
    for (int r = 1; r < 8; r++) {
        u16 *o = L + (106 + 30 * r - 1) * S;
        for (int x = 110; x < 782; x++) if (o[x] == bg) o[x] = sp;
    }
}

/* spots kept for stock buttons the design leaves out: the deck draws those
 * only when they change, so our background must never paint over them */
static int keep_row(int y, s16 *kx0, s16 *kx1)
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 n = R32(cb + m);
    int c = 0;
    for (u32 i = 0; i < n && i < 32; i++) {
        u32 e = cb + m + 4u + 8u * i;
        int ky = (s16)R16(e + 2), kh = (s16)R16(e + 6);
        if (y < ky || y > ky + kh) continue;
        kx0[c] = (s16)R16(e);
        kx1[c] = (s16)(kx0[c] + (s16)R16(e + 4) + 1);
        c++;
    }
    if (pg_x1 && y >= pg_y0 && y < pg_y1) { kx0[c] = (s16)pg_x0; kx1[c] = (s16)pg_x1; c++; }
    return c;
}

static void bg_rect(int x0, int y0, int x1, int y1)
{
    s16 kx0[33], kx1[33];
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > 800) x1 = 800;
    if (y1 > 480) y1 = 480;
    u32 bg = cb + HDR(H_BG);
    for (int y = y0; y < y1; y++) {
        const u16 *r = (const u16 *)(bg + R32(bg + 4u * (u32)y));
        u16 *dst = L + y * S;
        int nk = keep_row(y, kx0, kx1);
        int x = 0;
        while (x < x1) {
            int n = r[0];
            u16 c = r[1];
            r += 2;
            if (!n) break;
            int a = x > x0 ? x : x0, b = x + n < x1 ? x + n : x1;
            if (!nk)
                for (int k = a; k < b; k++) dst[k] = c;
            else
                for (int k = a; k < b; k++) {
                    int in = 0;
                    for (int j = 0; j < nk && !in; j++) in = k >= kx0[j] && k < kx1[j];
                    if (!in) dst[k] = c;
                }
            x += n;
        }
    }
}

static inline u16 blend(u16 bg, u16 fg, int a)          /* a 0..3 */
{
    if (a >= 3) return fg;
    u32 br = bg >> 11, bgg = (bg >> 5) & 63, bb = bg & 31;
    u32 fr = fg >> 11, fgg = (fg >> 5) & 63, fb = fg & 31;
    u32 m = (u32)a * 85u;                                /* /3 as x85>>8 */
    br = (br * (256u - m) + fr * m) >> 8;
    bgg = (bgg * (256u - m) + fgg * m) >> 8;
    bb = (bb * (256u - m) + fb * m) >> 8;
    return (u16)(br << 11 | bgg << 5 | bb);
}

/* atlas: u32 bits u8 asc desc tabadv pad, 96 x {u16 off_lo u8 off_hi u8 w u8 h s8 dx s8 dy u8 adv} */
static u32 atlas(int i) { return cb + HDR(H_ATL) + (u32)i * (8u + 96u * 8u); }

static int gadv(u32 a, int c)
{
    if (c < 32 || c > 127) c = '?';
    return R8(a + 8u + (u32)(c - 32) * 8u + 7u);
}

static void gdraw(u32 a, int c, int x, int y, u16 col, int clipx0, int clipx1)
{
    if (c < 32 || c > 127) c = '?';
    u32 e = a + 8u + (u32)(c - 32) * 8u;
    u32 off = R8(e) | R8(e + 1) << 8 | R8(e + 2) << 16;
    int w = R8(e + 3), h = R8(e + 4), dx = (s8)R8(e + 5), dy = (s8)R8(e + 6);
    const u8 *bits = (const u8 *)(cb + R32(a));
    for (int j = 0; j < h; j++) {
        int yy = y + dy + j;
        if (yy < 0 || yy >= 480) continue;
        u16 *row = L + yy * S;
        for (int i = 0; i < w; i++) {
            int xx = x + dx + i;
            if (xx < clipx0 || xx >= clipx1) continue;
            u32 p = off + (u32)(j * w + i);
            int v = bits[p >> 2] >> ((p & 3) * 2) & 3;
            if (v) row[xx] = blend(row[xx], col, v);
        }
    }
}

/* ----------------------------------------------------- live values -- */
static char sbuf[3][72];

static void put2(char *s, u32 v) { s[0] = (char)('0' + v / 10u % 10u); s[1] = (char)('0' + v % 10u); }

/* one UTF-16 unit as plain letters (room r >= 1); returns how many */
COLD static int plain(u16 c, char *o, int r)
{
    /* U+00C0..U+017F, one letter each ('1' = two letters, below) */
    static const char LAT[] =
        "AAAAAA1CEEEEIIIIDNOOOOOxOUUUUYT1aaaaaa1ceeeeiiiidnooooo/ouuuuyty"
        "AaAaAaCcCcCcCcDdDdEeEeEeEeEeGgGgGgGgHhHhIiIiIiIiIi11JjKkkLlLlLlLlLl"
        "NnNnNnnNnOoOoOo11RrRrRrSsSsSsSsTtTtTtUuUuUuUuUuUuWwYyYZzZzZzs";
    /* U+0410..U+044F */
    static const char *const CYR[32] = {"A", "B", "V", "G", "D", "E", "ZH", "Z", "I", "Y", "K", "L", "M", "N", "O",
        "P", "R", "S", "T", "U", "F", "KH", "TS", "CH", "SH", "SCH", "", "Y", "", "E", "YU", "YA"};
    const char *t = 0;
    int low = 0;
    if (c >= 32 && c < 127) { o[0] = (char)c; return 1; }
    switch (c) {
    case 0xA0: o[0] = ' '; return 1;
    case 0xB4: case 0x2018: case 0x2019: case 0x201B: case 0x2032: o[0] = '\''; return 1;
    case 0x201C: case 0x201D: case 0x201E: case 0xAB: case 0xBB: o[0] = '"'; return 1;
    case 0x2010: case 0x2011: case 0x2012: case 0x2013: case 0x2014: case 0xAD: o[0] = '-'; return 1;
    case 0x2026: t = "..."; break;
    case 0x200B: case 0xFEFF: return 0;
    case 0xC6: t = "AE"; break; case 0xE6: t = "ae"; break;
    case 0xDF: t = "ss"; break; case 0xDE: t = "TH"; break;
    case 0x132: t = "IJ"; break; case 0x133: t = "ij"; break;
    case 0x152: t = "OE"; break; case 0x153: t = "oe"; break;
    case 0x401: t = "E"; break; case 0x451: t = "e"; break;
    case 0x404: t = "YE"; break; case 0x406: t = "I"; break; case 0x407: t = "YI"; break;
    case 0x454: t = "ye"; break; case 0x456: t = "i"; break; case 0x457: t = "yi"; break;
    }
    if (!t && c >= 0xC0 && c < 0xC0 + sizeof LAT - 1) { o[0] = LAT[c - 0xC0]; return 1; }
    if (!t && c >= 0x410 && c < 0x450) { low = c >= 0x430; t = CYR[(c - 0x410) & 31]; }
    if (!t && c > 0xFF00 && c < 0xFF5F) { o[0] = (char)(c - 0xFEE0); return 1; }    /* full width */
    if (!t) { o[0] = '?'; return 1; }
    int k = 0;
    for (; t[k] && k < r; k++) o[k] = (char)(t[k] + (low ? 32 : 0));
    return k;
}

static int utf16(u32 a, char *o, int n)
{
    int k = 0;
    for (int i = 0; i < 128 && k < n - 1; i++) {
        u16 c = R16(UNCACHED(a + 2u * (u32)i));
        if (!c) break;
        k += plain(c, o + k, n - 1 - k);
    }
    o[k] = 0;
    return k;
}

/* The loaded file's tags live in one of two records -- WAV/AIFF in the
 * first, MP3 in the second -- each with the device + track number it is
 * for (2026-12-13: only the first was read, so every MP3 had no title).
 * The text is UTF-16 or, for old tags, 8-bit (Latin or UTF-8). */
#define TAG_B 0x09D2934Cu
static u16 wt[48];                          /* what the deck's own title bar shows (ve_txt_c) */
static u32 wt_trk;
COLD static int tag_for(u32 rec, u32 title)
{
    return R32(UNCACHED(rec)) == R32(UNCACHED(0x09D246CCu)) && R32(UNCACHED(rec + 4)) == R32(UNCACHED(0x09D246D0u))
        && R16(UNCACHED(title)) != 0;
}
COLD static int tag_text(u32 a, u16 *o, int n);
/* tag title = the title bar's, all of it (the bar keeps 47 characters)? After
 * a load the deck reads the NEIGHBOUR's tags into the record but leaves the
 * loaded track's number on it: six letters let "Adventure" pass for "Adventure
 * (DJ DLG & Redroche Remix)" (deck, 2026-12-27). */
COLD static int tag_agrees(u32 a)
{
    u16 t[48];
    int n = tag_text(a, t, 48);
    for (int i = 0; i < 47; i++) {
        u16 x = i < n ? t[i] : 0, y = wt[i];
        if (!x && !y) break;
        if (x >= 'a' && x <= 'z') x -= 32;
        if (y >= 'a' && y <= 'z') y -= 32;
        if (x != y) return 0;
    }
    return n > 0;
}
COLD static u32 tag_title(void)
{
    /* both records get the new track's number, but only one its name: the other
     * keeps the last one (deck 2026-12-13: an MP3 loaded after an AIFF showed
     * the AIFF's name). The file type says which: 1 MP3, 11 WAV, 12 AIFF;
     * anything else = the name in the deck's own title bar. */
    u32 ty = R32(UNCACHED(0x09D2916Cu)), a = 0;
    if ((ty == 11u || ty == 12u) && tag_for(0x09D2832Cu, TITLE)) a = TITLE;
    else if (ty == 1u && tag_for(0x09D29164u, TAG_B)) a = TAG_B;
    /* 2026-12-15 (LINK, deck): a track loaded over LINK never fills these
     * records, so they still held an earlier track's name with a matching
     * number. When the deck's own title bar has drawn this track, the tag
     * must start like it, else we show the title bar's name instead. */
    if (a && wt[0] && wt_trk == R32(UNCACHED(0x09D246D0u)) && !tag_agrees(a)) a = 0;
    return a;
}
COLD static int tag8(u32 a)                      /* 8-bit text? (no UTF-16 letter we can draw looks like it) */
{
    for (int i = 0; i < 16; i++) {
        u32 b = R8(UNCACHED(a + (u32)i));
        if (!b) return i > 1;
        if (b < 0x20u) return 0;
    }
    return 1;
}
/* characters of a tag -> UTF-16, at most n - 1 */
COLD static int tag_text(u32 a, u16 *o, int n)
{
    int k = 0, i = 0;
    if (tag8(a)) while (k < n - 1 && i < 256) {
        u32 c = R8(UNCACHED(a + (u32)i++)), d;
        if (!c) break;
        if (c >= 0xC2u && c < 0xE0u && ((d = R8(UNCACHED(a + (u32)i))) & 0xC0u) == 0x80u) { c = (c & 31u) << 6 | (d & 63u); i++; }
        o[k++] = (u16)c;
    }
    else while (k < n - 1 && (o[k] = R16(UNCACHED(a + 2u * (u32)k))) != 0) k++;
    o[k] = 0;
    return k;
}
/* 1 = no track for 0.5 s (art_update, every frame). The deck redraws its title only on
 * the player screen: unloaded with BROWSE open, a look kept the old name and cover
 * (random test, 2026-12-29). */
static u32 no_trk, no_ms;
COLD static int tag_line(int artist, char *o, int n)
{
    if (no_trk) {
        const char *q = artist ? "" : "Not Loaded.";
        int i = 0;
        while (q[i] && i < n - 1) { o[i] = q[i]; i++; }
        o[i] = 0;
        return i;
    }
    u16 t[128];
    int k = 0;
    u32 a = tag_title();
    if (a) tag_text(a + (artist ? 0x200u : 0), t, 128);
    else if (!artist && wt[0] && wt_trk == R32(UNCACHED(0x09D246D0u))) for (int i = 0; i < 48; i++) t[i] = wt[i];
    else t[0] = 0;
    for (int i = 0; t[i] && k < n - 1; i++) k += plain(t[i], o + k, n - 1 - k);
    o[k] = 0;
    return k;
}

COLD static int key_now(char *o)     /* strict: exactly a key (F#m, or 8A / 11B / 4m / 12d) or nothing */
{
    char t[6];
    int n = utf16(KEYSTR, t, 6), i = 1;
    if (n < 1 || n > 3) { o[0] = 0; return 0; }
    if (t[0] >= '1' && t[0] <= '9') {
        if (t[0] == '1' && t[1] >= '0' && t[1] <= '2') i++;
        i = t[i] == 'A' || t[i] == 'B' || t[i] == 'm' || t[i] == 'd' ? i + 1 : 9;
    } else if (t[0] >= 'A' && t[0] <= 'G') {
        if (t[i] == '#' || t[i] == 'b') i++;
        if (t[i] == 'm') i++;
    } else i = 9;
    if (i != n) { o[0] = 0; return 0; }
    for (int k = 0; k <= n; k++) o[k] = t[k];
    return n;
}

/* The deck writes the title and then the key into ONE text buffer, and other
 * screens use it too: read at the wrong moment there is no key in it, and it
 * vanished from the screen (deck, 2026-12-13). Remember the loaded track's key.
 * After a load the old key may still be in there: believe it only once the
 * text changed, or after 1.5 s. */
char ve_key[5];
#define ky ve_key
static u32 ky_trk, ky_t, ky_old;
static char kt[5]; static u32 kt_trk;            /* the key as the deck drew it (issue 20: any spelling, "8A", "4m") */
COLD static int keyname(char *o)
{
    char t[5];
    u32 trk = R32(UNCACHED(0x09D246D4u)) * 31u + R32(UNCACHED(0x0BA3C050u)), ms = R32(UNCACHED(0x0B704A80u));
    u32 h = R32(UNCACHED(KEYSTR)) * 33u ^ R32(UNCACHED(KEYSTR + 4u));
    if (trk != ky_trk) { ky_trk = trk; ky_t = ms; ky_old = h; ky[0] = 0; }
    if (!R32(UNCACHED(LEN150))) { o[0] = 0; return 0; }          /* stick gone: no track (#20) */
    if (h != ky_old) ky_old = 0;
    if ((R32(MODEW) == 1u || R32(MODEW) == 7u) && (!ky_old || ms - ky_t > 1500u) && key_now(t))
        for (int i = 0; i < 4; i++) { ky[i] = t[i]; if (!t[i]) break; }
    int n = 0;
    if (kt[0] && kt_trk == R32(UNCACHED(0x09D246D0u)))
        for (int i = 0; i < 4; i++) if (!(ky[i] = kt[i])) break;
    while (n < 4 && ky[n]) { o[n] = ky[n]; n++; }
    o[n] = 0;
    return n;
}

/* the key text -> 0..11 (C = 0), | 16 = minor; -1 = no key */
static const u8 KBASE[7] = {9, 11, 0, 2, 4, 5, 7};          /* A..G */
COLD static int key_pc(const char *k)
{
    if (k[0] < 'A' || k[0] > 'G') return -1;
    int v = KBASE[k[0] - 'A'], i = 1;
    if (k[i] == '#') { v++; i++; } else if (k[i] == 'b') { v--; i++; }
    return (v + 12) % 12 | (k[i] == 'm' ? 16 : 0);
}
/* wheel number: a fifth up = one step; 8B = C, 8A = Am */
COLD static int camelot(int pc, char *o)
{
    int n = (7 * ((pc & 15) + (pc & 16 ? 3 : 0)) + 7) % 12 + 1, p = 0;
    if (n >= 10) o[p++] = '1';
    o[p++] = (char)('0' + n % 10);
    o[p++] = pc & 16 ? 'A' : 'B';
    o[p] = 0;
    return p;
}

typedef struct { u32 rem_ms, len_ms, pos_ms, wpos_ms, sys; int warn; } now_t;     /* sys: the 1 ms clock then */
/* One moment for one picture (2026-12-23, deck video: the meter 20..40 ms behind
 * the waveform, the linked deck's row ~20 ms ahead of ours with SYNC on): the UI
 * layer takes ~25 ms to draw and the waveform came after it, each looking at the
 * position and the clock for itself. */
static now_t N;
u32 ve_lag;                                 /* ms from the UI's moment to the waveform's (diag) */

/* the deck updates its position word in steps (tens of ms); the waveform
 * scrolls from a position carried forward on the 1 ms clock between steps
 * (the phase meter's pos_ms, 2026-12-01), so it moves every frame */
#define SYSMS 0x0B704A80u
static u32 xp_pos, xp_sys, xp_rate, xp_ivl, xp_shown;
static u32 smooth_pos(u32 p)
{
    u32 sys = R32(UNCACHED(SYSMS)), dt = sys - xp_sys, d;
    if (p != xp_pos) {
        if (xp_pos && p > xp_pos && dt > 0 && dt < 500) {
            u32 r = ((p - xp_pos) << 8) / dt;
            if (r > 512) r = 512;
            xp_rate = xp_rate ? (xp_rate * 3 + r) >> 2 : r;
            xp_ivl = xp_ivl ? (xp_ivl * 7 + dt) >> 3 : dt;
        } else if (!(xp_pos && p > xp_pos)) xp_rate = 0;    /* jump back / start: wait for two steps */
        xp_pos = p; xp_sys = sys; dt = 0;
    }
    if (!xp_ivl || !xp_rate || dt > 2 * xp_ivl) return xp_shown = p;      /* stopped */
    else {
        u32 cap = xp_ivl + (xp_ivl >> 1);
        if (dt > cap) dt = cap;
        d = p + ((dt * xp_rate) >> 8);
    }
    /* never step backwards a little (the guess ran ahead of the next real
     * position): hold until the track catches up; a real jump back (cue,
     * needle, loop) of more than 300 ms goes through at once */
    if (d < xp_shown && xp_shown - d < 300u && xp_rate) d = xp_shown;
    xp_shown = d;
    return d;
}

COLD static void now(now_t *n)
{
    u32 len = R32(UNCACHED(LEN150));
    n->len_ms = len && len < 150u * 60u * 180u ? len * 20u / 3u : 0;
    n->pos_ms = R32(UNCACHED(POSMS)); n->sys = R32(UNCACHED(SYSMS));
    if ((int)n->pos_ms < 0) n->pos_ms = 0;
    if (n->pos_ms > n->len_ms) n->pos_ms = n->len_ms;
    n->wpos_ms = smooth_pos(n->pos_ms);
    if (n->wpos_ms > n->len_ms + 1000u) n->wpos_ms = n->len_ms;
    n->rem_ms = n->len_ms > n->pos_ms ? n->len_ms - n->pos_ms : 0;
    n->warn = n->len_ms && n->rem_ms < 30000u;
}

/* beats from the play position up to the next set hot cue (A-C slots),
 * shown as bars.beat like the CDJ's countdown; "--.-" with none ahead */
#define SLOTS 0x0B6C4118u
COLD static u32 next_cue(const now_t *n)      /* ms, all ones = none ahead */
{
    u32 cue = 0xFFFFFFFFu;
    for (u32 k = 0; k < 3; k++) {
        u32 b = SLOTS + k * 0x40u;
        u16 st = R16(UNCACHED(b + 8));
        u32 ms = R32(UNCACHED(b + 0x0C));
        if (st && st != 0xFFFFu && ms > n->pos_ms && ms < cue) cue = ms;
    }
    return n->len_ms ? cue : 0xFFFFFFFFu;
}
COLD static int cuebars(const now_t *n, char *o)
{
    u32 cue = next_cue(n);
    u32 cnt = R32(UNCACHED(BEATCNT));
    if (cue == 0xFFFFFFFFu || cnt < 2 || cnt > 20000u) {
        o[0] = '-'; o[1] = '-'; o[2] = '.'; o[3] = '-'; o[4] = 0; return 4;
    }
    /* first beat after pos, first beat after cue (binary searches) */
    u32 lo, hi, a, b, ps = n->pos_ms;
    int g = GOFF;
    ps = (int)ps > g ? ps - (u32)g : 0; cue = (int)cue > g ? cue - (u32)g : 0;
    for (lo = 0, hi = cnt; lo < hi; ) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= ps) lo = m + 1; else hi = m; }
    a = lo;
    for (lo = 0, hi = cnt; lo < hi; ) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= cue) lo = m + 1; else hi = m; }
    b = lo;
    u32 nb = b > a ? b - a : 0, bars = nb / 4u;
    if (bars > 99) bars = 99;
    put2(o, bars); o[2] = '.'; o[3] = (char)('0' + nb % 4u + 1u); o[4] = 0;
    return 4;
}

/* ------------------------------------------------ PERFORM pad texts -- */
static u32 pv_loop;                         /* 1 = the BEAT LOOP tab shows */
static int set_cue(u32 k)                   /* live slot k holds a cue */
{
    u32 st = R16(CUESLOT + k * 0x40u + 8u);
    return st != 0 && st != 0xFFFFu;
}
static int num(char *o, u32 v)
{
    char t[6]; int q = 0, p = 0;
    do { t[q++] = (char)('0' + v % 10u); v /= 10u; } while (v && q < 5);
    while (q) o[p++] = t[--q];
    o[p] = 0;
    return p;
}
u32 ve_camelot;                             /* UTILITY > KEY DISPLAY: 1 = Camelot numbers */
COLD static int shift_now(void)                  /* live key shift, semitones (0 = none / no MASTER TEMPO) */
{
    return R16(0x08D36B3Au) == 0x0009u && R8(UNCACHED(MTW)) == 1 ? (int)(signed char)R8(RTKEY) : 0;
}
COLD static int key_at(int d, char *o)           /* the track's key, d semitones up */
{
    static const char *const N[12] = {"C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"};
    char k[8];
    o[0] = '-'; o[1] = 0;
    if (!keyname(k)) return 1;
    if (k[0] <= '9') {                      /* written 8A / 4m: a semitone = 7 steps round the wheel */
        int v = k[0] - '0', i = 1;
        if (k[1] >= '0' && k[1] <= '9') { v = v * 10 + k[1] - '0'; i++; }
        int q = num(o, (u32)((v - 1 + 7 * d + 84) % 12 + 1));
        o[q] = k[i]; o[q + 1] = 0;
        return q + 1;
    }
    int v = key_pc(k), p = 0;
    if (v < 0) return 1;
    v = ((v & 15) + d + 48) % 12 | (v & 16);
    if (ve_camelot) return camelot(v, o);
    for (const char *c = N[v & 15]; *c; ) o[p++] = *c++;
    if (v & 16) o[p++] = 'm';
    o[p] = 0;
    return p;
}
/* "+2", or "+1.02" with a fine key (tools/touchfx/tfx.c) */
COLD static int cents_text(int c, char *o)
{
    int p = 0;
    u32 a = (u32)(c < 0 ? -c : c);
    if (c) o[p++] = c < 0 ? '-' : '+';
    p += num(o + p, a / 100u);
    if (a % 100u) { o[p++] = '.'; put2(o + p, a % 100u); p += 2; }
    o[p] = 0;
    return p;
}
COLD static int shift_text(int st, char *o)
{
    return cents_text(st * 100 + (R8(TFX_HEAD) ? (int)R32(TFX_FINE) : 0), o);
}
COLD static int key_from(char *o)                /* " (+2 from F#m)" while the key is shifted */
{
    int d = shift_now(), p = 0;
    char t[8];
    o[0] = 0;
    if ((!d && !(R8(TFX_HEAD) && R32(TFX_FINE))) || !keyname(t)) return 0;
    o[p++] = ' '; o[p++] = '(';
    p += shift_text(d, o + p);
    for (const char *c = R8(TFX_HEAD) && R32(TFX_FINE) ? " of " : " from "; *c; ) o[p++] = *c++;      /* fine: "+1.02 of F#m" is as wide */
    p += key_at(0, o + p);
    o[p++] = ')'; o[p] = 0;
    return p;
}
static int cpy(char *o, const char *s)
{
    int p = 0;
    while (*s) o[p++] = *s++;
    o[p] = 0;
    return p;
}
COLD static int fx_text(int i, char *o)          /* TOUCH FX panel (ids = tools/touchfx/tfx.c) */
{
    static const char *const NM[8] = {"FILTER", "CRUSH", "GATE", "ECHO", "FLANGER", "PITCH", "ROLL", "REVERB"};
    static const char *const AX[8] = {"CUTOFF", "RATE", "BEATS 1/2 - 1/16", "BEATS 1/8 - 2", "RATE", "SEMITONES", "LOOP 1/16 - 4", "LENGTH"};
    static const char *const AY[8] = {"RESONANCE", "BITS", "DEPTH", "FEEDBACK", "DEPTH", "", "FILTER", "TONE"};
    u32 e = R32(TFX_EFF) & 7u;
    if (i == 0) return cpy(o, NM[e]);
    if (i == 1) return cpy(o, AX[e]);
    if (i == 2) return cpy(o, AY[e]);
    if (i == 3) {                               /* why nothing happens */
        if (e != 6u) {
            if (!R32(TFX_ENGINE) || R16(0x08D36B3Au) != 0x0009u) return cpy(o, "FX ENGINE NOT INSTALLED");
            if (R32(TFX_ENGINE) < 2u && R8(UNCACHED(MTW)) != 1) return cpy(o, "TURN ON MASTER TEMPO");
        }
        return cpy(o, !(R32(TFX_LIVE) >> e & 1u) ? "COMING SOON" : R32(TFX_ON) ? "" : "FX OFF");
    }
    if (i >= 13) {                              /* the same in four letters */
        const char *t = "FLTR\0CRSH\0GATE\0ECHO\0FLNG\0PTCH\0ROLL\0REVB";
        return cpy(o, t + 5u * (R32(PS_SLOT + 4u * (u32)(i - 13)) & 7u));
    }
    if (i >= 9) return cpy(o, NM[R32(PS_SLOT + 4u * (u32)(i - 9)) & 7u]);      /* what a preset holds */
    if (i >= 5) {                               /* BUILD UP (tools/touchfx/bu.c) */
        static const char *const BN[6] = {"SWEEP", "ROLL", "RISER", "CHOP", "ECHO", "WASH"};
        static const char *const BD[6] = {"THE FILTER CLOSES", "THE LOOP GETS SHORTER", "THE PITCH CLIMBS",
                                          "CUTS GET FASTER", "THE ECHO GROWS", "THE REVERB SWELLS"};
        u32 b = R32(BU_SEL) % 6u, run = R32(TFX_AUTO), fl = R32(BU_FLASH);
        if (i == 5) return fl ? cpy(o, "DROP") : num(o, run ? R32(BU_LEFT) : 2u << (R32(BU_LEN) & 3u));
        if (i == 6) return cpy(o, fl ? "" : run ? "BEATS LEFT" : "BARS");
        return cpy(o, i == 7 ? BN[b] : R32(TFX_ENGINE) < 2u || R16(0x08D36B3Au) != 9u ? "FX ENGINE NOT INSTALLED"
                      : R32(BU_MSG) == 1u ? "PRESS PLAY FIRST" : R32(BU_MSG) ? "TOO CLOSE TO THE END" : BD[b]);
    }
    int p = num(o, ((R32(TFX_DEPTH) & 255u) * 100u + 127u) / 255u);
    o[p++] = '%'; o[p] = 0;
    return p;
}
COLD static int pv_text(int i, char *o)
{
    u32 pg = R8(HCPAGE);
    o[0] = 0;
    if (i >= 18) return fx_text(i - 18, o);
    if (pg > 2) pg = 0;
    if (i < 3) {                                /* cue letter */
        u32 n = 3u * pg + (u32)i;
        if (n < 8) { o[0] = (char)('A' + n); o[1] = 0; }
        return 1;
    }
    if (i < 6) {                                /* cue time m:ss.t */
        u32 k = (u32)i - 3u;
        if (3u * pg + k > 7) return 0;
        if (!set_cue(k)) { const char *e = "EMPTY"; int p = 0; while (*e) o[p++] = *e++; o[p] = 0; return p; }
        u32 ms = R32(CUESLOT + k * 0x40u + 12u), s = ms / 1000u, m = s / 60u;
        if (m > 99) m = 99;
        int p = num(o, m);
        o[p++] = ':'; put2(o + p, s % 60u); p += 2;
        o[p++] = '.'; o[p++] = (char)('0' + ms / 100u % 10u); o[p] = 0;
        return p;
    }
    if (i == 6) {                               /* which cues the pads show */
        static const char *const P[3] = {"A-C", "D-F", "G-H"};
        int p = 0;
        for (const char *c = P[pg]; *c; ) o[p++] = *c++;
        o[p] = 0;
        return p;
    }
    if (i < 13) {                               /* jump size of pad i-7 */
        u32 jp = R8(PST + 1u);
        if (jp > 2) jp = 0;
        return num(o, 1u << (2u * jp + ((u32)i - 7u) / 2u));
    }
    int st = (int)(signed char)R8(RTKEY), eng = R16(0x08D36B3Au) == 0x0009u, rt = eng && R8(UNCACHED(MTW)) == 1;
    if ((i == 13 || i == 15) && rt && R8(TFX_HEAD) && R32(TFX_ENGINE) >= 2u && R32(TFX_STEP) != 100u) {   /* fine steps: where it goes */
        int d = i == 15 ? (int)R32(TFX_STEP) : -(int)R32(TFX_STEP), c = st * 100 + (int)R32(TFX_FINE) + d;
        return c > 600 || c < -600 ? cpy(o, "-") : cents_text(c, o);
    }
    if (i == 13) { if (rt && st > -6) return key_at(st - 1, o); o[0] = '-'; o[1] = 0; return 1; }
    if (i == 14) return key_at(st, o);
    if (i == 15) { if (rt && st < 6) return key_at(st + 1, o); o[0] = '-'; o[1] = 0; return 1; }
    if (i == 16) return shift_text(st, o);      /* shift now */
    if (i == 17) {                              /* why KEY SHIFT does nothing */
        u32 sp = R8(TFX_HEAD) && R32(TFX_ENGINE) >= 2u ? R32(TFX_STEP) : 0;     /* TAB AGAIN = finer steps */
        return cpy(o, !eng ? "NOT INSTALLED" : !rt ? "TURN MT ON" : sp == 10u ? "STEP 0.10" : sp == 1u ? "STEP 0.01"
                      : st ? "TAP TO RESET" : sp ? "STEP 1" : "");
    }
    return 0;
}

/* the text of one source; returns length */
COLD static int text_of(int src, const now_t *n, char *o)
{
    int bpm = R16(UNCACHED(BPM100));
    u32 ta = TEMPO;                             /* SYNC: what the deck's own display shows (FUN at 0x08D4E0B0) */
    if (R32(UNCACHED(SYNCW))) ta = R32(UNCACHED(0x09D2470Cu)) == 1 ? 0x0B6C400Eu : TEMPOS;
    int tp = (s16)R16(UNCACHED(ta));
    switch (src) {
    case 1: {
#ifdef DB_MSG                                                    /* instant doubles: what it is doing (tools/doubles) */
        u32 dm = R8(DB_HEAD) ? R32(DB_MSG) : 0;
        if (dm >= DB_HEAD && dm < DB_HEAD + 0x4000u ) return cpy(o, (const char *)dm);
#endif
#ifdef AS_MSG                                                    /* set helpers (tools/assist) */
        u32 am = R8(AS_HEAD) ? R32(AS_MSG) : 0;
        if (am >= AS_HEAD && am < AS_HEAD + 0x2000u) return cpy(o, (const char *)am);
#endif
        if (R32(UNCACHED(GRIDON)) == 1u && n->len_ms) {          /* GRID ADJUST: how far */
            int g = GOFF, k = cpy(o, "GRID  "), v = g < 0 ? -g : g, d = 1;
            o[k++] = g < 0 ? '-' : '+';
            while (v / d >= 10) d *= 10;
            for (; d; d /= 10) o[k++] = (char)('0' + v / d % 10);
            return k + cpy(o + k, " ms");
        }
        int k = tag_line(0, o, 64); return k || n->len_ms ? k : cpy(o, "Not Loaded."); }
    case 2: return tag_line(1, o, 64);
    case 3: {                                   /* bar.beat */
        u32 k = R32(UNCACHED(BEATN)), b = R8(UNCACHED(BEATB));
        if (b < 1 || b > 4) b = 1;
        u32 bar = k / 4u + 1u;
        int p = 0;
        char t[8];
        int q = 0;
        do { t[q++] = (char)('0' + bar % 10u); bar /= 10u; } while (bar && q < 4);
        while (q) o[p++] = t[--q];
        o[p++] = '.';
        o[p++] = (char)('0' + b);
        o[p] = 0;
        return p;
    }
    case 4: {
        if (!n->len_ms) return cpy(o, "--:--");
        u32 s = n->rem_ms / 1000u, mm = s / 60u;
        if (mm > 99) mm = 99;
        put2(o, mm); o[2] = ':'; put2(o + 3, s % 60u); o[5] = 0;
        return 5;
    }
    case 5: if (!n->len_ms) return cpy(o, "");
        o[0] = '.'; o[1] = (char)('0' + n->rem_ms / 100u % 10u); o[2] = 0; return 2;
    case 13: {                                  /* track length mm:ss */
        if (!n->len_ms) return cpy(o, "--:--");
        u32 s = n->len_ms / 1000u, mm = s / 60u;
        if (mm > 99) mm = 99;
        put2(o, mm); o[2] = ':'; put2(o + 3, s % 60u); o[5] = 0;
        return 5;
    }
    case 14: {                                  /* .mmm of the remaining time */
        if (!n->len_ms) return cpy(o, "");
        u32 m = n->rem_ms % 1000u;
        o[0] = '.'; o[1] = (char)('0' + m / 100u); o[2] = (char)('0' + m / 10u % 10u);
        o[3] = (char)('0' + m % 10u); o[4] = 0;
        return 4;
    }
    case 6: {                                   /* +0.00 */
        int v = tp, p = 0;
        o[p++] = v < 0 ? '-' : '+';
        if (v < 0) v = -v;
        if (v >= 10000) o[p++] = '1';
        if (v >= 1000) o[p++] = (char)('0' + v / 1000 % 10);
        o[p++] = (char)('0' + v / 100 % 10);
        o[p++] = '.';
        o[p++] = (char)('0' + v / 10 % 10);
        o[p++] = (char)('0' + v % 10);
        o[p] = 0;
        return p;
    }
    case 7: o[0] = '%'; o[1] = 0; return 1;
    case 12: o[0] = 'M'; o[1] = 'T'; o[2] = 0; return 2;
    case 8: return key_at(shift_now(), o);                      /* as it sounds */
    case 23: return key_from(o);
    case 9: { char k[5]; if (keyname(k)) { if (k[0] <= '9') { int i = 0; while ((o[i] = k[i]) != 0) i++; } else { int v = key_pc(k); o[0] = 0; if (v >= 0) camelot(v, o); } } else o[0] = 0; if (!o[0]) { o[0] = '-'; o[1] = 0; } return 1; }
    case 15: {                                  /* wall clock H:MM (24 h) */
        if (ve_clk_s >= 86400u) { o[0] = 0; return 0; }
        u32 t = (ve_clk_s + (R32(UNCACHED(SYSMS)) - ve_clk_sys) / 1000u) % 86400u;
        u32 hh = t / 3600u, mm = t / 60u % 60u;
        int p = 0;
        if (hh >= 10) o[p++] = (char)('0' + hh / 10u);
        o[p++] = (char)('0' + hh % 10u); o[p++] = ':';
        put2(o + p, mm); p += 2; o[p] = 0;
        return p;
    }
    case 20: {                                  /* linked player's number */
        u32 q = mt[m_sel].p ? pm_peer : 0;
        o[0] = q ? (char)('0' + q) : '-'; o[1] = 0;
        return 1;
    }
    case 21: {                                  /* linked player's tempo */
        u32 q = mt[m_sel].p, v = 0, w;                   /* BPM x10 */
        if (q) v = (600000u + q / 2) / q;
        if (pm_peer) {                          /* its status packet: track BPM x100 at +0x90, */
            u32 r = LINK_ST(pm_peer);           /* tempo at +0x8C (0x100000 = 100 %) (deck 2026-12-13) */
            u32 b = R16(UNCACHED(r + 0x90u)), t = R32(UNCACHED(r + 0x8Cu)) & 0xFFFFFFu;
            if (R16(UNCACHED(r + 0x92u)) == 0x8000u && b > 2000u && b < 50000u && t)
                v = (b * (t >> 8) + 20480u) / 40960u;
        }
        if (!v) { o[0] = '-'; o[1] = '-'; o[2] = '-'; o[3] = 0; return 3; }
        w = v / 10u;
        int p = 0;
        if (w >= 100) o[p++] = (char)('0' + w / 100 % 10);
        o[p++] = (char)('0' + w / 10 % 10); o[p++] = (char)('0' + w % 10);
        o[p++] = '.'; o[p++] = (char)('0' + v % 10u); o[p] = 0;
        return p;
    }
    case 30: case 31: case 32: case 33: case 34: case 35: case 36: case 37: case 38: case 39:
    case 40: case 41: case 42: case 43: case 44: case 45: case 46: case 47: case 48: case 49:
    case 50: case 51: case 52: case 53: case 54: case 55: case 56: case 57: case 58: case 59: case 60: case 61: case 62: case 63: case 64:
        return pv_text(src - 30, o);
    case 22: return cpy(o, R32(UNCACHED(0x0B6C3D4Cu)) ? "LOOP" : "");   /* a loop is playing */
    case 16: return cuebars(n, o);              /* bars.beat to the next hot cue */
    case 24: {                                  /* the same as time, m:ss ("" = none ahead) */
        u32 t = next_cue(n);
        o[0] = 0;
        if (t == 0xFFFFFFFFu) return 0;
        t = (t - n->pos_ms) / 1000u;
        int p = num(o, t / 60u);
        o[p++] = ':'; put2(o + p, t % 60u); o[p + 2] = 0;
        return p + 2;
    }
    case 17: case 18: case 19: {                /* deck-probed numbers */
        u32 a = src == 17 ? ve_a_range : src == 18 ? ve_a_player : ve_a_trackno;
        if (!a) { o[0] = 0; return 0; }
        u32 ad = a & 0x0FFFFFFFu, wd = a >> 28;
        u32 v = wd == 1 ? R8(UNCACHED(ad)) : wd == 2 ? R16(UNCACHED(ad)) : R32(UNCACHED(ad));
        int p = 0;
        if (src == 17) {                        /* range index (deck-probed): 0 6, 1 10, 2 16, 3 WIDE */
            if (v >= 3) { o[0] = 'W'; o[1] = 'I'; o[2] = 'D'; o[3] = 'E'; o[4] = 0; return 4; }
            o[p++] = '~';                        /* drawn as ± (compile.py) */
            v = v == 0 ? 6u : v == 1 ? 10u : 16u;
        }
        if (v > 999) v = 999;
        char t[4]; int q = 0;
        do { t[q++] = (char)('0' + v % 10u); v /= 10u; } while (v && q < 3);
        if (src == 19 && !n->len_ms) q = 1, t[0] = '0';   /* stock: TRACK 00 with no track (#20) */
        if (src == 19 && q == 1) o[p++] = '0';  /* track 01 */
        while (q) o[p++] = t[--q];
        o[p] = 0;
        return p;
    }
    case 10: case 11: {
        /* effective BPM x10 = bpm100 * (10000 + tempo) / 100000 */
        if (bpm == 0xFFFF || !bpm || !n->len_ms) return cpy(o, src == 10 ? "---" : "");     /* none / not analysed */
        u32 v = (u32)bpm * (u32)(10000 + tp) / 100000u;
        if (src == 11) { o[0] = '.'; o[1] = (char)('0' + v % 10u); o[2] = 0; return 2; }
        u32 w = v / 10u;
        char t[6];
        int q = 0, p = 0;
        do { t[q++] = (char)('0' + w % 10u); w /= 10u; } while (w && q < 5);
        while (q) o[p++] = t[--q];
        o[p] = 0;
        return p;
    }
    }
    o[0] = 0;
    return 0;
}

static u32 hash(const char *s, u32 h)
{
    while (*s) h = h * 33u ^ (u8)*s++;
    return h;
}

/* ------------------------------------------------------------- cover -- *
 * The deck unpacks every browsed track's cover into a cache of 16 entries
 * (0x0F97905C, stride 0x7818): +0 state 1 = ready, +0x10 key {device << 8 | 1,
 * picture number}, 112x112 RGB565 at (entry + 0x11B7) & ~15. Nothing in RAM
 * links the LOADED track to its picture, so ve_artid (pool 0x08B801A0, the
 * list code's row -> key call) notes {device, track, picture} for each row
 * shown; when the loaded track (0x09D246CC device, 0x09D246D0 number) changes
 * its picture is looked up and kept in art_px. 2026-12-13, emulator. */
#define ART_CACHE 0x0F97905Cu
#define ART_STEP  0x7818u
#define ART_N     56                        /* kept size, px */
#define NOTES     96
#define VE_NOTES 0x09A3C000u                /* 4 x 96 words (no room behind the code) */
#define note_dev ((u32 *)VE_NOTES)
#define note_trk (note_dev + NOTES)
#define note_pic (note_dev + 2 * NOTES)
#define note_tit (note_dev + 3 * NOTES)
static u32 note_i;
static u32 art_ver, art_dev, art_trk, art_have, art_chk;
#define VE_ART 0x09BC2000u                  /* 0x1880 B, after VE_S6 */
#define art_px ((u16 *)UNCACHED(VE_ART))
#define art_big ((u16 *)UNCACHED(0x09BD2000u))   /* the deck's own 112 x 112 copy, for covers bigger than ART_N (0x6200 B) */
u32 ve_art_notes, ve_art_shown;

COLD static u32 title_hash(u32 t)                /* album / artist rows use the same id word: the */
{                                           /* name must match the loaded title as well */
    u32 h = 5381u;
    for (int i = 0; i < 24; i++) {
        u32 c = R16(t + 2 * i);
        if (!c) break;
        h = h * 33u + c;
    }
    return h;
}

void ve_artid_c(u32 row, u32 key)           /* after the stock call */
{
    if (!row || !key || (row & 3) || (key & 3)) return;
    u32 trk = R32(row), dev = R32(key), pic = R32(key + 4), h;
    if (!trk || (dev & 0xFF) != 1) return;
    dev >>= 8;
    h = title_hash(row + 0x14);
    for (u32 i = 0; i < NOTES; i++)
        if (note_trk[i] == trk && note_dev[i] == dev && note_tit[i] == h) { note_pic[i] = pic; return; }
    note_dev[note_i] = dev; note_tit[note_i] = h; note_pic[note_i] = pic; note_trk[note_i] = trk;
    note_i = (note_i + 1) % NOTES;
    ve_art_notes++;
}

COLD static void art_update(void)
{
    u32 dev = R32(UNCACHED(0x09D246CCu)) >> 8, trk = R32(UNCACHED(0x09D246D0u)), ms = R32(UNCACHED(SYSMS));
    if (R8(UNCACHED(0x0B6C4264u)) || R32(UNCACHED(LEN150))) no_ms = ms;
    no_trk = ms - no_ms > 500u;
    if (no_trk) trk = 0;
    if (trk != art_trk || dev != art_dev) {
        art_trk = trk; art_dev = dev;
        if (art_have) { art_have = 0; art_ver++; }
        art_chk = 0;
    }
    if (art_have || !trk || art_chk++ % 8u) return;      /* look every 8th frame until found */
    static u16 t[32];
    u32 a = tag_title(), pic = 0, h;
    t[0] = 0;
    if (a) tag_text(a, t, 32);
    h = title_hash((u32)t);
    u32 h2 = wt_trk == trk && wt[0] ? title_hash((u32)wt) : h;   /* the name in the library can differ from the file's */
    for (u32 i = 0; i < NOTES; i++)
        if (note_trk[i] == trk && note_dev[i] == dev && (note_tit[i] == h || note_tit[i] == h2)) pic = note_pic[i];
    if (!pic) return;
    for (u32 k = 0; k < 16; k++) {
        u32 e = ART_CACHE + k * ART_STEP;
        if (R32(e) != 1u || R32(e + 0x10) != (dev << 8 | 1u) || R32(e + 0x14) != pic) continue;
        const u16 *s = (const u16 *)UNCACHED((e + 0x11B7u) & ~15u);
        for (int y = 0; y < 112 * 112; y++) art_big[y] = s[y];
        for (int y = 0; y < ART_N; y++)                  /* 112 -> 56: average 2x2 */
            for (int x = 0; x < ART_N; x++) {
                const u16 *q = s + 224 * y + 2 * x;
                u32 a = q[0], b = q[1], c = q[112], d = q[113];
                u32 r = (a >> 11) + (b >> 11) + (c >> 11) + (d >> 11);
                u32 g = (a >> 5 & 63) + (b >> 5 & 63) + (c >> 5 & 63) + (d >> 5 & 63);
                u32 bl = (a & 31) + (b & 31) + (c & 31) + (d & 31);
                art_px[y * ART_N + x] = (u16)((r >> 2) << 11 | (g >> 2) << 5 | bl >> 2);
            }
        if (R32(e) != 1u || R32(e + 0x14) != pic) return;   /* replaced while we copied */
        art_have = 1; art_ver++; ve_art_shown++;
        return;
    }
}

COLD static void art_draw(int x0, int y0, int w, int h)
{
    if (!art_have || w < 1 || h < 1) return;             /* the plain tile stays */
    const u16 *src = w > 64 || h > 64 ? art_big : art_px;
    const u32 N = src == art_big ? 112u : ART_N;
    u32 sx = ((N - 1u) << 16) / (u32)(w > 1 ? w - 1 : 1);
    for (int y = 0; y < h; y++) {
        u32 f = (u32)y * (N - 1u) * 16u / (u32)(h > 1 ? h - 1 : 1), fy = f & 15, q = 0;
        const u16 *r0 = src + (f >> 4) * N, *r1 = (f >> 4) + 1 < N ? r0 + N : r0;
        u16 *o = L + (y0 + y) * S + x0;
        for (int x = 0; x < w; x++, q += sx) {
            u32 i = q >> 16, j = i + 1 < N ? i + 1 : i, fx = q >> 12 & 15;
            u32 p[4] = {r0[i], r0[j], r1[i], r1[j]}, W[4] = {(16 - fx) * (16 - fy), fx * (16 - fy), (16 - fx) * fy, fx * fy};
            u32 r = 0, g = 0, b = 0;
            for (int k = 0; k < 4; k++) { r += (p[k] >> 11) * W[k]; g += (p[k] >> 5 & 63) * W[k]; b += (p[k] & 31) * W[k]; }
            o[x] = (u16)((r >> 8) << 11 | (g >> 8) << 5 | b >> 8);
        }
    }
}

/* ------------------------------------------------------- one field -- */
#define NSLOT 2
static int lay_k;
static u32 lay_addr[NSLOT], lay_drawn[NSLOT];
#define lay_last ((u32 (*)[64])0x09A3C600u)        /* 2 x 64 words */

static int width(u32 a, const char *s, int maxw)
{
    int w = 0;
    for (int i = 0; s[i]; i++) w += gadv(a, (u8)s[i]);
    (void)maxw;
    return w;
}

static u16 segcol(const field_t *f, int i, const now_t *n)
{
    if (f->seg[i].src == 12)                    /* MT chip: lit when MASTER TEMPO is on */
        return R8(UNCACHED(MTW)) == 1 ? f->seg[i].col : f->seg[i].wcol;
    return n->warn && f->seg[i].wcol != 0xFFFF ? f->seg[i].wcol : f->seg[i].col;
}

static void draw_text(const field_t *f, const now_t *n)
{
    char *t[3] = {sbuf[0], sbuf[1], sbuf[2]};
    int ns = f->nseg > 3 ? 3 : f->nseg, ws[3], tot = 0;
    int maxw = f->bx1 - f->bx0;
    for (int i = 0; i < ns; i++) {
        text_of(f->seg[i].src, n, t[i]);
        u32 a = atlas(f->seg[i].atlas);
        if (f->seg[i].src <= 2) {               /* title / artist: cut with ... */
            int lim = f->bx1 - f->x;
            if (width(a, t[i], 0) > lim) {
                int e = gadv(a, 127), k = 0, w = 0;
                while (t[i][k] && w + gadv(a, (u8)t[i][k]) + e <= lim) w += gadv(a, (u8)t[i][k++]);
                t[i][k] = 127; t[i][k + 1] = 0;
            }
        }
        ws[i] = width(a, t[i], maxw);
        tot += ws[i];
    }
    int x = f->x, y = f->y, first = 0;
    if (f->ax == 'p') {                          /* first right of x, rest left from x+2 */
        u32 a = atlas(f->seg[0].atlas);
        int xx = x - ws[0];
        u16 col = segcol(f, 0, n);
        for (int k = 0; t[0][k]; k++) { gdraw(a, (u8)t[0][k], xx, y, col, f->bx0, f->bx1); xx += gadv(a, (u8)t[0][k]); }
        x += 2;
        first = 1;
    } else if (f->ax == 'r') x -= tot;
    else if (f->ax == 'm') x -= tot / 2;
    for (int i = first; i < ns; i++) {
        u32 a = atlas(f->seg[i].atlas);
        u16 col = segcol(f, i, n);
        for (int k = 0; t[i][k]; k++) { gdraw(a, (u8)t[i][k], x, y, col, f->bx0, f->bx1); x += gadv(a, (u8)t[i][k]); }
    }
}

/* the beat the position is in (index into the deck's beat grid) and how far
 * through it (0..255); -1 without a grid */
#define NOX 0x7000000
static int master_x(u32 sms, int step, int *bar0)     /* px from the playhead to the last beat */
{
    const mtap *m = &mt[m_sel];
    if (!m->p) return NOX;
    int now_ = (int)sms, lim = (int)(m->a + 2u * m->p);
    if (now_ - lim > 0) now_ = lim;             /* the other deck stopped: hold still */
    *bar0 = (int)(m->bar - 1);
    return -(((now_ - (int)m->a) * step + (int)(m->p / 2u)) / (int)m->p);          /* the nearest pixel */
}

/* The rulers are drawn to the scale of the big waveform, at every zoom: a tick stands
 * right over its beat line (deck video 2026-12-23: 28 px a beat over a waveform with 47
 * reads as "terribly out of sync"). beat_at: the beat at or before `ms` (0 before the
 * first), and bsp = the px (Q8) of a beat there. -1 = no beat grid. */
static u32 wv_ppx(void), wv_zoom;
static int bsp, bfr;                    /* bfr: how far into that beat, px Q8 (stock ruler) */
/* Look page "Phase meter like the original" (Reddit, 2026-12-25): 8 beats of fixed
 * width with the playhead in the middle, red bars across the line -- not the
 * waveform's scale. The design says so (compile.py stock_meter). */
#define STOCKM(f) ((f)->ax & 2u)
COLD static __attribute__((noinline)) int col_of(u32 ms) { return (int)((ms * 3u / 20u << 8) / wv_ppx()); }     /* waveform column of a time */
/* nothing loaded: the table still holds the last track's beats (2026-12-29) */
static __attribute__((noinline)) u32 beats(void) { return no_trk ? 0 : R32(UNCACHED(BEATCNT)); }
COLD static int beat_at(u32 ms, const field_t *f)
{
    u32 cnt = beats(), lo = 0, hi = cnt;
    bsp = f->seg[1].wcol << 8;
    if (cnt < 2 || cnt > 20000u || !HDR(H_WAVE)) return -1;
    ms = (int)ms > GOFF ? ms - (u32)GOFF : 0;
    while (lo + 1 < hi) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= ms) lo = m; else hi = m; }
    u32 b = BEATTAB + 8u * (lo + 1 < cnt ? lo : lo - 1), d = R32(UNCACHED(b + 8u)) - R32(UNCACHED(b));
    if (STOCKM(f)) {
        if (d - 100u < 3000u) bfr = (int)(ms - R32(UNCACHED(BEATTAB + 8u * lo))) * (bsp >> 4) / (int)d * 16;
        return (int)lo;
    }
    b = d * 9830u / wv_ppx();                   /* 150 entries a second */
    if (b - 1024u < 0x20000u) bsp = (int)b;
    return (int)lo;
}

static int boxes(void) { return R32(PM_PREV) && R32(PM_MODE) == 0; }        /* UTILITY > PHASE METER: TYPE 2 */
static int box_beat(const field_t *f, const now_t *n)  /* 1..4, 0 = none: which box is lit */
{
    if (!f->nseg) { u32 b = R8(UNCACHED(BEATB)); return n->len_ms && b <= 4u ? (int)b : 0; }
    int b0 = 0, x = master_x(n->sys, 256, &b0);
    if (x == NOX) return 0;
    while (x > 0) { x -= 256; b0--; }
    while (x <= -256) { x += 256; b0++; }
    return (b0 & 3) + 1;
}
COLD static u32 field_key(const field_t *f, const now_t *n)
{
    u32 h = 5381u;
    if (f->kind == 1) {
        for (int i = 0; i < f->nseg && i < 3; i++) {
            text_of(f->seg[i].src, n, sbuf[0]);
            h = hash(sbuf[0], h * 7u + f->seg[i].src);
        }
        return h ^ (u32)n->warn ^ (R8(UNCACHED(MTW)) == 1 ? 0x80000000u : 0);
    }
    if (f->kind == 2) {
        int w = f->bx1 - f->bx0;
        u32 fill = n->len_ms ? (u32)w * (n->pos_ms / 64u) / (n->len_ms / 64u + 1u) : 0;
        return fill * 2u + (u32)n->warn;
    }
    if (f->kind == 3) return R8(UNCACHED(BEATB));
    if (f->kind == 5) return art_ver * 2u + 1u;
    if (f->kind == 4 && boxes()) return 0xF0000000u + (u32)box_beat(f, n);
    if (f->kind == 4 && f->nseg) {
        beat_at(n->wpos_ms, f);
        int b0 = 0, x = master_x(n->sys, bsp, &b0);
        return ((u32)(x >> 8) * 8u + (u32)b0) ^ (u32)bsp << 16;
    }
    if (f->kind == 4) {
        if (STOCKM(f)) return (u32)beat_at(n->wpos_ms, f) << 12 ^ (u32)(bfr >> 8);
        return (u32)col_of(n->wpos_ms) ^ (u32)GOFF << 12 ^ wv_zoom << 28 ^ beats() << 20;
    }
    return 0;
}

static void fill_rect(int x0, int y0, int x1, int y1, u16 c)
{
    for (int y = y0; y < y1; y++) {
        if (y < 0 || y >= 480) continue;
        u16 *r = L + y * S;
        for (int x = x0; x < x1; x++) if (x >= 0 && x < 800) r[x] = c;
    }
}

COLD static void disc(int cx, int cy, int r, u16 c, int ring, u16 rc)
{
    for (int dy = -r; dy <= r; dy++)
        for (int dx = -r; dx <= r; dx++) {
            int d = dx * dx + dy * dy;
            if (d > r * r + r) continue;
            int yy = cy + dy, xx = cx + dx;
            if (yy < 0 || yy >= 480 || xx < 0 || xx >= 800) continue;
            L[yy * S + xx] = ring && d > (r - 1) * (r - 1) ? rc : c;
        }
}

COLD static void draw_field(const field_t *f, const now_t *n)   /* (the pixels: draw_text, fill_rect, bg_rect) */
{
    if (f->kind == 1) {
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        draw_text(f, n);
    } else if (f->kind == 2) {                  /* progress bar */
        int w = f->bx1 - f->bx0;
        u32 fill = n->len_ms ? (u32)w * (n->pos_ms / 64u) / (n->len_ms / 64u + 1u) : 0;
        if (fill > (u32)w) fill = (u32)w;
        fill_rect(f->bx0, f->by0, f->bx1, f->by1, f->seg[0].col);
        fill_rect(f->bx0, f->by0, f->bx0 + (int)fill, f->by1, n->warn ? f->seg[1].col : f->seg[0].wcol);
    } else if (f->kind == 5) {                  /* the loaded track's cover */
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        art_draw(f->bx0, f->by0, f->bx1 - f->bx0, f->by1 - f->by0);
    } else if (f->kind == 4 && boxes()) {       /* TYPE 2: four boxes, like the deck's own meter */
        int b = box_beat(f, n), w = (f->bx1 - f->bx0 - 18) / 4;
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        if (f->nseg && !b) return;              /* nobody to show */
        for (int i = 0; i < 4; i++) {
            int x = f->bx0 + i * (w + 6);
            u16 c = f->seg[0].col;
            fill_rect(x, f->by0, x + w, f->by1 - 1, c);
            if (i != b - 1) fill_rect(x + 1, f->by0 + 1, x + w - 1, f->by1 - 2, (u16)(c >> 2 & 0x39E7u));
        }
    } else if (f->kind == 4) {                  /* live beat ruler (nseg: the linked deck's): ticks scroll past the playhead */
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        if (f->nseg && !mt[m_sel].p) return;    /* nobody to show */
        fill_rect(f->bx0, f->y, f->bx1, f->y + 2, f->seg[0].col);
        int i = beat_at(n->wpos_ms, f), x0 = 0, own = !f->nseg;
        if (own && i < 0) return;
        if (!own) x0 = master_x(n->sys, bsp, &i);
        else x0 = -bfr;
        for (int k = -60; k <= 60; k++) {
            int x, j = i + k, bar = (j & 3) == 0;
            if (own) {                          /* the waveform's own columns (ring_update, beat_in) */
                if (j < 0 || (u32)j >= beats()) continue;
                u32 q = BEATTAB + 8u * (u32)j;
                int bm = (int)R32(UNCACHED(q)) + 6 + GOFF;
                if (bm < 0) continue;
                x = f->x + col_of((u32)bm) - col_of(n->wpos_ms);
                bar = R32(UNCACHED(q + 4u)) == 1;
            }
            if (!own || STOCKM(f)) x = f->x + ((x0 + k * bsp + 128) >> 8);
            if (x < f->bx0 || x >= f->bx1) continue;
            int y0 = f->ax & 1u ? f->y : f->y - 6, y1 = f->ax & 1u || (bar && STOCKM(f)) ? f->y + 7 : f->y + 1;
            fill_rect(x, y0, x + (bar ? 2 : 1), y1, bar ? f->seg[1].col : f->seg[0].wcol);
        }
    } else if (f->kind == 3) {                  /* beat dots */
        int b = R8(UNCACHED(BEATB));
        int r = f->bx0, step = f->bx1, cnt = f->by0;
        for (int i = 0; i < cnt && i < 4; i++) {
            int cx = f->x + i * step;
            if (f->by1) {                       /* beat blocks: this beat lit, the 1 in its own colour */
                fill_rect(cx - r, f->y - f->by1, cx + r, f->y + f->by1,
                          i != b - 1 ? f->seg[0].wcol : i ? f->seg[0].col : f->seg[1].col);
                continue;
            }
            bg_rect(cx - r - 1, f->y - r - 1, cx + r + 2, f->y + r + 2);
            if (i < b) disc(cx, f->y, r, f->seg[0].col, 0, 0);
            else disc(cx, f->y, r, f->seg[0].wcol, 1, f->seg[1].col);
        }
    }
}


/* ============================================================ track data --
 * On a new track (the overview input 0x0BA3BCCC changes) we check that the
 * ANLZ cache really holds THIS track (its PWAV agrees with the input on
 * >= 360 of 400 columns -- the 1.1 same-track rule) and copy PWV7 (centre,
 * 150/s, 3 bands) and PWV6 (overview, 3 bands) out of it. LINK tracks and
 * tracks without that data keep the deck's own waveform layer. */
u32 ve_trk_hash, ve_trk_ver, ve_ok7, ve_ok6, ve_same_fail;
u32 ve_src7, ve_src6;                  /* 7 / 5 (centre), 6 / 4 (overview), 0 = none */
static u32 k7[3], nt6, s7_sh;
static const u32 g7[3] = {256, 184, 67};          /* band gains 1.0 0.72 0.26 */
static const u16 x15[3][128] = {   /* 1500X curve: gain * x^p (Q8), x = 0..1.2 (low mid high) */
    {0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 7, 7, 7, 8, 8, 9, 9, 10, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 16, 17, 18, 18, 19, 19, 20, 20, 21, 22, 22, 23, 23, 24, 25, 25, 26, 26, 27, 28, 28, 29, 30, 30, 31, 32, 32, 33, 34, 35, 35, 36, 37, 37, 38, 39, 40, 40, 41, 42, 43, 43, 44, 45, 46, 47, 47, 48, 49, 50, 51, 51, 52, 53, 54, 55, 56, 56, 57, 58, 59, 60, 61, 62, 63, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 74, 75},
    {0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 7, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 14, 14, 15, 15, 16, 17, 17, 18, 19, 19, 20, 21, 21, 22, 23, 24, 24, 25, 26, 27, 27, 28, 29, 30, 31, 31, 32, 33, 34, 35, 36, 37, 38, 39, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 54, 55, 56, 57, 58, 59, 60, 61, 62, 64, 65, 66, 67, 68, 69, 71, 72, 73, 74, 76, 77, 78, 79, 81, 82, 83, 85, 86, 87, 89, 90, 91, 93, 94, 95, 97, 98, 100},
    {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6, 7, 7, 8, 9, 10, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 31, 32, 34, 35, 37, 39, 40, 42, 44, 45, 47, 49, 51, 53, 55, 57, 59, 61, 63, 66, 68, 70, 73, 75, 77, 80, 82, 85, 87, 90, 93, 95, 98, 101, 104, 107, 110, 112, 115, 119, 122, 125, 128, 131, 134, 138, 141, 144, 148, 151, 155, 159, 162, 166, 169, 173, 177, 181, 185, 189, 193, 197, 201, 205, 209, 213, 217, 222, 226, 230, 235, 239, 244, 249, 253, 258, 262, 267, 272, 277, 282, 287}
};
          /* band gains (Q16), overview sum norm */

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static int ok_ptr(u32 a, u32 len)
{
    return !(a & 3) && a >= 0x08000000u && a < 0x10000000u && len <= 0x10000000u - a;
}

COLD static u32 find_sec(u32 ctx, u32 tag)
{
    if (!ok_ptr(ctx, IDX_OFF + 4 + 16 * 32)) return 0;
    u32 idx = ctx + IDX_OFF, n = R32(idx);
    if (n > 32) return 0;
    for (u32 i = 0; i < n; i++) {
        u32 e = idx + 4 + 16 * i;
        if (R32(e + 4) != tag) continue;
        u32 sec = R32(e + 12);
        if (!ok_ptr(sec, 24) || R32(sec) != tag) return 0;
        return sec;
    }
    return 0;
}

/* copy a section; returns the entry count or 0. Longer than `max`: entries
 * are joined two by two (four by four ...) until it fits, *sh = how often */
COLD static u32 copy_sec(u32 sec, u32 dst, u32 max, u32 esz, u32 *sh)
{
    *sh = 0;
    if (!sec) return 0;
    u32 hl = be32((const u8 *)sec + 4), len = be32((const u8 *)sec + 8);
    if (len > 0x800000u || len < 24 || hl < 12 || hl > 64 || hl >= len || !ok_ptr(sec, len)) return 0;
    u32 n = (len - hl) / esz, k = 0;
    if (esz > 3 && len > max) return 0;
    while ((n >> k) * esz + hl > max && k < 6) k++;
    if ((n >> k) * esz + hl > max) return 0;
    if (!k) {
        const u32 *s = (const u32 *)sec;
        u32 *d = (u32 *)UNCACHED(dst);
        for (u32 w = 0; w < (len + 3) / 4; w++) d[w] = s[w];
        return n;
    }
    const u8 *p = (const u8 *)sec;
    u8 *d = (u8 *)UNCACHED(dst);
    for (u32 i = 0; i < hl; i++) d[i] = p[i];
    p += hl; d += hl;
    n >>= k; *sh = k;
    for (u32 j = 0; j < n; j++, d += esz) {
        u8 m[3] = {0, 0, 0};
        for (u32 q = 0; q < (1u << k); q++, p += esz) {
            if (esz == 2) { if ((p[1] & 0x7C) >= (m[1] & 0x7C)) { m[0] = p[0]; m[1] = p[1]; } }   /* tallest */
            else for (int b = 0; b < 3; b++) if (p[b] > m[b]) m[b] = p[b];
        }
        for (u32 b = 0; b < esz; b++) d[b] = m[b];
    }
    return n;
}

/* gain so the per-track `pct` level of each band fills `full` (Q16) */
COLD static void band_gain(u32 data, u32 n, u32 pct_permille, const u32 *gq8, u32 *k)
{
    u16 *hist = (u16 *)0x09A3D100u;          /* scratch, cleared first (no room behind the code) */
    for (int b = 0; b < 3; b++) {
        for (int i = 0; i < 256; i++) hist[i] = 0;
        const u8 *p = (const u8 *)UNCACHED(data);
        static const int col[3] = {2, 0, 1};          /* low mid high in (mid, high, low) */
        for (u32 j = 0; j < n; j++) if (hist[p[3 * j + col[b]]] < 0xFFFF) hist[p[3 * j + col[b]]]++;
        u32 want = n - n * pct_permille / 1000u, acc = 0;
        int v = 255;
        for (; v > 1; v--) { acc += hist[v]; if (acc >= want) break; }
        if (v < 8) v = 8;                            /* a silent band stays flat */
        k[b] = (gq8[b] << 8) / (u32)v;               /* 0..256 of full = val * k >> 8 */
    }
}

COLD static u32 src_sec(u32 ctx, u32 tag);
COLD static void load4(u32 ctx)
{
    u32 z;
    u32 n4 = copy_sec(src_sec(ctx, TAG_PWV4), VE_S6, VE_S6_MAX, 6, &z);
    if (n4 >= 100) {
        u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
        const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
        u16 *hs = (u16 *)0x09A3D300u;        /* scratch */
        for (int i = 0; i < 256; i++) hs[i] = 0;
        for (u32 j = 0; j < n4; j++) {
            const u8 *e = p + 6 * j;
            u32 m = e[3] + (e[4] * OVWM() >> 8) + (e[5] * OVWH() >> 8);
            if (m > 255) m = 255;
            hs[m]++;
        }
        u32 want = n4 - n4 * 98u / 100u, acc = 0;
        int v = 255;
        for (; v > 1; v--) { acc += hs[v]; if (acc >= want) break; }
        nt6 = v > 8 ? (u32)v : 8;
        ve_ok6 = n4; ve_src6 = 4;
    }
}

/* the cache's PWAV agrees with the loaded track's overview */
COLD static int same_track(u32 ctx)
{
    if (!ok_ptr(ctx, PWAV_OFF + 420) || R32(ctx + PWAV_OFF) != TAG_PWAV) return 0;
    const u8 *c = (const u8 *)(ctx + PWAV_OFF + 20);
    const u8 *pv = (const u8 *)UNCACHED(PREVIEW);
    u32 agree = 0, any = 0;
    for (u32 i = 0; i < 400; i++) {
        int ch = c[i] & 31, cw = c[i] >> 5, dh = pv[2 * i] - ch;
        if (pv[2 * i + 1] == cw && dh >= -1 && dh <= 30) agree++;
        any |= pv[2 * i];                       /* quiet tracks are drawn scaled up */
    }
    return any && agree >= 380;                 /* nothing loaded = all zero on both sides */
}

/* a detail section (150 entries a second) of the loaded track: as many entries
 * as the player's own length word says, +-1 s */
COLD static int fits(u32 a, u32 esz)
{
    const u8 *p = (const u8 *)a;
    int d = (int)((be32(p + 8) - be32(p + 4)) / esz) - (int)R32(UNCACHED(LEN150));
    return d > -150 && d < 150;
}
/* a track from the other deck: the LINK colour mod (tools/linkrgb.py) fetches
 * its PWV4 / PWV5 into the snapshot slots; ours only if the length fits */
COLD static int link_there(void)
{
    if (R32(UNCACHED(RGB_SLOT5)) != TAG_PWV5 || R32(UNCACHED(RGB_SLOT4)) != TAG_PWV4) return 0;
    const u8 *p = (const u8 *)UNCACHED(RGB_SLOT5);
    u32 hl = be32(p + 4), len = be32(p + 8);
    return hl >= 12 && hl < len && len <= 0x40000u && fits((u32)p, 2);
}
/* UTILITY > WAVEFORM COLOR in a look: 3-BAND = the look's own colours; RGB and
 * BLUE come from the track's private copy (tools/rgb_detail.py COPY5, also
 * filled over LINK), which stays right while another track is browsed. */
static u32 wm;                                   /* 0 3-band, 1 RGB, 2 blue */
static u32 src_kind;                             /* 1 = this deck's stick, 2 = LINK colours */
COLD static u32 src_sec(u32 ctx, u32 tag)
{
    u32 a = 0;
    if (src_kind == 1) a = find_sec(ctx, tag);
    else if (src_kind == 2) {                    /* LINK: what tools/linkrgb.py fetched */
        a = tag == TAG_PWV5 ? RGB_SLOT5 : tag == TAG_PWV4 ? RGB_SLOT4 :
            tag == TAG_PWV6 ? RGB_SLOT6 : RGB_SLOT7;
        /* the plain address: copy_sec's ok_ptr refuses P2 (0xA...) ones, so
         * until 2026-12-16 the looks never used a LINK fetch at all */
        if (R32(a) != tag) a = 0;
    }
    /* the deck reads a track's .DAT (overview, what same_track looks at) and
     * its .EXT (these) one after the other: for a moment the big waveform's
     * data can still be the track before */
    if (a && ((tag == TAG_PWV7 && !fits(a, 3)) || (tag == TAG_PWV5 && !fits(a, 2)))) a = 0;
    return a;
}
/* a section as one number, from its length and 64 words all over it: the same
 * data at another address stays the same */
COLD static u32 sec_sum(u32 h, u32 a)
{
    h *= 33u;
    if (!a) return h;
    u32 n = be32((const u8 *)a + 8), st = (n >> 8) << 2;
    if (!ok_ptr(a & 0x1FFFFFFFu, n)) return h;
    for (u32 i = 0; i < 64; i++, a += st) h = h * 33u + R32(a);
    return h + n;
}

static u32 trk_ms, old_copy;                     /* old_copy: the private copy is the track before's */
COLD static void track_update(void)
{
    static const u32 T[4] = {TAG_PWV7, TAG_PWV5, TAG_PWV6, TAG_PWV4};
    static u32 again, sig, own_h, own_sum;
    u32 h = R32(UNCACHED(LEN150)), z, q, i, ctx = R32(CTX_TAB), old = src_kind;
    for (i = 0; i < 200; i++) h = h * 33u + R32(UNCACHED(PREVIEW + 4 * i));
    /* the overview is filled in BEFORE the deck has read the track's colour
     * sections: one early "no" used to leave the stock blue waveform up for the
     * whole track (2026-12-13), and one early "yes" the track before's (2.1.1)
     * -> look again every few screens, also after both waveforms are there */
    int retry = h == ve_trk_hash, have = retry && ve_ok7 && ve_ok6;
    if (retry && (++again & (have ? 31u : 3u))) return;
    src_kind = same_track(ctx) ? 1 : link_there() ? 2 : 0;
    /* the copy we made of OUR last track is no LINK colour data: a linked track as
     * long as that one (+-1 s) got its waveform (2026-12-29) */
    old_copy = src_kind != 1 && h != own_h && own_sum && sec_sum(0, RGB_SLOT5) == own_sum;
    if (old_copy) src_kind = 0;
    if (have && src_kind != 1 && src_kind != old) { src_kind = old; return; }    /* browsing: the cache is another track's now */
    for (q = src_kind, i = 0; i < 4; i++) q = sec_sum(q, src_sec(ctx, T[i]));
    if (!(src_sec(ctx, TAG_PWV7) || src_sec(ctx, TAG_PWV5)) ||
        !(src_sec(ctx, TAG_PWV6) || src_sec(ctx, TAG_PWV4))) src_kind = 0;       /* not (all) there yet */
    i = !retry || (src_kind && q != sig);        /* 0 = nothing new; only the private copy may be missing */
    if (i) sig = q;
    /* RGB / BLUE draw from the private copy, which the stock overview fills
     * only when it repaints: right after a load it is often still empty, so
     * the look showed 3-BAND until MENU (GitHub #20, 2026-12-16), or still the
     * last track's (2.1.1), or emptied while another track is browsed. Fill it
     * from this deck's own stick. */
    if (src_kind == 1 && (i || !link_there()) && (q = src_sec(ctx, TAG_PWV5)) && be32((const u8 *)q + 8) <= 0x40000u) {
        copy_sec(q, RGB_SLOT5, 0x40000u, 2, &z);
        R32(UNCACHED(RGB_SLOT4)) = 0;            /* never this track's big waveform over the last one's overview */
        copy_sec(src_sec(ctx, TAG_PWV4), RGB_SLOT4, 0x2000u, 6, &z);
        own_h = h; own_sum = sec_sum(0, RGB_SLOT5);
    }
    if (!i) { if (have) src_kind = old; return; }
    ve_ok7 = ve_ok6 = ve_src7 = ve_src6 = 0;
    if (src_kind) {
        u32 n7 = copy_sec(src_sec(ctx, TAG_PWV7), VE_S7, VE_S7_MAX, 3, &s7_sh);
        if (n7 > 150) {
            u32 hl = be32((const u8 *)UNCACHED(VE_S7) + 4);
            band_gain(VE_S7 + hl, n7, 990, g7, k7);
            ve_ok7 = n7; ve_src7 = 7;
        } else {                                     /* rekordbox colour detail (always exported) */
            u32 n5 = copy_sec(src_sec(ctx, TAG_PWV5), VE_S7, VE_S7_MAX, 2, &s7_sh);
            if (n5 > 150) { ve_ok7 = n5; ve_src7 = 5; }
        }
        u32 n6 = copy_sec(src_sec(ctx, TAG_PWV6), VE_S6, VE_S6_MAX, 3, &z);
        if (n6 >= 100 && !z) {
            u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
            const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
            u16 *hs = (u16 *)0x09A3D500u;    /* scratch */
            for (int i = 0; i < 512; i++) hs[i] = 0;
            for (u32 j = 0; j < n6; j++) {
                u32 v = p[3 * j + 2] + (p[3 * j] * OVWM() >> 8) + (p[3 * j + 1] * OVWH() >> 8);
                if (v > 511) v = 511;
                hs[v]++;
            }
            u32 want = n6 - n6 * 98u / 100u, acc = 0;
            int v = 511;
            for (; v > 1; v--) { acc += hs[v]; if (acc >= want) break; }
            nt6 = v > 8 ? (u32)v : 8;
            ve_ok6 = n6; ve_src6 = 6;
        } else load4(ctx);
        /* one look for both waveforms: a track with 3-band data for only one
         * of them shows RGB on both (deck 2026-12-08: centre RGB + bottom 3-band) */
        if (ve_src7 == 7 && ve_src6 == 4) {
            u32 n5 = copy_sec(src_sec(ctx, TAG_PWV5), VE_S7, VE_S7_MAX, 2, &s7_sh);
            ve_ok7 = ve_src7 = 0;
            if (n5 > 150) { ve_ok7 = n5; ve_src7 = 5; }
        } else if (ve_src7 == 5 && ve_src6 == 6) {
            ve_ok6 = ve_src6 = 0;
            load4(ctx);
        }
        /* the list cursor re-uses the cache: still the same track after copying? */
        if (src_kind == 1 ? !same_track(ctx) : !link_there()) { ve_ok7 = ve_ok6 = ve_src7 = ve_src6 = 0; sig = 0; }
    } else ve_same_fail++;                           /* LINK / foreign cache: stock layers */
    if (!retry) trk_ms = R32(UNCACHED(SYSMS));
    ve_trk_hash = h;
    ve_trk_ver++;
}

/* ===================================================== centre waveform -- *
 * Drawn into our own ring buffer (2 x width, every column written twice)
 * and shown by pointing the stock centre-waveform present at it: each
 * frame only the columns that scrolled in, the ones the playhead passed
 * and the playhead are drawn. */
/* cue colours A-H, the same as the hot cue mod (tools/hotcue8/hc.c) */
static const u16 MK_COL[8] = { 0x07E0, 0xF8C3, 0x4C9F, 0xFC60,
                               0x07FF, 0xF8B6, 0xFFE0, 0xA41F };
u32 ve_cols, ve_ringfull;
static int rg_valid; static u32 rg_ver;
static int rg_a0, rg_play;

#define WB(o) (cb + HDR(H_WAVE) + (o))
static int wv_w(void) { return (s16)R16(WB(4)) - (s16)R16(WB(0)); }
/* the 2D engine takes a picture's address in 16-byte steps and its pitch in
 * 8-pixel steps (the low bits are dropped): a scroll position went up to 7 px
 * wrong and left flashing pixels at the edge (deck, 2026-12-13). Rows are
 * padded to 8 px and the rest goes into the quad's source x. */
static int wv_st(void) { return (2 * wv_w() + 7) & ~7; }
static int wv_full(void) { return (s16)R16(WB(6)) - (s16)R16(WB(2)); }
/* a box too tall for the ring's memory is drawn at half (quarter) height
 * and the 2D engine stretches it back when it is shown */
static int wv_sh(void)
{
    u32 b = 2u * (u32)wv_st() * (u32)wv_full();
    int k = 0;
    while (k < 3 && (b >> k) > VE_RING_MAX) k++;
    return k;
}
static int wv_h(void) { return wv_full() >> wv_sh(); }
/* While the track changes (1.5 s) ours stays up, empty: the deck's own picture
 * under it is an old one (another track, other colours) and showed for a moment
 * at every load (deck, 2026-12-27). A track without colour data gets it after. */
static u32 trk_ms;                               /* when the loaded track last changed */
/* A track without colour data (not analysed by rekordbox, or over LINK): the
 * player's own plain waveform, {height 0..55, brightness 0..7} 150 a second, the
 * one its painter reads. Until 2026-12-29 the deck's own blue-on-black picture
 * was shown for these: a black box in the day looks. */
#define PLAINP 0x0BA6AE68u
static u32 plain_wave(void)                      /* its address, 0 = none */
{
    u32 p = R32(UNCACHED(PLAINP)), n = R32(UNCACHED(LEN150));
    return !ve_ok7 && n > 150u && n < 1080000u && ok_ptr(p, 2 * n) && R32(UNCACHED(SYSMS)) - trk_ms >= 1500u ? UNCACHED(p) : 0;
}
static int wave_ok(void)
{
    int w = wv_w(), h = wv_h();
    return (ve_ok7 || wm || plain_wave() || R32(UNCACHED(SYSMS)) - trk_ms < 1500u) && w > 16 && h > 16 && (u32)(wv_st() * h * 2) <= VE_RING_MAX;
}

COLD static int beat_in(u32 i0, u32 i1)          /* 0 none, 1 beat, 2 bar */
{
    u32 n = R32(UNCACHED(BEATCNT));
    if (!n || n > 20000u) return 0;
    u32 lo = 0, hi = n;
    int g = GOFF, m1 = (int)(i1 * 20u / 3u) - g, m0 = (int)(i0 * 20u / 3u) - g;
    if (m1 <= 0) return 0;
    u32 ms0 = m0 > 0 ? (u32)m0 : 0, ms1 = (u32)m1;
    while (lo < hi) {                           /* first beat >= ms0 */
        u32 m = (lo + hi) >> 1;
        if (R32(UNCACHED(BEATTAB + 8 * m)) < ms0) lo = m + 1; else hi = m;
    }
    if (lo >= n) return 0;
    u32 ms = R32(UNCACHED(BEATTAB + 8 * lo));
    if (ms >= ms1) return 0;
    return R32(UNCACHED(BEATTAB + 8 * lo + 4)) == 1 ? 2 : 1;
}

/* the loop on the big waveform (orange, as on the deck's own screen): the
 * display's loop record {flags: 8 = a loop is playing, in, out}, 1/150 s;
 * it follows beat loops, 1/2X, 2X, LOOP IN / OUT and RELOOP/EXIT */
#define LOOPREC 0x0BA6D0E4u
static int lp_a, lp_b;                       /* ring columns [a, b), a == b: none */

#define ZOOMW 0x0C0E6BCCu                    /* 0..4, the knob on the player screen; 2 at power-on */
static u32 wv_zoom = 2, qc_n, qc_sig;
static int qc[8];                           /* cue columns on the big waveform */
static u8 qc_l[8];
static u32 wv_ppx(void)
{
    u32 p = R16(WB(10));
    return wv_zoom > 2u ? p >> (wv_zoom - 2u) : p << (2u - wv_zoom);
}
static u16 blue(int i) { return R16(0x0E736150u + 2u * (u32)i); }      /* the deck's palette, themed */
/* BLUE/THEME colour: the look's own accent; the CDJ looks (accent left at the
 * default orange) keep the deck's blue like the real players (2026-12-15) */
static u16 wvcol(int lite)
{
    const u16 *pal = (const u16 *)WB(16);
    int d = (int)(ACC >> 5 & 63) - (int)(pal[0] >> 5 & 63);
    if (ACC != 0xF3C3u && d < 12 && d > -12 && (pal[0] >> 5 & 63) > 40) return pal[lite ? 3 : 2];   /* white accent on a day look: its own waveform colours */
    return ACC == 0xF3C3u ? blue(lite ? 6 : 3) : lite ? blend(ACC, 0xFFFFu, 2) : ACC;
}
/* the waveform setting says RGB / BLUE: tallest entry of the column */
static int col_rgb(u32 i0, u32 i1, int half, int *dh, u16 *c)
{
    const u8 *d = (const u8 *)UNCACHED(RGB_SLOT5);
    u32 hl = be32(d + 4), n = (be32(d + 8) - hl) / 2u, best = 0, bw = 0;
    d += hl;
    for (u32 i = i0; i < i1 && i < n; i++) {
        u32 w = (u32)d[2 * i] << 8 | d[2 * i + 1], hh = (w >> 2) & 31;
        if (hh >= best) { best = hh; bw = w; }
    }
    dh[0] = (int)(best * (u32)half / 31u);
    dh[1] = dh[2] = 0;
    if (wm == 1u) c[0] = (u16)((bw >> 13 & 7u) << 13 | (bw >> 10 & 7u) << 8 | (bw >> 7 & 7u) << 2);
    else { c[0] = wvcol(0); c[1] = wvcol(1); dh[1] = dh[0] / 3; }   /* BLUE/THEME */
    return 1;
}
static void lift(int *h, int full, int stacked);
static int col_plain(u32 d, u32 i0, u32 i1, int half, int mono, int *dh, u16 *c)
{
    u32 n = R32(UNCACHED(LEN150)), h = 0, w = 0;
    for (u32 i = i0; i < i1 && i < n; i++) if (R8(d + 2 * i) >= h) { h = R8(d + 2 * i); w = R8(d + 2 * i + 1); }
    if (h > 55) h = 55;
    dh[0] = (int)(h * (u32)half / 55u);
    dh[1] = dh[2] = 0;
    lift(dh, half, 0);
    if (mono == 1) { dh[1] = dh[0]; dh[0] = dh[2] = -1; return 0; }    /* a look with one waveform colour */
    dh[1] = dh[0] * (int)(w & 7u) / 14;
    c[0] = wvcol(0); c[1] = wvcol(1);
    return 1;
}
/* hot cues on the big waveform: their columns (1/150 s -> column) */
COLD static void cues_find(u32 ppx)
{
    int hc = R32(HC_HEAD) != 0;
    qc_n = 0;
    u32 sig = ppx;
    for (u32 n = 1; n <= 8; n++) {
        u32 t = hc ? ((u32 (*)(u32))HC_MKT)(n) : n <= 3 && set_cue(n - 1) ? R32(CUESLOT + (n - 1) * 0x40u + 0x14u) : ~0u;
        if (t >= 0x400000u) continue;
        sig = sig * 33u ^ (t << 3 | n);
        qc[qc_n] = (int)((t << 8) / ppx); qc_l[qc_n++] = (u8)(n - 1);
    }
    if (sig != qc_sig) { qc_sig = sig; rg_valid = 0; }
}

/* Quiet parts stay visible (an arp or pad alone was next to nothing on the
 * screen: deck, 2026-12-14; issue 20): the whole column grows, most when it is
 * small, not at all when full. h[] = band heights out of `full`, same shape. */
static void lift(int *h, int full, int stacked)
{
    int t = stacked ? h[0] + h[1] + h[2] : h[0];
    if (!stacked) for (int b = 1; b < 3; b++) if (h[b] > t) t = h[b];
    if (t <= 0 || t >= full) return;
    int u = (full - t) * 256 / full;                     /* squared: beats keep their punch */
    int f = 256 + u * u / 256 * full / (3 * (t + full * 3 / 32 + 1));
    for (int b = 0; b < 3; b++) h[b] = h[b] * f >> 8;
}

static void col_draw(int a, int play)
{
    int vw = wv_w(), vh = wv_h();
    u16 *ring = (u16 *)UNCACHED(VE_RING);
    int rx = a % vw;
    if (rx < 0) rx += vw;
    u16 *c0 = ring + rx, *c1 = ring + rx + vw;
    int st = wv_st();
    const u16 *pal = (const u16 *)WB(16);      /* bg low mid high plow pmid phigh beat bar head g1 g2 */
    int half = vh / 2 - 4, cy = vh / 2;
    u32 ppx = wv_ppx();
    u16 sc[2] = {0, 0}; int own = 0;
    int mono = R8(WB(12));
    u32 opt = R16(WB(14));                     /* bit 15: one entry per column; low 10: size Q8 */
    u32 scale = opt & 0x3FF;
    if (!scale) scale = mono == 2 ? 256u : 210u;
    u32 hl = be32((const u8 *)UNCACHED(VE_S7) + 4);
    const u8 *d = (const u8 *)UNCACHED(VE_S7 + hl);
    int dh[3] = {0, 0, 0};
    u32 i0 = 0, i1 = 0;
    int bt = 0;                                /* beat line in this column: 1 beat, 2 bar */
    if (a >= 0) {
        /* everything the column covers, not just the entry it draws (one per
         * column in the CDJ looks: every third beat had no line, 2026-12-23);
         * a bar is two columns wide */
        u32 b0 = (u32)a * ppx >> 8;
        bt = beat_in(b0, ((u32)a + 1u) * ppx >> 8);
        if (!bt && a && beat_in(((u32)a - 1u) * ppx >> 8, b0) == 2) bt = 2;
        i0 = (u32)a * ppx >> 8; i1 = ((u32)a + 1u) * ppx >> 8;
        if (i1 <= i0 || ((opt & 0x8000u) && wv_zoom >= 2u)) i1 = i0 + 1;
        u32 pw = wm ? 0 : plain_wave();
        if (wm) own = col_rgb(i0, i1, half, dh, sc);
        else if (pw) own = col_plain(pw, i0, i1, half, mono, dh, sc);
        else {
        if (s7_sh) { i1 = ((i1 - 1) >> s7_sh) + 1; i0 >>= s7_sh; }
        if (ve_src7 == 7) {
            u32 m[3] = {0, 0, 0};
            for (u32 i = i0; i < i1 && i < ve_ok7; i++) {
                const u8 *e = d + 3 * i;
                if (e[2] > m[0]) m[0] = e[2];          /* low */
                if (e[0] > m[1]) m[1] = e[0];          /* mid */
                if (e[1] > m[2]) m[2] = e[1];          /* high */
            }
            u32 v[3];
            for (int b = 0; b < 3; b++) {
                v[b] = m[b] * k7[b] >> 8;               /* 0..256 = full half */
                if (v[b] > 256) v[b] = 256;
                dh[b] = (int)(v[b] * (u32)half * scale >> 16);
            }
            if (mono == 2) {                            /* 1500X stack: highs core */
                u32 q[3], xs[3], top = 0;
                for (int b = 0; b < 3; b++) {           /* x = band / its 99th percentile, 0..1.2 */
                    u32 x = m[b] * k7[b] >> 8;
                    x = x * 256u / g7[b];
                    if (x > 307) x = 307;
                    q[b] = x15[b][x * 127u / 307u];
                    xs[b] = x;
                    if (v[b] > top) top = v[b];
                }
                u32 h3 = q[2], h2 = h3 + q[1], h1 = h2 + q[0];
                top = top * 5u / 8u;                    /* that curve makes nothing of an arp or a pad alone */
                if (h1 < top) {
                    u32 d = top - h1, t = xs[0] + xs[1] + xs[2] + 1u;
                    h1 = top; h2 += d * (xs[1] + xs[2]) / t; h3 += d * xs[2] / t;
                }
                u32 t3[3] = {h1, h2, h3};
                for (int b = 0; b < 3; b++) {
                    if (t3[b] > 256) t3[b] = 256;
                    dh[b] = (int)(t3[b] * (u32)half * scale >> 16);
                }
            }
            lift(dh, (int)((u32)half * scale >> 8), 0);
        } else {                                     /* PWV5: height + r g b -> bands */
            u32 bw = 0, best = 0;
            for (u32 i = i0; i < i1 && i < ve_ok7; i++) {
                u32 w = (u32)d[2 * i] << 8 | d[2 * i + 1], hh = (w >> 2) & 31;
                if (hh >= best) { best = hh; bw = w; }
            }
            u32 r = bw >> 13 & 7, g = bw >> 10 & 7, b = bw >> 7 & 7, t = r + g + b;
            int H = (int)(best * (u32)half / 31u);
            dh[0] = H;
            dh[1] = t ? (int)((u32)H * (g + b) / t) : 0;
            dh[2] = t ? (int)((u32)H * b / t) : 0;
        }
        if (mono == 1) { int mx = dh[0] > dh[1] ? dh[0] : dh[1]; if (dh[2] > mx) mx = dh[2]; dh[0] = dh[2] = -1; dh[1] = mx; }
        }
    }
    int played = a < play;
    u16 bg = a >= lp_a && a < lp_b ? ((pal[0] >> 5 & 63) > 34 ? 0xFE56u : 0x9AA0u) : pal[0];
    u16 cl = played ? pal[4] : pal[1], cm = played ? pal[5] : pal[2], ch = played ? pal[6] : pal[3];
    if (own) {
        cl = sc[0]; cm = sc[1];
        if (played && wm != 1u) { cl = blend(pal[0], cl, 2); cm = blend(pal[0], cm, 2); }
    }
    u16 bc = pal[6 + (bt ? bt : 1)];
    if (bt) bg = blend(bg, bc, 1);             /* faint all the way down behind the waveform ... */
    int head = a == play || a == play - 1, glow = a == play - 2 || a == play + 1;
    for (int dy = 0; dy <= cy; dy++) {
        u16 c = bg;
        if (dy <= dh[0] && dh[0] > 0) c = cl;
        if (dy <= dh[1] && dh[1] > 0) c = cm;
        if (dy <= dh[2] && dh[2] > 0) c = ch;
        if (glow && c == bg) c = pal[11];
        if (head) c = pal[9];
        int yt = cy - dy, yb = cy + dy;
        if (yt >= 0) { c0[yt * st] = c; c1[yt * st] = c; }
        if (yb < vh && dy) { c0[yb * st] = c; c1[yb * st] = c; }
    }
    if (bt && !head)                             /* ... full colour at both ends, over it */
        for (int y = (bt == 2 ? 20 : 12) >> wv_sh(); y-- > 0; ) {
            c0[y * st] = c1[y * st] = bc;
            c0[(vh - 1 - y) * st] = c1[(vh - 1 - y) * st] = bc;
        }
    if (a >= 0 && !head)                         /* hot cues: a line and a flag in the cue's colour */
        for (u32 i = 0; i < qc_n; i++) {
            int d = a - qc[i];
            if (d < 0 || d > 7) continue;
            u16 c = R8(HCCOL) == 2u || (R8(HCCOL) == 1u && qc_l[i] < 3) ? MK_COL[0] : MK_COL[qc_l[i]];
            int len = d < 2 ? vh : 8 >> wv_sh();
            for (int y = 0; y < len; y++) { if (d < 2 && y > 8 && (y & 2)) continue; c0[y * st] = c; c1[y * st] = c; }
        }
    ve_cols++;
}

COLD static void ring_update(const now_t *n)
{
    int vw = wv_w();
    u32 z = R32(ZOOMW);
    if (z > 4u) z = 2u;
    if (z != wv_zoom) { wv_zoom = z; rg_valid = 0; }
    static int g_off;
    if (GOFF != g_off) { g_off = GOFF; rg_valid = 0; }
    static u32 pl_sig;                           /* the deck is still working the plain one out: draw it again as it grows */
    u32 pw = plain_wave(), ps = pw, st = R32(UNCACHED(LEN150)) >> 7 << 1;     /* bytes, even: an odd address stops the deck */
    if (pw) for (u32 i = 0; i < 128u; i++) ps = ps * 33u + R16(pw + i * st);
    if (ps != pl_sig) { pl_sig = ps; rg_valid = 0; }
    u32 ppx = wv_ppx();
    cues_find(ppx);
    int play = col_of(n->wpos_ms);
    int a0 = play - (int)R16(WB(8));
    int la = 0, lb = 0, oa = lp_a, ob = lp_b;
    if (R32(UNCACHED(LOOPREC)) & 8u) {
        u32 in = R32(UNCACHED(LOOPREC + 4u)), out = R32(UNCACHED(LOOPREC + 8u));
        if (in < out && out < 0x400000u) { la = (int)((in << 8) / ppx); lb = (int)((out << 8) / ppx); }
    }
    lp_a = la; lp_b = lb;
    if (!rg_valid || rg_ver != ve_trk_ver || a0 - rg_a0 >= vw || rg_a0 - a0 >= vw) {
        for (int a = a0; a < a0 + vw; a++) col_draw(a, play);
        rg_valid = 1; rg_ver = ve_trk_ver; ve_ringfull++;
    } else {
        if (a0 > rg_a0) for (int a = rg_a0 + vw; a < a0 + vw; a++) col_draw(a, play);
        if (a0 < rg_a0) for (int a = a0; a < rg_a0; a++) col_draw(a, play);
        int lo = (rg_play < play ? rg_play : play) - 3, hi = (rg_play > play ? rg_play : play) + 3;
        if (lo < a0) lo = a0;
        if (hi > a0 + vw) hi = a0 + vw;
        for (int a = lo; a < hi; a++) col_draw(a, play);
        if (la != oa || lb != ob)                    /* loop set / changed / left: those columns again */
            for (int a = a0; a < a0 + vw; a++)
                if ((a >= oa && a < ob) != (a >= la && a < lb)) col_draw(a, play);
    }
    rg_a0 = a0; rg_play = play;
}

static u32 pv_fx;                           /* PERFORM: the TOUCH FX panel is open */
u32 ve_menu, ve_menu_taps;
static u32 menu_drawn[NSLOT], menu_close, t_prev, t_swallow;
static u32 menu_at(void)
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 b = cb + m, nk = R32(b);
    if (nk > 32) return 0;
    b += 4u + 8u * nk;
    u32 nr = R32(b);
    if (nr > 8) return 0;
    b += 4u + 16u * nr;
    return R32(b) == 1u ? b + 4u : 0;
}
#define MI(a, i) ((int)(s16)R16((a) + 2u * (i)))

/* the open menu list covers (part of) this box: leave it alone, everything
 * under the list is painted again when it closes */
static int menu_hit(int x0, int y0, int x1, int y1)
{
    u32 ma = ve_menu ? menu_at() : 0;
    return ma && x1 > MI(ma, 4) && x0 <= MI(ma, 6) && y1 > MI(ma, 5) && y0 <= MI(ma, 7);
}
/* UTILITY > VINYL MIXING MODE (MSHIDE): BPM numbers, beat rulers, beat dots
 * and SYNC / MASTER (off_ctl) are left out; kind 6 = something of theirs in the
 * still picture (the BPM's frame, the unlit buttons), painted over then */
COLD static int gone(const field_t *f)
{
    u32 k = f->kind, s = f->seg[0].src;
    return R8(MSHIDE) && (k == 3 || k == 4 || k == 6 || (k == 1 && (s - 10u < 2u || s - 20u < 2u)));
}
COLD static void field_box(const field_t *f, int *b)
{
    b[0] = f->bx0; b[1] = f->by0; b[2] = f->bx1; b[3] = f->by1;
    if (f->kind == 3) {                         /* dots: x, y = the first one's centre */
        int hh = f->by1 ? f->by1 : f->bx0;
        b[0] = f->x - f->bx0 - 1; b[1] = f->y - hh - 1; b[2] = f->x + 3 * f->bx1 + f->bx0 + 2; b[3] = f->y + hh + 2;
    }
}
COLD static void put_away(const field_t *f)
{
    int b[4];
    field_box(f, b);
    bg_rect(b[0], b[1], b[2], b[3]);
    if (f->kind == 6) fill_rect(b[0], b[1], b[2], b[3], f->seg[0].col);
}
COLD static int field_hid(const field_t *f)
{
    int b[4];
    if (!ve_menu) return 0;
    field_box(f, b);
    return menu_hit(b[0], b[1], b[2], b[3]);
}

/* point the stock centre-waveform present list at the ring */
static void present_ring(volatile u32 *w, u32 qi)
{
    int vw = wv_w(), vh = wv_h(), fh = wv_full();
    int a = rg_a0 % vw;
    if (a < 0) a += vw;
    u32 src = VE_RING + 2u * (u32)(a & ~7);
    int got = 0;
    for (u32 i = 0; i + 2 < qi; ) {             /* the src address / stride register writes */
        u32 op = w[i] >> 24;
        if (op == 0x18) {
            if (w[i + 1] == 0x4C) { w[i + 2] = src; got |= 1; }
            else if (w[i + 1] == 0x58) { w[i + 2] = (u32)wv_st(); got |= 2; }
            i += 3;
        } else if (op == 0x40 || op == 0x48) i += 2;
        else i += 1;
    }
    if (got != 3) return;
    volatile u32 *q = w + qi;
    int x0 = (s16)R16(WB(0)), y0 = (s16)R16(WB(2));
    {                                           /* the menu list is open over it: stop at its edge */
        u32 ma = menu_at();
        if (ve_menu && ma && MI(ma, 7) > y0 && MI(ma, 4) > x0 && MI(ma, 4) < x0 + vw)
            vw = MI(ma, 4) - x0;
    }
    q[1] = (u32)(a & 7) << 16;
    q[2] = (u32)vw << 16 | (u32)vh;
    q[4] = (u32)(x0 & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
    q[5] = (u32)((x0 + vw - 1) & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
    q[6] = (u32)((x0 + vw - 1) & 0xFFFF) << 16 | (u32)((y0 + fh - 1) & 0xFFFF);
    q[7] = (u32)(x0 & 0xFFFF) << 16 | (u32)((y0 + fh - 1) & 0xFFFF);
    ve_moved++;
}

/* ============================================================ overview -- */

static int ov_ok(void) { return (s16)R16(OB(4)) - (s16)R16(OB(0)) > 40; }
static u32 ov_ver[NSLOT]; static int ov_px[NSLOT];
static u32 warn_line;                       /* the deck's red error line lies over the overview: no bars */

static void ov_col(int x, int px, const now_t *n)
{
    int x0 = (s16)R16(OB(0)), y0 = (s16)R16(OB(2)), x1 = (s16)R16(OB(4)), y1 = (s16)R16(OB(6));
    int tile = R8(OB(8));
    const u16 *pal = (const u16 *)OB(12);         /* base low mid high plow pmid phigh head tick */
    if (tile) { x0 += 4; x1 -= 4; y0 += 3; y1 -= 3; }
    if (x < x0 || x >= x1 || menu_hit(x, y0, x + 1, y1)) return;
    int ob = y1 - 6, oh = y1 - y0 - 10, span = x1 - x0;
    int played = x < px;
    int hs[3] = {0, 0, 0};
    int layered = 0;
    u16 oc[2] = {0, 0};
    if (wm == 1u) {
        /* RGB: the track's private PWV4 */
        const u8 *p = (const u8 *)UNCACHED(RGB_SLOT4);
        u32 hl = be32(p + 4), m = 1;
        const u8 *e = p + hl + 6u * ((u32)(x - x0) * ((be32(p + 8) - hl) / 6u) / (u32)span);
        for (int b = 3; b < 6; b++) if (e[b] > m) m = e[b];
        oc[0] = (u16)(e[3] * 23u / m << 11 | e[4] * 47u / m << 5 | e[5] * 23u / m);
        hs[0] = (int)(m * (u32)oh / 127u);
    } else if (wm) {                                  /* BLUE/THEME: the look's own colour */
        hs[0] = R8(UNCACHED(PREVIEW + 2u * ((u32)(x - x0) * 400u / (u32)span))) * oh / 31;
        oc[0] = played ? blend(pal[0], wvcol(0), 2) : wvcol(0);
    } else if (ve_src6 == 4) {
        /* 3-BAND but the track has no 3-band data (e.g. a LINK track): its RGB
         * overview (PWV4: red = lows, green = mids, blue = highs) split into
         * the look's 3 band colours, same height as RGB -- so it still looks
         * like 3-band, like the big waveform's PWV5 bands (2026-12-15) */
        const u8 *p = (const u8 *)UNCACHED(VE_S6);
        u32 hl = be32(p + 4), m = 1;
        const u8 *e = p + hl + 6u * ((u32)(x - x0) * ((be32(p + 8) - hl) / 6u) / (u32)span);
        for (int b = 3; b < 6; b++) if (e[b] > m) m = e[b];
        u32 t = (u32)e[3] + e[4] + e[5], H = m * (u32)oh / 127u;
        if (t) { hs[0] = (int)(H * e[3] / t); hs[1] = (int)(H * e[4] / t); hs[2] = (int)H - hs[0] - hs[1]; }
    } else if (ve_ok6) {
        u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
        const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
        u32 i = (u32)(x - x0) * ve_ok6 / (u32)span;
        const u8 *e = p + 3 * i;
        u32 v[3] = {e[2], e[0] * OVWM() >> 8, e[1] * OVWH() >> 8};
        for (int b = 0; b < 3; b++) hs[b] = (int)(v[b] * 16u * (u32)oh / nt6);
    } else {
        u32 i = (u32)(x - x0) * 400u / (u32)span;
        hs[1] = R8(UNCACHED(PREVIEW + 2 * i)) * oh / 31;
    }
    if (!wm && ve_ok6 && ve_src6 != 4) {
        lift(hs, 16 * oh, 1);
        int t = hs[0] + hs[1] + hs[2];
        for (int b = 0; b < 3; b++) hs[b] = (hs[b] + 8) >> 4;
        if (t && !(hs[0] | hs[1] | hs[2])) hs[1] = 1;              /* never a hole where there is sound */
    }
    if (warn_line || !R32(UNCACHED(LEN150))) hs[0] = hs[1] = hs[2] = 0;   /* no track: empty (#20) */
    u32 fl = OVF();
    int ytop = (fl & 4u) ? y0 - 15 : y0, ybot = (fl & 6u) ? ob + 19 : y1;
    for (int y = ytop; y <= ybot; y++) if (y >= 0 && y < 480) L[y * S + x] = pal[0];
#ifdef AS_MSG                                        /* phrase colours (tools/assist): over the waveform, whose bars end at y0 + 4 */
    if (R8(AS_HEAD) && (R32(AS_OPTS) & 16u) && R32(AS_PHN)) {
        u16 c = R16(AS_PAL + 2u * R8(AS_PCOL + (u32)(x - x0) * 400u / (u32)span));
        if (c) L[y0 * S + x] = L[(y0 + 1) * S + x] = L[(y0 + 2) * S + x] = c;
    }
#endif
    if (layered) {                                   /* tallest first, then smaller bands over it */
        for (int b = 0; b < 3; b++) {
            u16 c = played ? pal[4 + b] : pal[1 + b];
            for (int yy = ob - hs[b]; yy < ob; yy++) L[yy * S + x] = c;
        }
        hs[0] = hs[1] = hs[2] = 0;
    }
    int y = ob;
    for (int b = 0; b < 3; b++) {
        int top = y - hs[b];
        if (top < ob - oh) top = ob - oh;
        u16 c = oc[0] ? oc[0] : played ? pal[4 + b] : pal[1 + b];
        for (int yy = top; yy < y; yy++) L[yy * S + x] = c;
        y = top;
    }
    if (fl & 2u) {                                   /* CDJ-3000: played line red, rest white */
        u16 c = played ? 0xD945u : pal[7];
        L[(ob + 2) * S + x] = c; L[(ob + 3) * S + x] = c;
    } else if (fl & 4u)                              /* CDJ-1500X: thin white baseline */
        L[(ob + 2) * S + x] = pal[7];
    if (n->len_ms && !(fl & 4u)) {                   /* minute ticks */
        u32 l0 = (u32)(x - x0) * (n->len_ms / 10u) / (u32)span, l1 = (u32)(x - x0 + 1) * (n->len_ms / 10u) / (u32)span;
        int t0 = (fl & 2u) ? ob + 5 : ob + 2, t1 = (fl & 2u) ? ob + 10 : ob + 4;
        if (l0 / 6000u != l1 / 6000u || (x == x0 && (fl & 2u)))
            for (int yy = t0; yy <= t1; yy++) L[yy * S + x] = pal[8];
    }
    if (fl & 6u) {                                   /* the previews' playhead + triangle */
        int d = x - px;                              /* px, px+1 = the 2-px line */
        if (d == 0 || d == 1)
            for (int yy = (fl & 4u) ? y0 - 15 : y0; yy < ((fl & 4u) ? ob + 13 : ob); yy++)
                L[yy * S + x] = pal[7];
        int ad = d < 0 ? -d : d;
        int ty0 = (fl & 4u) ? ob + 13 : ob + 9, th = (fl & 4u) ? 6 : 7;
        u16 tc = (fl & 4u) ? pal[7] : 0xF3C3u;      /* orange (240,120,30) on the 3000 */
        for (int r = 0; r <= th; r++) {              /* point up, widening downwards */
            int half = r * 5 / th;
            if (ad <= half) L[(ty0 + r) * S + x] = tc;
        }
        return;
    }
    if (x == px || x == px + 1) for (int yy = y0 + 1; yy < y1 - 1; yy++) L[yy * S + x] = pal[7];
}

static void ov_update(int k, const now_t *n)
{
    int x0 = (s16)R16(OB(0)), x1 = (s16)R16(OB(4));
    int tile = R8(OB(8));
    int ix0 = tile ? x0 + 4 : x0, ix1 = tile ? x1 - 4 : x1;
    int px = n->len_ms ? ix0 + (int)((u32)(ix1 - ix0) * (n->pos_ms / 16u) / (n->len_ms / 16u + 1u)) : ix0;
    u32 ver = (ve_trk_ver + 1u) * 2u + (warn_line != 0 || !R32(UNCACHED(LEN150)));
#ifdef AS_MSG
    if (R8(AS_HEAD)) ver += R32(AS_PVER) << 16;
#endif
    if (ov_ver[k] != ver) {
        for (int x = ix0; x < ix1; x++) ov_col(x, px, n);
        ov_ver[k] = ver;
    } else if (px != ov_px[k]) {
        int lo = (px < ov_px[k] ? px : ov_px[k]) - 7, hi = (px > ov_px[k] ? px : ov_px[k]) + 8;
        if (lo < ix0) lo = ix0;
        if (hi > ix1) hi = ix1;
        for (int x = lo; x < hi; x++) ov_col(x, px, n);
    }
    ov_px[k] = px;
}


/* ============================================================ controls --
 * Every stock touch control the design places: its touch zone moves to the
 * design's rectangle while the view is up (stock rectangles back otherwise),
 * and its lit state is read from the deck's own button picture before that
 * picture is switched off (row 5 of the sprite: lit LED = bright red/green).
 * Controls the design leaves out keep their stock picture and place. */
typedef struct {
    u8 zone, pad;
    s16 sx, sy, sw, sh, dx, dy, dw, dh;
    u16 pad2;
    u32 pic;
} __attribute__((packed)) ctl_t;
#define MAXCTL 32
u32 ve_zones_on, ve_lit_seen;
u8 ve_ctl_lit[MAXCTL], ve_lit_acc[MAXCTL];
#define ctl_lit ve_ctl_lit
#define lit_acc ve_lit_acc
static u8 lit_drawn[NSLOT][MAXCTL], zlit[40];   /* zlit: last seen light per stock button */
#define zone_save ((u32 (*)[4])0x09A3C800u)      /* (no room behind the code) */

static u32 nctl(void)
{
    u32 n = cb && HDR(H_CTL) ? R32(cb + HDR(H_CTL)) : 0;
    return n > MAXCTL ? MAXCTL : n;
}
static const ctl_t *ctl(u32 i) { return (const ctl_t *)(cb + HDR(H_CTL) + 4u + 24u * i); }

/* SYNC (11) and MASTER (12): not there in VINYL MIXING MODE */
COLD static int off_ctl(const ctl_t *c) { return R8(MSHIDE) && c->zone - 11u < 2u; }

extern u32 ve_nprev;
extern void ve_needle(void);
static int nd_x, nd_w;           /* the design's needle spot while it is moved */

int ve_needle_c(int x)
{
    if (nd_w <= 0) return x;
    int o = (x - nd_x) * 500 / nd_w;
    if (o < 0) o = 0;
    if (o > 500) o = 500;
    return nd_x + o;
}

/* ---- the drop-down menu (700-only buttons the style does not show) ----
 * misc block tail: u32 has, i16 icon x0 y0 x1 y1, i16 row x0 y0 x1 y1,
 * u32 row picture. Menu controls (ctl pad bit 0) have NO touch spot while
 * the row is closed and their design spot while it is open. */


static void zone_menu_one(const ctl_t *c, volatile u32 *z)
{
    if (ve_menu && !off_ctl(c)) { z[0] = (u32)c->dx; z[1] = (u32)c->dy; z[2] = (u32)c->dw; z[3] = (u32)c->dh; }
    else { z[0] = 0; z[1] = 0; z[2] = 0; z[3] = 0; }
}

COLD static void zones_menu(void)                       /* the menu opened / closed */
{
    if (!ve_zones_on) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (c->zone > 40 || !(c->pad & 1) || zone_save[i][0] == 0xFFFFFFFFu) continue;
        zone_menu_one(c, (volatile u32 *)UNCACHED(ZONES + 0x14u * c->zone));
    }
}

COLD static void zones(int on)
{
    if (on == (int)ve_zones_on) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (c->zone > 40) continue;
        volatile u32 *z = (volatile u32 *)UNCACHED(ZONES + 0x14u * c->zone);
        if (on) {
            for (int k = 0; k < 4; k++) zone_save[i][k] = z[k];
            /* only a zone that still holds its stock rectangle is moved */
            if (z[0] != (u32)c->sx || z[1] != (u32)c->sy) { zone_save[i][0] = 0xFFFFFFFFu; continue; }
            if (c->pad & 1) { zone_menu_one(c, z); continue; }
            z[0] = (u32)c->dx; z[1] = (u32)c->dy; z[2] = (u32)c->dw; z[3] = (u32)c->dh;
            if (off_ctl(c)) z[2] = z[3] = 0;
            if (c->zone == 13 && c->dw != 500 && (z[4] & 0x1FFFFFFFu) >= 0x08000000u) {
                ve_nprev = z[4];                    /* needle: scale the touch (see ve_needle) */
                nd_x = c->dx; nd_w = c->dw;
                z[4] = (u32)ve_needle;
            }
        } else if (zone_save[i][0] != 0xFFFFFFFFu) {
            if (c->zone == 13 && z[4] == (u32)ve_needle) { z[4] = ve_nprev; nd_w = 0; }
            if ((c->pad & 1) || (z[0] == (u32)c->dx && z[1] == (u32)c->dy))
                for (int k = 0; k < 4; k++) z[k] = zone_save[i][k];
        }
    }
    ve_zones_on = (u32)on;
}

static void sample_lit(int x, int y, int w, int h, u32 src, u32 stride)
{
    if (w < 40 || h < 8 || !src || stride < (u32)w || stride > 1024) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (x < c->sx || x >= c->sx + c->sw || y < c->sy || y >= c->sy + c->sh) continue;
        u32 a = (src & 0x1FFFFFFFu);
        if (a < 0x08000000u || a >= 0x10000000u) return;
        /* QUANTIZE, MASTER, SYNC, SLIP, VINYL BRAKE (+ brake mode): the lit and
         * lit+pressed pictures by address (mods/litbuttons.py) -- right under
         * every colour theme, incl. LIGHT where unlit buttons are bright too */
        static const u8 LZ[5] = {20, 12, 11, 9, 8};
        static const u32 LA[6] = {0x0826AAF0u, 0x088647E0u, 0x08873660u, 0x0886BF20u, 0x0887E940u, 0x088824E0u};
        int known = 0, on = 0;
        for (int q = 0; q < 5; q++) if (c->zone == LZ[q]) known = 1;
        for (int q = 0; q < 6; q++) if (a == LA[q] || a == LA[q] + 0x1DD0u) on = 1;
        if (!known) {                               /* the others: a bright red / orange / green stripe */
            u16 px = R16(UNCACHED(a + 2u * (5u * stride + (u32)w / 2u)));
            int r = px >> 11, g = (px >> 6) & 31, b = px & 31, hi = r > g ? r : g;
            on = hi >= 20 && hi - b >= 8;
        }
        if (on) lit_acc[i] = 1;
        lit_acc[i] |= 2;                             /* seen this frame */
        ve_lit_seen++;
        return;
    }
}

/* lit look: the button's lit picture, else the background */
static void draw_pic(u32 off, int x0, int y0)
{
    u32 pb = cb + off;
    int w = R16(pb), h = R16(pb + 2);
    for (int y = 0; y < h; y++) {
        int yy = y0 + y;
        if (yy < 0 || yy >= 480) continue;
        const u16 *r = (const u16 *)(pb + R32(pb + 4u + 4u * (u32)y));
        u16 *dst = L + yy * S;
        int x = 0;
        while (x < w) {
            int n = r[0];
            u16 c = r[1];
            r += 2;
            if (!n) break;
            for (int k = 0; k < n; k++) { int xx = x0 + x + k; if (xx >= 0 && xx < 800) dst[xx] = c; }
            x += n;
        }
    }
}

/* the open menu's row picture */
COLD static void menu_pic(u32 ma)
{
    int x = MI(ma, 4), y = MI(ma, 5);
    draw_pic(R32(ma + 16u), x, y);
    u16 bg = L[(y + 1) * S + x + 1];
    for (u32 i = 0, n = nctl(); i < n; i++) {
        const ctl_t *c = ctl(i);
        if ((c->pad & 1) && off_ctl(c)) fill_rect(c->dx, c->dy, c->dx + c->dw + 1, c->dy + c->dh + 1, bg);
    }
}

COLD static __attribute__((noinline)) void lit_update(int k)
{
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {                   /* this frame's verdict */
        if (lit_acc[i] & 2) { ctl_lit[i] = lit_acc[i] & 1; if (ctl(i)->zone < 40) zlit[ctl(i)->zone] = ctl_lit[i]; }
        lit_acc[i] = 0;
    }
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (!c->pic || off_ctl(c) || lit_drawn[k][i] == ctl_lit[i] + 1u || c->dy < (int)pg_cover || (kb && c->dy + c->dh > 320)) continue;
        if (!(c->pad & 1) && menu_hit(c->dx, c->dy, c->dx + c->dw, c->dy + c->dh)) continue;
        if (c->pad & 1) {                           /* in the menu row */
            if (!ve_menu) continue;
            if (!ctl_lit[i] && lit_drawn[k][i] == 2u) {   /* unlit again: the row picture */
                u32 ma = menu_at();
                if (ma) menu_pic(ma);
                for (u32 j = 0; j < n; j++) if (ctl(j)->pad & 1) lit_drawn[k][j] = 0;
                lit_drawn[k][i] = 1;
                i = (u32)-1;                        /* re-check the lit ones over it */
                continue;
            }
        }
        if (ctl_lit[i]) draw_pic(c->pic, c->dx, c->dy);
        else if (!(c->pad & 1)) bg_rect(c->dx, c->dy, c->dx + c->dw + 1, c->dy + c->dh + 1);
        lit_drawn[k][i] = (u8)(ctl_lit[i] + 1u);
    }
}

/* stock pictures kept (left out of the design) / moved (indicators) */
static int in_keep(int x, int y, int x1, int y1)
{
    if (in_page(x, y, x1, y1)) return 1;
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 n = R32(cb + m);
    for (u32 i = 0; i < n && i < 32; i++) {
        u32 e = cb + m + 4u + 8u * i;
        int kx = (s16)R16(e), ky = (s16)R16(e + 2), kw = (s16)R16(e + 4), kh = (s16)R16(e + 6);
        if (x >= kx && x1 <= kx + kw && y >= ky && y1 <= ky + kh) return 1;
    }
    return 0;
}

static int reloc(int *x, int *y, int right, int bottom)    /* 1 = moved */
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 nk = R32(cb + m);
    if (nk > 32) return 0;
    u32 b = cb + m + 4u + 8u * nk;
    u32 n = R32(b);
    for (u32 i = 0; i < n && i < 8; i++) {
        u32 e = b + 4u + 16u * i;
        int sx = (s16)R16(e), sy = (s16)R16(e + 2), sw = (s16)R16(e + 4), sh = (s16)R16(e + 6);
        int dx = (s16)R16(e + 8), dy = (s16)R16(e + 10), dw = (s16)R16(e + 12), dh = (s16)R16(e + 14);
        int cx = *x - right, cy = *y - bottom;                /* the corner's pixel start */
        if (cx < sx || cx > sx + sw || cy < sy || cy > sy + sh) continue;
        *x = dx + (*x + right - sx) * dw / sw - right;
        *y = dy + (*y + bottom - sy) * dh / sh - bottom;
        return 1;
    }
    return 0;
}

/* ------------------------------------------------ overview cue markers -- */
/* The deck (and the hot cue mod) draw the overview's cue flags into their
 * own 528x60 layer (x 108, y 399; cue c at layer column c+8, rows 0..8).
 * Scaled into a wider overview box the flags came out stretched (deck,
 * 2026-12-08). Instead each flag is copied unscaled into a layer of our own
 * (VE_MK), at the place the cue falls on the design's overview, and the
 * stock present quad is pointed at it. */
#define MK_SW 528
#define MK_SH 60
#define MK_KEYC 0xF81Fu
u32 ve_mk_builds, ve_mk_why, ve_mk_src, ve_mk_str;
static u32 mk_hash, mk_bw;
/* the flags under the bar (layer rows 46..59) go under OUR bar: that many
 * lines further down than in the deck's own, lower one (issue 20 picture 2) */
static int mk_dy(void)
{
    int y0 = (s16)R16(OB(2)), d = (s16)R16(OB(6)) - y0 - 43;
    if (d > 480 - MK_SH - (y0 - 9)) d = 480 - MK_SH - (y0 - 9);
    if (d < -14) d = -14;
    return d > 56 ? 56 : d;
}
COLD static void mk_build(u32 src, u32 sstr, int bw)
{
    int dy = mk_dy(), MH = MK_SH + (dy > 0 ? dy : 0);
    int dst = (bw + 7) & ~7;                        /* pitch: 8-px steps */
    int x0 = (s16)R16(OB(0)), x1 = (s16)R16(OB(4)), span = x1 - x0;
    const u16 *L0 = (const u16 *)src;
    int sp = (int)sstr;                             /* stride in pixels */
    u32 h = 5381u + (u32)bw;
    for (int y = 0; y < MK_SH; y++)
        for (int x = 0; x < MK_SW; x++) {
            u16 c = L0[y * sp + x];
            if (c != MK_KEYC) h = (h * 33u) ^ (u32)(y << 10 | x) ^ c;
        }
    if (h == mk_hash && (u32)bw == mk_bw) return;
    mk_hash = h; mk_bw = (u32)bw;
    u16 *D = (u16 *)UNCACHED(VE_MK);
    for (int i = 0; i < dst * MH; i++) D[i] = MK_KEYC;
    /* blobs = runs of used columns (gaps under 4 px join them); a blob's
     * cue column is its left edge - 4 (the flag's triangle starts at c+4) */
    int x = 0;
    while (x < MK_SW) {
        int used = 0;
        for (int y = 0; y < MK_SH && !used; y++) used = L0[y * sp + x] != MK_KEYC;
        if (!used) { x++; continue; }
        int a = x, b = x, gap = 0;
        for (x++; x < MK_SW && gap < 4; x++) {
            int u = 0;
            for (int y = 0; y < MK_SH && !u; y++) u = L0[y * sp + x] != MK_KEYC;
            if (u) { b = x; gap = 0; } else gap++;
        }
        int c = a - 4;
        if (c < 0) c = 0;
        int sh = 8 + c * span / 500 - c - 8;        /* our column - stock column */
        for (int xx = a; xx <= b; xx++) {
            int dx = xx + sh;
            if (dx < 0 || dx >= bw) continue;
            for (int y = 0; y < MK_SH; y++) {
                u16 v = L0[y * sp + xx];
                if (v != MK_KEYC) D[(y < 46 ? y : y + dy) * dst + dx] = v;
            }
        }
    }
    ve_mk_builds++;
}

static int mk_present(volatile u32 *w, u32 qi)        /* 1 = handled */
{
    if (!ov_ok()) { ve_mk_why = 1; return 0; }
    int x0 = (s16)R16(OB(0)), y0 = (s16)R16(OB(2)), x1 = (s16)R16(OB(4));
    int bw = x1 - x0 + 16;
    if (bw < 16 || (u32)((bw + 7) * (MK_SH + (mk_dy() > 0 ? mk_dy() : 0)) * 2) > VE_MK_MAX) { ve_mk_why = 2; return 0; }
    u32 src = 0, sstr = 0;
    volatile u32 *ps = 0, *pt = 0;
    for (u32 i = 0; i + 2 < qi; ) {
        u32 op = w[i] >> 24;
        if (op == 0x18) {
            if (w[i + 1] == 0x4C) { src = w[i + 2]; ps = &w[i + 2]; }
            else if (w[i + 1] == 0x58) { sstr = w[i + 2]; pt = &w[i + 2]; }
            i += 3;
        } else if (op == 0x40 || op == 0x48) i += 2;
        else i += 1;
    }
    ve_mk_src = src; ve_mk_str = sstr;
    u32 sp_ = src & 0x1FFFFFFFu;
    if (!ps || !pt || sstr < MK_SW || sstr > 2048 || sp_ < 0x08000000u || sp_ >= 0x10000000u
        || sp_ == VE_MK) { ve_mk_why = 3; return 0; }
    ve_mk_why = 4;
    {
        static u32 mk_t;                            /* reading 31,680 px is slow: every 4th screen */
        if (!mk_hash || (u32)bw != mk_bw || !(++mk_t & 3u)) {
            /* the hot cue mod's eight coloured flags: it looks for this very
             * list after us and no longer knows it (issue 20: A-C, green) */
            if (R32(HC_HEAD) && sstr <= 1024u) ((void (*)(u16 *, int))HC_MARKERS)((u16 *)UNCACHED(src), (int)sstr);
            mk_build(src, sstr, bw);
        }
    }
    *ps = VE_MK;
    *pt = (u32)((bw + 7) & ~7);
    volatile u32 *q = w + qi;
    int dy = mk_dy(), MH = MK_SH + (dy > 0 ? dy : 0);
    int X = x0 - 8, Y = y0 - 9;                     /* flag rows 0..8 sit just above the box */
    q[2] = (u32)bw << 16 | (u32)MH;
    q[4] = (u32)(X & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    q[5] = (u32)((X + bw - 1) & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    q[6] = (u32)((X + bw - 1) & 0xFFFF) << 16 | (u32)((Y + MH - 1) & 0xFFFF);
    q[7] = (u32)(X & 0xFFFF) << 16 | (u32)((Y + MH - 1) & 0xFFFF);
    ve_moved++;
    return 1;
}

#define FB_LO 0x0E780000u       /* the two display pictures */
#define FB_HI 0x0E8F7000u
u32 ve_warn, ve_warn_sz;
/* ------------------------------------------------- stock switched off -- */
static int is_layer(u32 size);
static void move_layer(volatile u32 *q);
/* ---- the deck's messages (2026-12-13). A window is a surface filled with one
 * blue, text on top, shown over everything; the red line (Not Loaded.,
 * EMERGENCY LOOP, E-83xx) is a 528x51 surface over the stock overview. The
 * text comes out in the look's letters by itself; here: the window's colour,
 * a stripe in the look's highlight colour, and the line's place. */
#define LF_HEAD 0x09A2C000u                  /* tools/lookfont: the look's letters in the deck's lists */
#define WIN_BLUE 0x0A4Fu
#define LF_DATA (LF_HEAD + 0x1000u)
u32 ve_wins;                                /* windows recoloured (diag) */
u32 ve_nlhid;                               /* "Not Loaded." lines left out (diag) */
static u32 line_ours;                       /* the line was drawn while the look was on */
static u16 wcol(int cur)                    /* window background / its stripe */
{
    u32 p = ve_blob8 ? R32(ve_blob8 + 4u) : 0;
    u16 c = p > 64u ? R16(ve_blob8 + p + (cur ? 14u : 20u)) : WIN_BLUE;
    return cur || dark(c) ? c : 0x2104u;                        /* its text is white */
}
/* "Not Loaded." that was on the screen before the look came: written again */
COLD static void line_again(u32 surf, u32 st)
{
    static const char T[] = "Not Loaded.";
    if (R32(UNCACHED(0x09D246D4u)) || R32(LF_DATA) != 0x3144464Cu || st < 528u || st > 1024u) return;
    u16 *d = (u16 *)UNCACHED(surf);
    for (u32 i = 0; i < 51u * st; i++) d[i] = 0;
    for (int pass = 0, x = 0; pass < 2; pass++) {
        x = pass ? (528 - x) / 2 : 0;
        for (const char *t = T; *t; t++) {
            u32 k = R16(LF_DATA + 4u + 2u * (u8)*t), r = LF_DATA + 4u * k;
            if (k == 0xFFFFu) continue;
            for (u32 j = 0, rb = R8(r + 3); pass && j < (u32)R8(r + 2) * rb * 4u; j++) {
                u32 v = R8(r + 4u + j / 4u) >> (6u - 2u * (j & 3u)) & 3u, yy = 11u + R8(r + 1) + j / (rb * 4u);
                if (v && yy < 51u) d[yy * st + (u32)x + j % (rb * 4u)] = blend(0, 0xEA69u, (int)v);
            }
            x += R8(r);
        }
    }
    line_ours = 1;
}
/* The deck wipes and rewrites the red line about once a second, and a screen
 * in between showed it empty ("Not Loaded" flashing, deck 2026-12-14). We show
 * a copy. On LINK the deck rewrites it several times a second and it stays
 * empty for whole screens (deck, same night): with no track an empty or a
 * half-written line only counts after 60 screens, a full one after 3. */
#define VE_LINE 0x09BC4000u                 /* 528 x 51 px, after our other areas (tools/artguard.py keeps it free) */
static u32 ln_have, ln_last, ln_n, ln_ink;
#ifdef VE_DBGL
u32 ve_win[4];                              /* tests: where the window / the red line are */
#endif
COLD static int line_copy(u32 surf, u32 st)
{
    const u16 *d = (const u16 *)UNCACHED(surf);
    u32 h = 1, ink = 0;
    if (st < 528u || st > 1024u) return 0;
    for (u32 y = 9; y < 45; y += 3) for (u32 x = y & 3u; x < 528u; x += 5) { u32 v = d[y * st + x]; h = h * 33u ^ v; ink += v != 0; }
    ln_n = h == ln_last ? ln_n + 1u : 0;
#ifdef VE_DBGL
    ve_win[3] = surf;
#endif
    ln_last = h;
    if (h != ln_have && (ln_n >= (ink < ln_ink && !R32(UNCACHED(0x09D246D4u)) ? 60u : 2u) || !ln_have)) {
        u16 *c = (u16 *)UNCACHED(VE_LINE);
        for (u32 y = 0; y < 51u; y++) for (u32 x = 0; x < 528u; x++) c[y * 528u + x] = d[y * st + x];
        ln_have = h; ln_ink = ink;
    }
    return 1;
}
/* The deck's CPU keeps parts of a window in its cache, still in its own blue,
 * and they land on our colour later as stripes: write them out now, recolour. */
COLD static void win_blue(u32 surf, u32 st, u32 ww, u32 wh, u16 b)
{
#ifdef VE_DBGL
    ve_win[0] = surf; ve_win[1] = st; ve_win[2] = ww << 16 | wh;
#endif
    for (u32 y = 0; y < wh; y++) {
        u32 a = (surf & 0x1FFFFFFFu) + y * st * 2u;
        u16 *d = (u16 *)UNCACHED(a), *c = (u16 *)a;
        for (u32 p = a & ~31u; p < a + ww * 2u; p += 32u) __asm__ volatile("ocbp @%0" : : "r"(p) : "memory");
        for (u32 x = 0; x < ww; x++) if (c[x] == WIN_BLUE) c[x] = d[x] = b;
    }
}
COLD static void message(volatile u32 *q, u32 surf, u32 st, volatile u32 *ps, volatile u32 *pt)
{
    if ((surf & 0x1FFFFFFFu) < 0x08000000u) return;
    if (q[2] != 0x02100033u) {
        u16 *d = (u16 *)UNCACHED(surf), b = wcol(0), c = wcol(1);
        u32 wh = q[2] & 0xFFFFu, ww = q[2] >> 16;
        if (st > 1024u || ww > st || wh > 480u || wh < 8u) return;
        win_blue(surf, st, ww, wh, b);                          /* (its corner code writes that blue too) */
        for (u32 y = 0; y < wh; y++)
            for (u32 x = 0; x < 4u; x++) if (d[y * st + x] == b) d[y * st + x] = c;
        return;
    }
    /* No track: the line can only say "Not Loaded.", which our title already
     * shows; the deck sends the line on some screens and not on others (more
     * on LINK), so it flashed. Leave it out (2026-12-20). */
    if (!R8(UNCACHED(0x0B6C4264u)) && !R32(UNCACHED(LEN150))) {   /* idle, nothing loaded */
        for (u32 k = 0; k < 8u; k++) q[k] = 0x08000000u;
        ve_nlhid++;
        return;
    }
    warn_line = 12;
    if (!line_ours) line_again(surf, st);
    if (ps && pt && line_copy(surf, st)) { *ps = VE_LINE; *pt = 528u; }
    u32 gb = cb + HDR(H_OV);
    int x0 = (s16)R16(gb), y0 = (s16)R16(gb + 2), x1 = (s16)R16(gb + 4), y1 = (s16)R16(gb + 6);
    if (x1 <= x0 || y1 <= y0 || q[4] != 0x006C0188u) return;    /* no overview here / moved already */
    int X = (x0 + x1) / 2 - 264, Y = (y0 + y1) / 2 - 24, h = 480 - Y < 51 ? 480 - Y : 51;
    if (X < 0) X = 0;
    if (X > 272) X = 272;
    q[2] = 0x02100000u | (u32)h;
    q[4] = (u32)X << 16 | (u32)Y; q[5] = (u32)(X + 527) << 16 | (u32)Y;
    q[6] = (u32)(X + 527) << 16 | (u32)(Y + h - 1); q[7] = (u32)X << 16 | (u32)(Y + h - 1);
}
static void strip_all(u32 req, int strip)
{
    u32 l = R32(req), end = R32(req - 4);
    if ((l >> 29) != 5 || end <= l || end - l > 0x2000 || ((end - l) & 3)) return;
    volatile u32 *w = (volatile u32 *)l;
    volatile u32 *ps = 0, *pt = 0;
    u32 n = (end - l) >> 2, i = 0, src = 0, sstr = 0, dst = R32(req + 12) & 0x1FFFFFFFu;
    while (i < n) {
        u32 op = w[i] >> 24, len;
        if (op == 0x18 && i + 2 < n) {
            if (w[i + 1] == 0x4C) { src = w[i + 2]; ps = &w[i + 2]; }
            else if (w[i + 1] == 0x58) { sstr = w[i + 2]; pt = &w[i + 2]; }
        }
        switch (op) {
        case 0x18: len = 3; break;
        case 0x40: case 0x48: len = 2; break;
        case 0x08: case 0x12: len = 1; break;
        case 0xA0: case 0xA2: case 0x80: len = 6; break;
        case 0x82: len = 8; break;
        case 0xB0: len = 3 + (i + 1 < n ? (w[i + 1] & 0xFFFF) : 0); break;
        default: return;
        }
        if (i + len > n) return;
#ifdef VE_DBG
        if (op == 0x82 && (w[i + 2] >> 16) >= 0x1F0) {
            extern u32 ve_dbg[64];
            u32 sz = w[i + 2], seen = 0;
            for (int j = 0; j < 8; j++) if (ve_dbg[60 - j] == sz) seen = 1;
            for (int j = 0; j < 8 && !seen; j++) if (!ve_dbg[60 - j]) { ve_dbg[60 - j] = sz; ve_dbg[52 - j] = (u32)strip << 16 | i; break; }
        }
#endif
        if (op == 0x82 && (w[i + 2] == 0x01F8008Fu || w[i + 2] == 0x01F80048u) && (pv_fx || (!N.len_ms && !wave_ok()))) {
            for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;   /* TOUCH FX covers the waveform; nothing loaded: the deck's black strip would lie over the design */
        } else if (op == 0x82 && (w[i + 2] == 0x01F8008Fu || w[i + 2] == 0x01F80048u) && wave_ok()) {
            u32 lag = R32(UNCACHED(SYSMS)) - N.sys;          /* our centre waveform */
            if (lag > 80u) now(&N); else ve_lag = lag;
            ring_update(&N);
            present_ring(w, i);
        } else if (op == 0x82 && ov_ok() && (w[i + 2] == 0x01F80022u || w[i + 2] == 0x0008002Bu ||
                                             w[i + 2] == 0x02000005u || w[i + 2] == 0x01F40006u)) {
            for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;   /* our overview replaces these */
            ve_stripped++;
        } else if (op == 0x82 && w[i + 2] == 0x0210003Cu && mk_present(w, i)) {
            ;                                      /* cue flags: our unstretched copy */
        } else if (op == 0x82 && is_layer(w[i + 2])) {
            move_layer(&w[i]);                     /* a stock live layer: keep, move */
        } else if (op == 0x82 && dst >= FB_LO && dst < FB_HI) {
            ve_warn++;                             /* a message window or the red error line */
            ve_warn_sz = w[i + 2];
            message(&w[i], src, sstr, ps, pt);
        } else if (op == 0xA0 && !strip && (u16)w[i + 2] == WIN_BLUE) {
            w[i + 2] = (w[i + 2] & 0xFFFF0000u) | wcol(0);
            ve_wins++;
        } else if (op == 0xA0 && !strip && (w[i + 3] & 0xFFFFu) == 527u && (w[i + 4] & 0xFFFFu) == 50u) {
            line_ours = 1;                         /* the deck starts a fresh red line */
        } else if (strip && op >= 0x80) {
            int x = 0, y = 0, x1 = 9999, y1 = 9999, sz = 0;
            if (op == 0x82) {
                x = (s16)(w[i + 4] >> 16); y = (s16)(w[i + 4] & 0xFFFF);
                x1 = (s16)(w[i + 6] >> 16); y1 = (s16)(w[i + 6] & 0xFFFF); sz = 1;
            } else if (op == 0xA0 || op == 0xA2) {
                x = (s16)(w[i + 5] >> 16) - (s16)(w[i + 3] >> 16);
                y = (s16)(w[i + 5] & 0xFFFF) - (s16)(w[i + 4] >> 16);
                x1 = (s16)(w[i + 5] >> 16) + (s16)(w[i + 3] & 0xFFFF);
                y1 = (s16)(w[i + 5] & 0xFFFF) + (s16)(w[i + 4] & 0xFFFF);
            } else if (op == 0x80) { x = (s16)(w[i + 2] >> 16); y = (s16)(w[i + 2] & 0xFFFF); x1 = x; y1 = y; }
            if (op == 0xA0 && strip) { pg_a0 = w[i]; pg_a1 = w[i + 1]; }
            /* the MENU pop-up over the player / PERFORM screen: menu page look */
            if (op == 0x82 && x == 429 && y == 76 && y1 - y > 200 && ve_blob8 && !PG) pg_pop = 20;
            if (op == 0x82 && x == 429 && PG && y1 - y > 200) pg_pop = 20;
            /* a pass draws the player screen's own buttons (CALL, QUANTIZE) first, then
             * the pop-up over them: buttons and no pop-up = it was closed (ve_flush) */
            if (op == 0x82 && x == 429 && y1 - y > 200) pop_bg = 1;
            if (op == 0x82 && PG && pg_x0 == 429 && x >= 636 && y >= 90 && y < 300 && x1 - x >= 55 && x1 - x < 90 && y1 - y > 40) pop_btn = 1;
            if (in_keep(x, y, x1, y1)) {                 /* left out of the design: stock */
                if (op == 0x82 && in_page(x, y, x1, y1)) pg_pic(&w[i]);
                i += len; continue;
            }
            int moved = 0;
            if (op == 0x82) {
                int ok = 1, nx[4], ny[4];
                for (int k = 0; k < 4 && ok; k++) {
                    nx[k] = (s16)(w[i + 4 + k] >> 16); ny[k] = (s16)(w[i + 4 + k] & 0xFFFF);
                    ok = reloc(&nx[k], &ny[k], k == 1 || k == 2, k >= 2);
                }
                if (ok) {
                    for (int k = 0; k < 4; k++) w[i + 4 + k] = (u32)(nx[k] & 0xFFFF) << 16 | (u32)(ny[k] & 0xFFFF);
                    moved = 1;
                } else if (sz)
                    sample_lit(x, y, (int)(w[i + 2] >> 16), (int)(w[i + 2] & 0xFFFF), src, sstr);
            } else if (op == 0xA0) {
                int ax = (s16)(w[i + 5] >> 16), ay = (s16)(w[i + 5] & 0xFFFF);
                int l0 = (s16)(w[i + 3] >> 16), r0 = (s16)(w[i + 3] & 0xFFFF);
                int u0 = (s16)(w[i + 4] >> 16), d0 = (s16)(w[i + 4] & 0xFFFF);
                int x0 = ax - l0, y0 = ay - u0, x1 = ax + r0, y1 = ay + d0;
                if (reloc(&x0, &y0, 0, 0) && reloc(&x1, &y1, 1, 1)) {
                    w[i + 3] = (u32)(x1 - x0) & 0xFFFF;
                    w[i + 4] = (u32)(y1 - y0) & 0xFFFF;
                    w[i + 5] = (u32)(x0 & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
                    moved = 1;
                }
            }
            if (!moved) {
                for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;
                ve_stripped++;
            }
        }
        i += len;
    }
}

/* stock layer quads (screen coordinates) -> the design's boxes */
static int is_layer(u32 size)
{
    return size == 0x01F8008Fu || size == 0x01F80022u || size == 0x02000005u ||
           size == 0x0008002Bu || size == 0x01F40006u || size == 0x0210003Cu;
}

static int stock_group(u32 size, int x, int y)
{
    if (size == 0x01F8008Fu) return 1;                       /* centre waveform 504x143 */
    if (x >= 100 && x < 640 && y >= 395 && y < 465) return 2;   /* overview family */
    return 0;
}

static void move_layer(volatile u32 *q)
{
    u32 size = q[2];
    int tlx = (s16)(q[4] >> 16), tly = (s16)(q[4] & 0xFFFF);
    int brx = (s16)(q[6] >> 16), bry = (s16)(q[6] & 0xFFFF);
    int g = stock_group(size, tlx, tly);
    if (!g) return;
    /* only an unscaled (stock) quad: the list may survive a frame */
    if (brx - tlx + 1 != (int)(size >> 16) || bry - tly + 1 != (int)(size & 0xFFFF)) return;
    u32 gb = cb + (g == 1 ? HDR(H_WAVE) : HDR(H_OV));
    int nx0 = (s16)R16(gb), ny0 = (s16)R16(gb + 2), nx1 = (s16)R16(gb + 4), ny1 = (s16)R16(gb + 6);
    if (nx1 <= nx0 || ny1 <= ny0) {             /* the design has no such piece */
        for (int k = 0; k < 8; k++) q[k] = 0x08000000u;
        ve_moved++;
        return;
    }
    if (g == 1 && ve_menu) {                    /* the open menu list: stop at its edge */
        u32 ma = menu_at();
        if (ma && MI(ma, 7) > ny0 && MI(ma, 4) > nx0 + 32 && MI(ma, 4) < nx1) {
            int cw = 504 * (MI(ma, 4) - nx0) / (nx1 - nx0);
            q[2] = (u32)cw << 16 | 143u;
            q[4] = (u32)(nx0 & 0xFFFF) << 16 | (u32)(ny0 & 0xFFFF);
            q[5] = (u32)(MI(ma, 4) - 1) << 16 | (u32)(ny0 & 0xFFFF);
            q[6] = (u32)(MI(ma, 4) - 1) << 16 | (u32)(ny1 - 1);
            q[7] = (u32)(nx0 & 0xFFFF) << 16 | (u32)(ny1 - 1);
            ve_moved++;
            return;
        }
    }
    int sx0 = g == 1 ? 116 : 108, sy0 = g == 1 ? 170 : 399, sw = g == 1 ? 504 : 528, sh = g == 1 ? 143 : 60;
    for (int k = 4; k < 8; k++) {
        int x = (s16)(q[k] >> 16), y = (s16)(q[k] & 0xFFFF);
        int X = nx0 + (x - sx0) * (nx1 - nx0) / sw, Y = ny0 + (y - sy0) * (ny1 - ny0) / sh;
        if (k == 5 || k == 6) X = nx0 + (x + 1 - sx0) * (nx1 - nx0) / sw - 1;   /* right edge */
        if (k == 6 || k == 7) Y = ny0 + (y + 1 - sy0) * (ny1 - ny0) / sh - 1;   /* bottom edge */
        q[k] = (u32)(X & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    }
    ve_moved++;
}

/* ================================================== PERFORM tabs + pads -- *
 * The PERFORM design keeps the playing screen and puts a row of tabs and a
 * row of pads under the waveform. Nothing of the deck's PERFORM logic is
 * copied: a touch on one of our pads is handed on as a touch on the STOCK
 * spot of the same button (it_t s*), so the pads / hot cue / Touch FX mods and
 * the firmware work exactly as on the stock screen. 2026-12-13. */
typedef struct {
    u8 tab, kind, idx, fl;                  /* tab 0 = always, 1.. = that tab only */
    s16 x, y, w, h, sx, sy, sw, sh;         /* design spot, stock spot */
    u32 pic[3];                             /* looks: normal, on, alternative */
} __attribute__((packed)) it_t;
enum { K_TAB = 1, K_CUE, K_CUEPG, K_STOCK, K_JUMP, K_JUMPPG, K_KEY, K_STEM,
       K_FXPAD, K_FX, K_FXON, K_FXHOLD, K_FXDEPTH, K_BU, K_BULEN, K_BUGO, K_BUNUM, K_BURAMP, K_FXSAVE, K_FXPRE, K_FXOUT };
#define PSROW (R32(PS_HEAD) == 0x31455250u)
enum { T_CUE = 1, T_LOOP, T_JUMP, T_KEY, T_STEM, T_FX, T_BU };
#define MAXIT 80
enum { PV_PASS = 0, PV_MAP, PV_EAT, PV_NAV };
static u32 pv_ver, pv_drawn[NSLOT], pv_st[NSLOT][MAXIT];
static int pv_h = -1, pv_m, pv_x, pv_y, pv_bx, pv_by, pv_nav;
int ve_fwd[3];
static u32 pv_keys, pv_cb;
u32 ve_loopx, ve_loopn;                     /* RELOOP/EXIT presses: frames to go, count */
u32 ve_pvtaps, ve_pvtab;
static u32 blob_good, tr_lo, tr_hi, tr_y, tr_keep;

/* TOUCH FX open: its panel (12,66)..(788,311) has the middle of the screen,
 * ours is the top bar and everything under the pad row */
#define FX_Y0 fx_y0()
static int fx_y0(void)
{
    u32 p = cb + HDR(H_PANEL);
    return (s16)R16(p + 4u + sizeof(it_t) * R32(p) + 8u);       /* under the top bar */
}
static int fx_y1(void)
{
    u32 p = cb + HDR(H_PANEL);
    return (s16)R16(p + 4u + sizeof(it_t) * R32(p) + 6u);
}

static u32 nitems(void)
{
    u32 p = HDR(H_PANEL), n = p ? R32(cb + p) : 0;
    return n > MAXIT ? MAXIT : n;
}
static const it_t *item(u32 i) { return (const it_t *)(cb + HDR(H_PANEL) + 4u + sizeof(it_t) * i); }

static u32 pv_tab(void)
{
    if (R32(TFX_MODE)) return R32(TFX_MODE) == 2u ? T_BU : T_FX;
    if (pv_loop) return T_LOOP;
    u32 m = R8(PMODE);
    return m == 1 ? T_JUMP : m == 2 ? T_KEY : m >= 3 ? T_STEM : T_CUE;
}

COLD static int tab_there(u32 t)
{
    u32 f = R8(FEATB);
    if ((t == T_JUMP || t == T_KEY || t == T_STEM) && !R32(PADS_HEAD)) return 0;   /* pads mod not in */
    if (t == T_KEY) return !(f & 1u);
    if (t == T_STEM) return !(f & 2u);
    if (t == T_FX) return !(f & 4u) && R32(TFX_HEAD) != 0;
    if (t == T_BU) return !(f & 4u) && R32(TFX_HEAD) != 0 && R32(BU_HEAD) == 0x31505542u;
    return 1;
}

COLD static u32 it_state(u32 i, const it_t *t)       /* 0 normal 1 on 2 alternative 3 not there */
{
    int held = pv_h == (int)i;
    switch (t->kind) {
    case K_TAB:
        if (!tab_there(t->idx)) return 3;
        return t->idx == pv_tab();
    case K_CUE: {
        u32 pg = R8(HCPAGE);
        if (held) return 1;
        return (pg ? R32(HC_RECARM) != 0 : ctl_lit[REC_CTL] != 0) ? 2 : 0;   /* REC armed: red */
    }
    case K_STOCK:
        if (held) return 1;
        if (t->idx == REC_CTL && R8(HCPAGE)) return R32(HC_RECARM) != 0;
        /* the CALL pads are 1/2X and 2X while a loop plays */
        if ((t->idx == 10 || t->idx == 11) && (R32(UNCACHED(LOOPREC)) & 8u)) return 2;
        return t->idx < MAXCTL ? ctl_lit[t->idx] : 0;
    case K_STEM:
        if (!R8(STEMSOK)) return 2;
        return R8(PMASK) >> t->idx & 1u;
    case K_FXPAD: return 0;
    case K_FX: return !(R32(TFX_LIVE) >> t->idx & 1u) ? 2 : R32(TFX_EFF) == t->idx;
    case K_FXON: return R32(TFX_ON) != 0;
    case K_FXHOLD: return R32(TFX_HOLD) != 0;
    case K_FXDEPTH: return 0;
    case K_BU: return R32(BU_SEL) == t->idx;
    case K_BULEN: return R32(BU_LEN) == t->idx;
    case K_BUGO: return R32(TFX_AUTO) ? 2 : (R8(0xAA8D01D9u) & 0x40u) && R32(TFX_ENGINE) >= 2u && R16(0x08D36B3Au) == 9u;
    case K_BUNUM: case K_BURAMP: return 0;
    case K_FXSAVE: return !PSROW ? 3 : R32(PS_SAVE) != 0;
    case K_FXPRE: return !PSROW ? 3 : R32(PS_PLAY) == t->idx + 1u;
    case K_FXOUT: return !PSROW ? 3 : R32(PS_OUT) ? 1 : (R8(0xAA8D01D9u) & 0x40u) && R32(TFX_ENGINE) >= 2u && R16(0x08D36B3Au) == 9u ? 0 : 2;
    }
    return held;
}

/* the keyboard in the look's own style (listview.py keyboard()), where the
 * deck has its keys. A held key = its face in another colour. (#21) */
static void kb_draw(int k)
{
    u32 s = KBKEY, i = s >> 16, pg = s & 1u;
    if (s == kb_st[k]) return;
    kb_st[k] = s;
    draw_pic(kb - cb + R32(kb + 4u * pg), 0, 320);
    if (i > 28u) return;
    const s16 *r = (const s16 *)(kb + 12u + 232u * pg + 8u * i);
    u16 f = R16(kb + 8u), h = R16(kb + 10u);
    for (int y = r[1]; y < r[3]; y++)
        for (int x = r[0]; x < r[2]; x++) if (L[y * S + x] == f) L[y * S + x] = h;
}
static void draw_text(const field_t *f, const now_t *n);
static u32 field_key(const field_t *f, const now_t *n);
/* the crosshair on the XY pad: only its own lines are drawn and erased */
static int fxc[NSLOT][3];                   /* x, y, colour drawn (0 = none) */
static u16 fx_bg;                           /* the pad's own face: not black in every look */
COLD static void cross(const it_t *t, int cx, int cy, u16 c, u16 dot)
{
    int x0 = t->x + 2, y0 = t->y + 2, x1 = t->x + t->w - 1, y1 = t->y + t->h - 1;
    fill_rect(x0, cy, x1, cy + 1, c);
    fill_rect(cx, y0, cx + 1, y1, c);
    int a = cx - 4 < x0 ? x0 : cx - 4, b = cx + 5 > x1 ? x1 : cx + 5;
    int d = cy - 4 < y0 ? y0 : cy - 4, e = cy + 5 > y1 ? y1 : cy + 5;
    fill_rect(a, d, b, e, dot);
}
static int fx_cross(int k, const it_t *t)   /* 1 = something was erased: labels again */
{
    int want = R32(TFX_TOUCHING) || R32(TFX_HOLD), er = 0;
    int cx = t->x + 6 + (int)(R32(TFX_X) & 255u) * (t->w - 12) / 255;
    int cy = t->y + t->h - 6 - (int)(R32(TFX_Y) & 255u) * (t->h - 12) / 255;
    u16 c = R32(TFX_ACTIVE) ? ACC : 0x8C71;
    if (fxc[k][2] && (!want || fxc[k][0] != cx || fxc[k][1] != cy || fxc[k][2] != c)) {
        cross(t, fxc[k][0], fxc[k][1], fx_bg, fx_bg);
        fxc[k][2] = 0; er = 1;
    }
    return er | (want && !fxc[k][2]) << 1;
}
/* BUILD UP's ramp: blocks that fill as the beats go by; was = beats left as last
 * drawn here (0 = all new): then only what changed is painted */
static u32 bu_drawn[NSLOT];
COLD static void bu_ramp(const it_t *t, u32 was)
{
    const u16 *K = (const u16 *)(cb + HDR(H_PANEL) + 4u + sizeof(it_t) * nitems() + 12u);      /* 4 colours, unlit, drop, style */
    u32 b = 8u << (R32(BU_LEN) & 3u), run = R32(TFX_AUTO), left = R32(BU_LEFT), tot = R32(BU_TOTAL), fl = R32(BU_FLASH), st = K[6];
    int n = b > 32u ? 32 : (int)b, W = t->w - 14, H = t->h - 14;
    for (int i = 0; i < n; i++) {
        int x = t->x + 7 + i * W / n, x2 = t->x + 7 + (i + 1) * W / n - (n > 16 ? 3 : 5), h = H / 8 + (H - H / 8) * (i + 1) / n;
        int on = run && (u32)i * tot < (tot - left + 1u) * (u32)n, bef = was && (u32)i * tot < (tot - was + 1u) * (u32)n;
        if (was && on == bef) continue;
        u16 c = fl ? K[5] : on ? K[i * 4 / n] : K[4];
        int bot = t->y + t->h - 7;
        if (st == 3) { int m = (x + x2) / 2; x = m - (n > 16 ? 2 : 4); x2 = m + (n > 16 ? 2 : 4); }      /* thin bars */
        if (st == 1) {                                       /* LCD segments, whole ones only */
            for (int q = 0; (q + 1) * 8 <= h; q++) fill_rect(x, bot - q * 8 - 6, x2, bot - q * 8, c);
            continue;
        }
        if (st == 2) {                                       /* rounded corners */
            fill_rect(x + 2, bot - h, x2 - 2, bot - h + 1, c); fill_rect(x + 1, bot - h + 1, x2 - 1, bot - h + 2, c);
            fill_rect(x + 1, bot - 2, x2 - 1, bot - 1, c); fill_rect(x + 2, bot - 1, x2 - 2, bot, c);
            fill_rect(x, bot - h + 2, x2, bot - 2, c);
        } else fill_rect(x, bot - h, x2, bot, c);
    }
}
COLD static __attribute__((noinline)) void panel_update(int k, const field_t *fs, int nf, const now_t *n)
{
    u32 tab = pv_tab(), nn = nitems(), all = 0;
    ve_pvtab = tab;
    if (pv_drawn[k] != tab + 1u) {              /* another tab: clear the pad row */
        u32 b = cb + HDR(H_PANEL) + 4u + sizeof(it_t) * nn;
        bg_rect((s16)R16(b), (s16)R16(b + 2), (s16)R16(b + 4), (s16)R16(b + 6));
        /* TOUCH FX and BUILD UP share the waveform's place and do not cover the same
         * parts of it (deck 2026-12-29: the build-up's bars between the effects) */
        if (tab >= 6u) for (u32 i = 0; i < nn; i++) {
            const it_t *t = item(i);
            if (t->kind == K_BURAMP) bg_rect(0, t->y, 800, t->y + t->h + 1);
        }
        pv_drawn[k] = tab + 1u;
        all = 1;
    }
    for (u32 i = 0; i < nn; i++) {
        const it_t *t = item(i);
        if (t->tab && t->tab != tab) continue;
        u32 st = it_state(i, t), h = st + 5381u;
        for (int j = 0; j < nf; j++) if (fs[j].tab == i + 1u) h = h * 33u ^ field_key(&fs[j], n);
        int cue = t->kind == K_CUE ? 3 * (int)R8(HCPAGE) + t->idx : -1;
        if (cue > 7 || (cue >= 0 && !set_cue(t->idx))) cue = -1;
        h = h * 33u ^ (u32)(cue + 1);
        if (t->kind == K_FXDEPTH) h = h * 33u ^ R32(TFX_DEPTH);
        if (t->kind == K_BURAMP) h = h * 33u ^ (R32(BU_LEN) | R32(TFX_AUTO) << 4 | (R32(BU_FLASH) != 0) << 5 | R32(BU_MSG) << 6);
        int cr = 0;
        if (t->kind == K_FXPAD) {
            if (all || pv_st[k][i] != h) fxc[k][2] = 0;      /* repainted whole below */
            cr = fx_cross(k, t);
        }
        if (!all && pv_st[k][i] == h) {
            if (t->kind == K_BURAMP && R32(TFX_AUTO) && bu_drawn[k] != R32(BU_LEFT)) {
                bu_ramp(t, bu_drawn[k]); bu_drawn[k] = R32(BU_LEFT);
            }
            if (cr & 1) for (int j = 0; j < nf; j++) if (fs[j].tab == i + 1u) {
                fill_rect(fs[j].bx0, fs[j].by0, fs[j].bx1, fs[j].by1, fx_bg);
                draw_text(&fs[j], n);
            }
            goto crossed;
        }
        pv_st[k][i] = h;
        if (st == 3) { bg_rect(t->x, t->y, t->x + t->w + 1, t->y + t->h + 1); continue; }
        draw_pic(t->pic[st] ? t->pic[st] : t->pic[0], t->x, t->y);
        if (t->kind == K_FXPAD) fx_bg = L[(t->y + t->h / 2) * S + t->x + 5];
        if (cue >= 0) fill_rect(t->x + 5, t->y + 5, t->x + t->w - 4, t->y + 10, MK_COL[cue]);
        if (t->kind == K_FXDEPTH)                /* the slider along the bottom (cdjview.py depth()) */
            fill_rect(t->x + 14, t->y + t->h - 23,
                      t->x + 14 + (int)(R32(TFX_DEPTH) & 255u) * (t->w - 27) / 255, t->y + t->h - 10, ACC);
        if (t->kind == K_BURAMP) { bu_ramp(t, 0); bu_drawn[k] = R32(BU_LEFT); }
        for (int j = 0; j < nf; j++) if (fs[j].tab == i + 1u) draw_text(&fs[j], n);
crossed:
        if (cr & 2) {
            int cx = t->x + 6 + (int)(R32(TFX_X) & 255u) * (t->w - 12) / 255;
            int cy = t->y + t->h - 6 - (int)(R32(TFX_Y) & 255u) * (t->h - 12) / 255;
            u16 c = R32(TFX_ACTIVE) ? ACC : 0x8C71;
            cross(t, cx, cy, c, 0xFFFF);
            fxc[k][0] = cx; fxc[k][1] = cy; fxc[k][2] = c;
        }
    }
}

static int inbox(int x, int y, int bx, int by, int bw, int bh)
{
    return x >= bx && x < bx + bw && y >= by && y < by + bh;
}

static int fwd(int x, int y) { ve_fwd[0] = 1; ve_fwd[1] = x; ve_fwd[2] = y; return 2; }
static int part(int v, int a, int len, int to)      /* 0..to along a design edge, clamped */
{
    v = (v - a) * to / len;
    return v < 0 ? 0 : v > to ? to : v;
}

/* 0 = chain as is, 1 = consumed, 2 = chain with ve_fwd */
/* key table byte + bit of touch zones 0..7 (their stock handlers) */
static const u8 NAVK[8][2] = {{103, 8}, {103, 4}, {103, 2}, {103, 1}, {102, 8}, {102, 16}, {103, 128}, {103, 64}};
static void nav_key(int z) { R8(pv_keys + NAVK[z][0]) = (u8)(R8(pv_keys + NAVK[z][0]) | NAVK[z][1]); }

/* INFO / MENU from PERFORM: the stock PERFORM screen has no top bar, and
 * these two keys open a pop-up there that the deck cannot draw (its waveform
 * strip stays on top) or do nothing. So leave PERFORM first (its own key),
 * then press the key on the player screen, for as long as the finger is
 * down (held MENU = UTILITY, held INFO = LINK INFO). */
static int nx_key, nx_n, nx_t, nx_out;
u32 ve_navx;
COLD static void nav_exit(int down)
{
    if (!nx_key) return;
    if (!nx_out && R32(MODEW) == 7u) {
        nav_key(4);
        if (++nx_t > 900) nx_key = 0;                   /* never left: give up */
        return;
    }
    if (!nx_out) { nx_out = 1; nx_n = 0; }
    if (++nx_n < 8) return;                             /* PERFORM key up first */
    nav_key(nx_key);
    if (nx_n >= 16 && !down) nx_key = 0;
}

/* a soft press on the real panel: the first readings land beside the pad, or far
 * off, before the finger settles (#22: slow presses did nothing). The pad is
 * looked for again until SOFT_MS, and movement in the first SETTLE_MS is not
 * a swipe. */
#define SOFT_MS 400u
#define SETTLE_MS 35u                  /* two readings: longer eats a quick flick */
static u32 pv_t, pv_soft;
COLD static int perf_touch(int down, int fresh, int x, int y)
{
    if (!down) {
        int m = pv_m;
        pv_m = PV_PASS; pv_h = -1;
        return m >= PV_EAT;
    }
    u32 ms = R32(UNCACHED(SYSMS));
    if (fresh) { pv_t = ms; pv_soft = 1; }
    if (fresh || (pv_m == PV_EAT && pv_soft && ms - pv_t < SOFT_MS)) {
        pv_m = PV_EAT; pv_h = -1; pv_cb = cb;
        pv_x = x; pv_y = y;
        u32 n = nctl(), tab = pv_tab(), nn = nitems();
        for (u32 i = 0; i < n; i++) {
            const ctl_t *c = ctl(i);
            if (c->zone > 40 || (c->pad & 1) || off_ctl(c) || !inbox(x, y, c->dx, c->dy, c->dw, c->dh)) continue;
            /* the stock hit tester ignores BROWSE..MENU and the source buttons
             * while PERFORM is open: press their keys ourselves */
            if (c->zone < 8 && c->zone != 4) {
                pv_m = PV_NAV; pv_nav = c->zone;
                if (c->zone == 2 || c->zone == 3) { nx_key = c->zone; nx_out = nx_n = nx_t = 0; ve_navx++; }
                break;
            }
            pv_m = PV_PASS;
            return 0;
        }
        for (u32 i = 0; i < nn && pv_m == PV_EAT; i++) {
            const it_t *t = item(i);
            if ((t->tab && t->tab != tab) || !inbox(x, y, t->x - 2, t->y - 2, t->w + 5, t->h + 5)) continue;
            pv_soft = 0; pv_t = ms;
            if (it_state(i, t) == 3) break;
            ve_pvtaps++;
            pv_h = (int)i;
            if (t->kind == K_TAB) {
                if (t->idx == T_LOOP) {
                    pv_loop = 1;
                    if (tab != T_FX && tab != T_BU) break;      /* TOUCH FX / BUILD UP open: tap its tab = close */
                    pv_m = PV_MAP; pv_bx = 62; pv_by = tab == T_BU ? 224 : (R8(FEATB) & 1u) ? 269 : 299;
                    break;
                }
                int was = (int)pv_loop;
                pv_loop = 0;
                /* back from BEAT LOOP: the mods are already on that tab (a
                 * second tap there would turn the page) */
                if (was && t->idx == pv_tab()) break;
            }
            /* a lit loop pad: the stock deck ignores the tap and wants
             * RELOOP/EXIT. Press that instead (a loop in SLIP ends by itself). */
            if (t->kind == K_STOCK && t->tab == T_LOOP && t->idx >= 2 && t->idx <= 7 &&
                ctl_lit[t->idx] && R32(0x0B6C3E4Cu) != 1u) {
                pv_h = -1;                      /* stays PV_EAT */
                ve_loopx = 1; ve_loopn++;
                break;
            }
            pv_m = PV_MAP;
            pv_bx = t->sx + (x - t->x) * t->sw / (t->w + 1);
            pv_by = t->sy + (y - t->y) * t->sh / (t->h + 1);
            if (pv_bx < t->sx) pv_bx = t->sx;
            if (pv_bx >= t->sx + t->sw) pv_bx = t->sx + t->sw - 1;
            if (pv_by < t->sy) pv_by = t->sy;
            if (pv_by >= t->sy + t->sh) pv_by = t->sy + t->sh - 1;
            if (t->idx == T_FX && t->kind == K_TAB && (R8(FEATB) & 1u)) pv_by -= 30;   /* its tab moves up */
            break;
        }
    }
    if (pv_m == PV_NAV) {
        if (R32(MODEW) == 7u && pv_nav != 2 && pv_nav != 3) nav_key(pv_nav);
        return 1;
    }
    if (pv_m == PV_MAP) {
        if (pv_cb != cb) return 1;              /* the screen changed under the finger */
        const it_t *t = pv_h >= 0 ? item((u32)pv_h) : 0;
        /* XY pad and depth follow the finger (tfx.c PAD_* / DF_*) */
        if (t && t->kind == K_FXPAD)
            return fwd(117 + part(x, t->x + 6, t->w - 12, 497), 71 + part(y, t->y + 6, t->h - 12, PSROW ? 175 : 223));
        if (t && t->kind == K_FXDEPTH)
            return fwd(58, 204 - part(x, t->x + 14, t->w - 27, 112));
        if (t && (t->kind >= K_FX || t->kind == K_TAB || t->kind == K_CUEPG || t->kind == K_JUMPPG)) return fwd(pv_bx, pv_by);
        if (ms - pv_t < SETTLE_MS) { pv_x = x; pv_y = y; }
        return fwd(pv_bx + x - pv_x, pv_by + y - pv_y);      /* swipes still page */
    }
    return pv_m == PV_EAT;
}

/* The installer sends the two screens packed (tools/viewengine/lz.py) and
 * the deck unpacks each one once, in its display task: a third of the bytes
 * over the cable / on the stick. ve_lz[k] = {packed at, packed size, goes
 * to, room there, size, sum}; [0] -> ve_blob, [1] -> ve_blob7. A wrong
 * byte anywhere = the screen stays off (the deck's own screen shows). */
u32 ve_lz[4][6], ve_lz_bad, ve_lz_done;
char ve_name[16];
static int lz_one(u32 k)
{
    u32 *z = ve_lz[k];
    u32 src = z[0], n = z[1], dst = z[2], room = z[3], want = z[4], i = 0, o = 0, sum = 5381u;
    z[0] = 0;
    if ((dst & 3) || want > room || !ok_ptr(src & ~3u, n) || !ok_ptr(dst, room)) return 0;
    const u8 *s = (const u8 *)src;
    u8 *d = (u8 *)dst;
    while (i < n) {
        u32 c = s[i++], len;
        if (c < 128) {
            len = c + 1;
            if (i + len > n || o + len > want) return 0;
            while (len--) d[o++] = s[i++];
        } else {
            if (i + 2 > n) return 0;
            u32 back = s[i] | (u32)s[i + 1] << 8;
            i += 2; len = (c & 127) + 4;
            if (!back || back > o || o + len > want) return 0;
            while (len--) { d[o] = d[o - back]; o++; }
        }
    }
    if (o != want) return 0;
    for (i = 0; i < want; i++) sum = sum * 33u + d[i];
    return sum == z[5];
}
static void zones(int on);
COLD static void unpack_screens(void)
{
    /* Another look is still on: let go of it while its lists are whole. With
     * cb = 0 zones(0) read them at address 0. The emulator has zeros there; with
     * anything else it freezes at every change from one look to another, which
     * is what real decks did (2026-12-23). */
    if (ve_zones_on) zones(0);
    if (R32(LF_HEAD) == 0x31464B4Cu) ((void (*)(int))R32(LF_HEAD + 4u))(0);     /* its letters too */
    blob_good = 0;
    for (u32 k = 0; k < 4; k++) {
        if (!ve_lz[k][0]) continue;
        u32 dst = ve_lz[k][2];
        if (lz_one(k)) { if (k == 3) ; else if (k == 2) ve_blob8 = dst; else if (k) ve_blob7 = dst; else ve_blob = dst; ve_lz_done++; }
        else ve_lz_bad++;
    }
    cb = 0; rg_valid = 0;                       /* (the packed data went through the waveform buffer) */
    if ((ve_on & 3u) == 2u) ve_on = ve_lz_bad == ve_on >> 2;       /* a look from the stick: on if all four are good */
}

static u32 design(void)                     /* the design the deck's screen calls for, 0 = none */
{
    /* TOUCH DISPLAY CALIBRATION uses the whole screen, the keyboard the lower
     * part: the deck's own then (#22, #21), unless the design has a keyboard */
    if (ve_on != 1u || R8(MSOFF) || R32(MODEW + 0x80u)) return 0;
    if (KBUP && !(ve_blob8 && R16(ve_blob8 + R32(ve_blob8 + 4u) + 22u))) return 0;
    u32 mw = R32(MODEW);
    if (ve_blob8 && ((mw >= 2u && mw <= 4u) || mw == 6u)) return ve_blob8;
    if (ve_blob8 && pg_pop && (mw == 1u || mw == 7u)) return ve_blob8;
    if (mw == 1u) return ve_blob;
    if (mw == 7u) return ve_blob7;
    return 0;
}
static u8 hid_drawn[NSLOT];                     /* MSHIDE as this layer was drawn: a change = all of it again */
/* the live values that changed since this layer was drawn last */
COLD static __attribute__((noinline)) void fields_update(int k, const field_t *fs, int nf, const now_t *n)
{
    for (int i = 0; i < nf; i++) {
        if (fs[i].tab) continue;                /* a pad's text: panel_update */
        if (pv_fx && fs[i].by1 > FX_Y0 && fs[i].by0 < fx_y1()) continue;
        if (field_hid(&fs[i]) || fs[i].by0 < (int)pg_cover || (kb && fs[i].by1 > 320) || (fs[i].kind == 3 && pg_cover)) continue;
        const field_t *f = &fs[i];
        int g = gone(f);
        u32 h = g ? 0xFFFFFFFEu : field_key(f, n);
        if (h == lay_last[k][i]) continue;
        if (g) put_away(f);
        else draw_field(f, n);
        lay_last[k][i] = h;
        ve_fields++;
    }
}

static int active(void) { return cb && design() == cb && blob_ok(); }
static void zones(int on);
COLD static void use_design(void)                /* display flush only */
{
    static u32 was_pop;
    u32 d = design(), pop = R32(MODEW) == 1u || R32(MODEW) == 7u;
    if (!d || (d == cb && (!PG || pop == was_pop))) return;              /* no screen of ours now: keep the last one, active() is 0 */
    if (d & 3u || R32(d) != 0x31304556u) return;
    if (ve_zones_on) zones(0);              /* with the old design's lists */
    cb = d; was_pop = pop;                  /* the pop-up and a page share one design, not one box */
    pg_set();
    for (int k = 0; k < NSLOT; k++) lay_drawn[k] = 0;
    rg_valid = 0; mk_hash = 0; ve_menu = 0; menu_close = 0;
    tr_hi = tr_lo = 0;
    for (u32 i = 0; i < MAXCTL; i++) {
        lit_acc[i] = 0;
        ctl_lit[i] = i < nctl() && ctl(i)->zone < 40 && ctl(i)->zone != 7 ? zlit[ctl(i)->zone] : 0;
    }
    pv_ver++;
}

/* called once per TEXT PIXEL (tens of thousands a frame): no blob check and
 * no division here. blob_good is refreshed by every flush; the row of the
 * last pixel is remembered (2026-12-13: was 20 % of the whole frame). */

static int keep_any(int y)
{
    u32 m = HDR(H_MISC);
    if (pg_x1 && y >= pg_y0 && y < pg_y1) return 1;
    if (!m) return 0;
    u32 n = R32(cb + m);
    for (u32 i = 0; i < n && i < 32; i++) {
        u32 e = cb + m + 4u + 8u * i;
        int ky = (s16)R16(e + 2), kh = (s16)R16(e + 6);
        if (y >= ky && y <= ky + kh) return 1;
    }
    return 0;
}

/* text in the content box: on the highlighted row the look's own ink, and
 * black text (made for white cards) turns light on a dark background.
 * 0 = as it is, 2 = draw in ve_txtcol */
u32 ve_txtcol;
static int pg_ink(u32 dst, u32 col)
{
    u16 b = R16(UNCACHED(dst));
    u32 c;
    u32 r = col & 0xFFu, g = col >> 8 & 0xFFu, bl = col >> 16 & 0xFFu;
    int grey = r > 70u && r < 205u && g > 70u && g < 205u && bl > 70u && bl < 205u;
    if (grey && b != PGC(C_CUR)) return 0;              /* switched-off entries stay dim */
    if (b == PGC(C_CUR)) c = grey ? blend(b, PGC(C_CURINK), 2) : PGC(C_CURINK);
    else if (r < 80u && g < 80u && bl < 80u && dark(b)) c = PGC(C_INK);
    else if (r >= 205u && g >= 205u && bl >= 205u && dark(PGC(C_INK)) && (b >> 11) > 15u && (b >> 6 & 31u) > 15u) c = PGC(C_INK);   /* a light design */
    else return 0;
    ve_txtcol = (c >> 11) * 255u / 31u | (c >> 5 & 63u) * 255u / 63u << 8 | (c & 31u) * 255u / 31u << 16 | (col & 0xFF000000u);
    return 2;
}

int ve_txt_c(u32 dst, u32 col)
{
    if (!blob_good || design() != cb) return 0;
    u32 d = dst & 0x1FFFFFFFu;
    if (d >= tr_lo && d < tr_hi) {
        if (tr_keep) {
            int x = (int)((d - tr_lo) >> 1);
            if (in_page(x, (int)tr_y, x, (int)tr_y)) return pg_ink(dst, col);
            if (in_keep(x, (int)tr_y, x, (int)tr_y)) return 0;
        }
        ve_txtskip++;
        return 1;
    }
    for (int k = 0; k < NSLOT; k++) {
        u32 a = lay_addr[k] & 0x1FFFFFFFu;
        u32 st = S >= 800 ? (u32)S : 800u;
        if (a && d >= a && d < a + st * 480u * 2u) {           /* (message windows live right after the layer) */
            u32 o = (d - a) >> 1;
            int x = (int)(o % st), y = (int)(o / st);
            tr_lo = a + 2u * st * (u32)y; tr_hi = tr_lo + 2u * st;
            tr_y = (u32)y; tr_keep = (u32)keep_any(y);
            /* the stock title is being drawn. Not the heading of a MENU pop-up over the
             * player screen (LOAD PREVIOUS TRACK, GRID ADJUST): it stayed up as the
             * song's name (random test, 2026-12-29). The pop-up starts at x 429; its
             * flag 0x0BA371E4 is no help, the heading can come after it went out. */
            if (R32(MODEW) == 1u && y >= 78 && y < 108 && x >= 100 && x < 425) {
                int i = 0;
                while (i < 47 && (wt[i] = R16(KEYSTR + 2u * (u32)i)) != 0) i++;
                wt[i] = 0;
                wt_trk = R32(UNCACHED(0x09D246D0u));
            }
            if (R32(MODEW) == 1u && y >= 78 && y < 108 && x >= 645 && x < 790) {  /* its key, right of the title */
                char t[5];
                if (key_now(t)) {
                    for (int i = 0; i < 4; i++) kt[i] = t[i];
                    kt_trk = R32(UNCACHED(0x09D246D0u));
                }
            }
            if (in_page(x, y, x, y)) return pg_ink(dst, col);
            if (in_keep(x, y, x, y)) return 0;             /* a stock button's caption */
            ve_txtskip++;
            return 1;
        }
    }
    if (PG && R16(UNCACHED(dst)) == 0xF81Fu) {      /* a long name scrolling on the highlighted row: own see-through strip */
        R16(UNCACHED(dst)) = PGC(C_CUR);            /* smooth edges against the highlight, not against the key pink */
        return pg_ink(dst, col);
    }
    if ((col & 0xFFFFFFu) == 0xFFu) { ve_txtcol = (col & 0xFF000000u) | 0x484CEBu; return 2; }   /* the red line */
    return 0;
}

void ve_flush(u32 dev, u32 req)
{
    (void)dev;
    if ((ve_lz[0][0] | ve_lz[1][0] | ve_lz[2][0] | ve_lz[3][0]) || (ve_on & 3u) == 2u) unpack_screens();
    use_design();
    {   /* colours + letters for the TRACK FILTER screen (tools/trackfilter/tfs.c) */
        u32 pg = ve_blob8 ? R32(ve_blob8 + 4u) : 0, on = ve_on == 1u && !R8(MSOFF) && pg > 64u;
        R32(SKIN + 4u) = ve_blob8 + pg + 8u;
        R32(SKIN + 8u) = R32(LF_HEAD) == 0x31464B4Cu && R32(LF_HEAD + 0x1000u) == 0x3144464Cu ? LF_HEAD + 0x1000u : 0;
        R32(SKIN) = on ? 0x314E4B53u : 0;
        /* its screen open: the top 320 lines (with a keypad: all) are its */
        u32 cv = cb && PG && R32(MODEW) == 2u && R32(TFS_MODE) ? R32(TFS_EDIT) ? 480u : 320u : 0;
        u32 kn = cb && PG && KBUP ? PG + R16(PG + 22u) : 0;
        if (cv != pg_cover || kn != kb) { pg_cover = cv; kb = kn; for (int k = 0; k < NSLOT; k++) lay_drawn[k] = 0; }
    }
    if (R32(LF_HEAD) == 0x31464B4Cu) ((void (*)(int))R32(LF_HEAD + 4u))(ve_on == 1u && !R8(MSOFF) && ve_blob8);   /* the look's letters */
    blob_good = (u32)blob_ok();
    {
        u32 fx = blob_good && HDR(H_PANEL) && R32(TFX_MODE) != 0;      /* XY pad over the waveform */
        if (fx != pv_fx) {
            pv_fx = fx;
            for (int k = 0; k < NSLOT; k++) lay_drawn[k] = 0;
            rg_valid = 0;
        }
    }
    R32(VE_OWN7) = active() ? R32(MODEW) == 7u ? 0x56453037u : 0x56453031u : 0;   /* other mods: don't paint */
    if (!active()) {
        tr_hi = tr_lo = 0;
        if (cb && !blob_ok()) ve_bad++;
        if (ve_zones_on) zones(0);
        mk_hash = 0;
        ve_menu = 0; menu_close = 0;
        for (int k = 0; k < NSLOT; k++) lay_drawn[k] = 0;   /* repaint on return */
        return;
    }
    const u32 *w = (const u32 *)R32(req);
    if (!w) return;
    int present = w[13] == 0x4C && w[16] == 0x58 && (w[27] >> 24) == 0x82 && w[29] == 0x032001E0u;
    if (!present) {
        /* lists drawing into the 800-px UI layer: every draw command off.
         * Every other list (the live layers' own presents): only their
         * stock layer quad is moved into the design */
#ifdef VE_DBG
        {
            static u32 nd;
            extern u32 ve_dbg[64];
            u32 sig = R32(req + 24) << 16 | R32(req + 28);
            int seen = 0;
            for (u32 i = 0; i < nd && i < 16; i++) if (ve_dbg[i * 4] == sig) seen = 1;
            if (!seen && nd < 15) { ve_dbg[nd * 4] = sig; ve_dbg[nd * 4 + 1] = R32(req + 16) << 16 | R32(req + 20);
                                    ve_dbg[nd * 4 + 2] = R32(req + 32); ve_dbg[nd * 4 + 3] = R32(req); nd++; }
        }
#endif
        strip_all(req, R32(req + 32) == 1600u);
        return;
    }
#ifdef VE_DBG
    {
        extern u32 ve_dbg[64];
        u32 l = R32(req), end = R32(req - 4);
        (void)l; (void)end;
    }
#endif
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    u32 la = w[14];
    if ((la & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    if (pop_btn && !pop_bg && pg_pop && PG && pg_x0 == 429) { pg_pop = 0; use_design(); }   /* MENU pressed again (deck, 2026-12-14) */
    pop_btn = pop_bg = 0;
    L = (u16 *)UNCACHED(la);
    S = stride;
    int k = lay_addr[0] == la ? 0 : lay_addr[1] == la ? 1 : -1;
    if (k < 0) {
        tr_hi = tr_lo = 0;
        k = lay_addr[0] == 0 ? 0 : lay_addr[1] == 0 ? 1 : 1 - lay_k;
        lay_addr[k] = la;
        lay_drawn[k] = 0;
    }
    lay_k = k;
    track_update();
    {   /* WAVEFORM COLOR as it can be drawn now (wm) */
        u32 mo = R8(MODEB) > 1u || old_copy || !link_there() ? 0u : R8(MODEB) ? 1u : 2u;
        if (mo != wm) { wm = mo; ve_trk_ver++; }
    }
    art_update();
    tap_master(R32(UNCACHED(SYSMS)));
    zones(1);
    now(&N);
    const field_t *fs = (const field_t *)(cb + HDR(H_FIELDS));
    int nf = (int)HDR(H_NF);
    if (hid_drawn[k] != R8(MSHIDE)) { hid_drawn[k] = R8(MSHIDE); lay_drawn[k] = 0; }
    if (!lay_drawn[k]) {
        if (pg_cover < 480u) bg_rect(0, (int)pg_cover, 800, 480);
        if (pv_fx) fill_rect(0, FX_Y0, 800, fx_y1(), (u16)HDR(H_BG565));      /* the page's own colour */
        lay_drawn[k] = 1;
        for (int i = 0; i < nf; i++) lay_last[k][i] = ~0u;
        ov_ver[k] = 0; kb_st[k] = ~0u;
        for (int i = 0; i < MAXCTL; i++) lit_drawn[k][i] = 0;
        menu_drawn[k] = 0;
        pv_drawn[k] = 0;
        ve_full++;
    }
    if (pg_pop && !--pg_pop && (R32(MODEW) == 1u || R32(MODEW) == 7u)) return;   /* pop-up gone */
    if (pg_x1 && !pg_cover) { pg_lines(); pg_icons(); }
    else pg_ni = 0;
    if (menu_close && !t_prev) { ve_menu = 0; menu_close = 0; zones_menu(); }
    {
        u32 ma = menu_at();
        if (ma && menu_drawn[k] != ve_menu + 1u) {
            if (ve_menu) {
                menu_pic(ma);
                u32 nn = nctl();
                for (u32 j = 0; j < nn; j++) if (ctl(j)->pad & 1) lit_drawn[k][j] = 1;
            } else {
                bg_rect(MI(ma, 4), MI(ma, 5), MI(ma, 6) + 1, MI(ma, 7) + 1);
                for (int i = 0; i < nf; i++) lay_last[k][i] = ~0u;   /* what was under it comes back */
                for (int i = 0; i < MAXCTL; i++) lit_drawn[k][i] = 0;
                ov_ver[k] = 0;
                pv_drawn[k] = 0;
            }
            menu_drawn[k] = ve_menu + 1u;
        }
    }
    if (pg_cover >= 480u) return;
    lit_update(k);
    if (warn_line) warn_line--;
    if (kb) kb_draw(k);
    else if (ov_ok()) ov_update(k, &N);
    if (HDR(H_PANEL)) panel_update(k, fs, nf, &N);
    fields_update(k, fs, nf, &N);
    ve_draws++;
}

/* hit-tester hook (pool 0x08D5278C): the menu icon opens / closes the row;
 * a tap outside an open row closes it (swallowed); a tap on a row button
 * goes to the deck and the row closes after the finger lifts. 1 = consumed */
COLD int ve_touch_c(int down, int x, int y, u32 keys)
{
    pv_keys = (keys & 0x1FFFFFFFu) >= 0x08000000u ? keys : 0x0B6C7A28u;
    int fresh;
    if (ve_loopx) {                             /* key byte 86 bit 0x10, as in touchfx/tfx.c */
        R8(pv_keys + 86u) = (u8)(R8(pv_keys + 86u) | 0x10u);
        if (++ve_loopx > 4) ve_loopx = 0;
    }
    if (x <= 0 && y <= 0) down = 0;             /* MASTER TEMPO / SYNC / MASTER keys, no finger */
    nav_exit(down);
    fresh = down && !t_prev;
    t_prev = down != 0;
    if (pv_m >= PV_EAT) return perf_touch(down, 0, x, y);   /* held since the press */
    if (!active()) { t_swallow = 0; pv_m = 0; pv_h = -1; return 0; }
    u32 ma = menu_at();
    if (!ma) return HDR(H_PANEL) ? perf_touch(down, fresh, x, y) : 0;
    if (fresh) {
        t_swallow = 0;
        if (x >= MI(ma, 0) && x < MI(ma, 2) && y >= MI(ma, 1) && y < MI(ma, 3)) {
            ve_menu = !ve_menu; ve_menu_taps++;
            zones_menu();
            t_swallow = 1;
        } else if (ve_menu) {
            if (x >= MI(ma, 4) && x < MI(ma, 6) && y >= MI(ma, 5) && y < MI(ma, 7))
            {
                menu_close = 1;                     /* a button: the deck handles it */
                for (u32 i = 0, nc = nctl(); HDR(H_PANEL) && i < nc; i++) {
                    const ctl_t *c = ctl(i);        /* PERFORM: source buttons need their handler run */
                    if ((c->pad & 1) && c->zone < 8 && inbox(x, y, c->dx, c->dy, c->dw, c->dh)) {
                        pv_m = PV_NAV; pv_nav = c->zone;
                        if (R32(MODEW) == 7u && (c->zone == 2 || c->zone == 3)) { nx_key = c->zone; nx_out = nx_n = nx_t = 0; ve_navx++; }
                        return 1;
                    }
                }
            }
            else { ve_menu = 0; zones_menu(); t_swallow = 1; }
        }
    }
    if (t_swallow) {
        if (!down) t_swallow = 0;
        return 1;
    }
    return HDR(H_PANEL) && !ve_menu ? perf_touch(down, fresh, x, y) : 0;
}

/* stock centre-waveform painter (pool 0x08DC4A6C -> 0x08DC39B6, its only
 * caller). While our screen draws its own waveform the stock picture is never
 * seen, yet it cost a third of every frame. Keep only what the caller relies
 * on: lock the layer and release it, so its present list still goes out
 * (present_ring points that list at our ring). 1 = done, 0 = paint as stock. */
u32 ve_paintskip;
int ve_paint_c(void)
{
    if (!blob_good || !active() || !rg_valid || !(wave_ok() || pv_fx)) return 0;
    u32 lay = R32(0x0E736160u), st = 0, surf = 0;
    ((void (*)(u32, u32 *, u32 *))0x08C2C8E4u)(lay, &surf, &st);
    ((void (*)(u32))0x08C2C984u)(lay);
    ve_paintskip++;
    return 1;
}
