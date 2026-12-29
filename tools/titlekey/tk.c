/* tk.c -- the loaded track's KEY in the main-screen title bar (1.4).
 *
 * The stock title bar (y 79..102) already shows the analysed key after its
 * key icon ("F#m"). While a real-time key shift is live we replace that text
 * with the SHIFTED key plus the offset ("G#m +2") on every full-screen UI
 * flush (main screen only, MODS on); unshifted = stock untouched.
 * KEYSTR is the title widget's shared text buffer: the stock draw writes the
 * title, then the key, so it ends on the key only for a track with a key --
 * hence the strict "exactly a key" parse (a title never passes).
 * Key text: the deck's own string for the loaded track (UTF-16 at
 * KEYSTR; musical "F#m"/"Bb" or Camelot "11A" -- shown in the same style).
 * Background under our text is restored each frame from the clean right
 * end of the bar (same dither parity), so the text never smears.
 * Layer writes through the uncached P2 alias (the 2D engine reads RAM). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#include "tk_glyphs.h"

#define MODEW  0x0BA371D4u
#define KEYSTR 0x09D30430u
#ifndef MSOFF
#define MSOFF  0x081DBDF1u
#endif
#ifndef RTKEY
#define RTKEY  0x081DD9C4u      /* perform_pads: i8 semitones */
#endif
#define RTMODE (RTKEY + 1)      /* 1 = real-time key shift panel live */

#define BAR_Y0 80
#define BAR_Y1 101
#define TX0    670              /* stock key text starts here */
#define TX1    776              /* text must end before the clean sample */
#define SAMPX  778              /* clean bar background (dither parity kept) */
#define TY     (81 - G_CAP)     /* stock cap top row */
#define ICONX  650             /* top edge of the key icon (layer) */
#define ICONY  82

u32 tk_mode = 1;                /* 0 = off (UTILITY / tests) */

/* ---- double-tap MASTER TEMPO -> PERFORM, KEY SHIFT tab (1.4) ----
 * Two MASTER TEMPO toggles within DT_MS (the user's own double tap, so MT
 * ends where it was) on the main or PERFORM screen: press PERFORM if it is
 * not up, then the KEY SHIFT tab. The presses go through the normal touch
 * path (our touch hook sits in front of the pads'), exactly like a finger. */
#define MTW     0x0B6C4308u     /* MASTER TEMPO 1 = on */
#define SYS_MS  0x0B704A80u     /* 1 ms system clock */
#ifndef FEATB
#define FEATB   0x081DD9BFu     /* perform_pads: bit 0 = KEY SHIFT tab hidden */
#endif
#define DT_MS   600u
#define PERF_X  709
#define PERF_Y  37
#define KS_X    62              /* KEY SHIFT tab (pads TAB_Y[2] 262..275) */
#define KS_Y    268
u32 tk_fwd[3];                  /* injected touch: down, x, y */
u32 tk_dt;                      /* double taps seen (diagnostic) */
static u8 dt_mt, dt_init, dt_step;   /* 0 idle 1 PERFORM 2 wait 3 tab 4/5 delay */
static u32 dt_t1, dt_t0, dt_frames;
static int dt_x, dt_y;
u32 tk_draws;                   /* frames drawn (diagnostic) */
u32 tk_last;

static const char nl[13] = "CCDDEFFGGAAB";   /* name letter; sharp if 0x54A bit */

static int tonic(char c, char acc)
{
    static const signed char base[7] = {9, 11, 0, 2, 4, 5, 7};   /* A..G */
    if (c < 'A' || c > 'G') return -1;
    int t = base[c - 'A'];
    if (acc == '#') t++;
    else if (acc == 'b') t--;
    return (t + 12) % 12;
}

/* key string -> text (shifted by k semitones). 0 = nothing to show */
static int key_text(char *out, int k)
{
    char s[8]; int n = 0;
    for (; n < 6; n++) {
        u16 c = R16(KEYSTR + 2 * n);
        if (!c) break;
        if (c > 0x7F) return 0;
        s[n] = (char)c;
    }
    s[n] = 0;
    if (!n) return 0;
    int o = 0;
    if (s[0] >= '0' && s[0] <= '9') {                  /* Camelot "11A" */
        int num = s[0] - '0', i = 1;
        if (s[1] >= '0' && s[1] <= '9') { num = num * 10 + s[1] - '0'; i = 2; }
        char l = s[i];
        if (num < 1 || num > 12 || (l != 'A' && l != 'B') || s[i + 1]) return 0;
        num = ((num - 1 + 7 * (k + 120)) % 12) + 1;
        if (num >= 10) out[o++] = '1';
        out[o++] = (char)('0' + num % 10);
        out[o++] = l;
    } else {
        int acc = (s[1] == '#' || s[1] == 'b') ? s[1] : 0;
        int t = tonic(s[0], (char)acc);
        if (t < 0) return 0;
        int i = acc ? 2 : 1, minor = s[i] == 'm';
        if (s[i + minor]) return 0;          /* must be exactly a key */
        int q = (t + k + 120) % 12;
        out[o++] = nl[q];
        if (0x54A >> q & 1) out[o++] = '#';
        if (minor) out[o++] = 'm';
    }
    if (k) {
        out[o++] = ' ';
        out[o++] = k > 0 ? '+' : '-';
        int a = k > 0 ? k : -k;
        if (a >= 10) out[o++] = '1';
        out[o++] = (char)('0' + a % 10);
    }
    out[o] = 0;
    return o;
}

static int glyph(char c)
{
    for (int i = 0; g_chars[i]; i++) if (g_chars[i] == c) return i;
    return -1;
}

