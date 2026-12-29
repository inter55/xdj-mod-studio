/* fxe.c -- the big TOUCH FX + key shift engine for the XDJ-700's audio chip
 * (TI C674x), living in the chip's unused top memory (2026-12-22).
 *
 * WHERE: 0xC1F40000..0xC2000000 = 768 KB the firmware never touches (deck,
 * tools/memwatch.py: 0 of 768 KB changed in 1146 readings). The old engine
 * (tools/fx_dsp/fx.c) had 2,496 B in the loader padding at 0xC005F4C0; that
 * spot now holds only stub.S, a jump here.
 *   0xC1F40000  code (max 16 KB)
 *   0xC1F44000  state (struct eng), zeroed by the installer
 *   0xC1F48000  reverb lines
 *   0xC1F80000  echo / flanger line, 65,536 stereo float frames = 1.49 s
 *
 * HOW: same hook as before -- it replaces the one call to the MASTER TEMPO
 * block puller (0xC0008D64 -> 0xC001CBF4) and feeds the stretcher from
 * pbuf; staging (0x1182AD70) is only ever READ (sec. 122).
 *
 * Every source frame goes through the effect exactly ONCE: the staging block
 * holds up to 32 frames of which the puller uses about 16, so the rest is
 * kept, processed, for the next block (`have`). The old engine ran each
 * block twice and could not have written a delay line cleanly.
 *
 * The lines are never cleared: `age` counts the frames written since the
 * effect started and anything older reads as 0 (this memory holds loud
 * power-on noise).
 *
 * Word (mailbox BD8, written only by tools/touchfx/tfx.c):
 *   31..30 = 10 tag   29 ON   28..26 effect   9..5 DEPTH   4..0 key (signed)
 *   25..18 X, 17..10 Y -- except ECHO: 25..14 delay / 16 frames, 13..10
 *   feedback 0..15, DEPTH 0 = the track is cut, only the echo rings (ECHO OUT); ROLL: 25..10 length in frames, 9..5 finger height.
 * 2026-12-28, FINE KEY: 31..30 = 11 = no effect held, 15..0 = the key in
 * CENTS (signed). Bit 29 = "key only": the effect word before it stays valid
 * (the panel sends this for a moment when the key moves under a held effect).
 * An effect word only has room for semitones; the cents kept from the last 11
 * word are used as long as they round to those semitones.
 * No tag = bit-exact pass-through.
 *
 * 2026-12-28, MASTER TEMPO OFF: the deck then runs its resampler
 * (0xC000FE88, called at 0xC0008AC0) instead of the stretcher. fxe_rs wraps
 * that call and puts the effect on its OUTPUT, 16 frames at 0x1182E780 (left)
 * / 0x1182E7C0 (right), written by the chip's own CPU a moment before. So all
 * lengths and rates are then in heard time (tfx.c uses the BPM as played).
 * PITCH has no stretcher there: two crossfaded readers of the echo line. No
 * key shift with MASTER TEMPO off. */
typedef unsigned int u32;
typedef unsigned short u16;
#define SMALL __attribute__((noinline, optimize("Os")))

#define B14          0x11806900u
#define SPEED        (*(volatile u32 *)(B14 + 316))
#define BLOCKNO      (*(volatile u16 *)(B14 + 510))
#define MAILBOX_BD8  (*(volatile u32 *)0x11837BD8u)
#define STAGE        ((const float *)0x1182AD70u)
#define STAGE_VALID  (*(volatile u32 *)0x1182AD5Cu)
#define PULLER       ((int (*)(void))0xC001CBF4u)
#define NFR 32
#define RESAMP       ((int (*)(void))0xC000FE88u)
#define OUTL         ((volatile float *)0x1182E780u)
#define OUTR         ((volatile float *)0x1182E7C0u)
#define NOUT 16
#define L1DWIBAR (*(volatile u32 *)0x01844030u)
#define L1DWIWC  (*(volatile u32 *)0x01844034u)

typedef struct { float l, r; } fr;
#define ELINE  ((fr *)0xC1F80000u)
#define EMASK  65535u
#define RLINE  ((fr *)0xC1F48000u)

