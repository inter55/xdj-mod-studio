/* as.c -- set helpers (2.3), each one optional (as_opts, written by the installer):
 *   1  "ENDS IN 0:29" once the music of the playing track has 30 s left
 *   2  safety loop: the track is about to run out and nothing else is playing ->
 *      its last full bar loops (the deck's own 4 beat loop: LOOP IN held)
 *   4  "SET TIME 1:15" for a few seconds every quarter of an hour of playing
 *   8  "MIX OUT IN 8 BARS": counts down to the outro (rekordbox's phrases), or to
 *      eight bars before the music ends when the track has none
 *  16  phrase colours: a thin strip on the overview (Classic: under it; a look
 *      draws it itself from as_pcol / as_pal, ve.c ov_col)
 * "Music", not "file": where the overview goes quiet for good, so a silent tail or
 * a long fade does not count. Messages: Classic's strip over the waveform, a look's
 * title line (ve.c reads as_msg) -- same way as instant doubles, which go first. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#ifndef MSOFF
#error "MSOFF missing (tools/assist/build.sh)"
#endif
#include "as_glyphs.h"
#ifndef WARN_MS
#define WARN_MS 30000
#endif
#ifndef QUARTER_S
#define QUARTER_S 900u
#endif
#ifndef STILL_MS
#define STILL_MS 600                    /* position unchanged that long = not playing */
#endif
#define SYS_MS  0x0B704A80u
#define KEYB    0x0B6C7A28u
#define POSMS   0x0C0E6D20u
#define LID     0x09D246D0u
#define LEN150  0x0BA3C050u
#define PTAB_N  0x0BA3C05Cu
#define PTAB    0x0BA3C060u
#define GOFF    ((int)(short)R16(UNCACHED(0x0BA3C054u)))
#define OVER    0x0BA3BCCCu             /* 400 (height, colour) pairs of the loaded track */
#define LOOPF   0x0BA6D0E4u             /* 8 = a loop is running */
#define LINK_ME 0x0A8BE5E8u
#define LINK_ST(p) (0x0A8D0150u + (p) * 0x11Cu)
#define MODEW   0x0BA371D4u

#define CTX     R32(0x09826BE4u)        /* the ANLZ cache: the stick's last-read track */
#define IDX     0x13B8u                 /* its .EXT sections {count, {off, tag, len, ptr}..} */
#define PWAVO   0xD9Cu

extern volatile u32 as_opts;            /* both at a fixed place (ashook.S): the looks and the installer know it */
extern const char *volatile as_msg;
u32 as_end, as_loops, as_at, as_set;    /* music end (ms), loops made, where the last one starts, seconds played */
u32 as_fwd[3];
u32 as_out;                             /* where to be mixed out (ms, 0 = not known) */
u32 as_phn, as_pver;                    /* phrases found, changes (the looks redraw the strip) */
u8 as_pcol[400];                        /* per 1/400 of the track: 0 none, 1 intro, 2 verse / up, 3 down / bridge, 4 chorus / drop, 5 outro */
const u16 as_pal[6] = { 0, 0x2E8E, 0x3C7F, 0xA2DE, 0xFAC5, 0x8C71 };
static u32 ph_out, ph_done;
static char txt[20];
static volatile u32 want, hold;         /* the panel hook: loop from this place on; LOOP IN is down */
static u32 last_pos, moved, tid, tlen, sec_t, show_t, quarter, scan_t, frac;

static void two(char *o, u32 v) { o[0] = (char)('0' + v / 10 % 10); o[1] = (char)('0' + v % 10); }
static void clock_txt(const char *head, u32 a, u32 b)   /* "HEAD a:bb" */
{
    int k = 0;
    while (head[k]) { txt[k] = head[k]; k++; }
    if (a > 9) txt[k++] = (char)('0' + a / 10 % 10);
    txt[k++] = (char)('0' + a % 10); txt[k++] = ':';
    two(txt + k, b); txt[k + 2] = 0;
}

