/* ut.c -- the mod rows in the deck's own UTILITY screen (XDJ-700 fw 1.15).
 *
 * UTILITY (hold MENU) is a scrolling list driven by a table of 52-byte
 * records (fw 1.15: RAM copy at 0x0E736410, count word 0x0E736750 = 16):
 *   +0 label (UTF-16)  +4 value texts (ptr[])  +8 u16 number of values
 *   +12 current index  +16 index being edited (-1 = not editing)  +20 1
 *   +24..+48 callbacks: init, draw(rec, ui), begin edit, select(rec, i),
 *   commit(rec) -> 1 if changed, query (0), end edit.
 * The installer copies the 16 stock records into ut_tab[0..15] and points
 * the firmware's four table pools here (count -> 21). Our five rows use
 * the stock generic edit callbacks and the stock PLAY MODE draw routine
 * (label + values[index]; nothing row-specific once +16 != -1); only the
 * value lookup and the commit are ours. Same state bytes as the MY
 * SETTINGS rows (tools/mysettings.py), so both menus always agree; a
 * linked deck's 7-row MY SETTINGS popup can't hold them all, UTILITY can.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define R8(a)  (*(volatile u8 *)(a))
#define R32(a) (*(volatile u32 *)(a))

#if !defined(MSOFF) || !defined(MSSAVE) || !defined(MODEB) || !defined(VSELB) \
    || !defined(TW_HEAD) || !defined(TW_QV) || !defined(BRAKE_LIT) || !defined(MSBRAKE) || !defined(MSGATE) \
    || !defined(TS_BASE) || !defined(TS_DATA) || !defined(BRAKE_STOCK) \
    || !defined(PM_MODE) || !defined(PM_PREV) || !defined(TF_HEAD) \
    || !defined(TF_CFG) || !defined(TF_PREV) || !defined(MSHCCOL) || !defined(MSHIDE)
#error address defines missing (tools/utility/build.sh)
#endif

#define R16(a) (*(volatile u16 *)(a))
#define SMALL __attribute__((optimize("Os"), noinline))   /* room is short here, speed is not */

#define MODEW 0x0BA371D4u               /* 1 player, 2 BROWSE, 6 UTILITY, 7 PERFORM */
#define NSTOCK 16
/* UT_LINK (build.sh UT_LINK=1): the settings are kept on the stick, and a deck
 * without any takes a linked deck's when it starts (needs the tick). */
#ifndef UT_LINK
#define UT_LINK 0
#endif
#define NOURS  19
#define CB_NOP   0x08DD0C6Au
#define CB_DRAW  0x08DD0C6Eu       /* PLAY MODE draw: label + values[idx] */
#define CB_BEGIN 0x08DD198Cu
#define CB_SEL   0x08DD1AD0u
#define CB_Q0    0x08DD20A0u
#define CB_END   0x08DD20E2u

/* the TRACK FILTER rows come first so the mod rows keep their places
 * at the end of the list (tests count them from the end) */
/* The order on the deck (tools/utility.py ROWS has the names). The list stops
 * at its end, so the last rows are the quickest to reach: what is used while
 * playing goes there. The six filter rows stay first (K_TF_LAST). */
enum { K_TF, K_TBPM, K_TRNG, K_TKEY, K_TCOL, K_TRAT,            /* finding tracks */
       K_HCCOL, K_KEYS, K_WAVE, K_PHASE, K_THEME, K_LOOK,       /* the screen */
       K_QBV, K_GATE, K_BRAKE, K_HIDE, K_LINK, K_REC, K_MODS };                /* playing */
#define K_TF_LAST K_TRAT

static const u16 L_MODS[] = u"MODS";
static const u16 L_WAVE[] = u"WAVEFORM COLOR";
static const u16 L_PHASE[] = u"PHASE METER";
static const u16 L_HIDE[] = u"VINYL MIXING MODE";
static const u16 L_BRAKE[] = u"VINYL BRAKE LENGTH";
static const u16 L_GATE[] = u"HOT CUE GATE";
static const u16 L_HCCOL[] = u"HOT CUE COLORS";
static const u16 L_QBV[] = u"QUANTIZE BEAT VALUE";
static const u16 L_THEME[] = u"THEME";
static const u16 L_LINK[] = u"LINKED DECKS";
static const u16 L_SREC[] = u"SET RECORDER";
#define SREC_IN  R32(0x098A6000u)        /* tools/setrec, fixed words behind its entry */
#define SREC_ON  R32(0x098A6078u)
static const u16 LD0[] = u"SAME SETTINGS", LD1[] = u"OWN SETTINGS";
static const u16 *const V_LINK[] = {LD0, LD1};
static const u16 L_LOOK[] = u"SCREEN LOOK";
static const u16 L_KEYS[] = u"KEY DISPLAY";
static const u16 KD0[] = u"NOTES (F#m)", KD1[] = u"CAMELOT (11A)";
static const u16 *const V_KEYS[] = {KD0, KD1};
static const u16 L_TF[] = u"TRACK FILTER";
static const u16 L_TBPM[] = u"FILTER BPM";
static const u16 L_TRNG[] = u"FILTER BPM RANGE";
static const u16 L_TKEY[] = u"FILTER RELATED KEY";
static const u16 L_TCOL[] = u"FILTER COLOR";
static const u16 L_TRAT[] = u"FILTER RATING";

static const u16 S_ON[] = u"ON", S_OFF[] = u"OFF", S_GATE[] = u"GATE";
static const u16 S_BLUE[] = u"BLUE/THEME",  /* 2026-11-12 user: blue follows the theme */ S_RGB[] = u"RGB", S_3B[] = u"3-BAND";
static const u16 S_B1[] = u"1X", S_B2[] = u"2X", S_B4[] = u"4X",
                 S_B8[] = u"8X", S_B15[] = u"15X", S_B05[] = u"0.5X";
static const u16 S_NONE[] = u"NOT INSTALLED";

static const u16 *const V_MODS[] = {S_ON, S_OFF};
static const u16 *const V_WAVE[] = {S_BLUE, S_RGB, S_3B};
static const u16 *const V_BRAKE[] = {S_B1, S_B2, S_B4, S_B8, S_B15, S_B05};
static const u16 *const V_GATE[] = {S_OFF, S_GATE};
/* 2026-11-22: colours of the overview hot cue markers (tools/hotcue8 hc.c
 * markers(), byte MSHCCOL): every letter its own / A-C in the deck's colour /
 * all eight in the deck's colour */
static const u16 S_HC8[] = u"8 COLORS", S_HCA[] = u"A-C STOCK", S_HCS[] = u"ALL STOCK";
static const u16 *const V_HCCOL[] = {S_HC8, S_HCA, S_HCS};
/* like the XDJ-1000MK2: TYPE 1 = scrolling beat ruler (tools/phasemeter),
 * TYPE 2 = the deck's own meter. pm_mode 1 / 0. */
static const u16 S_T1[] = u"TYPE 1", S_T2[] = u"TYPE 2";
static const u16 *const V_PHASE[] = {S_T1, S_T2};
/* ON = mix by ear: no BPM, no beat meter and no SYNC / MASTER button on the
 * player and PERFORM screens, in the looks and on the deck's own (byte
 * MSHIDE). */
static const u16 *const V_HIDE[] = {S_OFF, S_ON};
/* QUANTIZE BEAT VALUE: tools/tweaks tw_qv (0 = 1 beat .. 3 = 1/8) */
static const u16 Q1[] = u"1 BEAT", Q2[] = u"1/2 BEAT", Q4[] = u"1/4 BEAT", Q8[] = u"1/8 BEAT";
static const u16 *const V_QBV[] = {Q1, Q2, Q4, Q8};
#define TW_IN (R32(TW_HEAD) == 0x4B455754u)    /* "TWEK": tweaks installed */
#define PM_IN (R32(PM_PREV) != 0)              /* installer sets pm_prev */
static const u16 *const V_TNONE[] = {S_NONE};