enum { E_FILTER, E_CRUSH, E_GATE, E_ECHO, E_FLANGER, E_PITCH, E_ROLL, E_REVERB, E_NONE };

/* reverb, at half rate (22.05 kHz): 6 combs + 2 allpasses, L and R together */
#define NC 6
#define NA 2
static const u16 rlen[NC + NA] = { 797, 887, 971, 1061, 1153, 1237, 277, 211 };
static const u16 roff[NC + NA] = { 0, 800, 1688, 2660, 3724, 4880, 6120, 6400 };

struct chan { float lp, bp, held; u32 cnt; };
struct hot {                     /* copied to the (cached) stack per block */
    struct chan ch[2];
    float gph, flph;
    float dry, wet, send;        /* gains, moved 1/441 per frame (10 ms)   */
    fr    elp;                   /* echo: tone filter in the repeats       */
    fr    rin, rprev, rnow;      /* reverb: half-rate input / output       */
    fr    cl[NC];                /* reverb: damping                        */
    fr    last, res;             /* last effect part, decaying remainder   */
    u32   wp, age;               /* echo line: write place, frames written */
    u32   d0, d1, xf;            /* echo delay now / next / fade counter   */
    u32   rage, rph;             /* reverb: half frames written, phase     */
    u16   rp[NC + NA];
    u32   quiet, tail;
    u32   rt, q0, q1, rel;       /* roll: frames since the press, place in the old / new length, let go */
};
struct eng {
    fr    pbuf[NFR];             /* stretcher input: MUST stay first, 8-aligned */
    fr    keep[NFR];             /* processed frames carried to the next block */
    fr    yp;                    /* last frame handed over (interpolation)  */
    fr    c0, c1;                /* input of the first / last carried frame */
    u32   have, cur, word;       /* cur = effect whose state is live        */
    float pk, pphi, pkinv;
    struct hot h;
    u32   calls, tmax, tsum, tn; /* our own cost in chip cycles (diagnostic) */
    u32   carry, drop, idle, sp;
    int   cents;                 /* fine key, from the last 11 word           */
    u32   eword, rcalls;         /* last effect word; blocks with MASTER TEMPO off */
};
extern struct eng ENG;

static inline u32 tsc(void) { u32 v; __asm__ volatile("mvc .s2 TSCL,%0" : "=b"(v)); return v; }
static inline void tsc_on(void) { u32 z = 0; __asm__ volatile("mvc .s2 %0,TSCL" : : "b"(z)); }

static const short pktab[23] = { 8679, 9195, 9742, 10321, 10935,
    11585, 12274, 13004, 13777, 14596, 15464, 16384, 17358, 18390,
    19484, 20643, 21870, 23170, 24548, 26008, 27554, 29193, 30929 };
#define PK(x) ((float)pktab[x] * (1.0f / 16384.0f))
/* ratio of c cents, |c| <= 1100: table for the semitones, series for the rest */
SMALL static float ratio(int c)
{
    int n = (c + 1150) / 100;                    /* nearest semitone + 11 */
    float u = (float)(c - (n - 11) * 100) * 5.7762265e-4f;
    if (n < 0 || n > 22) return 1.0f;
    return PK(n) * (1.0f + u * (1.0f + u * (0.5f + u * (1.0f / 6.0f))));
}

static inline float soft(float v)          /* straight to 0.75, then rounds off at 1 */
{
    float a = v < 0.0f ? -v : v;
    if (a <= 0.75f) return v;
    float u = (a - 0.75f) * (1.0f / 0.75f);
    if (!(u < 1.0f)) u = 1.0f;
    a = 0.75f + 0.25f * u * (2.0f - u);
    return v < 0.0f ? -a : a;
}
static inline float toward(float v, float t)
{
    if (v < t) { v += 1.0f / 441.0f; return v > t ? t : v; }
    if (v > t) { v -= 1.0f / 441.0f; return v < t ? t : v; }
    return v;
}
static inline fr eread(const struct hot *h, u32 d)
{
    fr z = { 0.0f, 0.0f };
    return d <= h->age ? ELINE[(h->wp - d) & EMASK] : z;
}
static inline void ewrite(struct hot *h, float l, float r)
{
    fr v = { l, r };
    ELINE[h->wp] = v;
    h->wp = (h->wp + 1u) & EMASK;
    if (h->age < 65535u) h->age++;
}