static u32 music_end(u32 len_ms)
{
    u32 max = 0, last = 399;
    for (int i = 0; i < 400; i++) { u32 h = R8(UNCACHED(OVER + 2u * (u32)i)); if (h > max) max = h; }
    if (max < 4) return len_ms;                     /* no overview (yet) */
    while (last && 3u * R8(UNCACHED(OVER + 2u * last)) < max) last--;
    return (last + 1) * (len_ms / 400u);
}

/* the last bar line with four whole beats of music behind it, 0 = none */
static u32 last_bar(u32 end)
{
    u32 n = R32(UNCACHED(PTAB_N));
    if (n < 8 || n > 20000u) return 0;
    for (u32 i = n - 5; i; i--) {
        int t = (int)R32(UNCACHED(PTAB + 8u * i)) + GOFF, e = (int)R32(UNCACHED(PTAB + 8u * (i + 4))) + GOFF;
        if (R32(UNCACHED(PTAB + 8u * i + 4u)) == 1 && t > 0 && e > t && (u32)e <= end) return (u32)t;
    }
    return 0;
}

/* the ANLZ cache holds the LOADED track? (ve.c same_track: its overview is this one) */
static int same_track(u32 c)
{
    u32 agree = 0, any = 0;
    if (c < 0x08000000u || c > 0x0FFF0000u || (c & 3u) || R32(c + PWAVO) != 0x56415750u) return 0;
    for (u32 i = 0; i < 400; i++) {
        u32 e = R8(c + PWAVO + 20u + i), h = R8(UNCACHED(OVER + 2u * i));
        int d = (int)h - (int)(e & 31u);
        if (R8(UNCACHED(OVER + 2u * i + 1u)) == e >> 5 && d >= -1 && d <= 30) agree++;
        any |= h;
    }
    return any && agree >= 380;
}
/* rekordbox's phrases (section PSSI, scrambled with a key that depends on their number) */
static u32 pb(const u8 *p, u32 i, u32 n, int scr)
{
    static const u8 M[19] = {0xCB,0xE1,0xEE,0xFA,0xE5,0xEE,0xAD,0xEE,0xE9,0xD2,0xE9,0xEB,0xE1,0xE9,0xF3,0xE8,0xE9,0xF4,0xE1};
    return scr ? p[i] ^ (u8)(M[i % 19u] + n) : p[i];
}
static void phrases(u32 len_ms)
{
    static const u8 HI[7] = {0, 1, 2, 3, 3, 4, 5}, LO[11] = {0, 1, 2, 2, 2, 2, 2, 2, 3, 4, 5};
    u32 c = CTX, k, nb = R32(UNCACHED(PTAB_N));
    if (nb < 8u || nb > 20000u || !same_track(c)) return;
    k = R32(c + IDX);
    if (!k || k > 32u) return;                      /* (.EXT not read yet) */
    ph_done = 1;
    for (u32 i = 0; i < k; i++) {
        u32 e = c + IDX + 4u + 16u * i, s = R32(e + 12u), l = R32(e + 8u);
        if (R32(e + 4u) != 0x49535350u || s < 0x08000000u || l < 32u || l > 0x4000u || s + l > 0x10000000u) continue;
        const u8 *p = (const u8 *)s + 18;           /* after the entry count */
        u32 n = (u32)R8(s + 16u) << 8 | R8(s + 17u), scr = (u32)(p[0] << 8 | p[1]) > 3u;
        if (!n || n > 256u || 32u + 24u * n > l) return;
        u32 mood = pb(p, 1, n, (int)scr), at = 0, cat = 0, x;
        for (u32 q = 0; q <= n; q++) {
            u32 o = q < n ? 14u + 24u * q : 8u;     /* the end beat closes the last one */
            u32 b = pb(p, o + (q < n ? 2u : 0u), n, (int)scr) << 8 | pb(p, o + (q < n ? 3u : 1u), n, (int)scr);
            u32 kd = q < n ? pb(p, o + 5u, n, (int)scr) : 0;
            if (!b) b = 1;
            u32 t = b <= nb ? R32(UNCACHED(PTAB + 8u * (b - 1u))) : len_ms;
            for (x = t / (len_ms / 400u + 1u); at < x && at < 400u; at++) as_pcol[at] = (u8)cat;
            cat = mood == 1u ? (kd < 7u ? HI[kd] : 0) : kd < 11u ? LO[kd] : 0;
            if (cat == 5u && !ph_out) ph_out = t;
        }
        as_phn = n; as_pver++;
        return;
    }
}
/* first beat after ms, as its place in the grid */
static u32 beat_at(u32 ms)
{
    u32 lo = 0, hi = R32(UNCACHED(PTAB_N));
    if (hi > 20000u) return 0;
    while (lo < hi) { u32 m = (lo + hi) / 2u; if ((int)R32(UNCACHED(PTAB + 8u * m)) + GOFF <= (int)ms) lo = m + 1u; else hi = m; }
    return lo;
}
/* where to be mixed out: the outro, if it is worth the name (4 bars or more), else the
 * bar line eight bars before the music ends */
