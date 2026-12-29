/* tfx.c -- TOUCH FX panel on the XDJ-700 PERFORM screen (SH-4 side).
 *
 * A fifth button under the PERFORM tab stack (HOT CUE / BEAT JUMP / KEY
 * SHIFT / STEMS) opens the TOUCH FX panel over the beat-loop + hot-cue
 * rows: an X/Y pad with a crosshair on the left, and on the right a 2x4
 * FX grid, a DEPTH bar, FX ON and HOLD. The finger on the pad drives the
 * effect; lifting it turns the effect off unless HOLD is on.
 *
 * Audio: the effect itself runs on the DSP (tools/fx_dsp/fx.c, installed
 * live by the FX engine installer in place of real-time key shift). This
 * module only writes ONE tagged word to SH RAM 0x09D24DD8, which the
 * firmware pushes to the DSP mailbox 0x11837BD8 every frame (the store
 * 0x08D36B3A that would overwrite it is NOPed by the engine installer):
 *   0x80000000 | ON<<29 | effect<<26 | X<<18 | Y<<10 | DEPTH<<2
 * Effect off = 0x00100000 (untagged: the DSP passes audio through).
 *
 * Hooks (both CHAINED, previous values in tfx_prev_flush / tfx_prev_touch):
 *   flush  pool 0x08C92E20 (2DG flush) -> draw into the UI layer
 *   touch  pool 0x08D5278C (screen hit-tester, the pads' hook) -> consume
 *          touches on our button / panel, pass everything else on.
 * Gates: PERFORM screen only (mode word 7), MODS on, FEATB bit FB_FX clear.
 * MASTER TEMPO: the big engine (tools/fx_big) works with it on or off since
 * 2026-12-28; the small one only with it on (the panel then says so).
 *
 * Redraw policy (heavy redraws are what bit the deck before): the whole
 * panel only when its state changed or a stock repaint overwrote it
 * (sample points read back), per UI layer (the deck alternates two);
 * a moving finger only erases + redraws the two crosshair lines + dot.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)

#define MODEW    0x0BA371D4u   /* 7 = PERFORM screen */
#define MTW      0x0B6C4308u   /* MASTER TEMPO 1 = on */
#define KEYWORD  0x09D24DD8u   /* -> DSP mailbox BD8 every frame */
#define NOPSITE  0x08D36B3Au   /* 0x0009 when the engine is installed */
#ifndef PST
#error "build with -DPST=... -DMSOFF=... (build.sh)"
#endif
#define FEATB    (PST + 55u)
#define PMODE    (PST + 2u)    /* pads mode: 0 HOT CUE, 1 BJ, 2 KS, 3 STEMS */
#define FB_FX    4u            /* FEATB bit: TOUCH FX hidden */
#define WORD_OFF 0x00100000u

#define RGB(r, g, b) (u16)((((r) >> 3) << 11) | (((g) >> 2) << 5) | ((b) >> 3))
#define C_BG    RGB(8, 8, 12)
#define C_PAD   RGB(16, 20, 30)
#define C_EDGE  RGB(78, 92, 110)
#define C_GRID  RGB(40, 48, 62)
#define C_BTN   RGB(38, 44, 54)
#define C_BTNE  RGB(70, 80, 96)
#define C_SEL   RGB(40, 90, 200)
#define C_SELE  RGB(90, 140, 240)
#define C_CROSS RGB(70, 120, 230)
#define C_DOT   RGB(240, 244, 250)
#define C_WH    RGB(235, 238, 242)
#define C_GREY  RGB(150, 158, 170)
#define C_DIM   RGB(80, 86, 96)
#define C_OR    RGB(240, 140, 30)
#define C_BAR0  RGB(30, 34, 44)

/* ---- geometry (screen px): the whole PERFORM area inside the purple
 * frame, below the PERFORM button / phase meter line, above the player
 * strip (user, 2026-11-01: full screen, keep the player strip) ---- */
#define AR_X0 12
#define AR_Y0 66
#define AR_X1 788             /* exclusive */
#define AR_Y1 311
#define TAB_X 16
#define TAB_W 92
/* Its own tab: in the KEY SHIFT tab's slot when that tab is hidden (key
 * shift and TOUCH FX share the DSP slot, so a deck has one or the other),
 * else a short tab under the stack (TAB_Y in tools/perform_pads.py). */
#define TAB_KS (R8(FEATB) & 1u)
#define TAB_Y (TAB_KS ? 262 : 292)   /* pads' stack: 14-px tabs every 15 px from 232 */
#define TAB_H 14
#define HCT_Y 232             /* the HOT CUE tab, top of the stack */
/* 2026-12-07 (user: "looks like a weird GUI next to what Pioneer would
 * ship"): laid out on the stock PERFORM grid. The XY pad spans exactly the
 * stock pad rows (x 116..615, bottom 295); effects sit in the stock right
 * column (642 / 714, 68 wide); FX ON / HOLD take QUANTIZE / MEMORY's exact
 * places (y 232, 68x63); DEPTH is a vertical fader where REV sits. Section
 * labels are the stock grey "BEAT LOOP" style with a rule; no stats column. */
#define PAD_X0 116
#define PAD_Y0 70
#define PAD_X1 616            /* exclusive */
#define PAD_Y1 pad_y1          /* exclusive: 296, or 248 with the preset row (ps.c) under it */
static int pad_y1 = 296;
#define RX 642                /* right column: FX grid + FX ON / HOLD */
#define RW 140                /* 642..781 */
#define GB_W 68
#define GB_H 30
#define GB_DX 72
#define GB_DY 34
#define GB_Y0 88
#define BTN_Y 232
#define BTN_H 63
#define BTN_W 68
#define DF_X 42               /* depth fader slot (left column) */
#define DF_W 32
#define DF_Y0 90
#define DF_Y1 196             /* exclusive; its % must stay above the BUILD UP tab (217) */
#define C_LBL RGB(107, 134, 156)   /* stock section-label blue-grey ("BEAT LOOP", measured) */
#define C_RULE RGB(58, 77, 99)
#define C_PADF RGB(6, 9, 14)       /* XY pad face */

#include "tfx_glyphs.h"
/* not drawing loops: small code (the flash slot is nearly full) */
#define COLD __attribute__((noinline, optimize("Os")))

/* ---- state (zeroed bss; the installer writes the cave fresh) ---- */
u32 tfx_mode;          /* 1 = panel open, 2 = BUILD UP */
/* the CDJ PERFORM screen (tools/viewengine) draws this panel itself and
 * says so here; tfx_panel = the stock-style panel really is on screen (the
 * pads' painter asks that word, tools/perform_pads.py TFXCHK) */
#define CDJ_SCREEN (R32(0x09A0BFF8u) == 0x56453037u)
u32 tfx_panel;
extern u32 tfx_live;   /* bit i = effect i works in this build */
u32 tfx_eff;           /* 0 filter 1 crush 2 gate 3 echo 4 flanger (5..7 not yet) */
u32 tfx_x = 128, tfx_y = 128, tfx_depth = 200;
u32 tfx_on = 1, tfx_hold;
/* BUILD UP: a screen of its own beside this one (bu.c, a separate piece of code;
 * tfx_mode 2). Only there when its head word is. */
#define BU_ON (R32(BU_HEAD) == 0x31505542u)
extern u32 bu_left;
void bu_step(int here); void bu_draw(int k, int all); void bu_press(int x, int y); void bu_look(void);
/* SAVE, four presets and ECHO OUT under the pad (ps.c, one more piece of code) */
#define PS_ON (R32(PS_HEAD) == 0x31455250u)
extern u32 ps_w;
void ps_step(int modsoff); void ps_draw(void); u32 ps_press(int x);
#define BUT_Y 217             /* its tab, on top of the stack */
static u32 tfx_tabw;          /* the tab pressed: 1 TOUCH FX, 2 BUILD UP */
u32 tfx_auto;          /* 1 = running */
u32 tfx_touching, tfx_drag;   /* drag: 1 pad 2 depth 3 tab 4 button */
u32 tfx_engine;        /* DSP FX engine (the installer writes): 1 = the small one
                        * (tools/fx_dsp), 2 = the big one (tools/fx_big: ECHO,
                        * FLANGER, REVERB too, and their tails) */