struct par { u32 eff; float x, y, wet, fb, decay, damp; u32 delay; };

/* filter / crush / gate: the same maths as tools/fx_dsp/fx.c */
static fr simple(struct hot *h, const struct par *p, fr in)
{
    float w = p->wet, dry = 1.0f - w;
    fr o;
    if (p->eff == E_GATE) {
        float ph = h->gph + (2.0f + p->x * p->x * 38.0f) * (1.0f / 44100.0f);
        if (ph >= 1.0f) ph -= 1.0f;
        h->gph = ph;
        float e = dry + w * (ph < 0.5f ? 1.0f : 1.0f - p->y);
        o.l = in.l * e; o.r = in.r * e;
        return o;
    }
    for (int c = 0; c < 2; c++) {
        struct chan *s = &h->ch[c];
        float x = c ? in.r : in.l, y;
        if (p->eff == E_CRUSH) {
            float nb = 1.0f + p->y * 15.0f, levels = 1.0f, inv = 1.0f;
            for (int k = (int)nb; k > 0; k--) { levels *= 2.0f; inv *= 0.5f; }
            if (s->cnt == 0) {
                float q = x * levels * 0.5f;
                int qi = (int)(q >= 0.0f ? q + 0.5f : q - 0.5f);
                s->held = (float)qi * 2.0f * inv;
                s->cnt = 1u + (u32)(int)((1.0f - p->x) * 31.0f);
            }
            s->cnt--;
            y = s->held;
        } else {
            float f = 0.012f + p->x * p->x * 1.28f, q = 1.45f - p->y * 1.40f;
            float qm = 3.1f - 1.75f * f;         /* stability, 2026-11-09 */
            if (q < 0.05f) q = 0.05f;
            if (q > qm) q = qm;
            float hp = x - s->lp - q * s->bp;
            s->bp += f * hp;
            s->lp += f * s->bp;
            y = s->lp;
            if (!(y * y < 4096.0f)) { s->lp = s->bp = 0.0f; y = x; }
        }
        y = dry * x + w * y;
        if (c) o.r = y; else o.l = y;
    }
    return o;
}

static fr echo(struct hot *h, const struct par *p, float il, float ir)
{
    if (h->d1 != p->delay && !h->xf) {           /* new time: fade across (12 ms) */
        h->d1 = p->delay;
        h->xf = 512;
    }
    fr a = eread(h, h->d0);
    if (h->xf) {
        fr b = eread(h, h->d1);
        float t = (float)(int)(512u - h->xf) * (1.0f / 512.0f);
        a.l += (b.l - a.l) * t; a.r += (b.r - a.r) * t;
        if (--h->xf == 0) h->d0 = h->d1;
    }
    h->elp.l += 0.6f * (a.l - h->elp.l);         /* repeats get darker */
    h->elp.r += 0.6f * (a.r - h->elp.r);
    ewrite(h, soft(il + p->fb * h->elp.l), soft(ir + p->fb * h->elp.r));
    return a;
}

/* ROLL (2026-12-23): the first `len` frames after the press are recorded and
 * repeated OVER the track, which runs on underneath: let go = it is where it
 * would have been. (Before: the deck's own loop, which stops the track there;
 * not even SLIP brings it back.) The phase is time since the press modulo the
 * length, so a new length stays on the beat. */