static u32 mix_out(u32 end)
{
    u32 n = R32(UNCACHED(PTAB_N)), i;
    if (n < 100u || n > 20000u) return 0;
    if (ph_out && beat_at(end) >= beat_at(ph_out) + 16u) return (u32)((int)ph_out + GOFF);
    i = beat_at(end);
    if (i < 40u) return 0;
    for (i -= 33u; i && R32(UNCACHED(PTAB + 8u * i + 4u)) != 1u; i--) ;
    return i ? (u32)((int)R32(UNCACHED(PTAB + 8u * i)) + GOFF) : 0;
}

static int others_play(void)
{
    u32 me = R32(UNCACHED(LINK_ME));
    for (u32 p = 1; p <= 4; p++)
        if (p != me && (R8(UNCACHED(LINK_ST(p) + 0x89u)) & 0x40u)) return 1;
    return 0;
}

int as_touch(int down, int x, int y)    /* once per panel frame, before the keys are looked at */
{
    (void)down; (void)x; (void)y;
    u32 p = R32(UNCACHED(POSMS));
    if (want && p >= want) {
        if (p > want + 700u || hold > 400u) { want = 0; hold = 0; }           /* jumped over, or it did not take */
        else if (R32(UNCACHED(LOOPF)) & 8u) { if (hold) as_loops++; want = 0; hold = 0; }
        else { hold++; R8(KEYB + 86) |= 0x04; }
    }
    return 0;
}

