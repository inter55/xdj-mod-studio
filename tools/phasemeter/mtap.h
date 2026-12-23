/* mtap.h -- the linked deck's beat, shared by the phase meter (pm.c) and the
 * CDJ screens (viewengine/ve.c). Needs u32/u8, R32, R8, UNCACHED. */
/* ---- master (linked deck) tap ----
 * The deck keeps every linked player's last STATUS PACKET in an array
 * (receiver FUN_08CF66A6: record = 0x0A8D0150 + player * 0x11C, fields at
 * their packet offsets; index 0 = this deck itself, 1..4 = players):
 *   +0x89 flags: 0x40 playing, 0x20 tempo master   +0xA6 beat in bar 1..4
 * and its own player number at 0x0A8BE5E8 (FUN_08CF66A6 / FUN_08CFABBC
 * compare the packet's sender with it). 0x0A8BE660 + player = that player's
 * bar from its beat packets (finer than the 5-a-second status; the receiver
 * 0x08D40C20 stores packet byte 0x5C at the sender's number, byte 0x5F).
 * Until 2026-12-23 this read 0x0A8BE662 = PLAYER 2's as "the master's": with
 * three decks the row ran on player 2's beat whoever was master.
 * Until 2026-12-13 the row followed 0x0A8D042E (= player 2's record, so
 * nothing for other player numbers, and player 2 saw ITSELF) and 0x0A8BE662
 * with no master check (a deck playing alone is the master: both rows
 * moved, Reddit 2026-12-01). Now: follow another player that is PLAYING,
 * the master first; nobody else playing = the ruler holds still (2.1.1+: on
 * the master, or whoever has a track loaded). THIS deck is the master: there
 * is nothing to follow and no row (three decks, 2026-12-23). */
#define LINK_ST(p)  (0x0A8D0150u + (u32)(p) * 0x11Cu)
#define LINK_ME     0x0A8BE5E8u
#define LINK_MINE   0x0A8BE304u  /* 1 = this deck is the master (0x08DA1F02: cleared once another one says it is) */
#define ST_FLAGS    0x89u
#define ST_BAR      0xA6u
#define BEAT_OF(p)  (0x0A8BE660u + (u32)(p))
#define MST_MAXP   3000u              /* ms: slower than ~20 BPM = noise */
/* The master is timed on the firmware's 1 ms SYSTEM clock, NOT on POSL:
 * POSL is THIS deck's track position and stands still while this deck is
 * paused -- exactly when you sync to a playing master (first build used
 * POSL: every interval measured 0 ms, the period never set, the orange
 * row stayed empty). 0x0B704A80 is incremented by the TMU underflow ISR
 * at 0x08D632C0 (clears TCR.UNF @0xFFD9001C, then [0x0B704A80] += 1);
 * emulator: 1.000 per ms vs the 3 ms heartbeat / 10 ms / 100 ms
 * counters (2026-11-01, independent of play state). */
#define SYS_MS     0x0B704A80u

typedef struct {
    u32 prev;                    /* last raw bar (0 = not seen yet) */
    u32 bar;                     /* bar at the last accepted change (1..4) */
    u32 pos;                     /* monotonic beat count (per change) */
    u32 t;                       /* SYS_MS of the last accepted change */
    u32 p;                       /* smoothed period (ms); 0 = unknown */
    u32 a;                       /* smoothed beat time (ms) the row draws on */
    u32 lock;                    /* changes counted towards a lock (5 = locked) */
    u32 s0;                      /* SYS_MS where that count started */
    u32 miss;                    /* stray changes in a row while locked */
    int slew;                    /* ms still to move `a` by, one per screen */
    u32 b;                       /* plain beat clock */
    int lo;                      /* how late the earliest sightings are against it */
} mtap;
/* two per player (1..4): its status, its beat packets. All of them run all the
 * time, so the row is on the beat at once when another deck becomes master. */
static mtap mt[9];
#define MT(p)       (&mt[2u * (p) - 2u])
#define MT_NONE     8u           /* always empty: no row */
u32 pm_peer;                     /* player the row follows, 0 = nobody (diag) */
static u32 m_sel;                /* the tap the orange row draws from (p = 0: no row) */
u32 pm_mtap;                     /* accepted changes, all taps (diag) */
u32 pm_msel;                     /* the tap the row follows (diag) */

