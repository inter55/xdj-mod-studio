/* li.c -- BPM and key next to every track in the deck's lists (2.3).
 *
 * The stock list shows a name and, only when sorted by something, that one
 * value. rekordbox's track record has both numbers, and the deck reads that
 * record for every row it is about to show: its DB task asks for the name
 * column of the 7 rows of a page (FUN_08C248FA, one call site for lists,
 * 0x08CE0BBA). li_row runs right after it, in the same task, looks the same
 * record up with the same calls the track filter uses (tools/trackfilter/
 * tf.c) and notes: name (hash), picture number -> BPM, key.
 * The screen side (li_flush, display hook) reads the 7 names the deck has on
 * screen now (records of 0x220 B at 0x0BA351CA), finds each in the notes and
 * draws "124  8A" at the right end of its row, every frame (the deck repaints
 * the list every frame anyway). A row whose cover says it comes from another
 * player (LINK) is left alone: its numbers are not in this deck's database.
 * 2026-12-28: numbers that fit what is playing now stay bright, the others are
 * dimmed: the key when it is the same, a neighbour or the relative one on the
 * Camelot wheel, the BPM within 6 % (half and double count). "Playing" = this
 * deck, else the linked one (its key only if the track is on this stick).
 * Nothing playing = everything bright.
 * Only drawn where the row really ends there: under the MENU pop-up, on the
 * keyboard and on the TRACK FILTER screen the pixels do not match -> nothing.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#include "li_glyphs.h"
#ifndef MSOFF
#error "MSOFF missing (tools/listinfo/build.sh)"
#endif
#define ENG_Q 0x08E120A4u
#define ENG_F 0x08E12C90u
#define ENG_G 0x08E12DB0u
#define ENG_C 0x08E129B2u
typedef int (*q_t)(int *, const char *, const char *, u32, u32, u32, const char *, u32, u32 *);
typedef u32 (*f_t)(int, int *);
typedef u32 (*g_t)(u32, int, int *);
typedef void (*c_t)(int);

#define MODEW   0x0BA371D4u     /* 2 = BROWSE, 3 = TAG LIST */
#define KBOARD  0x0BA3721Cu     /* on-screen keyboard up */
#define POPUP   0x0BA371E4u     /* 1 = the MENU / SORT pop-up is over the list */
#define OWNPL   0x0A8BE5E8u     /* this deck's player number */
#define NAMES   0x0BA351CAu     /* row names, UTF-16 */
#define NSTEP   0x220u
#define SKIN    0x09A3D000u     /* a look is on: its letters (tools/viewengine/ve.c) */
#define VEHEAD  0x09A00000u
#define ROW_Y   106
#define ROW_H   30
#define X0      662
#define X1      782             /* exclusive: the row's right end */
#define CHIP_W  50

struct note { u32 h, pic, v, id; };  /* v = BPM x 100 | key number << 16 | written 8A << 21 | used << 31 */
#define NN 512
struct note li_n[NN];
u32 li_on = 1;                  /* 0 = off (tests) */
u32 li_rows, li_fail, li_hits, li_miss, li_drawn;     /* diagnostics */

static const char T_CONT[] = "djdbContent", I_CONT[] = "idxContent";
static const char T_KEY[] = "djdbKey", I_KEY[] = "idxKey", OP_EQ[] = "=";

/* key number: Camelot nA = 2n - 1, nB = 2n; 32 more when the library writes
 * it as 8A itself. "F#m", "8A", Open Key "1m" / "1d"; 0 = none / unknown */
