/* sr.c -- set recorder: writes down what the decks do while a set is played, on this
 * deck's own stick (XDJMODS/SET.LOG). tools/setlog.py turns it into a DAW project.
 *
 * Two halves:
 *  sr_touch  every panel frame (the hit-tester hook, runs all the time): looks at this
 *            deck and at the linked ones and puts what CHANGED in a ring
 *  sr_tick   every pass of the screen task: appends the ring to the file, one open /
 *            write / close every few seconds, so a pulled stick loses seconds only
 * A position is only written when it is not where the last one said it would be (a jump,
 * a loop, a jog move, a new speed), and once a second: ~100 KB an hour.
 *
 * Linked decks: a deck's status packets (some 8 a second) carry the track, the speed and
 * whether it plays, but not where in the track it is. While somebody records, a deck with
 * this mod says it in the 8 bytes a 700 leaves empty (LINKED DECKS uses them the other
 * half of the time, tools/utility/ut.c), always with the time it was true on ITS clock:
 *   +0x114  'S' | check | its ms, low 16 bits
 *   +0x118  kind << 30 | recording << 29 | ..
 *     0  where it is: first after a jump << 28 | plays << 27 | MASTER TEMPO << 26 | ms (23 bits)
 *     1  key changed now << 28 | key in cents (12 bits) << 16 | the least a packet of the
 *        recording deck was late here (its clock against ours, 16 bits)
 *     2  loop on << 28 | loop in (1/150 s)     3  stems << 20 | loop length (1/150 s)
 * Both clocks and both ways of delay known = the converter has its times on ours, however
 * late a packet came. Jumps, loops and keys wait in a queue until they went out twice.
 * A deck without the mod: its beat number, a beat at a time. Nobody records: silence. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNC(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)
#ifndef SYS_MS
#define SYS_MS  0x0B704A80u
#endif
#define POSMS   0x0C0E6D20u             /* ms; from the audio chip: uncached */
#define LEN150  0x0BA3C050u
#define LDEV    0x09D246CCu             /* where the loaded track is from: 1 << 16 | slot << 8 | player (0 = own stick) */
#define LID     0x09D246D0u
#define SPEED   0x0B6C2C50u             /* Q20, what the audio chip is told (brake and jog included) */
#define MTFLAG  0x0B6C4308u
#define SLIPF   0x0B6C3E4Cu
#define LOOPF   0x0BA6D0E4u             /* {flags: 8 running, in, out} */
#define TITLE   0x09D283E0u
#define KEYWORD 0x09D24DD8u
#define MNT_OWN (0x0A8BE6A8u + 3u * 0xA4u)      /* own USB: +4 letter, +8 state (2 = ready) */
#define LINK_ME 0x0A8BE5E8u
#define REC(p)  (0x0A8D0150u + (p) * 0x11Cu)
#define SPMARK  0x53u                   /* our half of the spare bytes */
#define OURS(w) ((w) >> 24 == SPMARK)
#ifndef FLUSH_MS
#define FLUSH_MS 8000u
#endif
#ifndef BEAT_MS
#define BEAT_MS 1000u                   /* a position at least this often */
#endif
#ifndef OFFMS
#define OFFMS 40                        /* ms off the prediction = something happened */
#endif

extern volatile u32 sr_on;              /* fixed place (srhook.S): the UTILITY row and the installer */
extern volatile u32 sr_state;           /* 0 nothing yet, 1 recording, 2 no stick, 3 the stick refused */
struct ev { u32 ms; u8 type, pl; u16 h; u32 a, b; };
enum { E_HEAD = 1, E_TRACK, E_TEXT, E_POS, E_KEY, E_STEMS, E_FX, E_LOOP, E_BEAT, E_LOST, E_ME, E_PEER };
#define RN 224u
static struct ev ring[RN];
static volatile u32 rw, rr;             /* written, read (counts) */
static volatile u32 lost;
u32 sr_n, sr_bytes, sr_writes, sr_fail, sr_worst;       /* events, bytes and files written, refusals, slowest write (ms) */
static u32 t_flush, t_retry;