/* TRACK FILTER (tools/trackfilter/tf.c): settings struct at TF_CFG
 * read with tf_get(k) / written with tf_put(k, v) (header +16 / +20):
 * k 0 on, 1 bpm (0 off, else BPM), 2 +/- percent 0..6, 3 key (0 off,
 * 1..12 = 1A..12A, 13..24 = 1B..12B; matches related keys), 4 colour
 * bitmask (this row picks one), 5 exact stars. The conditions live in
 * the deck's own filter store and are saved on the stick (RBFLTR.DAT). */
#define TF_IN (R32(TF_HEAD) == 0x544C4654u && R32(TF_PREV) != 0)
#define BPM_LO 60
#define BPM_HI 200
#define NBPM (BPM_HI - BPM_LO + 2)
static const u16 *const V_TF[] = {S_OFF, S_ON};
static u32 bpm_done;
/* tables without room behind the code: in the end of the stick loader's 64 KB
 * (its own part ends 0x0989B548). Filled before they are read. */
#define bpmtxt ((u16 (*)[4])0x0989C000u)                 /* NBPM - 1 */
#define bpmv   ((const u16 **)0x0989C600u)               /* NBPM */
static const u16 R0[] = u"+-0%", R1[] = u"+-1%", R2[] = u"+-2%", R3[] = u"+-3%",
                 R4[] = u"+-4%", R5[] = u"+-5%", R6[] = u"+-6%";
static const u16 *const V_TRNG[] = {R0, R1, R2, R3, R4, R5, R6};
static const u16 K1A[] = u"Abm (1A)", K2A[] = u"Ebm (2A)", K3A[] = u"Bbm (3A)",
    K4A[] = u"Fm (4A)", K5A[] = u"Cm (5A)", K6A[] = u"Gm (6A)", K7A[] = u"Dm (7A)",
    K8A[] = u"Am (8A)", K9A[] = u"Em (9A)", K10A[] = u"Bm (10A)", K11A[] = u"F#m (11A)",
    K12A[] = u"Dbm (12A)", K1B[] = u"B (1B)", K2B[] = u"F# (2B)", K3B[] = u"Db (3B)",
    K4B[] = u"Ab (4B)", K5B[] = u"Eb (5B)", K6B[] = u"Bb (6B)", K7B[] = u"F (7B)",
    K8B[] = u"C (8B)", K9B[] = u"G (9B)", K10B[] = u"D (10B)", K11B[] = u"A (11B)",
    K12B[] = u"E (12B)";
static const u16 *const V_TKEY[] = {S_OFF, K1A, K2A, K3A, K4A, K5A, K6A, K7A, K8A,
    K9A, K10A, K11A, K12A, K1B, K2B, K3B, K4B, K5B, K6B, K7B, K8B, K9B, K10B,
    K11B, K12B};
static const u16 C1[] = u"PINK", C2[] = u"RED", C3[] = u"ORANGE", C4[] = u"YELLOW",
    C5[] = u"GREEN", C6[] = u"AQUA", C7[] = u"BLUE", C8[] = u"PURPLE";
static const u16 *const V_TCOL[] = {S_OFF, C1, C2, C3, C4, C5, C6, C7, C8};
static const u16 S1[] = u"1 STAR", S2[] = u"2 STARS", S3[] = u"3 STARS",
    S4[] = u"4 STARS", S5[] = u"5 STARS";
static const u16 *const V_TRAT[] = {S_OFF, S1, S2, S3, S4, S5};
static const u8 TF_N[] = {2, NBPM, 7, 25, 9, 6};      /* values per row */

SMALL static const u16 *const *tf_vals(int k)
{
    switch (k) {
    case K_TF:   return V_TF;
    case K_TBPM:
        if (!bpm_done) {
            u32 i, b;
            for (i = 0; i < NBPM - 1; i++) {
                b = BPM_LO + i;
                bpmtxt[i][0] = b >= 100 ? '0' + b / 100 : '0' + (b / 10) % 10;
                bpmtxt[i][1] = b >= 100 ? '0' + (b / 10) % 10 : '0' + b % 10;
                bpmtxt[i][2] = b >= 100 ? '0' + b % 10 : 0;
                bpmtxt[i][3] = 0;
                bpmv[i + 1] = bpmtxt[i];
            }
            bpmv[0] = S_OFF; bpm_done = 1;
        }
        return bpmv;
    case K_TRNG: return V_TRNG;
    case K_TKEY: return V_TKEY;
    case K_TCOL: return V_TCOL;
    default:     return V_TRAT;
    }
}
/* the brake K literal per index (MY SETTINGS uses the same list) */
static const u32 BK[6] = {BRAKE_STOCK, BRAKE_STOCK * 2, BRAKE_STOCK * 4,
                          BRAKE_STOCK * 8, BRAKE_STOCK * 15, BRAKE_STOCK / 2};

/* theme names (UPPER ASCII in the theme blob) -> UTF-16 here */
#define MAXT 16
#define tnames ((u16 (*)[17])0x0989C900u)                /* MAXT */
#define tvals  ((const u16 **)0x0989CC00u)               /* MAXT + 1 */

int ut_draw(u32 *r, u32 ui);
int ut_commit(u32 *r);

#define REC(lbl, vals, n) {(u32)(lbl), (u32)(vals), (n), 0, 0xFFFFFFFFu, 1, \
    CB_NOP, (u32)ut_draw, CB_BEGIN, CB_SEL, (u32)ut_commit, CB_Q0, CB_END}

u32 ut_tab[NSTOCK + NOURS][13] = {
    [NSTOCK + K_TF]    = REC(L_TF, V_TNONE, 1),
    [NSTOCK + K_TBPM]  = REC(L_TBPM, V_TNONE, 1),
    [NSTOCK + K_TRNG]  = REC(L_TRNG, V_TNONE, 1),
    [NSTOCK + K_TKEY]  = REC(L_TKEY, V_TNONE, 1),
    [NSTOCK + K_TCOL]  = REC(L_TCOL, V_TNONE, 1),
    [NSTOCK + K_TRAT]  = REC(L_TRAT, V_TNONE, 1),
    [NSTOCK + K_HCCOL] = REC(L_HCCOL, V_HCCOL, 3),
    [NSTOCK + K_KEYS]  = REC(L_KEYS, V_TNONE, 1),
    [NSTOCK + K_WAVE]  = REC(L_WAVE, V_WAVE, 3),
    [NSTOCK + K_PHASE] = REC(L_PHASE, V_PHASE, 2),
    [NSTOCK + K_THEME] = REC(L_THEME, V_TNONE, 1),
    [NSTOCK + K_LOOK]  = REC(L_LOOK, V_TNONE, 1),
    [NSTOCK + K_QBV]   = REC(L_QBV, V_TNONE, 1),
    [NSTOCK + K_GATE]  = REC(L_GATE, V_GATE, 2),
    [NSTOCK + K_BRAKE] = REC(L_BRAKE, V_BRAKE, 6),
    [NSTOCK + K_HIDE]  = REC(L_HIDE, V_HIDE, 2),
    [NSTOCK + K_LINK]  = REC(L_LINK, V_LINK, 2),
    [NSTOCK + K_REC]   = REC(L_SREC, V_TNONE, 1),
    [NSTOCK + K_MODS]  = REC(L_MODS, V_MODS, 2),
};
u32 ut_draws, ut_commits;                 /* diagnostics */

struct ts_hdr {                            /* tools/themesw/ts.c blob head */
    u32 magic, nreg, ns, nt;
    u32 reg_off, s_off, d_off, name_off;
    u8 cur, target, busy, pad;
};

static struct ts_hdr *themes(void)
{
    struct ts_hdr *h = (struct ts_hdr *)TS_DATA;
    if (!R32(TS_BASE) || h->magic != 0x57535458u || h->nt == 0)
        return 0;
    return h;
}

