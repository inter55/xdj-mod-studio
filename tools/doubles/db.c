/* db.c -- instant doubles (2.3): hold SYNC for a second and this deck loads
 * the track that is playing on the linked deck, from the same stick, and runs
 * along with it on the same beat.
 *
 * Only while THIS deck is not playing: it can never replace a track on air.
 *
 * Everything is the deck's own machinery (emulator, real audio chip,
 * 2026-12-28):
 *  load   the main task takes "load this track" from the database task as
 *         message 0x13A0 {1 << 16 | slot << 8 | player (0 = own stick), track number, ...} and
 *         acts on it only when its state word 0x0BA14A1C is 7 (= a load was
 *         asked for, what a push of the knob sets). We set it and send the
 *         same message with the firmware's own sender.
 *  jump   a hot cue pad with state 3 LOADS its cue and plays from it, to the
 *         millisecond (~0.3 s of silence); pressed again it starts at once.
 *         So: borrow pad A with a beat a few beats AHEAD of the other deck,
 *         press it (loads), and press it again in the moment the other deck
 *         reaches that beat. Then pad A gets its own cue back. While waiting,
 *         one practice press tells how long THIS deck takes from key to sound.
 * What the other deck plays, and on which beat it is, comes from its status
 * packets (mtap.h): +0x28 player, +0x29 slot, +0x2A 1 = rekordbox track,
 * +0x2C track number, +0xA0 beat number, +0xA6 bar. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#define MTAP_FN __attribute__((noinline))
#include "../phasemeter/mtap.h"
#ifndef MSOFF
#error "MSOFF missing (tools/doubles/build.sh)"
#endif
#include "db_glyphs.h"
#ifndef HOLD_MS
#define HOLD_MS 1000u
#endif
#ifndef PRESS_MS
#define PRESS_MS 50                     /* key set -> the engine acts */
#endif
#ifndef LOAD_MS
#define LOAD_MS 30000u                  /* a load over LINK that takes longer: give up */
#endif
#define KEYB    0x0B6C7A28u             /* key bitmap of the panel frame */
#define KSNAP   0x0B6C40D8u             /* ... as the key task last saw it (bytes 84..) */
#define SYNCW   0x0B6C4010u             /* SYNC is on */
#define MSTATE  0x0BA14A1Cu             /* main task: 7 = a load was asked for */
#define SENDER  0x08D84452u             /* (message, mailbox, 0, +36, +40 ...) */
#define MAINBOX 0x0A8BCD5Cu             /* its mailbox number (handed out at boot) */
#define LDEV    0x09D246CCu             /* loaded track: 1 (rekordbox) << 16 | slot << 8 | player, 0 = this deck */
#define LID     0x09D246D0u
#define LEN150  0x0BA3C050u
#define PTAB_N  0x0BA3C05Cu
#define PTAB    0x0BA3C060u
#define GOFF    ((int)(short)R16(UNCACHED(0x0BA3C054u)))
#define SLOT0   0x0B6C4118u             /* hot cue pad A, live */
#define PADST   0x0B6C3C78u
#define PADFL   0x0B6C3C68u
#define QGUI    0x0C0E6B5Cu             /* QUANTIZE, 0 = off */
#define SLIPW   0x0B6C3E4Cu             /* SLIP is on: a pad let go would jump back */

enum { IDLE, LOADING, SETTLE, SYNCON, PREP, WAITPAD, FIRE, RUN, QOFF, CAL };
volatile u32 db_state;
u32 db_why, db_runs, db_done; /* why: how the last one ended, see W_* */
enum { W_NONE, W_OK, W_PLAYING, W_NOBODY, W_NOTRACK, W_LOAD, W_GRID, W_LATE, W_PAD };
static u32 s_off;                       /* SLIP likewise: off for the run, then on again */
static u32 q_off, q_t;                  /* we switched QUANTIZE off: with it on, a pad waits for the next beat of THIS
                                         * deck, and that is up to a beat late */