#define RMAX 65424u                              /* + the 96 frames of the seam */
static fr rat(const struct hot *h, u32 q, u32 len, fr in)
{
    if (h->rt < len) return in;
    fr a = ELINE[q];
    if (q < 96u) {                               /* seam: from what came after the end */
        fr b = ELINE[len + q];
        float k = (float)(int)q * (1.0f / 96.0f);
        a.l = b.l + (a.l - b.l) * k; a.r = b.r + (a.r - b.r) * k;
    }
    return a;
}
SMALL static fr roll(struct hot *h, const struct par *p, fr in)
{
    if (h->d1 != p->delay && !h->xf) {
        h->d1 = p->delay; h->xf = 256;
        h->q1 = h->rt;
        while (h->q1 >= h->d1) h->q1 -= h->d1;
    }
    if (h->rt < 65536u) ELINE[h->rt] = in;
    fr a = rat(h, h->q0, h->d0, in);
    if (h->xf) {
        fr b = rat(h, h->q1, h->d1, in);
        float t = (float)(int)(256u - h->xf) * (1.0f / 256.0f);
        a.l += (b.l - a.l) * t; a.r += (b.r - a.r) * t;
        if (++h->q1 >= h->d1) h->q1 = 0;
        if (--h->xf == 0) { h->d0 = h->d1; h->q0 = h->q1; }
        else if (++h->q0 >= h->d0) h->q0 = 0;
    } else if (++h->q0 >= h->d0) h->q0 = 0;
    h->rt++;
    if (p->y < 0.65f) {                          /* finger low: the repeats get darker */
        struct par f = { E_FILTER, 0.12f + p->y, 0.43f, 1.0f, 0, 0, 0, 0 };
        a = simple(h, &f, a);
    }
    return a;
}

SMALL static fr flanger(struct hot *h, const struct par *p, float il, float ir)
{
    float ph = h->flph + (0.05f + p->x * p->x * 3.95f) * (1.0f / 44100.0f);
    if (ph >= 1.0f) ph -= 1.0f;
    h->flph = ph;
    float tri = ph < 0.5f ? ph * 2.0f : 2.0f - ph * 2.0f;
    float df = 30.0f + tri * (20.0f + p->y * 280.0f);      /* 0.7 .. 7.5 ms */
    u32 d = (u32)(int)df;
    float t = df - (float)(int)d;
    fr a = eread(h, d), b = eread(h, d + 1u);
    a.l += (b.l - a.l) * t; a.r += (b.r - a.r) * t;
    ewrite(h, soft(il + 0.45f * a.l), soft(ir + 0.45f * a.r));
    return a;
}

/* PITCH with MASTER TEMPO off: two readers half a window (23 ms) apart walk
 * through the last 46 ms at speed k; each is silent when it jumps back */
#define PWIN 2048.0f
SMALL static fr pitcher(struct hot *h, float k, float il, float ir)
{
    ewrite(h, il, ir);
    float ph = h->flph + (1.0f - k) * (1.0f / PWIN);
    if (ph >= 1.0f) ph -= 1.0f;
    if (ph < 0.0f) ph += 1.0f;
    h->flph = ph;
    float g = ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;
    fr o = { 0.0f, 0.0f };
    for (int i = 0; i < 2; i++) {
        float df = 1.0f + ph * PWIN;
        u32 d = (u32)(int)df;
        float t = df - (float)(int)d;
        fr a = eread(h, d), b = eread(h, d + 1u);
        o.l += g * (a.l + (b.l - a.l) * t); o.r += g * (a.r + (b.r - a.r) * t);
        ph += ph < 0.5f ? 0.5f : -0.5f; g = 1.0f - g;
    }
    return o;
}

