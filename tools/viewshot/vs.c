/* vs.c -- CDJ-3000 / CDJ-1500X view screen on the XDJ-700 (static frame).
 *
 * The module hangs on the display-flush hook, which is a tail-jump chain:
 * our entry does its work and jumps to the previous handler. The stock draws
 * its dynamic waveform as many thin strips between full-screen flips, so on
 * EVERY gated job the two scan-out buffers are restored to our frame before
 * the stock work runs; on the full-screen job (w[29] = 800x480) the source
 * layer is restored too, so the flip composites the clean frame. Not the
 * main screen / no track: stock only.
 *
 * The picture is a 256-colour RLE with dedicated 1-byte tokens for the
 * background colour (palette index 255): ~51 KB for 1500X, ~48 KB for 3000.
 *
 * Picture: 256-colour RLE from tools/viewshot/mkscreen.py. Layer writes go
 * through the uncached P2 alias (the 2D engine reads RAM, not the cache).
 *
 * This is the view's first deck proof: layout and colours on the real panel.
 * It is a still frame, not live time/BPM (that is the renderer step). */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define R32(a) (*(volatile u32 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)

#define SCREEN_W 800
#define SCREEN_H 480
#define FULL_JOB 0x032001E0u           /* w[29]: 800 x 480, the flip */
#define FB0 0x0E780000u                /* the two scan-out buffers */
#define FB1 0x0E83B800u

#define SCREENW 0x0BA371D4u            /* 1 = main screen */
#define TRKMODE 0x0B6C4264u            /* 3 loaded, 5 playing */

extern const u16 vs_pal[256];
extern const u8 vs_rle[];
extern const u8 vs_rle_end[];
extern u32 vs_prev;

u32 vs_mode = 1;                /* 0 = off (revert / emulator tests) */
u32 vs_fb = 1;                  /* also write the scan-out buffers (diag) */
u32 vs_draws;                   /* blits (diagnostic) */
u32 vs_px;                      /* pixels written in the last blit */
u32 vs_calls;                   /* every flush call (diagnostic) */
u32 vs_gate;                    /* calls that passed the screen gate */
u32 vs_ring[30];                /* last 10 jobs: w29, layer, stride */
u32 vs_ring_n;

static void blit(u16 *lay, int stride)
{
    const u8 *p = vs_rle;
    const u8 *e = vs_rle_end;
    int x = 0, y = 0;
    u16 *row = lay;
    u32 px = 0;
    while (p < e && y < SCREEN_H) {
        u32 n;
        u8 t = *p++, v;
        if (t == 0) {                              /* long background run */
            if (p + 1 >= e) break;
            n = (u32)p[0] | ((u32)p[1] << 8);
            p += 2;
            v = 255;
        } else if (t < 128) {                      /* short background run */
            n = t;
            v = 255;
        } else if (t == 128) {                     /* long colour run */
            if (p + 2 >= e) break;
            n = (u32)p[0] | ((u32)p[1] << 8);
            p += 2;
            v = *p++;
        } else {                                   /* short colour run */
            n = t - 128;
            v = *p++;
        }
        {
            u16 c = vs_pal[v];
            while (n-- && y < SCREEN_H) {
                row[x++] = c;
                px++;
                if (x == SCREEN_W) { x = 0; y++; row += stride; }
            }
        }
    }
    vs_px = px;
    vs_draws++;
}

void vs_hook(u32 dev, u32 req)
{
    const u32 *w;
    int stride;
    u32 la;
    (void)dev;

    vs_calls++;
    if (!vs_mode || R32(SCREENW) != 1) return;
    {
        u8 m = R8(TRKMODE);
        if (m != 3 && m != 5) return;
    }
    vs_gate++;
    /* Every job starts by restoring the panel: the stock paints its dynamic
     * waveform as many thin strips into the layer, including straight after
     * our full-screen blit, and a flip would then latch that content. */
    if (vs_fb) {
        blit((u16 *)UNCACHED(FB0), SCREEN_W);
        blit((u16 *)UNCACHED(FB1), SCREEN_W);
    }
    w = (const u32 *)R32(req);
    if (!w) return;
    {
        u32 k = (vs_ring_n % 10) * 3;              /* diagnostics only */
        vs_ring[k] = w[29];
        vs_ring[k + 1] = w[14];
        vs_ring[k + 2] = w[17];
        vs_ring_n++;
    }
    stride = (int)w[17];
    la = w[14];
    if (stride < SCREEN_W || stride > 1024) return;
    if ((la & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    if (w[29] != FULL_JOB) return;      /* dirty rect: replaced at the flip */
    /* Flip job: the stock composites this layer into the back buffer and
     * then (on the deck) latches it. Put the frame into the source layer AND
     * both scan-out buffers, so the visible screen is ours whether or not
     * the base switch is modelled, and the composite is clean. */
    blit((u16 *)UNCACHED(la), stride);
}