#define POSMS   0x0C0E6D20u             /* this deck's place in the track, ms */
u32 db_lat = PRESS_MS;                  /* key -> sound, ms on the system clock, measured */
static u32 cue_ms, bt_ms;               /* the borrowed cue, the length of its beat in the track */
static volatile int lat_sum, lat_n;
/* The panel hook runs every few ms, the screen's only ~20 times a second: all
 * that has to be on time happens there. The screen side works out WHEN. */
static volatile u32 fire_at, fire_on;   /* press pad A at this time */
static volatile u32 press_new, press_t; /* a press just handed over; when it really went out */
static volatile u32 cal_p;              /* CAL: the other deck's beat length, ms (0 = not known yet) */
static u32 cal_last;
u32 db_miss;                            /* landed somewhere else, tried again (diag) */
u32 db_id, db_dev, db_nb, db_err;       /* track; the beat we start on; lead left at the press (ms) */
static u32 t0, held, hold_t, used, pl, tries, lead, saved[5];
static u32 t1;                          /* LOADING: the track is there since; FIRE: not playing since (0 = is) */
static volatile u32 k_pad, k_sync, k_q, k_s;       /* panel frames left to hold a key for */
u32 db_fwd[3];

/* What it is doing, and why it did not: Classic shows it in the empty strip
 * over the waveform, a look in its title line (ve.c reads db_msg). */
const char *db_msg;
static u32 msg_t;
static const char *const WHY[] = {0, "DOUBLES - IN STEP", "STOP THIS DECK FIRST", "NO OTHER DECK PLAYING",
    "NOT A REKORDBOX TRACK", "TRACK DID NOT LOAD", "NO BEAT GRID", "MISSED THE BEAT",
    "DOUBLES DID NOT START"};