static void draw(u16 *lay, int stride, const char *t)
{
    for (int y = BAR_Y0; y <= BAR_Y1; y++) {           /* clean background */
        u16 *row = lay + y * stride;
        for (int x = TX0; x < TX1; x++) row[x] = row[SAMPX + ((x - SAMPX) & 1)];
    }
    int x = TX0;
    for (; *t; t++) {
        int g = glyph(*t);
        if (g < 0) continue;
        int w = g_w[g];
        if (x + w > TX1) break;
        u32 off = g_off[g];
        for (int y = 0; y < G_H; y++) {
            u16 *row = lay + (TY + y) * stride + x;
            for (int i = 0; i < w; i++) {
                u32 p = off + (u32)y * w + i;
                if (g_b[p >> 3] >> (p & 7) & 1) row[i] = 0xFFFFu;
            }
        }
        x += w;
    }
}

static void dt_flush(void)
{
    u32 now = R32(SYS_MS), mw = R32(MODEW);
    u8 mt = R8(MTW) == 1;
    if (!dt_init) { dt_mt = mt; dt_init = 1; return; }
    if (tk_mode == 2) { tk_mode = 1; dt_step = mw == 7 ? 3 : 1; dt_frames = 0; dt_t0 = now; }  /* test */
    if (mt != dt_mt) {                       /* an MT toggle */
        dt_mt = mt;
        if (dt_t1 && now - dt_t1 < DT_MS && !dt_step && (mw == 1 || mw == 7)) {
            tk_dt++; dt_t1 = 0;
            dt_step = mw == 7 ? 5 : 4; dt_t0 = now; dt_frames = 0;
        } else {
            dt_t1 = now;
        }
    }
    /* the second MT press may still be held: the deck ignores a touch
     * during it, so press only after the button is back up */
    if ((dt_step == 4 || dt_step == 5) && now - dt_t0 > 350) {
        dt_step = dt_step == 4 ? 1 : 3; dt_frames = 0;
    }
    if (dt_step == 2) {                      /* PERFORM pressed: wait for it */
        if (mw == 7 && now - dt_t0 > 300) { dt_step = 3; dt_frames = 0; }
        else if (now - dt_t0 > 2500) dt_step = 0;
    }
}

/* touch hook: inject the presses (15 frames down = a real tap, then lift) */
u32 tk_seen[16];                 /* diagnostic: distinct real touches */
u32 tk_nseen, tk_calls;
u32 tk_touch(u32 down, u32 x, u32 y)
{
    tk_calls++;
    {
        u32 v = down << 24 | (x & 0xFFF) << 12 | (y & 0xFFF);
        if (tk_nseen < 16 && (!tk_nseen || tk_seen[tk_nseen - 1] != v)) tk_seen[tk_nseen++] = v;
    }
    if (dt_step == 1 || dt_step == 3) {
        if (dt_step == 3 && (R8(FEATB) & 1)) { dt_step = 0; return 0; }
        dt_x = dt_step == 1 ? PERF_X : KS_X; dt_y = dt_step == 1 ? PERF_Y : KS_Y;
        if (dt_frames++ < 15) {
            tk_fwd[0] = 1; tk_fwd[1] = (u32)dt_x; tk_fwd[2] = (u32)dt_y;
            return 2;
        }
        tk_fwd[0] = tk_fwd[1] = tk_fwd[2] = 0;  /* lift: a real lift is (0,0,0) */
        if (dt_frames > 22) {
            if (dt_step == 1) { dt_step = 2; dt_t0 = R32(SYS_MS); }
            else dt_step = 0;
        }
        return 2;
    }
    return 0;
}

void tk_hook(u32 dev, u32 req)
{
    (void)dev;
    if (!tk_mode || R8(MSOFF)) return;
    dt_flush();
    if (R32(MODEW) != 1 || (R32(0x09A0BFF8u) & 0xFFFF0000u) == 0x56450000u) return;   /* a new look draws the key itself */
    const u32 *w = (const u32 *)R32(req);
    if (!w || w[13] != 0x4C || w[16] != 0x58) return;
    if ((w[27] >> 24) != 0x82 || w[29] != 0x032001E0u) return;
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    u32 la = w[14];
    if ((la & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    u16 *lay = (u16 *)UNCACHED(la);
    /* the stock key icon is white -> title bar up and the track has a key */
    if (lay[ICONY * stride + ICONX] != 0xFFFFu) return;
    int k = R8(RTMODE) == 1 ? (signed char)R8(RTKEY) : 0;
    int c = 0;
#ifdef TFX_FINE                              /* 2026-12-28: cents, only trusted with TOUCH FX in memory */
    if (R8(0x09844000u) && R8(RTMODE) == 1) c = (int)R32(TFX_FINE);
    if (c < -50 || c > 49) c = 0;
#endif
    if (k < -11 || k > 11 || (!k && !c)) return;     /* unshifted: stock shows it */
    char t[16];
    if (!key_text(t, k)) return;
    if (c) {                                 /* "+1.02": no room for the key's name too */
        c += 100 * k;
        u32 a = (u32)(c < 0 ? -c : c), n = 0;
        t[n++] = c < 0 ? '-' : '+'; t[n++] = (char)('0' + a / 100u); t[n++] = '.';
        t[n++] = (char)('0' + a / 10u % 10u); t[n++] = (char)('0' + a % 10u); t[n] = 0;
    }
    draw(lay, stride, t);
    tk_draws++;
    tk_last = (u32)t[0] << 24 | (u32)t[1] << 16 | (u32)t[2] << 8 | (u32)t[3];
}