static struct pst {                     /* what was last written about a player (0 = this deck) */
    u32 id, dev, len, tw, ms, pos, spd, key, stems, fx, lf, cnt, beat, moved, mp, live, fast;
} P[5];
static u32 heard, hpl, dm[2], dt0;      /* another deck records: when it was last heard, which one, how late its packets are */
static struct { u32 b, t; } q[8];       /* what has to go out */
static u32 qw, qr;
static void say(u32 b, u32 t) { if (heard && qw - qr < 8u) { q[qw & 7u].b = b; q[qw & 7u].t = t; qw++; } }

static void put(u32 ms, u32 type, u32 pl, u32 h, u32 a, u32 b)
{
    if (!sr_on) return;
    if (rw - rr >= RN) { lost++; return; }
    struct ev *e = &ring[rw % RN];
    e->ms = ms; e->type = (u8)type; e->pl = (u8)pl; e->h = (u16)h; e->a = a; e->b = b;
    rw++; sr_n++;
}
static void track(struct pst *p, u32 ms, u32 pl, u32 id, u32 dev, u32 len)
{
    if (id == p->id && dev == p->dev && len == p->len) { p->tw = 0; return; }
    if (!p->tw) { p->tw = ms | 1u; return; }                    /* the words change one by one */
    if ((int)(ms - p->tw) < 250) return;
    p->id = id; p->dev = dev; p->len = len; p->ms = 0;
    put(p->tw, E_TRACK, pl, dev & 0xFFFFu, len ? id : 0, len);
    if (!pl && len)
        for (u32 i = 0; i < 10; i++) {
            u32 a = R32(TITLE + 8u * i), b = R32(TITLE + 8u * i + 4u);
            put(ms, E_TEXT, 0, i, a, b);
            if (!(a & 0xFFFFu) || !(a >> 16) || !(b & 0xFFFFu) || !(b >> 16)) break;
        }
    p->tw = 0;
}
/* flags: 1 playing (its position moves), 2 MASTER TEMPO, 4 SLIP */
static void where(struct pst *p, u32 ms, u32 pos, u32 spd, u32 fl)
{
    u32 step = pos != p->mp;                    /* the word has just changed: this is where it is NOW */
    if (step) { p->mp = pos; p->moved = ms; p->live = 1; }
    else if (p->live && ms - p->moved > 120u) p->live = 0;
    fl |= p->live;
    if (p->live && !step) return;
    u32 dt = ms - p->ms;
    int d = (int)(pos - p->pos);
    if (p->live) d -= (int)(dt * (p->spd >> 10) / 1024u);       /* dt stays under ~2 s */
    u32 jump = !p->ms || ((fl ^ p->lf) & 3u) || d > OFFMS || d < -OFFMS;
    /* a dozen quick ones after anything new: the converter lays its line through them */
    if (!jump && spd == p->spd && fl == p->lf && (!p->live || dt < (p->fast ? 80u : BEAT_MS))) return;
    if (p->ms && dt < 15u) return;
    if (jump) say(1u << 28 | (fl & 1u) << 27 | (fl >> 1 & 1u) << 26 | (pos & 0x7FFFFFu), ms);
    if (jump || spd != p->spd) p->fast = 12; else if (p->fast) p->fast--;
    p->ms = ms; p->pos = pos; p->spd = spd; p->lf = fl;
    put(ms, E_POS, 0, fl, pos, spd);
}
static u32 val(u32 *old, u32 v, u32 ms, u32 type) { if (v == *old) return 0; *old = v; put(ms, type, 0, v & 0xFFFFu, v, 0); return 1; }