static fr reverb(struct hot *h, const struct par *p, float il, float ir)
{
    h->rph ^= 1u;
    if (h->rph) {                                /* first of two frames */
        h->rin.l = il; h->rin.r = ir;
        fr o = { 0.5f * (h->rprev.l + h->rnow.l), 0.5f * (h->rprev.r + h->rnow.r) };
        return o;
    }
    fr was = h->rnow;
    float xl = (h->rin.l + il) * 0.11f, xr = (h->rin.r + ir) * 0.11f;
    float sl = 0.0f, sr = 0.0f, tl = 0.0f, tr = 0.0f;
    const float g = p->decay, dm = p->damp;
    const u32 age = h->rage;
    for (int i = 0; i < NC; i++) {
        u32 q = h->rp[i], n = rlen[i];
        fr *m = &RLINE[roff[i] + q];
        fr v = *m;
        if (age < n) v.l = v.r = 0.0f;
        h->cl[i].l += dm * (v.l - h->cl[i].l);
        h->cl[i].r += dm * (v.r - h->cl[i].r);
        fr w = { xl + g * h->cl[i].l, xr + g * h->cl[i].r };
        *m = w;
        h->rp[i] = (u16)(q + 1u >= n ? 0u : q + 1u);
        if (i & 1) { tl += v.l; tr += v.r; } else { sl += v.l; sr += v.r; }
    }
    /* width: the odd combs go to the other side, turned over */
    float al = sl + tr, ar = sr - tl;
    for (int i = NC; i < NC + NA; i++) {
        u32 q = h->rp[i], n = rlen[i];
        fr *m = &RLINE[roff[i] + q];
        fr v = *m;
        if (age < n) v.l = v.r = 0.0f;
        fr o = { v.l - 0.5f * al, v.r - 0.5f * ar };
        fr w = { al + 0.5f * o.l, ar + 0.5f * o.r };
        *m = w;
        h->rp[i] = (u16)(q + 1u >= n ? 0u : q + 1u);
        al = o.l; ar = o.r;
    }
    if (h->rage < 65535u) h->rage++;
    h->rprev = was;
    h->rnow.l = al; h->rnow.r = ar;
    return was;
}

SMALL static void start(struct eng *s, struct hot *h, u32 eff)
{
    /* leaving a sounding tail: what it was adding fades out instead of
     * stopping dead */
    h->res.l += h->last.l; h->res.r += h->last.r;
    h->last.l = h->last.r = 0.0f;
    h->dry = 1.0f; h->wet = 0.0f; h->send = 0.0f;
    h->quiet = h->tail = 0;
    h->rel = 0;
    if (eff <= E_GATE || eff == E_ROLL) {
        for (int c = 0; c < 2; c++) {
            h->ch[c].lp = h->ch[c].bp = h->ch[c].held = 0.0f;
            h->ch[c].cnt = 0;
        }
        h->gph = 0.0f;
        h->rt = h->q0 = h->d0 = h->xf = 0;
    } else if (eff == E_REVERB) {
        h->rage = h->rph = 0;
        h->rprev.l = h->rprev.r = h->rnow.l = h->rnow.r = 0.0f;
        h->rin.l = h->rin.r = 0.0f;
        for (int i = 0; i < NC; i++) h->cl[i].l = h->cl[i].r = 0.0f;
        for (int i = 0; i < NC + NA; i++) h->rp[i] = 0;
    } else {
        h->age = 0;
        h->elp.l = h->elp.r = 0.0f;
        h->d0 = h->d1 = h->xf = 0;
        h->flph = 0.0f;
    }
    s->cur = eff;
}

/* how loud: the track, the effect, what goes into the effect. ECHO at depth 0 =
 * ECHO OUT: no track, nothing new into the echo, only what rings */