static const u8 CAM_MAJ[12] = {8, 3, 10, 5, 12, 7, 2, 9, 4, 11, 6, 1};
static u32 key_num(const u16 *s)
{
    static const u8 PC[7] = {9, 11, 0, 2, 4, 5, 7};       /* A..G */
    if (!s || !s[0]) return 0;
    int i = 0;
    u32 n = 0;
    while (s[i] == ' ') i++;
    if (s[i] >= '0' && s[i] <= '9') {
        while (s[i] >= '0' && s[i] <= '9' && n < 100) n = n * 10 + s[i++] - '0';
        u16 c = s[i] | 0x20;
        if (n < 1 || n > 12) return 0;
        if (c == 'a' || c == 'b') return (2 * n - (c == 'a')) | 32u;
        if (c == 'm' || c == 'd') { n = (n + 6) % 12 + 1; return 2 * n - (c == 'm'); }
        return 0;
    }
    u16 c = s[i] | 0x20;
    if (c < 'a' || c > 'g') return 0;
    int pc = PC[c - 'a'];
    i++;
    if (s[i] == '#' || s[i] == 0x266F) { pc++; i++; }
    else if (s[i] == 'b' || s[i] == 0x266D) { pc--; i++; }
    pc = (pc + 12) % 12;
    if ((s[i] == 'm' || s[i] == 'M') && (s[i + 1] | 0x20) != 'a') return 2u * CAM_MAJ[(pc + 3) % 12] - 1;
    return 2u * CAM_MAJ[pc];
}
#define NKC 128
#define OWNUSB  0x0A8BE89Cu     /* this deck's own stick: mount state, 0 = none */
u8 li_kcache[NKC];                    /* key id -> number + 1, 0 = not looked up */
static u32 key_of(u32 kid)
{
    if (!kid) return 0;
    if (kid < NKC && li_kcache[kid]) return li_kcache[kid] - 1u;
    int err = 0, len = 0;
    u32 val = kid, key[2] = {(u32)&val, 4}, e = 0;
    int h = ((q_t)ENG_Q)(&err, T_KEY, I_KEY, 0, 0, 0, OP_EQ, 1, key);
    if (h) {
        u32 rec = ((f_t)ENG_F)(h, &err);
        if (rec && !err) e = key_num((const u16 *)((g_t)ENG_G)(rec, 1, &len));
        ((c_t)ENG_C)(h);
    }
    if (kid < NKC) li_kcache[kid] = (u8)(e + 1);
    return e;
}

/* the name's hash, from the database's string (ASCII or UTF-16) ... */
#define HMAX 96
static u32 hash_db(u32 s)
{
    u32 b = R8(s), n = 0, st = 1, wide = 0, h = 5381u;
    if (b & 1) n = (b >> 1) - 1;
    else if (b == 0x40 || b == 0x90) {
        n = R8(s + 1) | R8(s + 2) << 8;
        n = n > 4 ? n - 4 : 0; st = 4;
        if (b == 0x90) { n /= 2; wide = 1; }
    }
    if (n > HMAX) n = HMAX;
    for (u32 i = 0; i < n; i++) {
        u32 c = wide ? R8(s + st + 2 * i) | R8(s + st + 2 * i + 1) << 8 : R8(s + st + i);
        if (!c) break;
        h = h * 33u + c;
    }
    return h;
}
/* ... and from the row on screen */
static u32 hash_row(u32 a)
{
    u32 h = 5381u;
    for (u32 i = 0; i < HMAX; i++) {
        u32 c = R16(a + 2 * i);
        if (!c) break;
        h = h * 33u + c;
    }
    return h;
}

