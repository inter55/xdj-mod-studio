/* bj.c -- beat-jump retry for the PERFORM BEAT JUMP pads (GitHub #20).
 *
 * The deck only jumps as far as the audio it has already read in: its
 * handler (0x08D4318E) asks 0x08D2E856/876 for the beats available and exits
 * at 0x08D433B0 when that is below the size row. Right after a big jump it
 * has to read again, so a quick second 16/32/64 was silently dropped.
 *
 * bj_check() sees every answer for actions 1 (Rev1) and 2 (Fwd1) -- the two
 * our pads drive. A refused USER press is queued (max 8 jumps, same direction;
 * another direction replaces the queue). bj_hook() (touch hook, every panel frame) re-presses
 * the key bit for HOLD panel frames every RETRY_MS while nothing else is touching it;
 * an accepted re-press takes one off the queue. Queue gives up GIVEUP_MS after the last press or landed jump,
 * on leaving PERFORM and with MODS OFF. While the previous jump is still
 * travelling (phase word 0x0B6C3E50 != 0) the deck takes a new press and then
 * overwrites it, so a press then is refused here (-1) and queued too.
 * A 64 the deck has no room for (it needs ~30 s of audio read on that side,
 * about its whole buffer) is done as two 32s: the re-press writes 32 into the
 * action's size row and puts the user's size back after. Nothing else of the
 * deck is written. */
typedef unsigned char u8;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R8(a)  (*(volatile u8 *)(a))

#define MODEW   0x0BA371D4u
#define SYS_MS  0x0B704A80u     /* 1 ms system clock */
#define ROWS    0xA80B7D18u     /* {beats, rev} per action, uncached */
#define JPHASE  0x0B6C3E50u     /* jump phase: 0 idle, 4/8 a jump in flight */
#define KEY93   0x0B6C7A85u     /* Fwd1 = bit 0x80 */
#define KEY94   0x0B6C7A86u     /* Rev1 = bit 0x04 */
#ifndef MSOFF
#error MSOFF
#endif
#ifndef PST
#error PST
#endif
#ifndef PAYDOWN
#error PAYDOWN
#endif
#ifndef RETRY_MS
#define RETRY_MS 120u
#endif
#ifndef GIVEUP_MS
#define GIVEUP_MS 8000u
#endif
#ifndef FLIGHT_MS
#define FLIGHT_MS 2500u
#endif
#define QMAX 8u
#define HOLD 3u                 /* panel frames the re-press holds the key */

u32 bj_refused, bj_retries, bj_landed, bj_dropped, bj_avail;   /* diagnostics */
static u8 q_act, q_n, fire, hold, rw_on;
static int q_beats, rw_val;        /* queued jump size; row value we replaced */
static u32 q_t, q_next, p_since;

static void bit(u32 act, int on)
{
    u32 a = act == 2u ? KEY93 : KEY94;
    u8 m = act == 2u ? 0x80u : 0x04u;
    R8(a) = on ? (u8)(R8(a) | m) : (u8)(R8(a) & (u8)~m);
}

/* is the previous jump still travelling? (bounded: a phase word that never
 * clears must not block jumps for good) */
static int in_flight(u32 now)
{
    if (!R32(JPHASE)) return 0;
    if (!p_since) p_since = now ? now : 1u;
    return now - p_since < FLIGHT_MS;
}

static void enqueue(u32 act, int beats, int n, u32 now)
{
    if (q_act != act || q_beats != beats) { q_act = (u8)act; q_beats = beats; q_n = 0; }
    q_n = (u8)(q_n + n > QMAX ? QMAX : q_n + n);
    q_t = now;
    q_next = now + RETRY_MS;
}

/* our re-press of a split jump writes the half size into the action's row;
 * put the user's size back once nothing of ours is in flight (and only if the
 * row still holds what we wrote: a new pad tap rewrites it). */
static void row_restore(void)
{
    if (!rw_on) return;
    u32 a = ROWS + q_act * 8u;
    if ((int)R32(a) == q_beats) R32(a) = (u32)rw_val;
    rw_on = 0;
}

int bj_check(int avail, u32 act)
{
    if (act != 1u && act != 2u) return avail;
    int need = (int)R32(ROWS + act * 8u);
    bj_avail = (u32)avail;
    u32 now = R32(SYS_MS);
    int mine = R8(MSOFF) == 0 && R32(MODEW) == 7u;
    int ok = avail >= need;
    if (mine && ok && in_flight(now)) ok = 0;   /* the deck would overwrite it */
    u8 l = R8(PST);
    if (fire && !(l >= 1u && l <= 14u)) {   /* our own re-press (the pads'
                                   latch holds a jump code for a user press) */
        fire = 0;
        if (ok) { bj_landed++; if (q_n) q_n--; q_t = now; return avail; }
        if (avail < need && q_beats >= 64) {     /* still no room: 2 x half */
            q_beats /= 2;
            q_n = (u8)(q_n * 2u > QMAX ? QMAX : q_n * 2u);
        }
        return -1;
    }
    fire = 0;
    if (ok || !mine) return avail;          /* a press the deck takes */
    bj_refused++;
    if (avail < need && need >= 64)
        enqueue(act, need / 2, 2, now);     /* no room for 64: do 2 x 32 */
    else
        enqueue(act, need, 1, now);
    return -1;
}