u32 tfx_word;          /* last word written (0 = never) */
u32 tfx_active;        /* effect live now */
u32 tfx_ver = 1;       /* bumps on every visible state change */
u32 tfx_draws, tfx_full, tfx_touches;
u32 tfx_log[32], tfx_logn;   /* diagnostic: down<<31 | x<<16 | y per call */
static u32 lay_addr[2], lay_ver[2], lay_cx[2], lay_cy[2], lay_hasc[2];
static u32 lay_act[2];      /* crosshair drawn in the active colour */
static u16 lay_samp[2][16];
/* 2026-11-10 (Reddit, 1.0.5 on a deck: "fast swipes or switching effects
 * fast: first the sound goes, then the screen freezes, sometimes it comes
 * back"): every visible change repainted the WHOLE panel (190,000 pixels
 * through the uncached layer, twice -- the deck flips between two layers),
 * and one tap is three changes (finger down, effect, finger up); a DEPTH
 * drag is one per frame. That kept the display task busy for long stretches
 * and everything below it waited. A layer is now repainted at most once per
 * REDRAW_MS; a change inside that window is drawn by the next flush after
 * it (the crosshair is separate and still follows every frame). */
#define MSCLK     0x0B704A80u   /* firmware 1 ms clock (pm.c, sm.c) */
#ifndef REDRAW_MS
#define REDRAW_MS 60u
#endif
static u32 lay_t[2];
u32 tfx_defer;                  /* repaints put off by the limit */

/* Index = the effect id the DSP engine uses (tools/fx_dsp/fx.c), NOT the
 * button order: 4 is the flanger (it shares echo's delay line) and 5 is
 * pitch, so the two grid labels must follow the ids. */
const char *const fx_name[8] = {
    "FILTER", "CRUSH", "GATE", "ECHO", "FLANGER", "PITCH", "ROLL", "REVERB" };
static const char *const fx_x[8] = { "X: CUTOFF", "X: RATE", "X: SPEED", "X: TIME",
                                    "X: RATE", "X: SEMITONES", "X: LOOP",
                                    "X: LENGTH" };
static const char *const fx_y[8] = { "Y: RESONANCE", "Y: BITS", "Y: DEPTH", "Y: FEEDBACK",
                                    "Y: DEPTH", "Y: -", "Y: FILTER", "Y: TONE" };
/* What is actually live in this build: FILTER, CRUSH, GATE. ECHO (3) and
 * FLANGER (4) need a delay line the deck does not have -- the 52 KB block
 * came back in use with audio playing (docs/TOUCHFX_MEMORY_SURVEY.md).
 * PITCH (5) needs no buffer: it drives the deck's own stretcher, the way the
 * key-shift engine does -- and it is written, but it does not fit the FX
 * cave at first (2,912 B built vs the 2,496 B wall); compacted 2026-11-08
 * to 2,480 B, so the shipping build sets FX_PITCH=1 on BOTH sides (this
 * panel and tools/fx_dsp/build.sh) and offers it. */
#ifndef FX_PITCH
#define FX_PITCH 0
#endif
#ifndef FX_ROLL
#define FX_ROLL 0
#endif
#ifndef FX_REVERB
#define FX_REVERB 0
#endif
/* FILTER/CRUSH/GATE always; ROLL and REVERB only in a build whose DSP engine
 * carries them (tools/fx_dsp/build.sh FX_ROLL=1 FX_REVERB=1, which also needs
 * the state block moved out of the code window). The grid label ids must
 * match fx.c: 6 = Roll, 7 = Reverb. */
/* ROLL without a DSP build (FX_ROLL=0) is the deck's OWN loop, driven from
 * this panel (2026-11-12): no audio-chip memory at all. Finger down on the
 * pad = a touch forwarded to the stock BEAT LOOP row (zone 22, x 116..616,
 * y 154..207; the handler 0x08DD08F2 picks the size from x: 1/2 1 2 4 8 16)
 * at the size chosen by X (1/16 .. 4 beats, ROLLC), moving it as the finger
 * moves; finger up = release, then RELOOP/EXIT (key bit KEYB+86 0x10) ends
 * the loop and play carries on. With SLIP on (0x0B6C3E4C == 1) the deck's
 * beat loop is momentary and ends by itself, so no RELOOP/EXIT is sent (it
 * would re-arm the loop). Emulator, real audio chip: held 1/2-beat pad =
 * a 0.21 s loop in the DAC output, RELOOP/EXIT = plays on. */
#define LOOPROLL(i) ((i) == 6 && !FX_ROLL && !BIG)
/* With the big engine ROLL is a real one (2026-12-23): the part is repeated over
 * the running track in the audio chip, up to 2 beats (1.49 s of the track). */
/* 2026-12-22: which buttons work follows the engine in the chip (tfx_flush) */
#define LIVE_SMALL (7u | (FX_PITCH ? 32u : 0u) | 64u | (FX_REVERB ? 128u : 0u))
#define FX_LIVE(i) (tfx_live >> (i) & 1u)
#define BIG (tfx_engine >= 2u)
u32 tfx_live = LIVE_SMALL;
#define KEYB     0x0B6C7A28u   /* key bitmap */
#define SLIPW    0x0B6C3E4Cu   /* SLIP 1 = on */
#define BL_X0    116           /* stock BEAT LOOP row */
#define BL_STEP  83
#define BL_Y     180
u32 tfx_fwd[3];                /* rewritten touch for the hit-tester: down, x, y */
u32 tfx_roll;                  /* 1 = a roll is held */
u32 tfx_rexit;                 /* 0 idle, else parser frames of RELOOP/EXIT pressed */
u32 tfx_rolls;                 /* diagnostic: rolls started */
u32 tfx_mtpulse;               /* parser frames left pressing MASTER TEMPO */
u32 tfx_mtauto;                /* diagnostic: times MT was switched on for FX */
u32 tfx_kdown;                 /* finger down last frame (MT auto-on edge) */
u32 tfx_mtkey;                 /* diagnostic: times MT was switched on for KEY SHIFT */
static u32 tfx_tabx;           /* where a press on our tab landed (0x7FFF = moved) */
/* 2026-12-21: beat columns. ROLL 1/16..4: the loop pad handler sends the
 * deck a size CODE from a table (0x080D6220; 0x080D6238 while SLIP is on);
 * the engine knows more codes than the six pads use (2 = 1/16 .. 10 = 4
 * beats, measured in touchfx_roll_e2e.py). While a roll is held the pad we
 * press gets the wanted code in both tables; the stock code goes back when
 * it moves on or ends.
 * GATE 1/2..1/16 beat: the engine's rate is 2 + (x/255)^2 * 38 Hz of the
 * track itself (before MASTER TEMPO), so the track's own BPM is enough. */
#define LTAB(t, i) R32(0xA80D6220u + (t) * 24u + (i) * 4u)
#define BPM100   0x09D24692u   /* the loaded track's BPM x 100 */
#define NROLL 7
#define NGATE 4
static const u8 ROLLC[NROLL] = { 2, 3, 4, 6, 8, 9, 10 };
static const char *const ROLLN[NROLL] = { "1/16", "1/8", "1/4", "1/2", "1", "2", "4" };
static const char *const GATEN[NGATE] = { "1/2", "1/4", "1/8", "1/16" };
static u32 lt_slot, lt_old[2];                 /* slot + 1 = its codes are ours now */
COLD static void loop_code(int k)                   /* k = ROLL column, -1 = all stock again */
{
    u32 want = k < 0 ? 0 : (u32)k % 6u + 1u;
    if (lt_slot && lt_slot != want) {
        LTAB(0, lt_slot - 1u) = lt_old[0]; LTAB(1, lt_slot - 1u) = lt_old[1];
        lt_slot = 0;
    }
    if (!want) return;
    if (!lt_slot) { lt_old[0] = LTAB(0, want - 1u); lt_old[1] = LTAB(1, want - 1u); lt_slot = want; }
    LTAB(0, want - 1u) = LTAB(1, want - 1u) = ROLLC[k];
}
/* MASTER TEMPO off: the engine sits behind the deck's resampler and counts
 * heard time, so it is the BPM as PLAYED that sets lengths and rates (the
 * tempo rule = the deck's own display, ve.c text_of). Kept while an effect is
 * held unless it really moved: the fader word jitters by one step, and every
 * new ROLL length starts a crossfade. */