/* ------------------------------------- what is playing (screen task) -- */
#define LINK_ST(p) (0x0A8D0150u + (u32)(p) * 0x11Cu)
#define PLAYS(p)   (R8(UNCACHED(LINK_ST(p) + 0x89u)) & 0x40u)
u32 li_want, li_bpm;            /* its track number on OUR stick (0 = none), BPM x 100 as played */
u32 li_rid, li_rkey;            /* the DB task's answer: key number of track li_rid */
static int li_semi;             /* live key shift of this deck */
static void ref_look(void)
{
    u32 id = 0, b = 0, me = R32(UNCACHED(OWNPL));
    int semi = 0;
    if (PLAYS(0)) {
        if ((R32(0x09D246CCu) & 0xFFFF00FFu) == 0x00010000u) id = R32(0x09D246D0u);
        u32 a = 0x0B6C4088u;    /* tempo, the deck's own rule (ve.c text_of) */
        if (R32(UNCACHED(0x0B6C4010u))) a = R32(UNCACHED(0x09D2470Cu)) == 1 ? 0x0B6C400Eu : 0x0B6C3ED0u;
        b = R16(UNCACHED(0x09D24692u)) * (u32)(10000 + (short)R16(UNCACHED(a))) / 10000u;
        if (R16(0x08D36B3Au) == 0x0009u && R8(UNCACHED(MTW)) == 1) semi = (signed char)R8(RTKEY);
        if (semi < -11 || semi > 11) semi = 0;
    } else {
        u32 r = 0;
        for (u32 p = 1; p <= 4; p++)
            if (p != me && PLAYS(p) && (!r || R8(UNCACHED(LINK_ST(p) + 0x89u)) & 0x20u)) r = LINK_ST(p);
        if (r) {
            u32 t = (R32(UNCACHED(r + 0x8Cu)) & 0xFFFFFFu) >> 8;
            if (R8(UNCACHED(r + 0x28u)) == me && R8(UNCACHED(r + 0x2Au)) == 1) id = R32(UNCACHED(r + 0x2Cu));
            if (R16(UNCACHED(r + 0x92u)) == 0x8000u) b = R16(UNCACHED(r + 0x90u)) * t / 4096u;
        }
    }
    li_want = id; li_semi = semi;
    li_bpm = b >= 2000u && b <= 40000u ? b : 0;
}
static int bpm_fits(u32 v)
{
    if (!li_bpm || !v) return 1;
    for (u32 k = 0; k < 3; k++) {
        u32 q = k == 0 ? v : k == 1 ? 2 * v : v / 2, d = q > li_bpm ? q - li_bpm : li_bpm - q;
        if (d * 100u <= li_bpm * 6u) return 1;
    }
    return 0;
}
static int key_fits(u32 k)
{
    u32 r = li_rkey & 31u;
    if (!li_want || li_rid != li_want || !r || !(k & 31u)) return 1;
    int kn = (int)((k & 31u) + 1u) / 2, rn = ((int)(r + 1u) / 2 - 1 + 7 * li_semi + 84) % 12 + 1;
    int d = (kn - rn + 12) % 12;
    return (k & 1u) == (r & 1u) ? d <= 1 || d == 11 : d == 0;
}

/* DB task, after the deck fetched column `kind` of record `id` */
void li_row(u32 kind, u32 id)
{
    static u32 last;
    if (!id || !(kind - 1u <= 4u || kind - 0x16u <= 2u)) return;       /* the columns of a track */
    li_rows++;
    u32 rid = li_want;
    if (rid && rid != li_rid) {                   /* the key of what is playing */
        int e2 = 0, l2 = 0;
        u32 v2 = rid, k2[2] = {(u32)&v2, 4}, kn = 0;
        int h2 = ((q_t)ENG_Q)(&e2, T_CONT, I_CONT, 0, 0, 0, OP_EQ, 1, k2);
        if (h2) {
            u32 rec = ((f_t)ENG_F)(h2, &e2), p = rec && !e2 ? ((g_t)ENG_G)(rec, 0, &l2) : 0;
            if (p >= 0x08000000u && p < 0x10000000u && !(p & 3) && R32(p) == rid) kn = key_of(R32(p - 0x48u + 0x20u));
            ((c_t)ENG_C)(h2);
        }
        li_rid = 0; li_rkey = kn; li_rid = rid;
    }
    int err = 0, len = 0;
    u32 val = id, key[2] = {(u32)&val, 4};
    int h = ((q_t)ENG_Q)(&err, T_CONT, I_CONT, 0, 0, 0, OP_EQ, 1, key);
    if (!h) { li_fail++; return; }
    u32 rec = ((f_t)ENG_F)(h, &err);
    if (rec && !err) {
        u32 p = ((g_t)ENG_G)(rec, 0, &len);
        if (p >= 0x08000000u && p < 0x10000000u && !(p & 3) && R32(p) == id) {
            u32 row = p - 0x48u, hs = hash_db(row + R16(row + 0x5Eu + 2u * (kind == 1u ? 19u : 17u)));
            u32 pic = R32(row + 0x1Cu), v = (R32(row + 0x38u) & 0xFFFFu) | key_of(R32(row + 0x20u)) << 16 | 0x80000000u;
            u32 i = hs % NN, k, at = NN;
            for (k = 0; k < 8; k++) {
                struct note *q = &li_n[(i + k) % NN];
                if (!q->v || (q->h == hs && q->pic == pic)) { at = (i + k) % NN; break; }
            }
            if (at == NN) at = (i + last++ % 8u) % NN;
            li_n[at].v = 0; li_n[at].h = hs; li_n[at].pic = pic; li_n[at].id = id; li_n[at].v = v;
        } else li_fail++;
    } else li_fail++;
    ((c_t)ENG_C)(h);
}