/* 2026-11-03 deck: LIGHT without the light add-on (tools/lighttext)
 * = flipped pictures + WHITE text on a light screen (unreadable).
 * Offer LIGHT only once the add-on has armed itself for it
 * (lt_idx == LIGHT's number, written last by its installer). */
static u32 theme_n(struct ts_hdr *h)
{
    u32 nt = h->nt > MAXT ? MAXT : h->nt;
    if (nt && R32(LT_IDX) != nt) {
        const u8 *s = (const u8 *)h + h->name_off + 16 * (nt - 1);
        if (s[0] == 'L' && s[1] == 'I' && s[2] == 'G' && s[3] == 'H' && s[4] == 'T')
            nt--;
    }
    return nt;
}

/* SCREEN LOOK (2026-12-14): the looks of tools/viewengine, changed on the
 * deck. They live in <stick>:/XDJMODS/LOOKS.BIN (tools/looks_file.py):
 * 16-B head {"XDJL", 1, n, 0}, n x 32 B {name[16], at, length, sum, 0}; each
 * look = its 24-word ve_lz table + the packed screens for PACKED. The file is
 * read into the engine's waveform buffer (free while the engine is off) and
 * checked; only then the engine is told to unpack it. Anything wrong before
 * that = the old look simply comes back. */
#define VE_HEAD  0x09A00000u
#define VE_IN    (R32(VE_HEAD) == 0x31304556u && R32(VE_HEAD + 28) != 0)
#define VE_ON    (*(volatile u32 *)R32(VE_HEAD + 20))
#define VE_LZ    ((volatile u32 *)R32(VE_HEAD + 28))
#define VE_BAD   (*(volatile u32 *)R32(VE_HEAD + 32))
#define ut_look  ((char *)R32(VE_HEAD + 36))     /* name of the look in the engine's memory */
#define VE_CAM   R32(VE_HEAD + 40)                /* -> 1 = keys as Camelot numbers (the looks only) */
#define PACKED   0x09A40000u
#define PACKMAX  0xA0000u
#define LSTACK   0x09A40000u           /* grows down to ~0x09A3E000: engine area, unused */
#define MNT      0xA8BE6A8u            /* own stick in the mount table: player 0, USB */
#define SYSMS    (*(volatile u32 *)0xAB704A80u)
#define POSL     (*(volatile u32 *)0xAC0E6D18u)
#define MAXL 24
typedef struct { char name[16]; u32 at, len, sum, rsv; } look_t;
/* in the engine's area, between its scratch (ends 0x09A3D900) and LSTACK (1.2 KB used): no room behind the code */
#define lk  ((look_t *)0x09A3D900u)                      /* MAXL */
#define lkn ((u16 (*)[17])0x09A3DC00u)                   /* MAXL + 2 */
#define lkv ((const u16 **)0x09A3DF80u)                  /* MAXL + 3 */
#define lkm ((const u16 **)0x09A3E000u)                  /* MAXL + 3 */
static u32 lk_n, lk_try, lk_msgt, lk_want, lk_err;
static u32 ls_own;                      /* LINKED DECKS row: 1 = OWN SETTINGS */
static u32 lp_busy;                     /* ls_tick: a look is being read a piece at a time */
static u32 lp_was, ls_wlook, sv_look;
static void *lp_h;
static const u16 *lk_msg;
u32 ut_lst[4];                          /* diagnostics: reads, switches, last error, r15 */
static const u16 S_CLASSIC[] = u"CLASSIC", S_STOP[] = u"PAUSE TRACK FIRST",
    S_STICK[] = u"NOT ON STICK", S_READ[] = u"READ ERROR", S_LOAD[] = u"LOADING";

/* own stick first, then a linked player's (LINK: the file comes over the
 * network, device type 5; read and seek with the deck's generic media calls) */
static int lk_net;
static const u16 P_LOOKS[] = u"C:/XDJMODS/LOOKS.BIN", P_FILTER[] = u"C:/PIONEER/rekordbox/RBFLTR.DAT";
SMALL static void *lk_open(const u16 *P, u32 last)       /* last = 0: the own stick only */
{
    static const u32 MODE_R = 'r';
    u16 p[sizeof P_FILTER / 2];
    for (u32 pl = 0; pl <= last; pl++) {
        u32 i, a = MNT + pl * 0x3FCu + 3u * 0xA4u, f, k, l = R8(a + 4u), t = 0;
        void *h;
        if (R32(a + 8u) != 2u || l < 'A' || l > 'Z') continue;
        for (i = 0; (p[i] = P[i]) != 0; i++) ;
        p[0] = (u16)l;
        h = ((void *(*)(const u16 *, const void *, void *))0x08DDF53Cu)(p, &MODE_R, 0);
        if (!h) continue;
        f = (u32)h & 3 ? 0 : R32((u32)h);
        if (f && !(f & 3)) {
            k = (R8(f + 17) | 0x20) & 0xFF;
            t = *(volatile u16 *)(0x0C8D8028u + k * 12);
        }
        lk_net = t == 5;
        if (t == 3 || t == 5) return h;
        ((int (*)(void *, void *))0x08DDF992u)(h, 0);
    }
    return 0;
}
SMALL static int lk_read(void *h, u32 to, u32 n)
{
    while (n) {
        u32 cap = lk_net ? 2048u : 16384u;
        int want = n > cap ? (int)cap : (int)n, got;
        if (lk_net) got = ((int (*)(void *, int, int, void *, u32))0x08DDFC96u)((void *)to, 1, want, h, 0xA80B84A0u);
        else got = ((int (*)(void *, int, int, void *))0x08C61A6Cu)((void *)to, 1, want, h);
        if (got != want) return 0;
        to += (u32)got; n -= (u32)got;
    }
    return 1;
}
static int lk_seek(void *h, u32 at)
{
    if (lk_net) return ((int (*)(void *, int, int))0x08DE00D6u)(h, (int)at, 0);
    return ((int (*)(void *, int, int))0x08C62E1Cu)(h, (int)at, 0);
}
static u32 lk_sum(const u8 *b, u32 n) { u32 s = 5381u; while (n--) s = s * 33u + *b++; return s; }

SMALL static void lk_index(void)                  /* on the private stack */
{
    u32 hd[4], i;
    void *h = lk_open(P_LOOKS, 4);
    lk_n = 0;
    if (!h) return;
    ut_lst[0]++;
    if (lk_read(h, (u32)hd, 16) && hd[0] == 0x4C4A4458u && hd[1] == 1 && hd[2] && hd[2] <= MAXL
        && lk_read(h, (u32)lk, hd[2] * 32u)) {
        for (i = 0; i < hd[2]; i++)
            if (lk[i].len < 96u || lk[i].len > PACKMAX || lk[i].name[15]) break;
        if (i == hd[2]) lk_n = i;
    }
    ((int (*)(void *, void *))0x08DDF992u)(h, 0);
}
SMALL static void lk_commit(const u32 *z, u32 n, u32 sum)    /* PACKED holds n bytes: check, then tell the engine */
{
    u32 i;
    lk_err = 3;
    if ((lk_sum((const u8 *)z, 96u) ^ lk_sum((const u8 *)PACKED, n)) != sum) return;
    lk_err = 4;
    for (i = 0; i < 4; i++)                 /* only into the engine's own places */
        if (z[6 * i] < PACKED || z[6 * i + 1] > n || z[6 * i] + z[6 * i + 1] > PACKED + n
            || z[6 * i + 2] < VE_HEAD + 0xD000u || z[6 * i + 2] + z[6 * i + 3] > 0x09B60000u
            || z[6 * i + 4] > z[6 * i + 3]) return;
    for (i = 0; i < 24; i++) if (i % 6) VE_LZ[i] = z[i];
    for (i = 0; i < 4; i++) VE_LZ[18 - 6 * i] = z[18 - 6 * i];
    lk_err = 0;
}
extern void look_call(void (*fn)(void), u32 top);