/* 2026-11-24 report (1.2, stick loader): "Phase meter 1 is choppy and
 * stuttering when linked". Two causes, both fixed here:
 *  1. the row was anchored on the RAW time we saw each bar change. That time
 *     carries the link's delivery jitter and our own frame rate, so every
 *     beat the whole ruler snapped by tens of ms (several px). It now draws
 *     on a smoothed beat time `a`: each change moves it a quarter of the way
 *     to the observed time (a phase-locked loop), a big error (a jump or a
 *     new track) snaps.
 *  2. with both players playing, the row flipped between two players every
 *     beat. It now follows ONE player (see above) until that one stops. */
u32 pm_mrelock;                  /* loop lost and relocked (diag) */
/* The exact beat length from the player's own status packet: track BPM x100 at
 * +0x90 (valid when +0x92 = 0x8000), tempo at +0x8C (0x100000 = 100 %) (deck
 * 2026-12-13). 0 = not known. */
static u32 st_period(u32 pl)
{
    u32 r = LINK_ST(pl), b = *(volatile u16 *)UNCACHED(r + 0x90u);
    u32 t = (R32(UNCACHED(r + 0x8Cu)) & 0xFFFFFFu) >> 8;
    if (*(volatile u16 *)UNCACHED(r + 0x92u) != 0x8000u || b < 2000u || b > 50000u || t < 256u) return 0;
    return (6000000u / b * 4096u + (6000000u % b) * 4096u / b) / t;
}
#ifndef MTAP_FN
#define MTAP_FN                 /* the view engine compiles these for size */
#endif
/* With the beat length known only the beat TIME is open. A player that is not
 * the master shows its beat in the status packets alone, 5 a second: every
 * change is seen 0..200 ms LATE, never early. Here `b` is a plain beat clock
 * (one period a beat); each sighting says how late it was against it, and the
 * EARLIEST of them (`lo`), less what even that one is late on average, is the
 * true beat. The row moves there a little per screen.
 * `lo` may only creep up again, a bit each beat. Until 2.1.1 it was the
 * earliest of the last 8, and a sighting was judged against `b` itself:
 *  - `b` loses up to 1 ms a beat (the period is whole ms), so after a minute
 *    or more a good sighting looked like a jump: the row snapped and took
 *    seconds to slide back;
 *  - near 150 BPM the beats and the packets run almost in step, 8 sightings in
 *    a row are all late and the row sat up to half a beat off. */
MTAP_FN static void tap_known(mtap *m, u32 v, u32 ms, u32 p, int late)      /* late: from status packets */
{
    int s = m->slew / 16;
    if (m->slew) { if (!s) s = m->slew > 0 ? 1 : -1; m->a += (u32)s; m->slew -= s; }
    if (v < 1 || v > 4) return;
    m->p = p;                                    /* known at once: the row shows from the first */
    if (!m->prev) { m->prev = m->bar = v; m->t = m->a = ms; m->lock = 0; return; }   /* sighting on */
    if (v == m->prev) return;
    int seq = v == (m->prev % 4) + 1;
    m->prev = m->bar = v;
    m->t = ms; m->pos++;
    pm_mtap++;
    m->b += p;                                   /* exactly one beat on */
    int err = (int)(ms - m->b), d = err - m->lo, lim = (int)p * 2 / 3;
    if (!m->lock || !seq || d > lim || d < -lim) {         /* first beat, or it jumped */
        if (m->lock && seq && ++m->miss < 2) { m->a += p; return; }
        if (m->lock) pm_mrelock++;
        m->a = m->b = ms; m->slew = 0; m->lock = 5; m->miss = 0;
        m->lo = 0;
        return;
    }
    m->miss = 0;
    m->a += p;
    m->lo = d < 0 ? err : m->lo + 1 + d / 128;
    m->slew = (int)(m->b + (u32)m->lo - m->a) - (late ? 22 : 8);
}
MTAP_FN static void tap_one(mtap *m, u32 v, u32 ms)
{
    if (v < 1 || v > 4) return;                  /* mid-write / not live */
    if (!m->prev) {                              /* first sighting */
        m->prev = m->bar = v;
        m->t = m->a = ms;
        return;
    }
    if (v == m->prev) return;
    if (v != (m->prev % 4) + 1) return;          /* not a 1..4 beat step */
    u32 d = ms - m->t;
    m->prev = m->bar = v;                        /* exactly one beat */
    m->t = ms;
    m->pos++;
    pm_mtap++;
    if (m->lock < 5) {                           /* not locked yet */
        if (!m->lock || d <= 150 || d >= MST_MAXP) {
            m->s0 = ms;                          /* (re)start the count */
            m->lock = 1;
        } else {
            m->lock++;                           /* average over the span: */
            m->p = (ms - m->s0) / (m->lock - 1); /* jitter / beats, no EMA */
        }
        if (m->p) m->a = ms;
        return;
    }
    /* locked: nearest predicted beat to this change; the beat time moves a
     * quarter and the period a sixteenth of the error (2nd-order loop). One
     * stray change is ignored; two in a row = the master really jumped. */
    int p = (int)m->p, e = (int)(ms - m->a);
    int n = (e + p / 2) / p;
    if (n < 1) n = 1;
    int err = e - n * p;
    if (err > p / 3 || err < -(p / 3) || n > 4) {
        if (++m->miss < 2) return;
        m->miss = 0;
        m->a = m->s0 = ms;                       /* jump / new track: relock */
        m->lock = 1;
        pm_mrelock++;
        return;
    }
    m->miss = 0;
    m->a = m->a + (u32)(n * p) + (u32)(err / 4);
    p += err / (16 * n);
    if (p > 150 && p < (int)MST_MAXP) m->p = (u32)p;
}