/* pic = 0: any picture; two tracks of the same name that differ = unknown */
static u32 f_id;                                  /* its number in the library */
static u32 find(u32 hs, u32 pic)
{
    u32 got = 0;
    for (u32 k = 0; k < 8; k++) {
        const struct note *q = &li_n[(hs % NN + k) % NN];
        if (!q->v || q->h != hs) continue;
        if (pic) { if (q->pic == pic) { f_id = q->id; return q->v; } }
        else if (got && got != q->v) return 0;
        else got = q->v, f_id = q->id;
    }
    return got;
}

/* ---------------------------------------------------------- drawing -- */
static u16 *L;
static int S;
static u16 mix3(u16 f, u16 b, u32 a)              /* a = 0..3 thirds */
{
    if (a >= 3) return f;
    u32 F = (f | (u32)f << 16) & 0x07E0F81Fu, B = (b | (u32)b << 16) & 0x07E0F81Fu, w = a * 11u;       /* of 32 */
    u32 m = ((B * (32u - w) + F * w) >> 5) & 0x07E0F81Fu;
    return (u16)(m | m >> 16);
}
static u16 dim(u16 f, u16 b)                      /* 40 % of f */
{
    u32 F = (f | (u32)f << 16) & 0x07E0F81Fu, B = (b | (u32)b << 16) & 0x07E0F81Fu;
    u32 m = ((B * 19u + F * 13u) >> 5) & 0x07E0F81Fu;
    return (u16)(m | m >> 16);
}
static const u8 *glyph(char c)
{
    if (R32(SKIN) == 0x314E4B53u) {               /* a look's own letters */
        u32 d = R32(SKIN + 8u);
        if (d >= 0x08000000u && d < 0x10000000u && R32(d) == 0x3144464Cu) {
            u32 i = R16(d + 4u + 2u * (u8)c);
            if (i != 0xFFFFu) return (const u8 *)(d + 4u * i);
        }
    }
    for (int i = 0; li_ch[i]; i++) if (li_ch[i] == c) return li_g + li_off[i];
    return 0;
}
static int width(const char *t)
{
    int w = 0;
    for (; *t; t++) { const u8 *g = glyph(*t); if (g) w += g[0]; }
    return w;
}
/* the background is read back, so text sits on whatever the row looks like */
static void text(int x, int y, const char *t, u16 col)
{
    for (; *t; t++) {
        const u8 *g = glyph(*t), *b;
        if (!g) continue;
        b = g + 4;
        for (int j = 0; j < g[2]; j++, b += g[3]) {
            u16 *r = L + (y + g[1] + j) * S + x;
            for (int i = 0; i < 4 * g[3]; i++) {
                u32 a = b[i >> 2] >> (6 - 2 * (i & 3)) & 3u;
                if (a) r[i] = mix3(col, r[i], a);
            }
        }
        x += g[0];
    }
}
static int luma(u16 c) { return (c >> 11) * 2 * 3 + (c >> 5 & 63) * 6 + (c & 31) * 2; }        /* 0 .. 626 */

static int num(char *o, u32 v)
{
    char t[6]; int q = 0, p = 0;
    do { t[q++] = (char)('0' + v % 10u); v /= 10u; } while (v && q < 5);
    while (q) o[p++] = t[--q];
    o[p] = 0;
    return p;
}
static void key_name(u32 k, char *o)
{
    static const char *const N[12] = {"C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"};
    u32 n = ((k & 31u) + 1u) / 2u, major = !(k & 1u);
    int cam = (k & 32u) != 0;
    if (R32(VEHEAD) == 0x31304556u) { u32 c = R32(VEHEAD + 40u); if (c && R32(c) == 1u) cam = 1; }     /* UTILITY > KEY DISPLAY */
    if (cam) { int p = num(o, n); o[p] = major ? 'B' : 'A'; o[p + 1] = 0; return; }
    u32 pc = (7u * (n + 4u)) % 12u;               /* 8B = C: seven semitones a step */
    if (!major) pc = (pc + 9u) % 12u;
    int p = 0;
    for (const char *c = N[pc]; *c; ) o[p++] = *c++;
    if (!major) o[p++] = 'm';
    o[p] = 0;
}