u32 bpm_c;
static int mt_ok(void) { return BIG || R8(MTW) == 1; }
COLD static void bpm_look(int held)
{
    u32 b = R16(UNCACHED(BPM100));
    if (b < 4000u || b > 30000u) b = 0;
    else if (BIG && R8(MTW) != 1) {
        u32 a = 0x0B6C4088u;
        if (R32(UNCACHED(0x0B6C4010u))) a = R32(UNCACHED(0x09D2470Cu)) == 1 ? 0x0B6C400Eu : 0x0B6C3ED0u;
        b = b * (u32)(10000 + (short)R16(UNCACHED(a))) / 10000u;
        if (b < 2000u || b > 40000u) b = 0;
        u32 d = b > bpm_c ? b - bpm_c : bpm_c - b;
        if (held && d * 100u < b) return;
    }
    bpm_c = b;
}
static u32 bpm100(void) { return bpm_c; }

/* 2026-12-28, FINE KEY (user: "+1.01/02/03"): the KEY SHIFT tab tapped again
 * changes the step of [<] [>]: 1 semitone -> 0.10 -> 0.01; held = repeats.
 * The key = RTKEY (the pads' semitones, always the NEAREST one, so every
 * place that names the key stays right) * 100 + tfx_fine cents. Whole steps
 * with no cents are still the pads' own business. Big engine only: the small
 * one's word has no room for cents. */
int tfx_fine;                  /* -50 .. 49 cents */
u32 tfx_step = 100;            /* 100, 10, 1 */
static u32 ks_t0, ks_t1, ks_tab, ks_held, key_t, key_sent;
#define RTKEYB   (PST + 60u)
#define KEYLIM   600
static int key_cents(void) { return (signed char)R8(RTKEYB) * 100 + tfx_fine; }
COLD static void key_set(int c)
{
    if (c > KEYLIM) c = KEYLIM;
    if (c < -KEYLIM) c = -KEYLIM;
    int n = (c + 50 + 1200) / 100 - 12;
    tfx_fine = c - n * 100;
    R8(RTKEYB) = (u8)n;
}
static int fine_ok(void)
{
    return BIG && R16(NOPSITE) == 0x0009u && !R8(MSOFF) && R32(MODEW) == 7u &&
           R8(PMODE) == 2 && !tfx_mode && !(R8(FEATB) & 1u) && !(R32(VRVTBL + 8u) & 0xFFFFu);
}
/* 1 = this touch was ours */
COLD static int ks_touch(int down, int x, int y, int fresh)
{
    u32 now = R32(MSCLK);
    if (!down) {
        if (ks_tab == 1 && fine_ok()) tfx_step = tfx_step == 100u ? 10u : tfx_step == 10u ? 1u : 100u;
        ks_tab = 0; ks_held = 0;
        return 0;
    }
    if (!fine_ok()) { ks_tab = 0; ks_held = 0; return 0; }
    int ontab = x >= TAB_X && x < TAB_X + TAB_W && y >= KSTAB_Y - 1 && y < KSTAB_Y + TAB_H;
    if (fresh) ks_tab = ontab;
    else if (ks_tab && !ontab) ks_tab = 2;          /* slid away: not a tap */
    if (fresh) {
        ks_held = 0;
        if (y < KS_Y0 || y >= KS_Y1 || R8(MTW) != 1) return 0;
        if (tfx_step == 100u && !tfx_fine) return 0;
        if (x >= KSL_X0 && x < KSL_X1) ks_held = 1;
        else if (x >= KSR_X0 && x < KSR_X1) ks_held = 2;
        else if (x >= KSL_X1 && x < KSR_X0) { ks_held = 3; key_set(0); }
        else return 0;
        ks_t0 = ks_t1 = now;
    } else {
        if (!ks_held) return 0;
        if (ks_held == 3 || tfx_step == 100u || now - ks_t0 < 450u ||
            now - ks_t1 < (now - ks_t0 > 2000u && tfx_step == 1u ? 30u : 90u)) return 1;
        ks_t1 = now;
    }
    if (ks_held != 3) key_set(key_cents() + (ks_held == 2 ? (int)tfx_step : -(int)tfx_step));
    return 1;
}
/* ECHO: beats x 8 per column. The engine's line holds 65,520 frames of the
 * track itself (1.49 s), so the track's own BPM is what counts, as for GATE. */
#define NECHO 6
static const u8 ECHOB[NECHO] = { 1, 2, 4, 6, 8, 16 };
static const char *const ECHON[NECHO] = { "1/8", "1/4", "1/2", "3/4", "1", "2" };
static int columns(u32 e)
{
    return LOOPROLL(e) ? NROLL : e == 6 && bpm100() ? NROLL - 1 : !bpm100() ? 0 : e == 2 ? NGATE : e == 3 ? NECHO : 0;
}
static const char *column(u32 e, int i) { return e == 6 ? ROLLN[i] : e == 2 ? GATEN[i] : ECHON[i]; }
COLD static u32 echo_d16(void)                      /* echo time in 16-frame steps, 1..4095 */
{
    u32 b = bpm100(), d;
    if (!b) return 165u + tfx_x * 3700u / 255u;               /* 60 ms .. 1.4 s */
    d = 2067187u * ECHOB[tfx_x * NECHO / 256u] / b;           /* 44100 * 60 * 100 / 16 / 8 */
    while (d > 4095u) d >>= 1;                                 /* slow track: half of it */
    return d;
}
COLD static u32 roll_len(void)                      /* length in frames of the track */
{
    u32 b = bpm100(), d;
    if (!b) return 1400u + tfx_x * 230u;                      /* 30 ms .. 1.36 s */
    u32 c = tfx_x * (NROLL - 1) / 256u;                       /* 1/16 << c beat */
    d = ((16537500u << (c > 4u ? 4u : c)) + b / 2u) / b << (c > 4u);
    while (d > 65424u) d >>= 1;
    return d;
}
COLD static u32 gate_x(void)                        /* X for the column's rate at this BPM */
{
    u32 b = bpm100(), c = tfx_x * NGATE / 256u, x = 0;
    if (!b) return tfx_x & 0xFFu;
    b = (b << (c + 1u)) / 60u;                 /* Hz x 100 */
    while (b > 4000u) b >>= 1;                 /* faster than the engine can: every second one */
    while (x < 255u && 200u + (x * x + x) * 3800u / 65025u < b) x++;
    return x;
}

/* ---------------------------------------------------------- drawing ---- */
u16 *L;            /* current layer (uncached) */
int S;             /* stride in px */

/* 2026-11-13 (deck): the panel stayed dark under THEME > LIGHT. While the
 * light add-on says it is active (lt_active, tools/lighttext; zero when it is
 * not installed), neutral colours flip like the stock screen's fills
 * (lt.c flip565: v = 255 - 7/8 max); real colours (accent blue, orange)
 * stay. Computed once per fill and per text pixel. */
static int light;                               /* this flush */
static u16 lc(u16 c)
{
    u32 r = ((c >> 11) & 31) * 255 / 31, g = ((c >> 5) & 63) * 255 / 63, b = (c & 31) * 255 / 31;
    u32 mx = r > g ? (r > b ? r : b) : (g > b ? g : b);
    u32 mn = r < g ? (r < b ? r : b) : (g < b ? g : b);
    if (mx - mn > 48) return c;
    u32 v = 255 - (mx * 7 >> 3);
    return (u16)((v >> 3) << 11 | (v >> 2) << 5 | v >> 3);
}
static inline void put(int x, int y, u16 c) { L[y * S + x] = light ? lc(c) : c; }
void fill(int x, int y, int w, int h, u16 c)
{
    if (light) c = lc(c);
    for (int j = 0; j < h; j++) {
        u16 *p = L + (y + j) * S + x;
        for (int i = 0; i < w; i++) p[i] = c;
    }
}
void frame(int x, int y, int w, int h, u16 c)
{
    for (int i = 0; i < w; i++) { put(x + i, y, c); put(x + i, y + h - 1, c); }
    for (int j = 0; j < h; j++) { put(x, y + j, c); put(x + w - 1, y + j, c); }
}
u16 mix(u16 fg, u16 bg, int a)          /* a 0..32 */
{
    u32 f = ((u32)fg | ((u32)fg << 16)) & 0x07E0F81Fu;
    u32 b = ((u32)bg | ((u32)bg << 16)) & 0x07E0F81Fu;
    u32 r = ((f * (u32)a + b * (u32)(32 - a)) >> 5) & 0x07E0F81Fu;
    return (u16)(r | (r >> 16));
}
/* three faces, all rendered through aafont.py (mkglyphs.py) so the
 * panel matches the deck's own lettering -- KEY SHIFT tabs/buttons,
 * SYNC/MASTER buttons, TRACK-style small labels */