SMALL static void gains(u32 eff, u32 w, float wet, float *g)
{
    int out = eff == E_ECHO && !(w & 0x3E0u);
    if (out) wet = 1.0f;
    g[0] = 1.0f - (out ? 1.0f : eff == E_REVERB ? 0.6f : 0.4f) * wet;
    g[1] = eff == E_ECHO ? 0.85f * wet : eff == E_FLANGER ? 0.6f * wet : wet;
    g[2] = out ? 0.0f : 1.0f;
}
/* the effect (or the tail of the last one) over x[from..n) -> y */
static __attribute__((noinline)) void fxrun(struct eng *s, u32 w, u32 eff, const fr *x, fr *y, u32 from, u32 n)
{
        struct hot h;                            /* on the (cached) stack */
        u32 *hs = (u32 *)&s->h, *hd = (u32 *)&h;
        const int xi = (int)((w >> 18) & 255u), yi = (int)((w >> 10) & 255u);
        for (u32 i = 0; i < sizeof h / 4u; i++) hd[i] = hs[i];
        if (eff != E_NONE && (eff != s->cur || h.rel)) start(s, &h, eff);      /* (a second roll starts afresh) */
        if (eff == E_NONE && s->cur != E_NONE && s->cur != E_ECHO && s->cur != E_REVERB && s->cur != E_ROLL) {
            if (s->cur == E_FLANGER || s->cur == E_PITCH) { h.res.l += h.last.l; h.res.r += h.last.r; }
            h.last.l = h.last.r = 0.0f;
            s->cur = E_NONE;                     /* no tail: simply off */
        }
        struct par p = { 0 };
        p.eff = s->cur;
        p.x = (float)xi * (1.0f / 255.0f);
        p.y = (float)yi * (1.0f / 255.0f);
        p.wet = (float)(int)((w >> 5) & 31u) * (1.0f / 31.0f);
        /* echo + reverb keep their last settings for the tail */
        static const float zero = 0.0f;
        float tdry = 1.0f, twet = h.wet, tsend = zero;
        float tg[3];
        if (eff != E_NONE) {
            h.tail = 0;
            if (eff == E_ECHO) {
                u32 d = ((w >> 14) & 0xFFFu) * 16u;
                h.tail = (d < 64u ? 64u : d) | ((w >> 10) & 15u) << 16;
                if (!h.d0) h.d0 = h.d1 = h.tail & 0xFFFFu;
            } else if (eff == E_REVERB) h.tail = (u32)xi << 8 | (u32)yi;
            else if (eff == E_ROLL) {
                u32 d = (w >> 10) & 0xFFFFu;
                h.tail = d < 256u ? 256u : d > RMAX ? RMAX : d;
                if (!h.d0) h.d0 = h.d1 = h.tail;
            }
            gains(eff, w, p.wet, tg);
            tdry = tg[0]; twet = tg[1]; tsend = tg[2];
            if (eff == E_ROLL) { p.y = p.wet; twet = 1.0f; tdry = 0.0f; }
            if (eff == E_PITCH) { p.decay = ratio(((xi * 23) >> 8) * 100 - 1100); tdry = 1.0f - p.wet; }
        } else if (s->cur == E_ROLL) { p.y = 1.0f; twet = 0.0f; h.rel = 1; }      /* let go: 10 ms back to the track */
        if (s->cur == E_ROLL) p.delay = h.tail;
        if (s->cur == E_ECHO) {
            p.delay = h.tail & 0xFFFFu;
            p.fb = (float)(int)(h.tail >> 16) * 0.06f;               /* 0 .. 0.9 */
        } else if (s->cur == E_REVERB) {
            p.decay = 0.70f + (float)(int)(h.tail >> 8) * (0.265f / 255.0f);
            p.damp = 0.18f + (float)(int)(h.tail & 255u) * (0.75f / 255.0f);
        }

        float peak = 0.0f;
        for (u32 j = from; j < n; j++) {
            fr in = x[j], o;
            if (s->cur <= E_GATE) o = simple(&h, &p, in);
            else if (s->cur == E_NONE) o = in;
            else if (s->cur == E_ROLL) {
                h.dry = toward(h.dry, tdry);
                h.wet = toward(h.wet, twet);
                fr v = roll(&h, &p, in);
                o.l = in.l * h.dry + v.l * h.wet;
                o.r = in.r * h.dry + v.r * h.wet;
                if (h.wet > 0.0f) peak = 1.0f;
            }
            else {
                h.dry = toward(h.dry, tdry);
                h.wet = toward(h.wet, twet);
                h.send = toward(h.send, tsend);
                float il = in.l * h.send, ir = in.r * h.send;
                fr v = s->cur == E_ECHO ? echo(&h, &p, il, ir)
                     : s->cur == E_REVERB ? reverb(&h, &p, il, ir)
                     : s->cur == E_PITCH ? pitcher(&h, p.decay, il, ir) : flanger(&h, &p, il, ir);
                float a = v.l < 0.0f ? -v.l : v.l, b = v.r < 0.0f ? -v.r : v.r;
                if (a > peak) peak = a;
                if (b > peak) peak = b;
                h.last.l = v.l * h.wet; h.last.r = v.r * h.wet;
                o.l = soft(in.l * h.dry + h.last.l);
                o.r = soft(in.r * h.dry + h.last.r);
            }
            o.l += h.res.l; o.r += h.res.r;
            h.res.l *= 0.99f; h.res.r *= 0.99f;
            y[j] = o;
        }
        if (h.res.l * h.res.l + h.res.r * h.res.r < 1e-9f) h.res.l = h.res.r = 0.0f;
        if (eff == E_NONE && s->cur != E_NONE) {             /* tail: over yet? */
            h.quiet = peak < 0.0004f ? h.quiet + (n - from) : 0u;
            if (h.quiet > (s->cur == E_ROLL ? 0u : s->cur == E_ECHO ? h.d0 + 2048u : 4096u)) {
                h.last.l = h.last.r = 0.0f;
                s->cur = E_NONE;
            }
        } else h.quiet = 0;
        for (u32 i = 0; i < sizeof h / 4u; i++) hs[i] = hd[i];
}