static void draw(u32 req)               /* Classic (tools/doubles/db.c msg_draw: the same strip) */
{
    static u32 shown, strip;
    const u32 *w = (const u32 *)R32(req);
    int ph = (as_opts & 16u) && as_phn;
    if (!shown && !as_msg && !ph && !strip) return;
    if (R32(0x09A3D000u) == 0x314E4B53u || R32(MODEW) != 1u) { shown = 0; return; }
    if (!w || w[13] != 0x4C || w[16] != 0x58 || (w[27] >> 24) != 0x82 || w[29] != 0x032001E0u) return;
    int S = (int)w[17];
    if (S < 800 || S > 1024 || (w[14] & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    u16 *L = (u16 *)UNCACHED(w[14]), bg = L[163 * S + 108];
    if (ph || strip) {                              /* phrases: a strip under the overview's grey bar */
        for (int i = 0; i < 500; i++) {
            u16 c = ph ? as_pal[as_pcol[i * 4 / 5] % 6u] : 0;
            for (int j = 452; j < 456; j++) L[j * S + 116 + i] = c;
        }
        strip = (u32)ph;
    }
    if (!shown && !as_msg) return;
    int x = 116;                                    /* (the right half belongs to the bar counters) */
    for (int j = 157; j < 169; j++) for (int i = 116; i < 256; i++) L[j * S + i] = bg;
    shown = as_msg != 0;
    if (!shown) return;
    u16 ink = (bg >> 5 & 63) > 32 ? 0xA200 : 0xFC60;
    for (const char *t = as_msg; *t; t++) {
        int i = 0;
        while (as_ch[i] && as_ch[i] != *t) i++;
        if (!as_ch[i]) continue;
        const u8 *g = as_g + as_off[i], *b = g + 4;
        for (int j = 0; j < g[2]; j++, b += g[3])
            for (int k = 0; k < 4 * g[3]; k++)
                if ((b[k >> 2] >> (6 - 2 * (k & 3)) & 3) > 1) L[(158 + g[1] + j) * S + x + k] = ink;
        x += g[0];
    }
}

void as_hook(u32 dev, u32 req)
{
    (void)dev;
    u32 ms = R32(SYS_MS), len = R32(UNCACHED(LEN150)), id = R32(LID), p = R32(UNCACHED(POSMS));
    draw(req);
    if (R8(MSOFF) || !len || len > 1500u * 3600u) { as_msg = 0; want = hold = 0; tid = tlen = as_phn = 0; last_pos = p; return; }
    if (p != last_pos) { last_pos = p; moved = ms | 1u; }
    int playing = moved && (int)(ms - moved) < STILL_MS;
    if (id != tid || len != tlen) { tid = id; tlen = len; want = hold = 0; as_at = 0; scan_t = ms - 5000u;
        as_phn = ph_out = ph_done = as_out = 0; as_pver++; for (u32 i = 0; i < 400u; i++) as_pcol[i] = 0; }
    u32 len_ms = len * 20u / 3u;
    if ((int)(ms - scan_t) >= 2000) {               /* the overview arrives a little after the track */
        scan_t = ms; as_end = music_end(len_ms);
        if ((as_opts & 24u) && !ph_done) phrases(len_ms);
        as_out = as_opts & 8u ? mix_out(as_end) : 0;
        u32 b = last_bar(as_end);
        /* once per track: whoever leaves the loop wants the end */
        if ((as_opts & 2u) && b && b != as_at && p < b && !hold) { as_at = b; want = b; }
    }
    if (want && !hold && playing && p + 400u >= want && p < want && others_play()) want = 0;    /* somebody took over */
    if (!playing) sec_t = ms;
    else {
        frac += ms - sec_t; sec_t = ms;
        if (frac >= 1000u) { as_set += frac / 1000u; frac %= 1000u; }
    }
    if ((as_opts & 4u) && as_set / QUARTER_S != quarter) { quarter = as_set / QUARTER_S; show_t = ms | 1u; }
    as_msg = 0;
    if (!playing) return;
    int left = (int)(as_end - p);
    if (R32(UNCACHED(LOOPF)) & 8u) { if (as_at && p >= as_at && as_loops) as_msg = "LOOPING THE END"; }
    else if ((as_opts & 1u) && left >= 0 && left <= WARN_MS && as_end > 2u * WARN_MS) {
        clock_txt("ENDS IN ", (u32)left / 60000u, (u32)left / 1000u % 60u); as_msg = txt;
    }
    if (!as_msg && as_out && p + 60000u > as_out) {
        u32 a = beat_at(p), b = beat_at(as_out - 30u);              /* beats to go, whole bars rounded up */
        if (b > a) {
            u32 bars = (b - a + 3u) / 4u;
            if (bars <= 16u) {
                static const char H[] = "MIX OUT IN ";
                int k = 0;
                while (H[k]) { txt[k] = H[k]; k++; }
                if (bars > 9u) txt[k++] = '1';
                txt[k++] = (char)('0' + bars % 10u);
                for (const char *t = bars == 1u ? " BAR" : " BARS"; *t; ) txt[k++] = *t++;
                txt[k] = 0; as_msg = txt;
            }
        } else if (a - b <= 8u) as_msg = "MIX OUT NOW";
    }
    if (!as_msg && show_t) {
        if ((int)(ms - show_t) > 6000) show_t = 0;
        else { clock_txt("SET TIME ", as_set / 3600u, as_set / 60u % 60u); as_msg = txt; }
    }
}