typedef struct { int h, n, W; const char *cs; const unsigned char *w, *a; } tfont;
const tfont F_CAPS  = { TG_H, TG_N, TG_W, TG_chars, TG_w,
                               (const unsigned char *)TG_a };
const tfont F_TAB   = { TT_H, TT_N, TT_W, TT_chars, TT_w,
                               (const unsigned char *)TT_a };
const tfont F_LBL   = { TL_H, TL_N, TL_W, TL_chars, TL_w,      /* stock grey labels */
                               (const unsigned char *)TL_a };

static int glyph(const tfont *f, char ch)
{
    for (int i = 0; i < f->n; i++) if (f->cs[i] == ch) return i;
    return -1;
}
static int text_w(const tfont *f, const char *s)
{
    int w = 0;
    for (; *s; s++) { int g = glyph(f, *s); w += g < 0 ? 4 : f->w[g] + 1; }
    return w ? w - 1 : 0;
}
/* text over a known flat background colour (top of caps at y) */
void text(const tfont *f, int x, int y, const char *s, u16 fg, u16 bg)
{
    /* LIGHT: text on a COLOURED button (blue selection) keeps its colour --
     * only text on a flipped (neutral) background flips with it */
    u16 b2 = light ? lc(bg) : bg, f2 = (!light || b2 == bg) ? fg : lc(fg);
    int keep = light;
    light = 0;                                  /* colours already final */
    fg = f2; bg = b2;
    for (; *s; s++) {
        int g = glyph(f, *s);
        if (g < 0) { x += 4; continue; }
        for (int j = 0; j < f->h; j++)
            for (int i = 0; i < f->w[g]; i++) {
                int a = f->a[g * (f->h * f->W) + j * f->W + i];
                if (a) put(x + i, y + j, a >= 32 ? fg : mix(fg, bg, a));
            }
        x += f->w[g] + 1;
    }
    light = keep;
}
void ctext(const tfont *f, int x, int y, int w, int h, const char *s, u16 fg, u16 bg)
{
    text(f, x + (w - text_w(f, s)) / 2, y + (h - f->h) / 2, s, fg, bg);
}
static void num(char *p, u32 v)                /* "0".."100" + '%' */
{
    char t[4]; int n = 0;
    do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v && n < 3);
    while (n) *p++ = t[--n];
    *p++ = '%'; *p = 0;
}
/* 2026-12-07: buttons drawn the way the deck's own are (colours measured on
 * the stock PERFORM screen; nothing copied): REV-style tile = 1-px blue-grey
 * edge, fine two-tone dither body, lighter upper half; a LED strip along the
 * top on tall buttons. Modes: 0 normal, 1 unavailable (dim text), 2 selected
 * (orange outline, as an active BEAT LOOP pad), 3 lit (red, as QUANTIZE on). */
void pbtn(int x, int y, int w, int h, const char *s, int mode)
{
    int lit = mode == 3, led = h >= 30 ? 5 : 0;
    u16 eT = lit ? RGB(230, 4, 0) : RGB(58, 81, 99);
    u16 eS = lit ? RGB(230, 4, 0) : RGB(58, 77, 99);
    u16 eB = lit ? RGB(189, 8, 0) : RGB(49, 73, 99);
    u16 u0 = lit ? RGB(123, 32, 49) : RGB(41, 61, 82), u1 = lit ? RGB(115, 28, 41) : RGB(41, 57, 74);
    u16 l0 = lit ? RGB(99, 24, 33) : RGB(33, 53, 74), l1 = lit ? RGB(90, 20, 25) : RGB(33, 49, 66);
    u16 d0 = lit ? RGB(90, 20, 25) : RGB(25, 45, 58);
    static const u8 ledlit[4][3] = {{255, 53, 49}, {255, 65, 66}, {255, 81, 82}, {255, 101, 99}};
    for (int j = 1; j < h - 1; j++) {
        int k = j - 1;
        u16 a, b;
        if (led && k < led - 1) {                    /* LED strip */
            if (lit) a = b = RGB(ledlit[k][0], ledlit[k][1], ledlit[k][2]);
            else { a = RGB(16, 32, 49); b = RGB(25, 40, 58); }
        } else if (led && k == led - 1) {
            a = b = lit ? RGB(239, 4, 0) : RGB(58, 77, 99);
        } else if (j >= h - 3) {
            a = b = d0;
        } else if (j < (h + led) / 2) {
            a = u0; b = u1;
        } else {
            a = l0; b = l1;
        }
        for (int i = 1; i < w - 1; i++) {
            int inset = led && k < led && (i < 4 || i >= w - 4);   /* strip is inset */
            put(x + i, y + j, inset ? (((i + j) & 1) ? u1 : u0) : (((i + j) & 1) ? b : a));
        }
    }
    for (int i = 0; i < w; i++) { put(x + i, y, eT); put(x + i, y + h - 1, eB); }
    for (int j = 1; j < h - 1; j++) { put(x, y + j, eS); put(x + w - 1, y + j, eS); }
    if (mode == 2) frame(x, y, w, h, RGB(255, 113, 0));
    put(x, y, C_BG); put(x + w - 1, y, C_BG);          /* stock: soft corners */
    put(x, y + h - 1, C_BG); put(x + w - 1, y + h - 1, C_BG);
    u16 bg = mix(lit ? RGB(119, 30, 45) : RGB(37, 57, 76), lit ? RGB(95, 22, 29) : RGB(33, 51, 70), 16);
    ctext(&F_CAPS, x, y + led, w, h - led, s,
          mode == 1 ? RGB(92, 104, 120) : C_WH, bg);
}
static void button(int x, int y, int w, int h, const char *s, int sel, int live)
{
    pbtn(x, y, w, h, s, sel ? 2 : live ? 0 : 1);
}

/* XY pad: flat dark face, 1-px stock edge, soft corners; no grid. ROLL
 * shows its four sizes as quarter columns (the size follows X). */
static int pad_cols;
static int roll_div(int x)
{
    int n = pad_cols;                          /* set by draw_panel */
    if (!n || x <= PAD_X0 || x >= PAD_X1 - 1) return 0;
    x -= PAD_X0;
    return x * n / (PAD_X1 - PAD_X0) != (x - 1) * n / (PAD_X1 - PAD_X0);
}
static u16 pad_bg(int x, int y)
{
    int ex = x == PAD_X0 || x == PAD_X1 - 1, ey = y == PAD_Y0 || y == PAD_Y1 - 1;
    if (ex && ey) return C_BG;                        /* corner */
    if (ex || ey) return C_RULE;
    if (roll_div(x)) return RGB(22, 30, 42);
    return C_PADF;
}
static int pad_cx(void) { return PAD_X0 + 1 + (int)(tfx_x * (PAD_X1 - PAD_X0 - 3) / 255u); }
static int pad_cy(void) { return PAD_Y1 - 2 - (int)(tfx_y * (PAD_Y1 - PAD_Y0 - 3) / 255u); }
/* the crosshair never crosses the pad's top and bottom label strips, nor
 * the centred status line when one is shown */
static int show_status(void);
static int in_pad_label(int x, int y)
{
    (void)x;
    if (y < PAD_Y0 + 18 || y >= PAD_Y1 - 18) return 1;
    int my = (PAD_Y0 + PAD_Y1) / 2;
    return show_status() && y >= my - 10 && y < my + 10;
}
static const char *axis(const char *s) { return s[0] && s[1] == ':' ? s + 3 : s; }
COLD static void pad_labels(void)
{
    int e = FX_LIVE(tfx_eff) ? (int)tfx_eff : 0;
    text(&F_CAPS, PAD_X0 + 8, PAD_Y0 + 5, fx_name[e], C_WH, C_PADF);
    const char *ya = axis(fx_y[e]);
    if (ya[0] != '-')
        text(&F_LBL, PAD_X1 - 8 - text_w(&F_LBL, ya), PAD_Y0 + 6, ya, C_LBL, C_PADF);
    if (pad_cols) {
        int w = PAD_X1 - PAD_X0;
        for (int i = 0; i < pad_cols; i++)
            ctext(&F_LBL, PAD_X0 + i * w / pad_cols, PAD_Y1 - 14, w / pad_cols, 9,
                  column(tfx_eff, i), C_LBL, C_PADF);
    } else
        text(&F_LBL, PAD_X0 + 8, PAD_Y1 - 14, axis(fx_x[e]), C_LBL, C_PADF);
}
static void cross_line(int cx, int cy, int erase)
{
    u16 lc_ = tfx_active ? RGB(255, 113, 0) : RGB(70, 86, 104);
    for (int x = PAD_X0 + 1; x < PAD_X1 - 1; x++)
        if (!in_pad_label(x, cy)) put(x, cy, erase ? pad_bg(x, cy) : lc_);
    for (int y = PAD_Y0 + 1; y < PAD_Y1 - 1; y++)
        if (!in_pad_label(cx, y)) put(cx, y, erase ? pad_bg(cx, y) : lc_);
    for (int j = -4; j <= 4; j++)
        for (int i = -4; i <= 4; i++) {
            int x = cx + i, y = cy + j;
            if (i * i + j * j > 12 || x <= PAD_X0 || x >= PAD_X1 - 1 ||
                y <= PAD_Y0 || y >= PAD_Y1 - 1 || in_pad_label(x, y)) continue;
            put(x, y, erase ? pad_bg(x, y) : (tfx_active ? C_DOT : C_GREY));
        }
}