/* a tap that changed within the last 4 periods is the one that is playing */
static int fresh(const mtap *m, u32 ms)
{
    return m->p && (int)(ms - m->t) < (int)(4 * m->p + 500);
}

u32 pm_mflip;                    /* times the followed player changed (diag) */
/* one linked player's two taps -> playing? */
MTAP_FN static u32 tap_player(u32 pl, u32 ms)
{
    mtap *s = MT(pl), *b = s + 1;                /* status, beat packets */
    u32 p = st_period(pl), play = R8(UNCACHED(LINK_ST(pl) + ST_FLAGS)) & 0x40;
    u32 v = R8(UNCACHED(LINK_ST(pl) + ST_BAR)), w = R8(UNCACHED(BEAT_OF(pl)));
    if (!play) {
        /* loaded but paused (cued up, not started yet): the row stays where it
         * was, and is there from the start -- until 2.1.1 it was empty until
         * that deck had played two beats. The rulers draw a quiet player at
         * a + 2 periods, so its beat goes 2 back. */
        s->lock = b->lock = 0;                   /* starts again: lock on its first beat */
        if (!p) { s->prev = s->p = b->prev = b->p = 0; return 0; }          /* nothing loaded */
        if (s->prev || v < 1 || v > 4) return 0;
        s->prev = v; s->bar = ((v + 1) & 3) + 1;
        s->p = p; s->t = ms; s->a = ms - 2 * p;
        return 0;
    }
    if (p > 150 && p < MST_MAXP) {
        tap_known(s, v, ms, p, 1);
        tap_known(b, w, ms, p, 0);
    } else {
        tap_one(s, v, ms);
        tap_one(b, w, ms);
    }
    return 1;
}
MTAP_FN static void tap_master(u32 ms)
{
    u32 me = R32(UNCACHED(LINK_ME)), best = 0, score = 0, play = 0;
    for (u32 p = 1; p <= 4; p++) {
        if (p == me) continue;
        u32 f = R8(UNCACHED(LINK_ST(p) + ST_FLAGS)), pl = tap_player(p, ms);
        if (!pl && !MT(p)->p) continue;          /* nothing loaded */
        u32 sc = 1 + (p == pm_peer) + ((f & 0x20) ? 2 : 0) + (pl ? 4 : 0);
        if (sc > score) { score = sc; best = p; play = pl; }
    }
    if (R32(UNCACHED(LINK_MINE)) == 1u || (R8(UNCACHED(LINK_ST(0) + ST_FLAGS)) & 0x20)) best = 0;
    if (best != pm_peer) { pm_peer = best; pm_mflip++; m_sel = MT_NONE; }
    if (!best) { m_sel = MT_NONE; return; }
    /* the beat packets are the finer clock; the status until the first of them
     * and when they went quiet. A paused player's row stays as it was. */
    u32 s = 2 * best - 2;
    if (play) m_sel = s + (mt[s + 1].lock && fresh(&mt[s + 1], ms));
    else if (m_sel == MT_NONE) m_sel = s;
    pm_msel = m_sel;
}