/* what is asked for: the effect word, and the key in cents */
SMALL static u32 getword(struct eng *s)
{
    u32 w = MAILBOX_BD8, t = w >> 30;
    s->word = w;
    if (t == 3u) {
        s->cents = (int)(short)(w & 0xFFFFu);
        w = (w >> 29) & 1u ? s->eword : 0x80000000u;
    } else if (t == 2u) {
        int c = (((int)(w << 27)) >> 27) * 100, d = s->cents - c;
        if (!((w >> 29) & 1u) || d < -50 || d > 50) s->cents = c;      /* no effect: what it says (a fine key comes as 11) */
    } else s->cents = 0;
    s->eword = w;
    return w;
}

int fxe_pull(void)
{
    struct eng *s = &ENG;
    const fr *x = (const fr *)STAGE;
    u32 t0 = tsc();
    if (s->calls++ == 0) {
        s->cur = E_NONE;
        s->h.dry = 1.0f;
        s->sp = (u32)&t0;
        if (tsc() == t0) { tsc_on(); t0 = tsc(); }
    }
    L1DWIBAR = (u32)((const char *)STAGE - 32);  /* see what DMA put in staging */
    L1DWIWC = NFR * 2 + 8;
    while (L1DWIWC) ;

#ifdef BURN                                       /* tests: how much time is left */
    while (tsc() - t0 < BURN) ;
#endif
    u32 w = getword(s);
    int tag = (w >> 30) == 2u, on = tag && ((w >> 29) & 1u);
    u32 eff = on ? (w >> 26) & 7u : E_NONE;

    /* key: fixed per 512-sample chunk, only if staging can feed it */
    int ce = 0;
    if (tag) {
        ce = s->cents;
        if (eff == E_PITCH) ce += (int)((((w >> 18) & 255u) * 23u) >> 8) * 100 - 1100;
        if (ce < -1100) ce = -1100;
        if (ce > 1100) ce = 1100;
    }
    if (eff == E_PITCH) eff = E_NONE;
    u32 valid = STAGE_VALID;
    if (valid > NFR) valid = NFR;
    if (BLOCKNO == 0) {
        float k = ratio(ce);
        s->pk = 0.0f;
        if (ce && (float)(int)(SPEED >> 16) + 2.0f * k < 28.0f) {
            s->pk = k; s->pkinv = ratio(-ce);
        }
    }

    /* which effect runs: the held one, or the tail of the last one */
    fr y[NFR];                                   /* on the (cached) stack */
    int work = eff != E_NONE || s->cur != E_NONE || s->h.res.l != 0.0f || s->h.res.r != 0.0f;
    if (!tag && s->cur != E_NONE) {              /* MODS OFF / panel gone: stop now */
        s->cur = E_NONE; s->have = 0; work = 0;
        s->h.res.l = s->h.res.r = 0.0f;
    }
    if (work && valid) {
        /* frames kept from the last block, if staging really moved on by
         * what the puller used (a jump or a new track replaces it) */
        u32 have = s->have;
        if (have > valid) have = 0;
        if (have && (x[0].l != s->c0.l || x[0].r != s->c0.r ||
                     x[have - 1].l != s->c1.l || x[have - 1].r != s->c1.r)) { have = 0; s->drop++; }
        s->carry += have;
        for (u32 j = 0; j < have; j++) y[j] = s->keep[j];
        fxrun(s, w, eff, x, y, have, valid);
    } else {
        work = 0;
        for (u32 j = 0; j < NFR; j++) y[j] = x[j];           /* bit-exact */
    }
    if (work)
        for (u32 j = valid; j < NFR; j++) y[j] = y[valid - 1];

    float k = s->pk;
    int used;
    if (k != 0.0f && valid >= 4) {               /* key: resample, stretch by speed / k */
        int vl = (int)valid - 1;
        float pos = s->pphi;
        const fr yp = s->yp;
        for (int j = 0; j < NFR; j++, pos += k) {
            int i = (int)pos;
            float t = pos - (float)i;
            if (i >= vl) { i = vl; t = 0.0f; }
            fr a = i ? y[i - 1] : yp, b = y[i];
            fr c = y[i < vl ? i + 1 : vl], d = y[i + 1 < vl ? i + 2 : vl];
            fr o;                                /* Catmull-Rom */
            o.l = b.l + 0.5f * t * (c.l - a.l + t * (2.0f * a.l - 5.0f * b.l + 4.0f * c.l - d.l
                                    + t * (3.0f * (b.l - c.l) + d.l - a.l)));
            o.r = b.r + 0.5f * t * (c.r - a.r + t * (2.0f * a.r - 5.0f * b.r + 4.0f * c.r - d.r
                                    + t * (3.0f * (b.r - c.r) + d.r - a.r)));
            s->pbuf[j] = o;
        }
        u32 sp0 = SPEED, sp1 = (u32)(int)((float)(int)sp0 * s->pkinv);
        u32 dt = tsc() - t0;
        s->tn++; s->tsum += dt; if (dt > s->tmax) s->tmax = dt;
        SPEED = sp1;
        int ny = PULLER();
        if (SPEED == sp1) SPEED = sp0;           /* the host may have changed it */
        float end = s->pphi + (float)ny * k;
        used = (int)end;
        if (used > (int)valid) used = (int)valid;
        s->pphi = end - (float)used;
    } else {
        for (int j = 0; j < NFR; j++) s->pbuf[j] = y[j];
        u32 dt = tsc() - t0;
        s->tn++; s->tsum += dt; if (dt > s->tmax) s->tmax = dt;
        used = PULLER();
    }

    u32 n = used < 0 ? 0u : (u32)used > valid ? valid : (u32)used;
    if (n) { s->yp = y[n - 1]; s->idle = 0; }
    else if (++s->idle > 2000u && eff == E_NONE && s->cur != E_NONE) {   /* paused: no old tail later */
        s->cur = E_NONE; s->h.last.l = s->h.last.r = 0.0f;
    }
    if (work && s->cur != E_NONE && valid > n) {
        u32 m = valid - n;
        for (u32 j = 0; j < m; j++) s->keep[j] = y[j + n];
        s->c0 = x[n]; s->c1 = x[valid - 1];
        s->have = m;
    } else s->have = 0;
    return used;
}

/* MASTER TEMPO off: after the deck's own resampler */
int fxe_rs(void)
{
    int used = RESAMP();
    struct eng *s = &ENG;
    u32 w = getword(s), eff = (w >> 29) == 5u ? (w >> 26) & 7u : E_NONE;
    s->have = 0;                                 /* nothing carried to the stretcher path */
    if (s->rcalls++ == 0 && s->calls == 0) { s->cur = E_NONE; s->h.dry = 1.0f; }
    if ((w >> 30) != 2u) {                       /* MODS OFF: stop now */
        s->cur = E_NONE; s->h.res.l = s->h.res.r = 0.0f;
        return used;
    }
    if (eff == E_NONE && s->cur == E_NONE && s->h.res.l == 0.0f && s->h.res.r == 0.0f) return used;
    fr x[NOUT], y[NOUT];
    for (int j = 0; j < NOUT; j++) { x[j].l = OUTL[j]; x[j].r = OUTR[j]; }
    fxrun(s, w, eff, x, y, 0, NOUT);
    for (int j = 0; j < NOUT; j++) { OUTL[j] = y[j].l; OUTR[j] = y[j].r; }
    return used;
}