/* "+1.02" -> length (also read by the looks through tfx_fine) */
static int cents_text(int c, char *o)
{
    int p = 0;
    u32 a = (u32)(c < 0 ? -c : c);
    o[p++] = c < 0 ? '-' : '+';
    o[p++] = (char)('0' + a / 100u); o[p++] = '.';
    o[p++] = (char)('0' + a / 10u % 10u); o[p++] = (char)('0' + a % 10u); o[p] = 0;
    return p;
}

/* only what the DJ must act on; nothing while it simply works */
COLD static const char *status(void)
{
    if (LOOPROLL(tfx_eff)) return tfx_on ? 0 : "FX OFF";
    if (!tfx_engine || R16(NOPSITE) != 0x0009u) return "FX ENGINE NOT INSTALLED";
    if (!mt_ok()) return "TURN ON MASTER TEMPO";
    if (!FX_LIVE(tfx_eff)) return "COMING SOON";
    if (!tfx_on) return "FX OFF";
    return 0;
}
static int show_status(void) { return status() != 0; }

/* 2026-11-17 (deck photo): with KEY SHIFT hidden the tab stack ends at 295
 * and the firmware's USB source button (18,238 72x81, with its green access
 * light) shows in the gap under STEMS and across the panel's bottom border.
 * The emulator never draws it (no stick activity there). Repaint the corner
 * on every present while the panel is open: panel background inside, and
 * below our edge a copy of the same rows 128 px to the right (stock frame:
 * border line + black), so it matches whatever the firmware drew there. */
static void corner_patch(void)
{
    int y0 = TAB_Y + TAB_H;            /* under the last tab */
    if (y0 < AR_Y1 - 1)                       /* tab column background */
        fill(AR_X0, y0, 116 - AR_X0, AR_Y1 - 1 - y0, RGB(0, 0, 0));
    for (int y = AR_Y1 - 1; y < 320; y++) {   /* border row 310 and below */
        u16 *r = L + y * S;
        for (int x = AR_X0; x < 116; x++) r[x] = r[x + 128];
    }
}

static void one_tab(int y, const char *t, int sel)
{
    fill(TAB_X, y, TAB_W, TAB_H, sel ? RGB(190, 190, 190) : RGB(41, 41, 41));
    frame(TAB_X, y, TAB_W, TAB_H, RGB(74, 77, 74));
    ctext(&F_TAB, TAB_X, y + 1, TAB_W, TAB_H - 1, t, sel ? RGB(24, 28, 24) : RGB(140, 142, 140),
          sel ? RGB(190, 190, 190) : RGB(41, 41, 41));
}
COLD static void draw_tab(void)
{
    int sel = tfx_mode != 0;
    one_tab(TAB_Y, "TOUCH FX", tfx_mode == 1);
    if (BU_ON) one_tab(BUT_Y, "BUILD UP", tfx_mode == 2);
    /* the pads still show HOT CUE as the open tab: only one may be lit */
    if (sel && !light)
        for (int y = HCT_Y + 1; y < HCT_Y + TAB_H - 1; y++)
            for (int x = TAB_X + 1; x < TAB_X + TAB_W - 1; x++) {
                u16 *p = &L[y * S + x], c = (u16)(*p >> 5 & 63);
                if (y == HCT_Y + 1 && x == TAB_X + 1 && c < 30) return;       /* (is not lit, or done) */
                c = (u16)(35 - c / 2);
                *p = (u16)(c >> 1 << 11 | c << 5 | c >> 1);
            }
}

/* the stock-style KEY SHIFT panel: the pads draw it (whole semitones); the
 * cents and the step go over their number and their strip */
COLD static void ks_fine(void)
{
    char b[24], *p = b;
    if (tfx_step != 100u)                     /* where [<] [>] go, instead of the next keys */
        for (int i = 0; i < 2; i++) {
            int c = key_cents() + (i ? (int)tfx_step : -(int)tfx_step), x = i ? (int)KSR_X0 + 1 : (int)KSL_X0 + 41;
            if (c > KEYLIM || c < -KEYLIM) b[0] = '-', b[1] = 0;
            else cents_text(c, b);
            fill(x, KS_Y0 + 1, 88, KS_Y1 - KS_Y0 - 2, C_KSF);
            ctext(&F_CAPS, x, KS_Y0 + 1, 88, KS_Y1 - KS_Y0 - 2, b, C_WH, C_KSF);
        }
    if (tfx_fine) {
        cents_text(key_cents(), b);
        fill(KSM_X + 63, KSM_Y + 1, KSM_W - 64, 40, C_KSL);
        ctext(&F_CAPS, KSM_X + 63, KSM_Y + 1, KSM_W - 64, 40, b, C_KSD, C_KSL);
    }
    for (const char *c = tfx_step == 100u ? "RESET / STEP 1" : tfx_step == 10u ? "RESET / STEP 0.10" : "RESET / STEP 0.01"; *c; ) *p++ = *c++;
    *p = 0;
    fill(KSM_X + 1, KSM_Y + 41, KSM_W - 2, 15, C_KSS);
    ctext(&F_LBL, KSM_X + 1, KSM_Y + 41, KSM_W - 2, 15, b, C_KSD, C_KSS);
}

void section(int x0, int x1, int y, const char *s)   /* "-- LABEL --" */
{
    int w = text_w(&F_LBL, s), tx = x0 + (x1 - x0 - w) / 2;
    text(&F_LBL, tx, y, s, C_LBL, C_BG);
    for (int x = x0; x < tx - 6; x++) put(x, y + F_LBL.h / 2, C_LBL);
    for (int x = tx + w + 6; x < x1; x++) put(x, y + F_LBL.h / 2, C_LBL);
}

COLD static void draw_panel(void)
{
    char buf[8];
    pad_cols = columns(tfx_eff);
    /* the whole area except the pads' tab column (x 14..111, y 230..):
     * the panel draws after the pads, and their tabs stay usable */
    fill(AR_X0, AR_Y0, AR_X1 - AR_X0, 230 - AR_Y0, C_BG);
    fill(AR_X0, 230, 14 - AR_X0, AR_Y1 - 230, C_BG);
    fill(112, 230, AR_X1 - 112, AR_Y1 - 230, C_BG);
    /* DEPTH: vertical fader where REV sits */
    section(14, 110, 72, "DEPTH");
    frame(DF_X, DF_Y0, DF_W, DF_Y1 - DF_Y0, C_RULE);
    fill(DF_X + 1, DF_Y0 + 1, DF_W - 2, DF_Y1 - DF_Y0 - 2, C_PADF);
    {
        int hh = (int)(tfx_depth * (u32)(DF_Y1 - DF_Y0 - 4) / 255u);
        fill(DF_X + 2, DF_Y1 - 2 - hh, DF_W - 4, hh, RGB(255, 113, 0));
    }
    num(buf, (tfx_depth * 100u + 127u) / 255u);
    ctext(&F_LBL, 14, DF_Y1 + 5, 96, 9, buf, C_LBL, C_BG);
    /* XY pad */
    for (int y = PAD_Y0; y < PAD_Y1; y++)
        for (int x = PAD_X0; x < PAD_X1; x++) put(x, y, pad_bg(x, y));
    pad_labels();
    const char *st = status();
    if (st) ctext(&F_CAPS, PAD_X0, (PAD_Y0 + PAD_Y1) / 2 - 8, PAD_X1 - PAD_X0, 16, st,
                  C_GREY, C_PADF);
    if (PS_ON) ps_draw();
    /* effects: the stock right column, 2 x 4 */
    section(RX, RX + RW, 72, "EFFECT");
    for (int i = 0; i < 8; i++) {
        int x = RX + (i & 1) * GB_DX, y = GB_Y0 + (i >> 1) * GB_DY;
        button(x, y, GB_W, GB_H, fx_name[i], (u32)i == tfx_eff, FX_LIVE(i));
    }
    /* FX ON / HOLD where QUANTIZE / MEMORY sit, lit red like QUANTIZE */
    pbtn(RX, BTN_Y, BTN_W, BTN_H, "FX ON", tfx_on ? 3 : 0);
    pbtn(RX + GB_DX, BTN_Y, BTN_W, BTN_H, "HOLD", tfx_hold ? 3 : 0);
}

