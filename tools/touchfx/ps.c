/* ps.c -- TOUCH FX's bottom row (2026-12-30): SAVE, four presets, ECHO OUT.
 *
 * A preset is an effect with its spot on the pad and its depth. Pressed = that
 * effect plays for as long as the finger stays (and stays chosen); SAVE, then a
 * preset = what is set now goes into it (until the deck is switched off).
 *
 * ECHO OUT: the last beat goes on into the echo, then the track is cut and only
 * the echo rings; when it has died away the deck presses PLAY/PAUSE itself, so the
 * track stands still where it was. Pressed again before that = the track is back.
 *
 * Code + data are one piece (build/touchfx/ps.bin at PS_BASE); tfx.c shows the
 * row only when its head word is there (updates flashed from a file may leave it
 * out). A look draws the row itself (tools/viewengine/ve.c K_FXPRE..K_FXOUT). */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define RGB(r, g, b) (u16)((((r) >> 3) << 11) | (((g) >> 2) << 5) | ((b) >> 3))
typedef struct { int h, n, W; const char *cs; const u8 *w, *a; } tfont;
extern const tfont F_CAPS, F_TAB, F_LBL;
void ctext(const tfont *f, int x, int y, int w, int h, const char *s, u16 fg, u16 bg);
void pbtn(int x, int y, int w, int h, const char *s, int mode);
extern u32 tfx_eff, tfx_x, tfx_y, tfx_depth, tfx_on, tfx_touching, tfx_auto, tfx_engine, tfx_ver, tfx_drag, tfx_live, bpm_c;
extern const char *const fx_name[8];
#define MSCLK   0x0B704A80u
#define TRKMS   (R32(0xAC0E6D20u))
#define PLAYING (R8(0xAA8D0150u + 0x89u) & 0x40u)
#define PLAYKEY R8(0x0B6C7A28u + 87u)                /* bit 0x04 = PLAY/PAUSE */
#define TRACK   R32(0x09D246D0u)

#define P(e, x, y, d) ((e) | (x) << 8 | (y) << 16 | (u32)(d) << 24)
u32 ps_slot[4] = { P(0u, 80u, 150u, 255u), P(3u, 107u, 150u, 220u), P(6u, 107u, 230u, 255u), P(7u, 170u, 150u, 200u) };
u32 ps_save;                    /* SAVE is lit: ms clock */
u32 ps_play;                    /* 1 + the preset being held */
u32 ps_out;                     /* ECHO OUT: 0 no, 1 the echo fills, 2 the track is cut, 3 stopping the deck, 4 stopped */
u32 ps_w;                       /* its word for the audio chip, 0 = none */
u32 ps_outs, ps_stops;          /* diagnostics */
static u32 t0, trk, cut, pulse, seen;

int ps_ready(void) { return tfx_engine >= 2u && R16(0x08D36B3Au) == 9u; }
static void out_end(void) { ps_out = ps_w = pulse = 0; tfx_ver++; }

/* the beat after the next one, ms in the track */
static u32 cut_at(u32 ms)
{
    u32 n = R32(0x0BA3C05Cu), lo = 0, hi = n;
    int g = (short)R16(0xABA3C054u);
    if (n < 8u || n > 20000u) return ms + 700u;
    while (lo < hi) { u32 m = (lo + hi) / 2; if ((int)R32(0x0BA3C060u + 8u * m) + g <= (int)ms) lo = m + 1; else hi = m; }
    return lo + 1u < n ? (u32)((int)R32(0x0BA3C060u + 8u * (lo + 1u)) + g) : ms + 700u;
}
static u32 echo_word(u32 depth)                      /* half a beat, repeats at 0.66 */
{
    u32 b = bpm_c, d = b ? 8268748u / b : 1024u;
    while (d > 4095u) d >>= 1;
    return 0xA0000000u | 3u << 26 | d << 14 | 11u << 10 | depth << 5;
}
static void echo_out(void)
{
    if (ps_out == 1u || ps_out == 2u) { out_end(); return; }       /* changed his mind */
    if (ps_out || !ps_ready() || !PLAYING || tfx_auto) return;
    trk = TRACK; t0 = R32(MSCLK); cut = cut_at(TRKMS);
    ps_out = 1; ps_w = echo_word(31u); ps_outs++; tfx_ver++;
}