#define MODEW 0x0BA371D4u
static void msg_draw(u32 req)
{
    static const char *shown;
    const u32 *w = (const u32 *)R32(req);
    if (!shown && !db_msg) return;
    u32 mw = R32(MODEW);
    if (R32(0x09A3D000u) == 0x314E4B53u) { shown = 0; return; }          /* a look is on: it says so itself */
    if (mw - 1u > 2u) { shown = 0; return; }               /* (the deck paints the screen anew when it comes back) */
    if (!w || w[13] != 0x4C || w[16] != 0x58 || (w[27] >> 24) != 0x82 || w[29] != 0x032001E0u) return;
    int S = (int)w[17];
    if (S < 800 || S > 1024 || (w[14] & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    u16 *L = (u16 *)UNCACHED(w[14]), bg;
    int y0 = 158, x = 116;
    if (mw == 1u) {
        bg = L[163 * S + 108];                             /* black, or the light theme's white */
        for (int y = 157; y < 169; y++) for (int i = 116; i < 616; i++) L[y * S + i] = bg;
        shown = db_msg;
        if (!shown) return;
    } else {                                               /* BROWSE, TAG LIST: right end of the bar over the list, painted anew every frame */
        shown = 0;
        if (!db_msg) return;
        y0 = 85; bg = L[90 * S + 420]; x = 776;
        for (const char *t = db_msg; *t; t++) for (int i = 0; db_ch[i]; i++) if (db_ch[i] == *t) x -= db_g[db_off[i]];
    }
    u16 ink = (bg >> 5 & 63) > 32 ? 0xA200 : 0xFC60;
    for (const char *t = db_msg; *t; t++) {
        int i = 0;
        while (db_ch[i] && db_ch[i] != *t) i++;
        if (!db_ch[i]) continue;
        const u8 *g = db_g + db_off[i], *b = g + 4;
        for (int j = 0; j < g[2]; j++, b += g[3])
            for (int k = 0; k < 4 * g[3]; k++)
                if ((b[k >> 2] >> (6 - 2 * (k & 3)) & 3) > 1) L[(y0 + g[1] + j) * S + x + k] = ink;
        x += g[0];
    }
}

int db_touch(int down, int x, int y)    /* once per panel frame, before the keys are looked at */
{
    (void)down; (void)x; (void)y;
    u32 now = R32(SYS_MS);
    if (fire_on && (int)(now - fire_at) >= 0) {
        fire_on = 0;
        db_err = now - fire_at;
        if (db_err < 40u) { k_pad = 3; press_new = 1; db_state = RUN; }  /* (later: the screen side takes a new beat) */
    }
    if (k_pad)  { k_pad--;  R8(KEYB + 86) |= 0x40; if (press_new) { press_new = 0; press_t = now; } }
    if (db_state == CAL && cal_p && !press_new && !k_pad) {
        u32 ps = R32(UNCACHED(POSMS));
        if (ps != cal_last) {                   /* just counted on: that is where the deck is now */
            u32 tr = (now - press_t) * bt_ms / cal_p;
            int l = (int)tr - (int)(ps - cue_ms);
            cal_last = ps;
            if (tr >= 150u && tr < 500u && l > -20 && l < 250) { lat_sum += l; lat_n++; }
        }
    }
    if (k_sync) { k_sync--; R8(KEYB + 91) |= 0x40; }
    if (k_q)    { k_q--;    R8(KEYB + 91) |= 0x80; }
    if (k_s)    { k_s--;    R8(KEYB + 91) |= 0x10; }
    return 0;
}

static u32 be_playing(u32 p) { return R8(UNCACHED(LINK_ST(p) + ST_FLAGS)) & 0x40u; }
static void stop(u32 why) { db_why = why; msg_t = R32(SYS_MS); fire_on = 0; db_state = IDLE; k_pad = k_sync = 0; if (why == W_OK) db_done++; }

static void slot_put(const u32 *v, u32 st)
{
    for (int i = 0; i < 4; i++) R32(SLOT0 + 8u + 4u * (u32)i) = v[i];
    R32(PADFL) = 0;
    R32(PADST) = st;
}
static void slot_back(void)             /* its own cue again: it loads on its next press, like after CALL */
{
    u16 s = (u16)saved[0];
    slot_put(saved, s != 0 && s != 0xFFFFu && saved[0] != 0xFFFFFFFFu ? 3 : 0);
}

/* the other deck really stopped? A skip, a jump or a loading cue there is a
 * short stop too: 1 = playing, 0 = wait and see, -1 = stopped for 1.5 s */
static u32 pstop;
static int peer(u32 ms)
{
    if (be_playing(pl)) { pstop = 0; return 1; }
    fire_on = 0;
    if (!pstop) pstop = ms | 1u;
    return (int)(ms - pstop) > 1500 ? -1 : 0;
}

/* the other deck's beat number now, and when that beat was (system clock, ms) */
static int beat_now(u32 *nb, u32 *at, u32 *p)
{
    const mtap *m = &mt[m_sel];
    u32 r = LINK_ST(pl), n = R32(UNCACHED(r + 0xA0u)), b = R8(UNCACHED(r + ST_BAR));
    if (pm_peer != pl || m_sel == MT_NONE || !m->p || m->lock < 5 || n == 0 || n > 20000u || b - 1u > 3u) return 0;
    *nb = n + ((m->bar - b) & 3u);      /* the packet can be a beat behind the tap */
    *at = m->a; *p = m->p;
    return 1;
}

static void start(void)
{
    u32 me = R32(UNCACHED(LINK_ME)), r;
    db_runs++;
    if (be_playing(0)) { stop(W_PLAYING); return; }
    pl = pm_peer;
    if (!pl || pl > 4 || pl == me || !be_playing(pl)) { stop(W_NOBODY); return; }
    r = LINK_ST(pl);
    u32 sp = R8(UNCACHED(r + 0x28u)), sl = R8(UNCACHED(r + 0x29u));
    db_id = R32(UNCACHED(r + 0x2Cu)); db_dev = 1u << 16 | sl << 8 | (sp == me ? 0 : sp);
    if (R8(UNCACHED(r + 0x2Au)) != 1 || !db_id || sp - 1u > 3u || (sl != 2 && sl != 3)) { stop(W_NOTRACK); return; }
    tries = 0; lead = 8; t1 = pstop = 0;
    t0 = R32(SYS_MS);
    if (R32(LID) == db_id && R32(LDEV) == db_dev && R32(LEN150)) { db_state = SYNCON; return; }
    R32(MSTATE) = 7;
    ((u32 (*)(u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32))SENDER)
        (0x13A0u, R32(MAINBOX), 0, db_dev, db_id, 0xC, 4, 0x107, 0x147, 0x3070, 4, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0);
    db_state = LOADING;
}

void db_hook(u32 dev, u32 req)
{
    (void)dev;
    u32 ms = R32(SYS_MS);
    msg_draw(req);
    static u32 last;
    if (ms == last) return;
    last = ms;
    tap_master(ms);
    /* SYNC held? (the key task's own copy: whichever screen the press came from) */
    u32 k = R8(KSNAP + 7u) & 0x40u;
    if (k && !k_sync && db_state == IDLE) {
        if (!held) { held = 1; hold_t = ms; used = 0; }
        else if (!used && ms - hold_t >= HOLD_MS && !R8(MSOFF)) { used = 1; start(); }
    } else if (!k) held = 0;

    if (q_off && db_state == IDLE && !k_q && ms - q_t > 400u) {      /* and on again, however it ended */
        if (!R32(UNCACHED(QGUI))) k_q = 3;
        q_off = 0;
    }
    if (s_off && db_state == IDLE && !k_s && ms - q_t > 400u) {
        if (!R32(SLIPW)) k_s = 3;
        s_off = 0;
    }
    /* another track, or the stick is gone: pad A belongs to somebody else now */
    if (db_state >= SETTLE && (R32(LID) != db_id || R32(LDEV) != db_dev || !R32(LEN150))) { q_t = ms; stop(W_LOAD); }
    db_msg = R8(MSOFF) ? 0 : db_state == LOADING ? "DOUBLES - LOADING" : db_state == FIRE || db_state == RUN ? "WAITING FOR THE BEAT"
           : db_state ? "DOUBLES - GETTING READY" : db_runs && db_why && ms - msg_t < 3000u ? WHY[db_why] : 0;
    u32 nb, at, p, n = R32(PTAB_N);
    int i;
    switch (db_state) {
    case LOADING:
        /* a load starts the track by itself -- unless AUTO CUE is on: then it stands
         * ready at its first sound, and the pad starts it all the same */
        if (R32(LID) == db_id && R32(LDEV) == db_dev && R32(LEN150) && n >= 2 && n <= 20000u) {
            if (!t1) t1 = ms | 1u;
            if (be_playing(0) || (int)(ms - t1) > 1500) { t0 = ms; db_state = SETTLE; }
        } else if (R32(LID) == db_id && R32(LDEV) == db_dev && R32(LEN150)) {
            if (!t1) t1 = ms | 1u;
            if ((int)(ms - t1) > 10000) { stop(W_GRID); break; }       /* never analysed: it is loaded, no more to do */
        } else t1 = 0;
        if (db_state == LOADING && ms - t0 > LOAD_MS) stop(W_LOAD);
        break;
    case SETTLE:
        if (ms - t0 >= 300u) { t0 = ms; db_state = SYNCON; }
        break;
    case SYNCON:                                /* same tempo first: SYNC on, once the finger is off it */
        if (k || k_sync) break;
        if (!R32(SYNCW) && ms - t0 < 1500u) { if (!(tries & 0x100u)) { k_sync = 3; tries |= 0x100u; } break; }
        tries = 0; t0 = ms;
        for (int i = 0; i < 4; i++) saved[i] = R32(SLOT0 + 8u + 4u * (u32)i);
        db_state = PREP;
        break;
    case PREP:
        i = peer(ms);
        if (i < 0) stop(W_NOBODY);
        if (i <= 0) break;
        if (!beat_now(&nb, &at, &p)) { if (ms - t0 > 5000u) stop(W_NOBODY); break; }
        db_nb = nb + lead;
        if (n < 2 || db_nb + 4 > n) { stop(W_GRID); break; }
        {
            int c = (int)R32(PTAB + 8u * (db_nb - 1u)) + GOFF;
            if (c < 0) c = 0;
            cue_ms = (u32)c;
            bt_ms = R32(PTAB + 8u * db_nb) - R32(PTAB + 8u * (db_nb - 1u));
            u32 v[4] = {4u | 1u << 16, (u32)c, 0xFFFFFFFFu, (u32)c * 3u / 20u};
            slot_put(v, 3);
        }
        k_pad = 3; t0 = ms; db_state = WAITPAD;
        break;
    case WAITPAD:                               /* loaded and playing from there: early. Now wait for the other deck */
        if (R32(PADST) == 1 && ms - t0 > 100u) {
            if (!q_off && R32(UNCACHED(QGUI))) { q_off = 1; k_q = 3; }
            if (!s_off && R32(SLIPW)) { s_off = 1; k_s = 3; }
            t0 = ms; db_state = QOFF;
        }
        else if (ms - t0 > 6000u) { slot_back(); stop(W_PAD); }
        break;
    case QOFF:                                  /* QUANTIZE is off by now: the practice press */
        q_t = ms;
        if (ms - t0 < 150u || k_q || k_s) break;
        t0 = ms; t1 = 0; lat_sum = lat_n = 0; cal_p = 0; press_new = 1; k_pad = 3; db_state = CAL;
        break;
    case CAL: {
        q_t = ms;
        u32 dt = ms - t0;
        if (!beat_now(&nb, &at, &p) || bt_ms - 100u > 3000u) { if (dt > 1000u) { cal_p = 0; db_state = FIRE; } break; }
        cal_p = p;                                          /* db_touch measures, 150 .. 500 ms of the track after the press */
        if (dt * bt_ms / p < 550u) break;
        if (lat_n > 3) { int l = lat_sum / lat_n; db_lat = l > 0 ? (u32)l * p / bt_ms : 0; }
        db_state = FIRE;
        break; }
    case FIRE: {
        q_t = ms;
        i = peer(ms);
        if (i < 0) { slot_back(); stop(W_NOBODY); }
        if (i <= 0) break;
        if (be_playing(0)) t1 = 0;                  /* somebody stopped THIS deck: let go */
        else if (!t1) t1 = ms | 1u;
        else if ((int)(ms - t1) > 300) { slot_back(); stop(W_PLAYING); break; }
        if (!beat_now(&nb, &at, &p)) break;
        int left = (int)(at + (db_nb - nb) * p - ms) - (int)db_lat;
        if (left > (int)((lead + 2u) * p) || left < -40) {     /* it jumped, or our load took too long */
            fire_on = 0;
            if (++tries > 4) { slot_back(); stop(W_LATE); break; }
            lead += 4; t0 = ms; db_state = PREP;
            break;
        }
        if (db_state != FIRE) break;                /* (the panel hook was faster) */
        fire_at = ms + (u32)left; t0 = ms;
        if (left > 0) fire_on = 1;
        break; }
    case RUN:
        q_t = ms;
        if ((int)(ms - fire_at) >= 500 && cal_p) {
            /* did it land there? Now and then (emulator, 1 of 2 when the pad had
             * to be loaded a second time) the deck goes to the end of what it has
             * read from the stick instead, half a minute on. Then once more. */
            int off = (int)(R32(UNCACHED(POSMS)) - cue_ms) - (int)((ms - fire_at) * bt_ms / cal_p);
            if (off > 700 || off < -700) {
                db_miss++;
                if (++tries > 4) { slot_back(); stop(W_LATE); break; }
                t0 = ms; db_state = PREP;
                break;
            }
            cal_p = 0;
        }
        if ((int)(ms - fire_at) >= 700) { slot_back(); stop(W_OK); }
        break;
    default: break;
    }
}