/* sample points: panel pixels away from the crosshair + dynamic text */
static const u16 SPX[16] = { 14, 110, 24, 300, 629, 200, 400, 616,
                             600, 711, 784, 784, 629, 700, 711, 113 };
static const u16 SPY[16] = { 68, 68, 150, 68, 150, 300, 300, 300,
                             68, 98, 150, 230, 290, 228, 250, 300 };
u32 tfx_why;                    /* last repaint reason: 0x100 = state changed, n = sample point n-1 damaged */
static void sample(int k)
{
    for (int i = 0; i < 16; i++) lay_samp[k][i] = L[SPY[i] * S + SPX[i]];
}
static int intact(int k)
{
    int cx = lay_hasc[k] ? (int)lay_cx[k] : -9, cy = lay_hasc[k] ? (int)lay_cy[k] : -9;
    for (int i = 0; i < 16; i++) {
        int dx = SPX[i] - cx, dy = SPY[i] - cy;
        if (SPX[i] == cx || SPY[i] == cy || (dx * dx + dy * dy) <= 10) continue;
        if (L[SPY[i] * S + SPX[i]] != lay_samp[k][i]) { tfx_why = (u32)i + 1u; return 0; }
    }
    return 1;
}

/* ------------------------------------------------------------ word ---- */
COLD static void set_word(void)
{
    u32 e = tfx_eff & 7u, x = tfx_x & 0xFFu, y = tfx_y & 0xFFu, dep = tfx_depth & 0xFFu;
    int live = tfx_mode && tfx_engine && R16(NOPSITE) == 0x0009u && mt_ok() &&
               FX_LIVE(tfx_eff) && tfx_on && (tfx_touching || tfx_hold) &&
               R32(MODEW) == 7u && !R8(MSOFF);
    bpm_look(live);
    if (LOOPROLL(e)) {
        /* 2026-12-21: loop = main CPU, filter = audio chip, so they run
         * together: the lower the finger, the more the rolled part is
         * filtered (top third = none). Without the engine or MASTER TEMPO
         * ROLL is the plain loop it always was. */
        if (!tfx_roll || y > 170u) live = 0;
        x = 30u + y; y = 110u; e = 0; dep = 255u;
    } else if (e == 2) x = gate_x();
    u32 w = 0x80000000u | 1u << 29 | e << 26 | x << 18 | y << 10 | dep << 2;
    if (e == 6 && BIG) { w = 0xA0000000u | 6u << 26 | roll_len() << 10; dep = y; }
    if (e == 3) w = 0xA0000000u | e << 26 | echo_d16() << 14 | (y >> 4) << 10;
    if (e == 3 && dep < 8u) live = 0;          /* (the engine takes ECHO at depth 0 as "no track": ECHO OUT) */
    if (PS_ON && ps_w) { w = ps_w; dep = (ps_w >> 5 & 31u) << 3; e = 3; live = 1; }
    int shown = live || tfx_roll;
    if ((u32)shown != tfx_active) { tfx_active = (u32)shown; tfx_ver++; }
#ifdef FX_KEY
    /* 1.4: key shift + effects in ONE engine (tools/fx_dsp/fx.c FX_KEY).
     * This module is then the only writer of the word, every flush (the
     * deck clears it when a track loads): effect bits while one is held,
     * plus the PERFORM KEY SHIFT tab's key (RTKEY, signed semitones, which
     * the pads step; their own writes go to a shadow word). DEPTH is 5
     * bits (9..5), key 5 bits (4..0). Nothing on and key 0 = WORD_OFF
     * (untagged: bit-exact pass-through). MODS OFF = no key, no effect. */
    if (!tfx_engine || R16(NOPSITE) != 0x0009u) return;   /* not ours */
    {
        int key = (signed char)R8(PST + 60u);
        if (key < -11 || key > 11 || R8(MSOFF)) key = 0;
        if (R8(MTW) != 1 || R8(MSOFF)) { tfx_fine = 0; if (BIG) key = 0; }
        u32 kb = (u32)key & 31u;
        u32 want = live ? (w & ~0x3FFu) | (dep >> 3) << 5 | kb
                        : key || (BIG && !R8(MSOFF)) ? 0x80000000u | kb : WORD_OFF;
        if (BIG && !R8(MSOFF)) {
            /* cents go in a word of their own (tools/fx_big/fxe.c): always
             * while no effect is held, for 80 ms after a change under one */
            u32 ce = (u32)(key * 100 + tfx_fine) & 0xFFFFu;
            if (!live) {
                if (tfx_fine) want = 0xC0000000u | ce;
                key_sent = ce; key_t = 0;
            } else if (key_t || ce != key_sent) {
                u32 now = R32(MSCLK) | 1u;
                if (ce != key_sent) { key_sent = ce; key_t = now; }
                if (now - key_t < 80u) want = 0xE0000000u | ce;
                else key_t = 0;
            }
        }
        /* the big engine lets echo and reverb ring out after the finger
         * lifts; the untagged WORD_OFF would cut them */
        if (R32(KEYWORD) != want) R32(KEYWORD) = want;
        tfx_word = want;
        return;
    }
#endif
    if (live) {
        R32(KEYWORD) = w;                  /* every flush: loads clear it */
        tfx_word = w;
    } else if (tfx_word != 0 && tfx_word != WORD_OFF) {
        R32(KEYWORD) = WORD_OFF;           /* once, on the way out */
        tfx_word = WORD_OFF;
    }
}

/* While the panel is open, the firmware's own draw commands that lie
 * wholly inside our area (stock pads, REV, QUANTIZE, the PERFORM waveform
 * strip quad in the present list, ...) become NOPs (0x08000000), so the
 * stock never paints over the panel and we almost never redraw. Same
 * technique and list walk as the phase meter (pm.c strip_stock). Anything
 * reaching outside the area (the screen-sized UI quad, the frame) stays. */