/* SMART list (tools/trackfilter): its own right column, teal: the tempo change to
 * the playing track in % instead of the BPM, and a teal edge on every row */
#ifdef TF_SMART
#define SMART() (R32(TF_SMART) == 1u && li_bpm)
#else
#define SMART() 0
#endif
#define TEAL   0x1698u          /* 25 211 197 */
#define TEAL_D 0x0A8Au          /* 8 80 80 */
static int off_text(char *o, u32 bpm)        /* "+1.4%" from the nearest of x1, x2, /2 */
{
    int best = 0x7FFF, p = 0;
    for (u32 k = 0; k < 3; k++) {
        int q = (int)(k == 0 ? bpm : k == 1 ? 2 * bpm : bpm / 2), d = (q - (int)li_bpm) * 1000;
        d = (d + (d < 0 ? -(int)li_bpm / 2 : (int)li_bpm / 2)) / (int)li_bpm;
        if ((d < 0 ? -d : d) < (best < 0 ? -best : best)) best = d;
    }
    if (best) o[p++] = best < 0 ? '-' : '+';
    if (best < 0) best = -best;
    p += num(o + p, (u32)best / 10u);
    o[p++] = '.'; o[p++] = (char)('0' + best % 10); o[p++] = '%'; o[p] = 0;
    return p;
}

/* played tonight? (MY SET, tools/trackfilter/myset.h: 88-B rows, the id first) */
static int played(u32 id)
{
#ifdef SET_N
    u32 n = R32(SET_N);
    if (n <= 250u) for (u32 i = 0; i < n; i++) if (R32(0x09966000u + 88u * i) == id) return 1;
#endif
    return 0;
}
/* in SMART: mixed with the playing track before (tools/pairs.py) */
static int paired(u32 id)
{
    u32 n = R32(0x0996B604u);
    if (SMART() && li_want && R32(0x0996B600u) == 0x52494150u && n <= 1090u)
        for (u32 i = 1; i <= n; i++) if (R32(0x0996B604u + 4u * i) == (li_want << 16 | id)) return 1;
    return 0;
}
static const u16 HEART[9] = {0x0C6, 0x1EF, 0x1FF, 0x1FF, 0x1FF, 0x0FE, 0x07C, 0x038, 0x010};
static void row(int k, u32 v)
{
    int y0 = ROW_Y + k * ROW_H;
    /* the row runs through to its right end? (a pop-up over it: no) */
    int same = 0;
    for (int j = 2; j < 5; j++) {
        const u16 *r = L + (y0 + j) * S;
        same |= (r[193] == r[777] || r[194] == r[777]) && (r[193] == r[431] || r[194] == r[431]) && r[431] == r[433];      /* (429..434 = its frame) */
    }
    if (!same) return;
    u16 bg = L[(y0 + 3) * S + 193], ink = luma(bg) > 400 ? 0x0000 : 0xFFFF;
    for (int j = 1; j < ROW_H - 1; j++) {         /* clear: the row's own colour, line by line */
        u16 *r = L + (y0 + j) * S;
        u16 a = r[193], b = r[194];
        for (int x = X0; x < X1; x += 2) { r[x] = b; r[x + 1] = a; }       /* X0 is even like 194 */
    }
    char t[8];
    u32 bpm = v & 0xFFFFu, key = v >> 16 & 63u;
    int ty = y0 + 6;                              /* baseline row 19 of a letter cell */
    if (SMART()) {
        u16 hi = TEAL, lo = TEAL_D, on = 0xFFFF;
        if (R32(SKIN) == 0x314E4B53u && R32(SKIN + 4u)) {      /* a look: its own accent and page colours */
            u32 p = R32(SKIN + 4u);
            hi = R16(p + 6u); lo = dim(hi, R16(p)); on = luma(lo) > 400 ? 0x0000 : 0xFFFF;
        }
        for (int j = 1; j < ROW_H - 1; j++) {
            u16 *r = L + (y0 + j) * S;
            for (int x = X0 - 14; x < X1; x++) r[x] = lo;
            for (int x = 98; x < 104; x++) r[x] = hi;
        }
        if (paired(f_id)) {                      /* you mixed these two before: a heart instead of the tempo step */
            u16 c = luma(lo) > 400 ? 0xC0A6 : 0xFB2C;
            for (int j = 0; j < 18; j++) for (int i = 0; i < 18; i++)
                if (HEART[j >> 1] >> (i >> 1) & 1) L[(y0 + ROW_H / 2 - 8 + j) * S + X1 - 4 - CHIP_W - 30 + i] = c;
        } else if (bpm) { char o[12]; off_text(o, bpm); text(X1 - 4 - CHIP_W - 7 - width(o), ty - 2, o, on); }
        bg = lo;
    } else if (bpm) {
        u32 d = (bpm + 5u) / 10u;                 /* one decimal, only if it says something */
        int p = num(t, d / 10u), was = played(f_id);
        if (was) {                                /* a tick where the decimals would start */
            u16 c = luma(bg) > 400 ? 0x0400 : 0x57EA;
            for (int i = 0; i < 11; i++) {
                int y = y0 + (i < 4 ? 14 + i : 21 - i);
                for (int j = 0; j < 3; j++) L[(y + j) * S + X0 + 1 + i] = c;
            }
        } else if (d % 10u) { t[p++] = '.'; t[p++] = (char)('0' + d % 10u); t[p] = 0; }
        text(X1 - 4 - CHIP_W - 8 - width(t), ty - 2, t, !was && bpm_fits(bpm) ? ink : dim(ink, bg));
    }
    if (key) {
        u16 c = li_kc[(key & 31u) - 1u];
        int x = X1 - 4 - CHIP_W, fit = SMART() || (key_fits(key) && !played(f_id));
        if (!fit) c = dim(c, bg);
        for (int j = 4; j < ROW_H - 4; j++) {
            u16 *r = L + (y0 + j) * S;
            int in = j == 4 || j == ROW_H - 5 ? 2 : j == 5 || j == ROW_H - 6 ? 1 : 0;       /* soft corners */
            for (int i = in; i < CHIP_W - in; i++) r[x + i] = c;
        }
        key_name(key, t);
        text(x + (CHIP_W - width(t)) / 2, ty - 2, t, fit || luma(c) > 300 ? 0x0000 : dim(0xFFFF, c));
    }
    li_drawn++;
}