static void queue_run(u32 down)
{
    u32 now = R32(SYS_MS);
    if (!R32(JPHASE)) p_since = 0;
    if (!q_n && !hold && !rw_on) return;
    if (hold) {                 /* key bit up for HOLD frames, then drop it */
        if (--hold == 0) bit(q_act, 0);
        return;
    }
    if (!q_n) {                 /* queue done: user's size back once landed */
        if (!R32(JPHASE)) row_restore();
        return;
    }
    if (R8(MSOFF) || R32(MODEW) != 7u || now - q_t > GIVEUP_MS) {
        bj_dropped += q_n;
        q_n = 0; fire = 0;
        row_restore();
        return;
    }
    if (down || (R8(PAYDOWN) & 1u) || R8(PST)) return;   /* a finger / pads busy */
    if ((int)(now - q_next) < 0) return;
    if ((R8(KEY93) & 0x80u) || (R8(KEY94) & 0x04u)) return;
    u32 ra = ROWS + q_act * 8u;
    if ((int)R32(ra) != q_beats) {          /* split jump: half size in the row */
        if (!rw_on) { rw_val = (int)R32(ra); rw_on = 1; }
        R32(ra) = (u32)q_beats;
    }
    fire = 1;
    bit(q_act, 1);
    hold = HOLD;
    bj_retries++;
    q_next = now + RETRY_MS;
}

/* ---- what the touch panel reports is not what the finger does (GitHub #22,
 * 2026-12-23: "it fails on all jumps ... the classic one" too) ----
 * The pads take a press by its FIRST reading, and more than 48 px of movement
 * makes it a swipe. A first reading beside the pad = the whole press ignored;
 * a wild reading, also while the finger lifts = a swipe, which shows nothing
 * on the first / last size page. So, for the BEAT JUMP row of the deck's own
 * screen (the looks do this themselves, ve.c perf_touch):
 *  - a press is passed on after SETTLE_MS, from where the finger is then (a
 *    shorter tap: when it lifts; the jump comes on lifting anyway);
 *  - just beside a pad = that pad;
 *  - readings far from the last one count only if they last WILD_MS.
 * The pad's number is orange from then until the jump has landed. */
#ifndef SETTLE_MS
#define SETTLE_MS 24u
#endif
#ifndef WILD_MS
#define WILD_MS 28u
#endif
#define LOOK7  0x09A0BFF8u              /* 'VE07' = a look's own PERFORM screen is up */
static const short PADX[6] = {ITEMX};   /* perform_pads ITEMS, all PADW wide */
#define NEAR 10
static u8 st, lit;                /* st: 0 none, 1 settling, 2 passed on, 3 short tap: lift next; lit: pad + 1 */
static u32 t_t0, t_w;
static int lx, ly, was;

/* The deck repaints the row many times a second, so the light is a colour the
 * pads ask for: while lit, their "which ink" word PDKW points at bj_pdk
 * (bjhook.S), which gives orange for text inside [bj_lx, +PADW) of the row. */
#define PDKW (PST + 56u)
extern void bj_pdk(void);
u32 bj_pdkprev; int bj_lx;
static void light(int on)
{
    if (on) {
        bj_lx = PADX[lit - 1];
        if (R32(PDKW) != (u32)&bj_pdk) { bj_pdkprev = R32(PDKW); R32(PDKW) = (u32)&bj_pdk; }
    } else {
        if (R32(PDKW) == (u32)&bj_pdk) R32(PDKW) = bj_pdkprev;
        lit = 0;
    }
    R32(PST + 4u) = 0;                      /* paint the row again */
}
static void snap(int *x, int *y)
{
    if (*y < HCY - NEAR || *y >= HCY + HCH + NEAR) return;
    for (int i = 0; i < 6; i++) {
        int d = *x - PADX[i];
        if (d < -NEAR || d >= PADW + NEAR) continue;
        *x = PADX[i] + (d < 1 ? 1 : d > PADW - 2 ? PADW - 2 : d);
        if (*y < HCY) *y = HCY + 1;
        if (*y >= HCY + HCH) *y = HCY + HCH - 2;
        lit = (u8)(i + 1);
        light(1);
        return;
    }
}
/* a = the hit-tester's arguments as saved by bj_entry: y, x, down */
void bj_hook(int *a)
{
    int x = a[1], y = a[0], down = a[2] != 0, fresh = down && !was;
    u32 now = R32(SYS_MS);
    was = down;
    queue_run((u32)down);
    if (lit && !down && !st && !q_n && !hold && !R8(PST) && !R32(JPHASE)) light(0);
    if (R32(MODEW) != 7u || R8(MSOFF) || R8(PST + 2u) != 1u || R32(LOOK7) == 0x56453037u) { st = 0; return; }
    if (fresh && y >= HCY - 22 && y < HCY + HCH + 22 && x >= PADX[0] - 16 && x < PADX[5] + PADW + 20) { st = 1; t_t0 = now; t_w = 0; }
    if (!st) return;
    if (st == 3 || (!down && st == 2)) { st = 0; if (down) st = 1, t_t0 = now; else return; }
    if (st == 1) {
        if (down) { lx = x; ly = y; }
        if (down && now - t_t0 < SETTLE_MS) { a[2] = a[1] = a[0] = 0; return; }
        snap(&lx, &ly);
        st = down ? 2 : 3;
    } else {
        int d = x - lx;
        if (d <= 40 && d >= -40) { t_w = 0; lx = x; }
        else if (!t_w) t_w = now | 1u;
        else if ((int)(now - t_w) >= (int)WILD_MS) { t_w = 0; lx = x; }
    }
    a[2] = 1; a[1] = lx; a[0] = ly;
}