u32 tfx_stripped, tfx_cropped;
static int inside(int x0, int y0, int x1, int y1)
{
    /* y1 may reach the pane's bottom edge (319): the firmware's USB source
     * button (18,238 72x81) hangs 8 px below the panel. On PERFORM it is
     * normally erased by the pane-wide fill we now cut short. */
    return x0 >= AR_X0 && x1 <= AR_X1 && y0 >= AR_Y0 && y0 < AR_Y1 && y1 <= 320;
}
COLD static void strip_stock(u32 req)
{
    u32 l = R32(req), end = R32(req - 4);
    if ((l >> 29) != 5 || end <= l || end - l > 0x1000 || ((end - l) & 3))
        return;
    volatile u32 *w = (volatile u32 *)l;
    u32 n = (end - l) >> 2, i = 0;
    /* pass 0 finds the pane-wide fill (if any), pass 1 edits the list */
    u32 fi = ~0u;
    int fx0 = 0, fy0 = 0, fx1 = 0, fy1 = 0;
  for (int pass = 0; pass < 2; pass++) {
    i = 0;
    while (i < n) {
        u32 op = w[i] >> 24, len;
        switch (op) {
        case 0x18: len = 3; break;
        case 0x40: case 0x48: len = 2; break;
        case 0x08: case 0x12: len = 1; break;
        case 0xA0: case 0xA2: case 0x80: len = 6; break;
        case 0x82: len = 8; break;
        case 0xB0: len = 3 + (i + 1 < n ? (w[i + 1] & 0xFFFF) : 0); break;
        default: i = n; continue;                  /* 0x00 end / unknown: this pass is over */
        }
        if (i + len > n) break;
        int x0 = 0x7FFF, y0 = 0x7FFF, x1 = -1, y1 = -1, any = 0;
        if (op == 0x82 || op == 0x80) {            /* quad / flat polygon */
            u32 k0 = op == 0x82 ? 4 : 2;
            for (u32 k = k0; k < k0 + 4; k++) {
                int x = (short)(w[i + k] >> 16), y = (short)(w[i + k] & 0xFFFF);
                if (x < x0) x0 = x;
                if (x > x1) x1 = x;
                if (y < y0) y0 = y;
                if (y > y1) y1 = y;
            }
            any = 1;
        } else if (op == 0xA0 || op == 0xA2) {      /* fill / copy */
            int ax = (short)(w[i + 5] >> 16), ay = (short)(w[i + 5] & 0xFFFF);
            x0 = ax - (short)(w[i + 3] >> 16); x1 = ax + (short)(w[i + 3] & 0xFFFF);
            y0 = ay - (short)(w[i + 4] >> 16); y1 = ay + (short)(w[i + 4] & 0xFFFF);
            any = 1;
        } else if (op == 0xB0) {                   /* polyline */
            u32 np = w[i + 1] & 0xFFFF;
            for (u32 k = 0; k < np; k++) {
                int x = (short)(w[i + 3 + k] >> 16), y = (short)(w[i + 3 + k] & 0xFFFF);
                if (x < x0) x0 = x;
                if (x > x1) x1 = x;
                if (y < y0) y0 = y;
                if (y > y1) y1 = y;
            }
            any = np != 0;
        }
        if (pass == 0) {
            if (fi == ~0u && op == 0xA0 && x0 <= AR_X0 && x1 >= AR_X1 &&
                y0 <= AR_Y0 && y1 >= AR_Y1 && !inside(x0, y0, x1, y1)) {
                fi = i; fx0 = x0; fy0 = y0; fx1 = x1; fy1 = y1;
            }
            i += len;
            continue;
        }
        if (any && i < fi && fi != ~0u && y1 > AR_Y0 &&
            x0 >= fx0 && x1 <= fx1 && y0 >= fy0 && y1 <= fy1) {
            /* drawn BEFORE the pane-wide fill and under it: the firmware
             * meant it to be erased (its USB source button sits there on
             * PERFORM). The fill no longer reaches it, so drop it. */
            for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;
            tfx_stripped++;
        } else
        if (any && inside(x0, y0, x1, y1)) {
            for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;
            tfx_stripped++;
        } else if (op == 0xA0 && x0 <= AR_X0 && x1 >= AR_X1 &&
                   y0 <= AR_Y0 && y1 >= AR_Y1) {
            /* 2026-11-10: with a track PLAYING the firmware rebuilds the
             * whole upper pane every frame, starting with one fill that
             * covers it all (emulator: 4,4 796x315). It is bigger than the
             * panel, so it was left alone, wiped the panel, and the panel
             * was repainted in full on EVERY frame for as long as it was
             * open. The fill is cut down to the part above the panel; the
             * slivers left and right of it hold the frame art the firmware
             * blits again right after. */
            if (y0 >= AR_Y0) {
                for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;
            } else {
                w[i + 4] = (u32)(AR_Y0 - y0);                    /* up 0, down to our top edge */
                w[i + 5] = (w[i + 5] & 0xFFFF0000u) | ((u32)y0 & 0xFFFFu);
            }
            tfx_cropped++;
        }
        i += len;
    }
  }
}

/* ----------------------------------------------------------- hooks ---- */
void tfx_flush(u32 dev, u32 req)
{
    (void)dev;
    set_word();
    {
        u32 lv = BIG ? 0xFFu : LIVE_SMALL;
        if (tfx_live != lv) { tfx_live = lv; tfx_ver++; }
    }
#ifdef LT_ACTIVE
    {
        int l = R32(LT_ACTIVE) != 0;
        if (l != light) { light = l; tfx_ver++; }   /* theme switched: redraw */
    }
#endif
    if (R32(MODEW) != 7u || R8(MSOFF) || (R8(FEATB) & FB_FX)) return;
    tfx_panel = tfx_mode && !CDJ_SCREEN;
    pad_y1 = PS_ON ? 248 : 296;
    (void)*(volatile u32 *)&tfx_live;         /* read by the CDJ screen: keep it linked */
    if (CDJ_SCREEN) { lay_ver[0] = lay_ver[1] = 0; return; }
    const u32 *w = (const u32 *)R32(req);
    int present = w && w[13] == 0x4C && w[16] == 0x58 &&
                  (w[27] >> 24) == 0x82 && w[29] == 0x032001E0u;
    /* only lists drawing into the 800-px UI layer, and the present list
     * (screen coordinates); other layers have their own coordinates */
    if (tfx_mode && (present || R32(req + 32) == 1600u))
        strip_stock(req);
    /* the PERFORM waveform strip is presented by its own request with the
     * same list layout (quad 504x72, top-left 116,64 -- perform_pads.py):
     * while the panel is open its quad becomes NOPs */
    if (tfx_mode && w && !present && w[13] == 0x4C && w[16] == 0x58 &&
        (w[27] >> 24) == 0x82 && w[29] == 0x01F80048u && w[31] == 0x00740040u &&
        (((u32)w) >> 29) == 5) {
        volatile u32 *q = (volatile u32 *)&w[27];
        for (int k = 0; k < 8; k++) q[k] = 0x08000000u;
        tfx_stripped++;
    }
    if (!present) return;
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    L = (u16 *)UNCACHED(w[14]);
    S = stride;
    tfx_draws++;
    if (!tfx_mode) {
        if (R8(MTW) == 1 && fine_ok()) ks_fine();
        draw_tab();
        return;
    }
    int k = lay_addr[0] == w[14] ? 0 : lay_addr[1] == w[14] ? 1 : -1;
    if (k < 0) {                              /* a layer we haven't drawn */
        k = lay_addr[0] == 0 ? 0 : lay_addr[1] == 0 ? 1 : (int)(tfx_full & 1);
        lay_addr[k] = w[14]; lay_ver[k] = 0; lay_hasc[k] = 0;
    }
    int cx = pad_cx(), cy = pad_cy();
    int dmg = !intact(k);                     /* stock painted over us: never wait */
    if (lay_ver[k] != tfx_ver) tfx_why = 0x100u;
    if (lay_ver[k] != tfx_ver || dmg) {
        u32 now = R32(MSCLK);
        if (dmg || lay_ver[k] == 0 || now - lay_t[k] >= REDRAW_MS) {
            if (tfx_mode == 2) bu_draw(k, 1); else draw_panel();
            sample(k);
            lay_ver[k] = tfx_ver;
            lay_hasc[k] = 0;
            lay_t[k] = now;
            tfx_full++;
        } else
            tfx_defer++;
    }
    if (tfx_mode == 2) { bu_look(); bu_draw(k, 0); }
    corner_patch();
    draw_tab();                               /* on top of the panel fill */
    int want = tfx_mode == 1 && (tfx_touching || tfx_hold);
    if (lay_hasc[k] && (!want || (int)lay_cx[k] != cx || (int)lay_cy[k] != cy ||
                        lay_act[k] != tfx_active)) {
        cross_line((int)lay_cx[k], (int)lay_cy[k], 1);
        lay_hasc[k] = 0;
    }
    if (want && !lay_hasc[k]) {
        cross_line(cx, cy, 0);
        lay_cx[k] = (u32)cx; lay_cy[k] = (u32)cy; lay_hasc[k] = 1; lay_act[k] = tfx_active;
    }
}

static int inr(int x, int y, int x0, int y0, int w, int h)
{
    return x >= x0 && x < x0 + w && y >= y0 && y < y0 + h;
}
static u32 clamp255(int v) { return v < 0 ? 0u : v > 255 ? 255u : (u32)v; }