void li_flush(u32 dev, u32 req)
{
    (void)dev;
    /* another stick has other key numbers: forget everything when it goes out */
    static u32 had;
    if (R32(OWNUSB)) had = 1;
    else if (had) {
        had = 0;
        for (u32 i = 0; i < NKC; i++) li_kcache[i] = 0;
        for (u32 i = 0; i < NN; i++) li_n[i].v = 0;
        li_rid = 0;
    }
    ref_look();
    u32 mw = R32(MODEW);
    if (!li_on || R8(MSOFF) || (mw != 2u && mw != 3u) || R32(KBOARD) || R32(POPUP)) return;
#ifdef TFS_MODE
    if (R32(TFS_MODE) == 1u) return;              /* the TRACK FILTER screen */
#endif
    const u32 *w = (const u32 *)R32(req);
    if (!w || w[13] != 0x4C || w[16] != 0x58) return;
    if ((w[27] >> 24) != 0x82 || w[29] != 0x032001E0u) return;       /* the 800 x 480 picture */
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    if ((w[14] & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    L = (u16 *)UNCACHED(w[14]); S = stride;
    for (int k = 0; k < 7; k++) {
        u32 a = NAMES + (u32)k * NSTEP, c = R32(a - 10u), pic = 0, v;
        if (!R16(a)) continue;
        if (c >= 0x0F979080u && c < 0x0F979080u + 16u * 0x7818u) {     /* its cover: whose, and which */
            u32 e = c - 0x24u, q = R32(e + 0x10u);             /* {player, slot, 1}; anything else = the entry is being refilled */
            if ((q & 0xFFu) == 1u && (q >> 16) - 1u < 4u && (q >> 8 & 0xFFu) - 1u < 4u) {
                if (q >> 16 != R32(OWNPL)) continue;
                pic = R32(e + 0x14u);
            }
        }
        v = find(hash_row(a), pic);
        if (!v) { li_miss++; continue; }
        li_hits++;
        row(k, v);
    }
}