static void own(u32 ms)
{
    struct pst *p = &P[0];
    static u32 l0, l1, l2;
    u32 len = R32(UNC(LEN150));
    track(p, ms, 0, R32(LID), R32(LDEV), len);
    if (!len) return;
    u32 fl = (R8(MTFLAG) ? 2u : 0) | (R32(SLIPF) == 1u ? 4u : 0);
    if (!p->tw) where(p, ms, R32(UNC(POSMS)), R32(SPEED), fl);
    u32 a = R32(LOOPF) & 8u, b = R32(LOOPF + 4u), c = R32(LOOPF + 8u);
    if (a != l0 || (a && (b != l1 || c != l2))) {
        l0 = a; l1 = b; l2 = c; put(ms, E_LOOP, 0, a >> 3, b, c);
        say(2u << 30 | a << 25 | (b & 0xFFFFFu), ms); say(3u << 30 | (R8(PMASK) & 15u) << 20 | ((c - b) & 0xFFFFFu), ms);
    }
    if (val(&p->key, R8(RTKEY) * 100u + (u32)(int)R32(TFXFINE), ms, E_KEY)) say(1u << 30 | 1u << 28 | (p->key & 0xFFFu) << 16, ms);
    if (val(&p->stems, R8(PMASK) & 15u, ms, E_STEMS)) say(3u << 30 | p->stems << 20, ms);
    if (R32(KEYWORD) != p->fx && ms - p->cnt > 40u) { p->cnt = ms; p->fx = R32(KEYWORD); put(ms, E_FX, 0, 0, p->fx, 0); }
}
static void hush(void)                       /* no old position may go out */
{
    u32 me = R32(LINK_ME);
    if (!OURS(R32(REC(0) + 0x114u))) return;
    R32(REC(0) + 0x114u) = R32(REC(0) + 0x118u) = 0;
    if (me >= 1u && me <= 4u) R32(REC(me) + 0x114u) = R32(REC(me) + 0x118u) = 0;
}
/* another 700 is linked and nothing else (UTILITY's rule for LINKED DECKS: other gear gets the stock message) */
static u32 only700(u32 me)
{
    static const u8 nm[8] = "XDJ-700";
    u32 p, i, n = 0;
    for (p = 1; p <= 4u; p++) {
        if (p == me || !R8(REC(p) + 0x0Bu)) continue;
        for (i = 0; i < 8u; i++) if (R8(REC(p) + 0x0Bu + i) != nm[i]) return 0;
        n = 1;
    }
    return n;
}
static u32 chk(u32 b, u32 t) { b ^= t & 0xFFFFu; return (b ^ b >> 8 ^ b >> 16 ^ b >> 24 ^ 0x5Au) & 255u; }
static u32 late(void) { return (short)(dm[1] - dm[0]) < 0 ? dm[1] : dm[0]; }
static void tell(u32 ms)
{
    static u32 ev, c0;
    struct pst *p = &P[0];
    u32 me = R32(LINK_ME), c, b, t = ms;
    if (me < 1u || me > 4u) return;
    if (ms % 1000u < 500u || !(sr_on || heard) || !only700(me)) { ev = 0; hush(); return; }    /* the other half is LINKED DECKS' */
    c = R32(REC(0) + 0xC8u);                                    /* counts the packets sent */
    if (ev) { if (c - c0 < 2u) return; qr++; ev = 0; }
    if (qr != qw) { b = q[qr & 7u].b; t = q[qr & 7u].t; ev = 1; c0 = c; }
    else if (!(c & 3u) || !p->id || !p->ms) b = 1u << 30 | (p->key & 0xFFFu) << 16 | (heard ? late() & 0xFFFFu : 0xFFFFu);
    else { b = p->live << 27 | (p->lf >> 1 & 1u) << 26 | (p->mp & 0x7FFFFFu); if (p->live) t = p->moved; }
    if (sr_on) b |= 1u << 29;
    R32(REC(0) + 0x118u) = R32(REC(me) + 0x118u) = b;
    R32(REC(0) + 0x114u) = R32(REC(me) + 0x114u) = SPMARK << 24 | chk(b, t) << 16 | (t & 0xFFFFu);
}
static void other(u32 ms, u32 pl)
{
    struct pst *p = &P[pl];
    u32 r = REC(pl), c = R32(r + 0xC8u);
    if (!R8(r + 0x0Bu) || c == p->cnt) return;                  /* nobody there, or no new packet */
    p->cnt = c;
    u32 fl = R8(r + 0x89u), spd = R32(r + 0x8Cu) & 0xFFFFFFu, a = R32(r + 0x114u), b = R32(r + 0x118u);
    u32 id = R32(r + 0x2Cu), dev = (u32)R8(r + 0x29u) << 8 | R8(r + 0x28u);
    track(p, ms, pl, id, dev, id ? 1u : 0);
    if (!id) return;
    if (OURS(a) && (a >> 16 & 255u) == chk(b, a)) {
        p->mp = ms | 1u;
        if (b >> 29 & 1u && (!heard || pl <= hpl)) {
            u32 d = (ms - a) & 0xFFFFu;
            if (!heard || pl != hpl) { dm[0] = dm[1] = d; dt0 = ms; }
            else if (ms - dt0 > 8000u) { dt0 = ms; dm[1] = dm[0]; dm[0] = d; }
            else if ((short)(d - dm[0]) < 0) dm[0] = d;
            hpl = pl; heard = ms | 1u;
        }
        put(ms, E_PEER, pl, a & 0xFFFFu, b, spd | (fl >> 6 & 1u) << 24);
    } else if (!p->tw && (!p->mp || ms - p->mp > 3000u)) {
        u32 n = R32(r + 0xA0u);
        u32 d = ms - p->moved;                                  /* the beat came between the packet before and this one */
        if (n && n != p->beat) { put(ms, E_BEAT, pl, (fl >> 6 & 1u) | R8(r + 0xA6u) << 8, n, spd | (n == p->beat + 1u && d < 256u ? d << 24 : 0)); p->beat = n; }
        p->moved = ms;
    }
}