static int same(const char *a, const char *b)
{
    for (int i = 0; i < 16; i++) { if (a[i] != b[i]) return 0; if (!a[i]) return 1; }
    return 1;
}
static void wide(u16 *d, const char *s)     /* "big-wave" -> "BIG WAVE" */
{
    int i;
    for (i = 0; i < 16 && s[i]; i++) d[i] = s[i] == '-' ? ' ' : s[i] >= 'a' && s[i] <= 'z' ? (u16)(s[i] - 32) : (u8)s[i];
    d[i] = 0;
}
static void nap(void) { u32 t = SYSMS; while (SYSMS - t < 80u) ((void (*)(int))0x08E0335Cu)(5); }
static int moving(void) { u32 p = POSL; nap(); return POSL != p; }     /* is the track running? */
/* the list: CLASSIC, the looks on the stick, then the one in memory if the
 * stick has not got it. -> the current one */
SMALL static u32 look_list(u32 *r, int editing)
{
    u32 i, cur = 0, n = 1;
    if (!VE_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
    if (!editing && !lk_n && (!lk_try || SYSMS - lk_try > 3000u)) {
        look_call(lk_index, LSTACK);
        lk_try = SYSMS | 1u;
    }
    lkv[0] = S_CLASSIC;
    for (i = 0; i < lk_n; i++) {
        wide(lkn[i], lk[i].name);
        lkv[n++] = lkn[i];
        if (same(lk[i].name, ut_look)) cur = i + 1;
    }
    if (!cur && ut_look[0]) { wide(lkn[MAXL], ut_look); cur = n; lkv[n++] = lkn[MAXL]; }
    if (!VE_ON) cur = 0;
    r[1] = (u32)lkv; r[2] = n;
    if (lk_msg && !editing) {
        if (SYSMS - lk_msgt < 4000u) { for (i = 0; i < n; i++) lkm[i] = lk_msg; r[1] = (u32)lkm; }
        else lk_msg = 0;
    }
    return cur;
}
/* At power-on the engine waits, on the deck's own screen, until it is known
 * which look comes back (ls_tick): 1 = waiting, 2 = done. The one in the mods
 * file showed first, for seconds (deck, 2026-12-23). */
static u32 bt;
static int look_say(const u16 *s) { lk_msg = s; lk_msgt = SYSMS; return 1; }
/* Read look i, a piece a pass (ls_piece). In UTILITY the old look stays on
 * until the new one is unpacked: the waveform buffer the file goes through is
 * not on that screen. (deck, 2026-12-23: the classic screen flashed up) */
SMALL static void lp_go(u32 i)
{
    lk_want = i; lp_was = VE_ON;
    if (R32(MODEW) != 6u) VE_ON = 0;
    nap();                                  /* a screen being drawn right now is finished */
    lp_h = 0; lp_busy = 1;
}
SMALL static int look_set(u32 *r, u32 v)
{
    if (!VE_IN || (VE_ON & 2u) || lp_busy) return 0;
    bt = 2; ls_wlook = sv_look = 0;
    if (v == 0) { VE_ON = 0; return 1; }
    if (v > lk_n) { VE_ON = 1; return 1; }  /* only in memory */
    /* The one in memory is read again too, like any other. (deck, 2026-12-23:
     * switched straight on from memory, the 3000 look froze the deck) */
    if (moving()) return look_say(S_STOP);
    lp_go(v - 1);
    return look_say(S_LOAD);
}

static int kind_of(u32 *r)
{
    if (r[0] == (u32)L_MODS) return K_MODS;  /* MODS OFF: it is our first and only row */
    return (int)((r - ut_tab[NSTOCK]) / 13);
}

SMALL static u32 current(int k, u32 *r)
{
    if (k <= K_TF_LAST) {
        if (!TF_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        u32 v = (u32)((int (*)(int))R32(TF_HEAD + 16))(k), n = TF_N[k];
        r[1] = (u32)tf_vals(k); r[2] = n;
        if (k == K_TBPM)
            v = v >= BPM_LO && v <= BPM_HI ? v - BPM_LO + 1 : 0;
        if (k == K_TCOL) {                   /* bitmask -> lowest colour */
            u32 c = 0;
            while (c < 8 && !(v & (1u << c)))
                c++;
            v = c < 8 ? c + 1 : 0;
        }
        return v < n ? v : 0;
    }
    switch (k) {
    case K_KEYS:
        if (!VE_IN || !VE_CAM) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        r[1] = (u32)V_KEYS; r[2] = 2;
        return R32(VE_CAM) == 1u;
    case K_REC:
        if (!SREC_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        r[1] = (u32)V_MODS; r[2] = 2;
        return !SREC_ON;
    case K_LINK:  return ls_own;
    case K_LOOK:  return look_list(r, 0);
    case K_MODS:  return R8(MSOFF) ? 1 : 0;
    case K_WAVE:  { u32 v = R8(MODEB); return v < 3 ? v : 0; }
    case K_BRAKE: { u32 v = R8(MSBRAKE); return v < 6 ? v : 0; }
    case K_GATE:  return R8(MSGATE) ? 1 : 0;
    case K_HIDE:                             /* the phase meter module or a look has to do it */
        if (!PM_IN && !VE_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        r[1] = (u32)V_HIDE; r[2] = 2;
        return R8(MSHIDE) ? 1 : 0;
    case K_HCCOL: { u32 v = R8(MSHCCOL); return v < 3 ? v : 0; }
    case K_QBV:
        if (!TW_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        r[1] = (u32)V_QBV; r[2] = 4;
        { u32 v = R32(TW_QV); return v < 4 ? v : 0; }
    case K_PHASE:
        if (!PM_IN) { r[1] = (u32)V_TNONE; r[2] = 1; return 0; }
        r[1] = (u32)V_PHASE; r[2] = 2;
        return R32(PM_MODE) == 1 ? 0 : 1;
    default: {
        struct ts_hdr *h = themes();
        if (!h) {
            r[1] = (u32)V_TNONE; r[2] = 1;
            return 0;
        }
        u32 nt = h->nt > MAXT ? MAXT : h->nt, i, j;     /* names of all; offered = theme_n() */
        tvals[0] = S_OFF;
        for (i = 0; i < nt; i++) {
            const u8 *s = (const u8 *)h + h->name_off + 16 * i;
            for (j = 0; j < 16 && s[j]; j++)
                tnames[i][j] = s[j] == '-' ? ' ' : s[j];
            tnames[i][j] = 0;
            tvals[i + 1] = tnames[i];
        }
        nt = theme_n(h);
        r[1] = (u32)tvals; r[2] = nt + 1;
        return h->cur <= nt ? h->cur : 0;
    }
    }
}

typedef int (*draw_t)(u32 *, u32);

int ut_draw(u32 *r, u32 ui)
{
    int k = kind_of(r), ret;
    ut_draws++;
    if (r[4] != 0xFFFFFFFFu) {               /* editing: show the choice */
        if (k == K_LOOK) look_list(r, 1);
        return ((draw_t)CB_DRAW)(r, ui);
    }
    r[3] = current(k, r);
    r[4] = r[3];                             /* stock draw skips its own */
    ret = ((draw_t)CB_DRAW)(r, ui);          /* (PLAY MODE) value fetch */
    r[4] = 0xFFFFFFFFu;
    return ret;
}

SMALL static void mods(u32 off)
{
    volatile u8 *save = (volatile u8 *)MSSAVE;
    if (off == R8(MSOFF))
        return;
    if (off) {                               /* OFF: save, stock behaviour */
        R8(MSOFF) = 1;
        save[0] = R8(MODEB); R8(MODEB) = 0;
        save[1] = R8(VSELB); R8(VSELB) = 0;
        R32(BRAKE_LIT) = BRAKE_STOCK;
    } else {                                 /* ON: restore */
        R8(MSOFF) = 0;
        R8(MODEB) = save[0];
        R8(VSELB) = save[1];
        u32 b = R8(MSBRAKE);
        R32(BRAKE_LIT) = BK[b < 6 ? b : 0];
    }
}

typedef void (*fn_t)(void);

SMALL int ut_commit(u32 *r)
{
    int k = kind_of(r);
    u32 v = r[4];
    if (v >= (r[2] & 0xFFFF) || v == r[3])
        return 0;
    if (k != K_MODS && R8(MSOFF))            /* like MY SETTINGS: the other */
        return 0;                            /* rows rest while MODS = OFF */
    ut_commits++;
    if (k <= K_TF_LAST) {
        if (!TF_IN)
            return 0;
        ((int (*)(int, int))R32(TF_HEAD + 20))(k, (int)(k == K_TBPM && v ? v - 1 + BPM_LO
                              : k == K_TCOL && v ? 1u << (v - 1) : v));
        r[3] = v;
        return 1;
    }
    switch (k) {
    case K_REC:   if (!SREC_IN) return 0; SREC_ON = !v; break;
    case K_LINK:  ls_own = v; break;
    case K_KEYS:  if (!VE_IN || !VE_CAM) return 0; R32(VE_CAM) = v; break;
    case K_LOOK:  if (!look_set(r, v)) return 0; v = r[3]; break;
    case K_MODS:  mods(v); break;
    case K_WAVE:  R8(MODEB) = (u8)v; break;
    case K_BRAKE: R8(MSBRAKE) = (u8)v; R32(BRAKE_LIT) = BK[v]; break;
    case K_GATE:  R8(MSGATE) = (u8)v; break;
    case K_HIDE:  if (!PM_IN && !VE_IN) return 0; R8(MSHIDE) = (u8)v; break;
    case K_HCCOL: R8(MSHCCOL) = (u8)v; break;
    case K_QBV:
        if (!TW_IN)
            return 0;
        R32(TW_QV) = v;
        break;
    case K_PHASE:
        if (!PM_IN)
            return 0;
        R32(PM_MODE) = v == 0 ? 1u : 0u;
        break;
    default: {
        struct ts_hdr *h = themes();
        if (!h || h->busy)
            return 0;
        h->target = (u8)v;
        ((fn_t)R32(TS_BASE + 4))();          /* ts_apply: recolour now */
        break;
    }
    }
    r[3] = v;
    return 1;
}

#if UT_LINK
/* ------------------------------------------------- SETTINGS AT START-UP --
 * (saved settings: diogoaraujo017, PR #23; live sharing: 2.1; joined 2026-12-23)
 * After power-on, in this order:
 *   1. the starting settings from the app (ut_start);
 *   2. the ones saved on the deck's own stick, unless the mods file was
 *      written with other choices since (sv_tag);
 *   3. LINKED DECKS. The number a deck sends says how much its settings
 *      count: 0 = the mods file's, 1 = from its own stick, 2 = those, running
 *      for 15 s, more = changed by hand. The higher one wins, the lower player
 *      number if equal.
 * Every change, made here or on a linked deck, is saved on the own stick.
 * Nothing saved comes in any more once a track is loaded or a setting was
 * changed, so nothing moves in the middle of a set.
 *
 * On the stick. The deck keeps its filter conditions in PIONEER/rekordbox/
 * RBFLTR.DAT: it reads them when a stick with a library is mounted and
 * writes them when they changed (sv_write wakes its writer). The RATING condition
 * ("equals") is stored as {stars, 0}; that second number is never looked at.
 * VINYL BRAKE LENGTH and HOT CUE GATE are left out on purpose: they change how
 * the deck answers the hands, so each session starts with the mods file's.
 * The settings go there: bits 0..27 (sv_now), 28..31 a check (0 is never
 * right). We never write a file ourselves. The filter's own rows write
 * {stars, 0}: ours is put back then. If the deck does not take it, we stop
 * for good.
 *
 * Over LINK. Every deck already sends a status message to the others about 5
 * times a second, built from its own record (0x0A8D0150 + player * 0x11C,
 * sender FUN_08DA32EE), and stores the others' at the same offsets (receiver
 * FUN_08CF66A6). The last 8 bytes (+0x114, +0x118) are always 0 on a 700:
 *   +0x114  'X' 'M' + number     +0x118  bits 0..25 + a 6-bit check
 *           ('X' 'N' = bit 26, VINYL MIXING MODE, is on; 2.1 ignores that)
 * The highest number is the newest change; a deck that hears it takes it over.
 * Only while every linked player is an XDJ-700; OWN SETTINGS = neither. */
#define LSMARK 0x584Du
#define REC_AT(p)  (0x0A8D0150u + (p) * 0x11Cu)
#define OWN_PL     0x0A8BE5E8u
u32 ls_prev = 0x08DB5E6Au;              /* the deck's function behind our pool */
u32 ut_ls[4];                           /* diagnostics: number, sent, taken from a linked deck, wanted look */
u32 ut_lsup;                            /* ticks seen (tests: is the screen task still running?) */
static u32 ls_pos, ls_last, ls_seq, ls_up, ls_wt, ls_tries, ls_was, ls_took;
static u32 lp_z[24], lp_off;
static u32 lk_show;                     /* 1 = UTILITY's list is to be painted in the new look */
static u32 th_want;                     /* the saved theme + 1, until the look is there */

static u32 look_id(const char *s)       /* 1..254 */
{
    u32 h = 7;
    for (int i = 0; i < 16 && s[i]; i++) h = h * 31u + (u8)s[i];
    return h % 254u + 1u;
}
/* v = the 26 bits, vinyl = 0 / 1 */
SMALL static u32 ls_check(u32 v, u32 vinyl) { v &= 0x03FFFFFFu; return (v ^ v >> 6 ^ v >> 12 ^ v >> 18 ^ v >> 24 ^ 0x2Au ^ vinyl * 0x15u) & 63u; }
#define LS_VINYL(w) (((w) >> 16) - LSMARK)      /* 0 / 1; more = not ours */
#define WAVE (*(volatile u8 *)(R8(MSOFF) ? MSSAVE : MODEB))      /* MODS OFF: the one that comes back with ON */
static u32 md_off, md_theme;            /* MODS as last seen here; the theme that comes back with them */
static void theme(struct ts_hdr *h, u32 b)
{
    th_want = 0;
    if (h->cur != b) { h->target = (u8)b; ((fn_t)R32(TS_BASE + 4))(); }
}
/* MODS OFF / ON, whichever menu it came from: the theme goes with it (its
 * colours are painted into the deck's pictures, no byte to look at), and
 * UTILITY has only the MODS row while it is OFF. The list's place: 0x0BA37314
 * first row shown, 0x0BA37214 line of the bar (0..6), 0x0BA37250 editing. */
#define TRACK_LEN 0x0BA3C050u           /* the loaded track's length, 0 = none */
#define UCOUNT  0x0E736750u
#define UT_SHOW ((void (*)(u32, u32, u32))0x08DD2212u)  /* first row, line, 1 = paint it all */
static void ut_paint(void) { if (R32(MODEW) == 6u) UT_SHOW(R32(0x0BA37314u), R32(0x0BA37214u), 1u); }
/* No stick in any deck and no track loaded: MODS OFF by itself (nothing is
 * saved), back when a stick is in. MODS can still be turned on by hand. */
static u32 uo, uo_t;
SMALL static void uo_follow(void)
{
    u32 pl;
    for (pl = 0; pl <= 4; pl++) if (R32(MNT + pl * 0x3FCu + 3u * 0xA4u + 8u) == 2u) break;
    if (pl <= 4) {
        uo_t = SYSMS;
        if (uo) { uo = 0; mods(0); }
    } else if (!uo_t) return;                    /* never saw one: the mods came over the cable */
    else if (R32(TRACK_LEN)) uo_t = SYSMS;
    else if (!uo && SYSMS - uo_t > 3000u && !R8(MSOFF)) {
        struct ts_hdr *h = themes();
        if (h && h->busy) return;
        if (h) { md_theme = h->cur; md_off = 1; theme(h, 0); }   /* behind the look: it goes last, no flash of the theme */
        uo = 1; mods(1);
    }
}
SMALL static void md_follow(void)
{
    u32 off = R8(MSOFF) != 0, n = NSTOCK + (off ? 1u : NOURS), *r = ut_tab[NSTOCK];
    struct ts_hdr *h = themes();
    if (R32(0x0BA37250u)) return;
    if (R32(UCOUNT) != n && R32(UCOUNT) > NSTOCK) {
        r[0] = (u32)(off ? L_MODS : L_TF);
        r[1] = (u32)(off ? V_MODS : V_TNONE);
        r[2] = off ? 2u : 1u;
        R32(UCOUNT) = n;
        if (R32(MODEW) == 6u) UT_SHOW(n - 7u, 6u, 1u);  /* the bar stays on MODS */
        return;                              /* on the screen first: the colours take a second or two */
    }
    if (off == md_off || (h && h->busy)) return;
    if (h && off) md_theme = h->cur;
    md_off = off;
    if (h) theme(h, off ? 0 : md_theme);
    ut_paint();                              /* the THEME row has another value now */
}
SMALL static u32 ls_now(void)
{
    struct ts_hdr *h = themes();
    u32 v = VE_IN && (VE_ON || bt == 1u) ? look_id(ut_look) : 0;
    v |= (h ? (md_off ? md_theme : th_want ? th_want - 1u : h->cur) & 31u : 0) << 8 | (u32)(WAVE & 3u) << 13 | (u32)(R8(MSHIDE) != 0) << 26;
    v |= (u32)(PM_IN && R32(PM_MODE) == 1u) << 15 | (R8(MSBRAKE) & 7u) << 16 | (u32)(R8(MSGATE) != 0) << 19;
    v |= (R8(MSHCCOL) & 3u) << 20 | (u32)(VE_IN && VE_CAM && R32(VE_CAM) == 1u) << 22;
    v |= (u32)(R8(MSOFF) != 0 && !uo) << 23 | (TW_IN ? R32(TW_QV) & 3u : 0) << 24;
    return v;
}
SMALL static void ls_take(u32 v, int all)     /* everything but the look; !all = saved ones: no brake, no gate */
{
    struct ts_hdr *h = themes();
    u32 b = v >> 16 & 7u;
    if (all) {
        if (b < 6u) R8(MSBRAKE) = (u8)b;
        R8(MSGATE) = (u8)(v >> 19 & 1u);
    }
    mods(v >> 23 & 1u);
    b = R8(MSBRAKE);
    if (!R8(MSOFF)) R32(BRAKE_LIT) = BK[b < 6u ? b : 0];
    if ((v >> 13 & 3u) < 3u) WAVE = (u8)(v >> 13 & 3u);
    R8(MSHIDE) = (u8)(v >> 26 & 1u);
    if (PM_IN) R32(PM_MODE) = v >> 15 & 1u;
    if ((v >> 20 & 3u) < 3u) R8(MSHCCOL) = (u8)(v >> 20 & 3u);
    if (VE_IN && VE_CAM) R32(VE_CAM) = v >> 22 & 1u;
    if (TW_IN) R32(TW_QV) = v >> 24 & 3u;
    b = v >> 8 & 31u;
    if (h && !h->busy && b <= h->nt) {
        md_off = R8(MSOFF);
        if (md_off) { md_theme = b; b = 0; }
        th_want = b + 1u;                       /* after the look (ls_tick) */
    }
}
SMALL static void ls_look(void)               /* the wanted look, once no track runs */
{
    u32 i;
    if ((int)(SYSMS - ls_wt) < 1000 || (VE_ON & 2u)) return;
    ls_wt = SYSMS;
    if (ls_wlook == 1) { VE_ON = 0; ls_wlook = 0; bt = 2; return; }
    if (ut_look[0] && look_id(ut_look) + 1u == ls_wlook) { VE_ON = 1; ls_wlook = 0; bt = 2; return; }
    /* is the track running? Compare with the last look, a second ago: moving()
     * sleeps 80 ms and made this deck's screen stutter once a second for as
     * long as the track played (2026-12-21) */
    i = POSL;
    if (i != ls_pos) { ls_pos = i; return; }
    if (!lk_n) look_call(lk_index, LSTACK);
    for (i = 0; i < lk_n; i++) if (look_id(lk[i].name) + 1u == ls_wlook) break;
    if (i < lk_n) {
        if (same(lk[i].name, ut_look)) { VE_ON = 1; ls_wlook = 0; bt = 2; return; }   /* still in memory */
        /* 2.1.1: the file can come over LINK in 2 KB pieces -- reading it all
         * here stopped this deck's screen for many seconds (looked frozen).
         * ls_tick now reads one piece a pass (ls_piece). */
        lp_go(i);
        return;
    }
    if (++ls_tries >= 5u) { ls_wlook = 0; ls_last = ls_now(); }       /* not on the stick: keep ours, and don't send it round */
    else ls_wt = SYSMS + 4000u;
}
SMALL static void ls_piece(void)              /* on the private stack: one piece of the look file */
{
    look_t *e = &lk[lk_want];
    u32 n = e->len - 96u, k;
    lk_msgt = SYSMS;                            /* LOADING */
    if (R32(MODEW) != 6u && VE_ON == 1u) {      /* UTILITY left: the look wants its buffer. Off, and again */
        VE_ON = 0; nap();
        if (lp_h) ((int (*)(void *, void *))0x08DDF992u)(lp_h, 0);
        lp_h = 0;
    }
    if (!lp_h) {
        lp_h = lk_open(P_LOOKS, 4); lp_off = 0; lk_err = 1;
        if (!lp_h) goto fail;
        lk_err = 2;
        if (lk_seek(lp_h, e->at) != 0 || !lk_read(lp_h, (u32)lp_z, 96u)) goto fail;
        return;
    }
    k = n - lp_off;
    if (k > (lk_net ? 8192u : 32768u)) k = lk_net ? 8192u : 32768u;
    if (!lk_read(lp_h, PACKED + lp_off, k)) goto fail;
    lp_off += k;
    if (lp_off < n) return;
    ((int (*)(void *, void *))0x08DDF992u)(lp_h, 0);
    lp_h = 0; lp_busy = 0;
    lk_commit(lp_z, n, e->sum);
    if (lk_err) { ls_tries = 9; goto fail; }
    ut_lst[2] = 0;
    for (int i = 0; i < 16; i++) ut_look[i] = e->name[i];
    VE_ON = 2u | VE_BAD << 2;               /* the engine goes on once all is unpacked */
    ut_lst[1]++; ls_wlook = 0; bt = 2;
    lk_msg = 0; lk_show = 1;
    return;
fail:
    ut_lst[2] = lk_err;
    if (lp_h) ((int (*)(void *, void *))0x08DDF992u)(lp_h, 0);
    lp_h = 0; lp_busy = 0;
    /* The old look is whole: nothing was unpacked. On again if it was, or if it is the one that was wanted. */
    VE_ON = (lp_was & 1u) | (u32)same(e->name, ut_look) ? 2u | VE_BAD << 2 : 0;
    lk_n = 0; lk_try = 0; lk_show = 1;
    if (!ls_wlook) look_say(lk_err == 1 ? S_STICK : S_READ);
    else if (same(e->name, ut_look)) { ls_wlook = 0; bt = 2; }
    if (++ls_tries >= 5u) { ls_wlook = 0; ls_last = ls_now(); }     /* no change made here: don't send ours back */
    else ls_wt = SYSMS + 4000u;
}
#define RATING (0x09603674u + 8u + 0x1Cu * 2u)      /* the deck's condition store (tf.c ENT(2)) */
#define FW_TASK 0x0981A298u             /* the filter file writer's own record */
#define SV_WAIT 10000u                  /* ms after the mount: the deck has read the file by then */
u32 ut_sv[3];                           /* diagnostics: value brought back, saves, last value saved */
static u32 ls_oth;                       /* other players heard (last time) */
static u32 sv_dead, sv_t0, sv_mt, ls_t0;
static u32 sv_f, sv_ftry;                /* the number in the stick's filter file; times looked for */
static u32 sv_base;                     /* the settings when last brought back / saved: other ones = changed here */
static u32 sv_shut;                     /* 1 = a track was loaded or a setting changed: nothing comes in any more */
static u32 sv_own;                      /* 1 = the stick's have been looked at */
static u32 sv_tag;                      /* the app's choices as a number, 16..31 (sv_now) */
static u32 b_look, b_mode;              /* look and waveform the mods file came with */
static u32 sv_in;                       /* 1 = the first stick, 2 = it was out */
static u32 sv_ours;                     /* 1 = this stick has our number */

/* STARTING SETTINGS (2026-12-21): UTILITY choices are RAM, gone at every
 * power-off. The installer's last write is one word in the LINKED DECKS format
 * (tools/start_settings.py; bit 0 = OWN SETTINGS instead of a look); applied
 * once, as if picked in UTILITY. Not a change made by hand: a linked deck
 * that is already running still wins. */
u32 ut_start = 0, ut_stn;               /* the word; how often one was applied */
static u32 st_wait;
static u32 nt_day, nt_night;              /* the change to the night look: what is saved stays the day one */
/* DAY LOOK FIRST, NIGHT LOOK LATER (2026-12-22): bits 1..5 of the word = hours
 * after switching on (the deck has no wall clock). Then "NAME day" goes over
 * to "NAME", once, through ls_look: from the stick, when no track runs. */
u32 ut_night;                           /* ms after power-on, 0 = off */
SMALL static void night(void)
{
    char s[16];
    int i;
    if (!ut_night || SYSMS < ut_night || ls_wlook || !VE_IN || VE_ON != 1u) return;
    ut_night = 0;
    for (i = 0; i < 16 && (s[i] = ut_look[i]); i++) ;
    if (i < 5 || i > 15 || s[i - 4] != ' ' || s[i - 3] != 'd' || s[i - 2] != 'a' || s[i - 1] != 'y') return;
    nt_day = look_id(ut_look);
    s[i - 4] = 0;
    nt_night = look_id(s);
    ls_wlook = look_id(s) + 1u; ls_was = ls_now() & 255u;
    ls_wt = SYSMS - 2000u; ls_tries = 0;
}
SMALL static void st_apply(void)
{
    struct ts_hdr *h = themes();
    u32 v = ut_start, b = v >> 8 & 31u;
    if (v >> 26 == ls_check(v, 0)) {
        if (b && (!h || h->busy || b > theme_n(h)) && ++st_wait < 100u) return;   /* themes not in yet */
        ls_own = v & 1u;
        v &= 0x03FFFFFFu;
        ut_night = (v >> 1 & 31u) * 3600000u;
        if (h && b > theme_n(h)) v &= ~(31u << 8);
        ut_start = 0;                       /* taken (the installer reads this back) */
        ls_take(v, 1);
        ls_last = ls_now();
        ut_stn++;
    }
    ut_start = 0;
}
SMALL static u32 rating(u32 i)
{
    u32 p = R32(RATING + 0x10u);
    return i < R16(RATING + 0xEu) && p >= 0x08000000u && p < 0x10000000u ? R32(p + 4u * i) : 0;
}
SMALL static u32 sv_seal(u32 v)
{
    u32 c = 9, i;
    for (i = 0; i < 28; i += 4) c ^= v >> i;
    return v | c << 28;
}
SMALL static int sv_good(u32 v)
{
    u32 c = 9, i;
    for (i = 0; i < 32; i += 4) c ^= v >> i;
    return v && !(c & 15u);
}
SMALL static void sv_write(void)        /* on the private stack */
{
    u32 b[3], changed = 0, n = R16(RATING + 0xEu);
    b[0] = (u32)(R32(RATING + 4u) == 1u) | 2u << 16;
    b[1] = n ? rating(0) : 3u;          /* 3 stars, not ticked = what the filter screen starts with */
    b[2] = ut_sv[2] = sv_seal(sv_base);
    ((int (*)(u32, int, int, u32, u32, u32 *))0x08B34D5Au)(0x300, 7, 0, 12, (u32)b, &changed);
    ut_sv[1]++;
    sv_dead = rating(1) != b[2];
    /* The writer (FilterFileWrite_TASK 0x08B38820) looks for changes every 5 s
     * only. While it waits its state is 1, looked at every 50 ms, and any other
     * value sends it off at once; 2 is its own "at work". */
    if (!sv_dead && R32(FW_TASK) == 0xFD031002u && R32(FW_TASK + 0x44u) == 1u) R32(FW_TASK + 0x44u) = 2u;
}
/* The deck itself reads the filter file only about 7 s after the start; the
 * stick is there long before. "FMAI" head, then "FCND" blocks {id, u32 head
 * size, u32 size, u32 number, ...}, big-endian; 7 = RATING: {.., stars, ours} */
SMALL static u32 be(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
SMALL static void sv_file(void)         /* on the private stack */
{
    u8 b[512];
    u32 n, i;
    void *h = lk_open(P_FILTER, 0);
    sv_f = 0;
    if (!h) return;
    if (!lk_net && lk_read(h, (u32)b, 12u) && be(b) == 0x464D4149u && (n = be(b + 8)) > 12u && n <= sizeof b
        && lk_read(h, (u32)b + 12u, n - 12u))
        for (i = be(b + 4); i + 28u <= n; i += be(b + i + 8)) {
            if (be(b + i) != 0x46434E44u || be(b + i + 8) < 16u) break;
            if (be(b + i + 12) == 7u && be(b + i + 8) >= 28u) sv_f = be(b + i + 24);
        }
    ((int (*)(void *, void *))0x08DDF992u)(h, 0);
    if (!sv_good(sv_f)) sv_f = 0;
}
/* What is saved: ls_now without VINYL BRAKE LENGTH and HOT CUE GATE; bit 16
 * OWN SETTINGS; bits 17, 18, 19, 27 = a number made from what the app put in
 * the mods file (look, waveform, starting settings). Another number on the
 * stick = the file was written again with other choices after these were saved:
 * the app's win, once, and are saved. */
SMALL static u32 sv_now(void)
{
    u32 v = ls_now() & ~(15u << 16);
    if (nt_night && (v & 255u) == nt_night) v = (v & ~255u) | nt_day;
    return v | ls_own << 16 | (sv_tag & 7u) << 17 | (sv_tag >> 3 & 1u) << 27;
}
#define SV_TAG(v) (((v) >> 17 & 7u) | ((v) >> 27 & 1u) << 3)
/* use these settings -> 1, 0 = not yet */
SMALL static int sv_take(u32 v)
{
    /* The deck's own screen paints its BPM, SYNC and MASTER again only when it
     * is opened: while it shows them hidden, they come back once it is left. */
    if (R8(MSHIDE) && !R8(MSOFF) && ((v >> 23 & 1u) || !(v >> 26 & 1u)) && !(VE_IN && VE_ON)
        && (R32(MODEW) == 1u || R32(MODEW) == 7u)) return 0;
    ut_sv[0] = v;
    ls_own = v >> 16 & 1u;
    ls_take(v, 0);
    sv_base = sv_now();
    ls_last = ls_now();                         /* not a change made by hand: a linked deck that is running still wins */
    ls_was = ls_last & 255u;
    ls_seq = 1; ls_took = ~0u; ls_t0 = SYSMS;
    if (VE_IN && ls_was != (v & 255u)) {
        ls_wlook = (v & 255u) + 1u; ls_wt = SYSMS - 2000u; ls_tries = 0; sv_look = 1;
    }
    return 1;
}
void ls_tick(void)
{
    static const char NM[8] = "XDJ-700";
    u32 me = R32(OWN_PL), t = SYSMS, cur, v, s, p, i, best = 0, others = 0;
    struct ts_hdr *h;
    ut_lsup++;
    if (ls_up < 60u && bt != 2u && VE_IN && VE_ON == 1u) { VE_ON = 0; bt = 1; }  /* (the mods file may switch it on after us) */
    if (lp_busy) { look_call(ls_piece, LSTACK); return; }
    if (++ls_up & 3u) return;
    uo_follow();
    md_follow();
    if (lk_show && !(VE_ON & 2u) && !R32(0x0BA37250u)) { lk_show = 0; ut_paint(); return; }
    if (ls_up <= 20u || (VE_IN && (VE_ON & 2u) && !ls_wlook)) {     /* just loaded: that is no change */
        if (ls_up <= 20u) { b_look = VE_IN ? look_id(ut_look) : 0; b_mode = R8(MODEB); }
        ls_last = ls_now();
        return;
    }
    if (ut_start || !sv_tag) {
        v = (ut_start ^ b_look << 9 ^ b_mode << 5 ^ 0x5Bu) * 0x9E3779B1u;
        sv_tag = 16u | v >> 28;
    }
    if (ut_start) {
        st_apply();
        if (ut_start) return;                   /* waits for the themes */
        sv_own = sv_ftry = sv_f = 0;            /* the stick's go on top, unless the app's are newer */
        sv_base = sv_now();
    }
    night();
    if (R32(TRACK_LEN)) sv_shut = 1;
    h = themes();
    if (sv_look) {                          /* a look is being brought back */
        if (ls_wlook && (ls_now() & 255u) != ls_was) ls_wlook = 0;      /* another one was picked here */
        else {
            if (sv_shut) ls_wlook = 0;      /* too late for this one: a track is loaded */
            else if (ls_wlook) ls_look();
            if (ls_wlook || lp_busy) return;
            sv_base = (sv_base & ~255u) | (sv_now() & 255u);
            ls_last = (ls_last & ~255u) | (ls_now() & 255u);
        }
        sv_look = 0;
        return;
    }
    v = sv_now();
    if (!sv_t0) { sv_t0 = t | 1u; sv_base = v; sv_mt = t; }
    if (bt == 1u && !ls_wlook && (sv_own | sv_shut | ut_ls[2] || (sv_ftry >= 3u && !ls_oth) || (int)(t - sv_t0) > 5000)) { VE_ON = 1; bt = 2; return; }    /* nothing else to wait for */
    if (th_want && bt != 1u && h && !h->busy) { theme(h, th_want - 1u); return; }   /* after the look, so the deck's own screen never shows it */
    s = rating(1);
    if (!sv_good(s)) s = 0;
    /* ---- the own stick */
    if (R32(MNT + 3u * 0xA4u + 8u) != 2u) {
        sv_mt = t; sv_ours = sv_dead = 0;
        if (sv_in) sv_in = 2;
        if (v != sv_base) { sv_shut = 1; sv_base = v; }     /* changed here, nowhere to keep it */
    } else {
        if (!sv_in) sv_in = 1;
        if (!sv_own && !sv_shut && sv_in == 1u && sv_ftry < 3u) {  /* the start: at once, from the file */
            sv_ftry++; look_call(sv_file, LSTACK);
            if (sv_f && SV_TAG(sv_f) != (sv_tag & 15u)) { sv_own = 1; sv_base = ~0u; }     /* the app's are newer */
            else if (sv_f) {
                if (sv_take(sv_f)) sv_own = 1; else sv_ftry--;
                return;
            }
        }
        /* has the deck read its file? Ours in the store = yes, else wait. And
         * not while something is on its way in */
        if ((t - sv_mt > SV_WAIT || (s && (sv_in == 1u || sv_ours))) && !ls_wlook && !th_want) {
            if (s) {
                if (!sv_own) {
                    if (SV_TAG(s) != (sv_tag & 15u)) sv_base = ~0u;
                    else if ((!sv_shut || (int)(t - sv_t0) < 20000) && !sv_take(s)) return;
                    sv_own = sv_ours = 1;
                    return;
                }
                sv_ours = 1;
            }
            if (v != sv_base) sv_shut = 1;
            if ((v != sv_base || (sv_ours && !s)) && !sv_dead && R32(RATING + 0x18u)) {   /* 0 = no store yet */
                sv_base = v; sv_own = sv_ours = 1;
                if (s != sv_seal(v)) look_call(sv_write, LSTACK);
            }
        }
    }
    /* ---- LINKED DECKS (not before the own stick has been looked at) */
    if (sv_in == 1u && !sv_own && !sv_shut && sv_ftry < 3u) { ls_last = ls_now(); return; }
    if (ls_seq == 1u && t - ls_t0 > 15000u) ls_seq = 2;
    for (p = 1; p <= 4; p++) {
        u32 a = REC_AT(p), w = R32(a + 0x114u);
        v = R32(a + 0x118u);
        if (p == me || !R8(a + 0x0Bu)) continue;
        for (i = 0; i < 8; i++) if (R8(a + 0x0Bu + i) != (u8)NM[i]) break;
        if (i < 8) { others = 2; break; }       /* other gear: say nothing */
        others |= 1u;
        if (LS_VINYL(w) < 2u && v >> 26 == ls_check(v, LS_VINYL(w)) && (!best || (short)(w - R32(REC_AT(best) + 0x114u)) > 0)) best = p;
    }
    ls_oth = others;
    if (ls_own || others != 1u || me < 1u || me > 4u) {
        if (me >= 1u && me <= 4u && LS_VINYL(R32(REC_AT(me) + 0x114u)) < 2u) R32(REC_AT(me) + 0x114u) = R32(REC_AT(me) + 0x118u) = 0;
        if (LS_VINYL(R32(REC_AT(0) + 0x114u)) < 2u) R32(REC_AT(0) + 0x114u) = R32(REC_AT(0) + 0x118u) = 0;
        if (ls_own) ls_seq = 0;
        if (ls_wlook) ls_look();                /* (the night look; a linked deck's one ends below) */
        ls_last = ls_now();
        return;
    }
    cur = ls_now();
    if (ls_wlook) {                             /* still our old look: not a change */
        if ((cur & 255u) == ls_was) cur = (cur & ~255u) | (ls_wlook - 1u);
        else ls_wlook = 0;                      /* picked here meanwhile, or it is there now */
    }
    if (cur != ls_last) {                       /* changed on this deck */
        ls_seq = (ls_seq + 1u) & 0xFFFFu;
        if (best && (short)(R32(REC_AT(best) + 0x114u) - ls_seq) >= 0) ls_seq = (R32(REC_AT(best) + 0x114u) + 1u) & 0xFFFFu;
        ls_last = cur;
    } else if (best) {
        u32 w = R32(REC_AT(best) + 0x114u);
        int d = (short)((w & 0xFFFFu) - ls_seq);
        v = (R32(REC_AT(best) + 0x118u) & 0x03FFFFFFu) | LS_VINYL(w) << 26;
        if (d > 0 || (d == 0 && v != cur && v != ls_took && best < me)) {
            ls_was = ls_now() & 255u;
            ls_take(v, 1); ls_took = v;
            ls_seq = w & 0xFFFFu;
            ls_wlook = ls_was == (v & 255u) ? 0 : (v & 255u) + 1u;
            ls_wt = SYSMS - 2000u; ls_tries = 0;
            ls_last = (ls_now() & ~255u) | (v & 255u);
            ut_ls[2]++;
        }
    }
    if (ls_wlook) ls_look();
    /* slot 0 = this deck's own live status, the one the sender sends
     * (FUN_08DA32EE); slot `me` is rebuilt from it (2026-12-16 bench: writing
     * only slot `me`, the other deck heard 0) */
    p = ls_last >> 26 & 1u;
    R32(REC_AT(0) + 0x118u) = R32(REC_AT(me) + 0x118u) = (ls_last & 0x03FFFFFFu) | ls_check(ls_last, p) << 26;
    R32(REC_AT(0) + 0x114u) = R32(REC_AT(me) + 0x114u) = (LSMARK + p) << 16 | ls_seq;
    ut_ls[0] = ls_seq; ut_ls[1] = ls_last; ut_ls[3] = ls_wlook;
}
#endif /* UT_LINK */