/* 1 = consumed (the hit-tester and the pads never see it) */
static int touch(int down, int x, int y);
COLD int tfx_touch(int down, int x, int y)
{
    /* RELOOP/EXIT after a roll. This hook runs inside the panel parser
     * (0x8D5263A), after it has rebuilt the key bytes from the buttons and
     * before the snapshot copy (0x8D4A7A2) that the RELOOP/EXIT handler
     * 0x08D4632C edge-detects (current 0x0B6C40DA vs previous 0x0B6C4106,
     * bit 0x10; loop active -> exit 0x08D3D98A). Setting the bit here for a
     * few parser frames is one clean press; from the flush hook it was
     * cleared by the parser before the snapshot ever saw it. */
    if (tfx_rexit) {
        R8(KEYB + 86) = (u8)(R8(KEYB + 86) | 0x10u);
        if (++tfx_rexit > 4) tfx_rexit = 0;
    }
    /* 2026-11-12 (deck): the effects only work with MASTER TEMPO on, and the
     * user tested with it off -- the panel never armed (tfx_word 0 all
     * session). Opening the panel now presses MASTER TEMPO (key byte 85, bit
     * 0x04, a toggle; emulator-measured) when it is off, the same way ROLL
     * presses RELOOP/EXIT. */
#ifdef FX_KEY
    /* 2026-12-07: key shift only works with MASTER TEMPO on and people
     * forget it. A fresh press on the KEY SHIFT panel's [<] or [>] with MT
     * off presses MT for them. The key itself stays 0 (the pads ignore key
     * presses while MT is off on purpose: arming a key with MT off and then
     * switching MT on froze a deck, 2026-10-21); the next press steps it.
     * Only with the engine live, no version file, panel closed. */
    {
        int fresh = down && !tfx_kdown;
        tfx_kdown = down != 0;
        if (ks_touch(down, x, y, fresh)) {
            tfx_log[tfx_logn++ & 31] = (u32)(down != 0) << 31 | (u32)(x & 0x7FFF) << 16 | (u32)(y & 0xFFFF);
            set_word();
            return 1;
        }
        if (fresh && tfx_engine && R16(NOPSITE) == 0x0009u && R8(MTW) != 1 &&
            !R8(MSOFF) && R32(MODEW) == 7u && R8(PMODE) == 2 && !tfx_mode &&
            !(R32(VRVTBL + 8u) & 0xFFFFu) && !tfx_mtpulse &&
            y >= KS_Y0 && y < KS_Y1 &&
            ((x >= KSL_X0 && x < KSL_X1) || (x >= KSR_X0 && x < KSR_X1))) {
            tfx_mtpulse = 1; tfx_mtkey++;
        }
    }
#endif
    if (tfx_mtpulse) {
        R8(KEYB + 85) = (u8)(R8(KEYB + 85) | 0x04u);
        if (++tfx_mtpulse > 4) tfx_mtpulse = 0;
    }
    tfx_log[tfx_logn++ & 31] = (u32)(down != 0) << 31 | (u32)(x & 0x7FFF) << 16 | (u32)(y & 0xFFFF);
    int r = touch(down, x, y);
    if (BU_ON) bu_step(tfx_mode == 2 && R32(MODEW) == 7u && !R8(MSOFF));
    if (PS_ON) ps_step(R8(MSOFF));
    set_word();                               /* the word follows the finger */
    return r;
}
COLD static int touch(int down, int x, int y)
{
    if (tfx_roll && (!down || R32(MODEW) != 7u || R8(MSOFF))) {
        tfx_roll = 0;                         /* roll ends: release the loop pad */
        loop_code(-1);
        if (R32(SLIPW) != 1u) tfx_rexit = 1;  /* then RELOOP/EXIT (not in SLIP) */
        tfx_ver++;
    }
    if (R32(MODEW) != 7u || R8(MSOFF) || (R8(FEATB) & FB_FX)) {
        tfx_drag = 0; tfx_touching = 0;
        return 0;
    }
    if (!down) {                              /* release: let the pads see it too */
        if (tfx_drag == 3 && tfx_tabx != 0x7FFF) {      /* a clean tap on our tab */
            if (tfx_auto) bu_step(0);
            tfx_mode = tfx_mode == tfx_tabw ? 0 : tfx_tabw;
            if (tfx_mode) R8(PMODE) = 0;      /* pads: HOT CUE row = stock */
            if (tfx_mode && !mt_ok() && !tfx_mtpulse) { tfx_mtpulse = 1; tfx_mtauto++; }
            tfx_ver++;
        }
        if (tfx_touching != tfx_auto) tfx_ver++;
        tfx_drag = 0; tfx_touching = tfx_auto;
        return 0;
    }
    tfx_touches++;
    int fresh = tfx_drag == 0;
    if (tfx_drag == 4 || tfx_drag == 6) return 1;        /* held on a button / a preset */
    /* 2026-11-13 (deck): a swipe across the hot cue pads that slid ONTO our
     * tab opened TOUCH FX -- the finger was "fresh" to us the first time we
     * looked at it. A touch that starts anywhere else (panel closed) is
     * marked not-ours (5) until the finger lifts. */
    if (tfx_drag == 5) return 0;
    /* 2026-11-12 (deck): a swipe along the HOT CUE tab opened TOUCH FX when
     * the finger strayed onto our tab. The tab now acts on a clean TAP only:
     * pressed on the tab, lifted within 12 px of where it landed. */
    if (fresh && inr(x, y, TAB_X, TAB_Y - 1, TAB_W, TAB_H + 3)) {
        tfx_tabw = 1;
tab:    tfx_tabx = (u32)x;
        tfx_drag = 3;
        return 1;
    }
    if (fresh && BU_ON && inr(x, y, TAB_X, BUT_Y - 3, TAB_W, TAB_H + 3)) { tfx_tabw = 2; goto tab; }
    if (tfx_drag == 3) {
        int dx = x - (int)tfx_tabx;
        if (dx > 12 || dx < -12) tfx_tabx = 0x7FFF;   /* moved: not a tap */
        return 1;
    }
    if (fresh && !tfx_mode) { tfx_drag = 5; return 0; }   /* started elsewhere */
    if (!tfx_mode) return 0;
    if (fresh && x < PAD_X0 - 4 && y >= 230 && y < 292) {    /* a pads tab: leave */
        if (tfx_auto) bu_step(0);
        tfx_mode = 0; tfx_touching = 0; tfx_ver++;
        return 0;
    }
    if (tfx_mode == 2) {                              /* BUILD UP: one press, one thing */
        if (!inr(x, y, AR_X0, AR_Y0, AR_X1 - AR_X0, AR_Y1 - AR_Y0)) return 0;
        tfx_drag = 4;
        bu_press(x, y);
        return 1;
    }
    if (fresh && PS_ON && inr(x, y, PAD_X0, 250, PAD_X1 - PAD_X0, 48)) { tfx_drag = ps_press(x); return 1; }
    if (tfx_drag == 1 || (fresh && inr(x, y, PAD_X0, PAD_Y0, PAD_X1 - PAD_X0, PAD_Y1 - PAD_Y0))) {
        tfx_x = clamp255((x - PAD_X0 - 1) * 255 / (PAD_X1 - PAD_X0 - 3));
        tfx_y = clamp255((PAD_Y1 - 2 - y) * 255 / (PAD_Y1 - PAD_Y0 - 3));
        if (!tfx_touching) tfx_ver++;
        tfx_touching = 1; tfx_drag = 1;
        if (LOOPROLL(tfx_eff) && tfx_on && !tfx_rexit) {   /* the deck's own loop */
            u32 k = tfx_x * NROLL / 256u;
            loop_code((int)k);
            k %= 6u;
            if (!tfx_roll) { tfx_roll = 1; tfx_rolls++; tfx_ver++; }
            tfx_fwd[0] = 1;
            tfx_fwd[1] = BL_X0 + k * BL_STEP + BL_STEP / 2;
            tfx_fwd[2] = BL_Y;
            return 2;                         /* forward the rewritten touch */
        }
        return 1;
    }
    if (tfx_drag == 2 || (fresh && inr(x, y, AR_X0, DF_Y0 - 14, PAD_X0 - 8 - AR_X0,
                                          DF_Y1 - DF_Y0 + 28))) {
        u32 d = clamp255((DF_Y1 - 2 - y) * 255 / (DF_Y1 - DF_Y0 - 4));
        if (d != tfx_depth) { tfx_depth = d; tfx_ver++; }
        tfx_drag = 2;
        return 1;
    }
    if (!fresh) return 1;
    for (int i = 0; i < 8; i++) {
        int bx = RX + (i & 1) * GB_DX, by = GB_Y0 + (i >> 1) * GB_DY;
        if (inr(x, y, bx, by, GB_W, GB_H)) {
            if (FX_LIVE(i) && (u32)i != tfx_eff) { tfx_eff = (u32)i; tfx_ver++; }
            tfx_drag = 4;
            return 1;
        }
    }
    if (inr(x, y, RX, BTN_Y, BTN_W, BTN_H)) { tfx_on = !tfx_on; tfx_drag = 4; tfx_ver++; return 1; }
    if (inr(x, y, RX + GB_DX, BTN_Y, BTN_W, BTN_H)) { tfx_hold = !tfx_hold; tfx_drag = 4; tfx_ver++; return 1; }
    if (inr(x, y, AR_X0, AR_Y0, AR_X1 - AR_X0, AR_Y1 - AR_Y0)) { tfx_drag = 4; return 1; }
    return 0;
}