void sr_touch(void)
{
    static u32 ms0, started, me0;
    u32 ms = R32(SYS_MS);
    if (ms == ms0) return;
    ms0 = ms;
    tell(ms);
    if (heard && (int)(ms - heard) > 4000) { heard = 0; qr = qw; }
    if (!sr_on) { started = 0; sr_state = 0; goto look; }
    if (!started) {
        started = 1; sr_state = sr_state == 1u ? 1u : 0;
        for (u32 i = 0; i < sizeof P / 4; i++) ((u32 *)P)[i] = 0;
        put(ms, E_HEAD, 0, 2, 0x31525358u, R32(LINK_ME));       /* "XSR1", version 2 */
    }
    if (R32(LINK_ME) != me0 || started == 1u) { started = 2; me0 = R32(LINK_ME); put(ms, E_ME, 0, 0, me0, 0); }     /* known only once the link is up */
    if (lost && rw - rr < RN / 2) { u32 n = lost; lost = 0; put(ms, E_LOST, 0, 0, n, 0); for (u32 i = 0; i < 5; i++) P[i].ms = 0; }
look:
    if (sr_on || heard) own(ms);
    for (u32 pl = 1, me = R32(LINK_ME); pl <= 4; pl++) if (pl != me) other(ms, pl);
}

/* on the private stack the deck's file code needs (srhook.S sr_call) */
static void sr_write(void)
{
    static const u16 F[] = u"C:/XDJMODS/SET.LOG";
    static const u32 MODE_A = 'a';
    u16 p[sizeof F / 2];
    u32 i, l = R8(MNT_OWN + 4u), n = rw - rr, t = R32(SYS_MS);
    if (l < 'A' || l > 'Z' || !n) return;
    for (i = 0; (p[i] = F[i]) != 0; i++) ;
    p[0] = (u16)l;
    void *h = ((void *(*)(const u16 *, const void *, void *))0x08DDF53Cu)(p, &MODE_A, 0);
    if (!h) { sr_fail++; sr_state = 3; return; }
    while (n) {
        u32 k = RN - rr % RN;
        if (k > n) k = n;
        int g = ((int (*)(const void *, int, int, void *, u32))0x08DDFF3Au)(&ring[rr % RN], 1, (int)(k * 16u), h, 0xA80B84A0u);
        if (g != (int)(k * 16u)) { sr_fail++; sr_state = 3; break; }
        rr += k; n -= k; sr_bytes += k * 16u;
    }
    ((int (*)(void *, void *))0x08DDF992u)(h, 0);
    if (!n) { sr_writes++; sr_state = 1; }
    t = R32(SYS_MS) - t;
    if (t > sr_worst) sr_worst = t;
}
extern void sr_call(void (*f)(void), u32 stack);

void sr_tick(void)
{
    u32 ms = R32(SYS_MS), n = rw - rr;
    if (!n || (ms - t_flush < FLUSH_MS && n < RN / 3)) return;
    if (R32(MNT_OWN + 8u) != 2u) { if (sr_on) sr_state = 2; return; }
    if (sr_state == 3u && ms - t_retry < 10000u) return;        /* full or locked: not at every pass */
    t_flush = t_retry = ms;
    sr_call(sr_write, 0x09A40000u);
}