/* a new press in the row; what the finger now holds: 4 = a button, 6 = a preset */
u32 ps_press(int x)
{
    int i;
    if (x < 180) { ps_save = ps_save ? 0 : R32(MSCLK) | 1u; tfx_ver++; return 4; }
    if (x >= 504) { echo_out(); return 4; }
    i = (x - 180) / 81;
    if (i > 3) i = 3;
    if (ps_save) {
        ps_slot[i] = P(tfx_eff & 7u, tfx_x & 255u, tfx_y & 255u, tfx_depth & 255u);
        ps_save = 0; tfx_ver++;
        return 4;
    }
    u32 s = ps_slot[i];
    if (!(tfx_live >> (s & 7u) & 1u)) return 4;
    tfx_eff = s & 7u; tfx_x = s >> 8 & 255u; tfx_y = s >> 16 & 255u; tfx_depth = s >> 24;
    tfx_on = tfx_touching = 1; ps_play = (u32)i + 1u; tfx_ver++;
    return 6;
}

/* every panel frame */
void ps_step(int modsoff)
{
    u32 now = R32(MSCLK), p = PLAYING != 0;
    if (p != seen) { seen = p; tfx_ver++; }           /* ECHO OUT follows PLAY / PAUSE */
    if (ps_play && tfx_drag != 6u) { ps_play = 0; tfx_ver++; }
    if (ps_save && (int)(now - ps_save) > 6000) { ps_save = 0; tfx_ver++; }
    if (!ps_out) return;
    if (modsoff || TRACK != trk || (int)(now - t0) > 25000) { out_end(); return; }
    if (ps_out == 1u) {
        u32 pos = TRKMS;
        if (!p && (int)(now - t0) > 600) { out_end(); return; }
        if (pos < cut && pos + 3000u > cut) return;
        ps_out = 2; ps_w = echo_word(0); t0 = now; cut = pos; tfx_ver++;     /* depth 0 = no track at all */
    } else if (ps_out == 2u) {
        if (!p) { out_end(); return; }                /* stopped by hand */
        /* 4.5 s of the (silent) track; in a loop its place says nothing: by the clock */
        if (TRKMS - cut - 4500u < 60000u || (int)(now - t0) > 18000) { ps_out = 3; t0 = now; pulse = 5; ps_stops++; }
    } else if (ps_out == 4u) {                        /* stands still: a little longer, the last blocks are still on their way */
        if (p || (int)(now - t0) > 1500) out_end();
    } else {
        if (pulse) { pulse--; PLAYKEY = (u8)(PLAYKEY | 0x04u); }
        if (!p) { ps_out = 4; t0 = now; }
        else if ((int)(now - t0) > 2500) out_end();
    }
}

/* Classic: the row under the pad, x 116..615, y 254..295 */
void ps_draw(void)
{
    static const char *const N[4] = {"1", "2", "3", "4"};
    int i;
    pbtn(116, 254, 60, 42, "SAVE", ps_save ? 3 : 0);
    for (i = 0; i < 4; i++) {
        int x = 180 + 81 * i, m = ps_play == (u32)i + 1u ? 2 : 0;
        pbtn(x, 254, 77, 42, "", m);
        ctext(&F_CAPS, x, 260, 77, 14, N[i], RGB(235, 238, 242), RGB(37, 57, 76));
        ctext(&F_LBL, x, 278, 77, 12, fx_name[ps_slot[i] & 7u], RGB(150, 172, 192), RGB(33, 51, 70));
    }
    pbtn(504, 254, 112, 42, "ECHO OUT", ps_out ? 3 : ps_ready() && PLAYING ? 0 : 1);
}
