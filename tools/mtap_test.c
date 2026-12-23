/* mtap_test.c -- the linked deck's beat row (mtap.h) against a simulated
 * other player: status packets 5 times a second, screens every 33..50 ms.
 * No firmware, no deck, no SH compiler:
 *   cc -O2 -o /tmp/mtap_test tools/mtap_test.c -lm && /tmp/mtap_test */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
static u8 ram[0x40000];                          /* 0x0A8B0000.. */
#define UNCACHED(a) ((size_t)(ram + ((u32)(a) - 0x0A8B0000u)))
#define R32(p) (*(volatile u32 *)(p))
#define R8(p) (*(volatile u8 *)(p))
#include "phasemeter/mtap.h"

static double rnd(void) { return rand() / (double)RAND_MAX; }
static u32 rec;
static void player(int n, int bpm)
{
    memset(ram, 0, sizeof ram); memset(mt, 0, sizeof mt);
    pm_peer = m_sel = pm_mrelock = 0;
    R32(UNCACHED(LINK_ME)) = 1; rec = LINK_ST(n);
    *(u16 *)UNCACHED(rec + 0x90) = (u16)bpm; *(u16 *)UNCACHED(rec + 0x92) = 0x8000;
    R32(UNCACHED(rec + 0x8C)) = 0x100000;
}
static int bad;
static void chk(const char *what, int ok) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); bad += !ok; }

int main(void)
{
    enum { STEADY, PAUSE, BEND, TEMPO, JUMP, KINDS };
    double err = 0, worst = 0, wmaster = 0, rsum = 0;
    int n = 0, rn = 0, blank = 0, relock = 0;
    for (int bpm = 11800; bpm <= 17600; bpm += 87) for (int master = 0; master < 2; master++) for (int k = 0; k < KINDS; k++) {
        double ph = 0.3, st = 0, scr = 0, last = 0;
        player(2, bpm); srand((unsigned)(bpm + k));
        for (double t = 0; t < 150000; t++) {
            int play = !(k == PAUSE && t > 60000 && t < 70000);
            double tempo = k == BEND && t > 60000 && t < 60600 ? 1.1 : k == TEMPO && t > 60000 ? 1.04 : 1;
            if (k == JUMP && t == 60000) ph += 1.37;
            if (play) ph += tempo * bpm / 6e6;
            if (t >= st) {
                R8(UNCACHED(rec + ST_BAR)) = (u8)((int)ph % 4 + 1);
                R8(UNCACHED(rec + ST_FLAGS)) = (u8)((play ? 0x40 : 0) | (master ? 0x20 : 0));
                if (k == TEMPO) R32(UNCACHED(rec + 0x8C)) = (u32)(0x100000 * tempo);
                st += 200 + (rnd() - .5) * 10;
            }
            if (master) R8(UNCACHED(BEAT_OF(2))) = (u8)((int)ph % 4 + 1);
            if (t < scr) continue;
            scr += 33 + rnd() * 17;
            u32 ms = (u32)t + 100000;
            tap_master(ms);
            const mtap *m = &mt[m_sel];
            if (!m->p) { blank++; continue; }
            if (!play || t < 8000) continue;
            double e = fmod(((double)ms - (int)m->a) / m->p + (m->bar - 1) - ph, 4);
            if (e > 2) e -= 4;
            if (e < -2) e += 4;
            e = fabs(e * 6e6 / bpm);
            if (k == STEADY) {
                err += e; n++;
                if (!master && e > worst) worst = e;
                if (master && e > wmaster) wmaster = e;
            } else if (e > 70) last = t;
        }
        if (k == STEADY) relock += (int)pm_mrelock;
        else { double r = last - (k == PAUSE ? 70000 : 60000); if (r > 0 && r < 60000) rsum += r; rn++; }
    }
    printf("steady: mean error %.1f ms, worst %.0f ms (tempo master %.0f ms), relocks %d; after a change %.1f s\n",
           err / n, worst, wmaster, relock, rsum / rn / 1000);
    chk("the row is there from the first screen", blank == 0);
    chk("steady play never loses the beat", relock == 0);
    chk("mean error under 10 ms", err / n < 10);
    chk("the tempo master's row within 30 ms", wmaster < 30);
    chk("back on the beat within 1.5 s on average", rsum / rn < 1500);

    player(2, 12800);                            /* loaded and cued up, not started */
    R8(UNCACHED(rec + ST_BAR)) = 3; R8(UNCACHED(rec + ST_FLAGS)) = 0x20;
    tap_master(5000);
    int a = (int)mt[m_sel].a;
    tap_master(9000);
    chk("a paused master shows, and stands still", mt[m_sel].p && (int)mt[m_sel].a == a && 5000 >= a + 2 * (int)mt[m_sel].p);
    chk("... on its own beat", ((mt[m_sel].bar - 1 + 2) & 3) + 1 == 3);
    u32 two = rec; rec = LINK_ST(3);             /* another player starts: that one is followed */
    *(u16 *)UNCACHED(rec + 0x90) = 14000; *(u16 *)UNCACHED(rec + 0x92) = 0x8000; R32(UNCACHED(rec + 0x8C)) = 0x100000;
    R8(UNCACHED(rec + ST_BAR)) = 1; R8(UNCACHED(rec + ST_FLAGS)) = 0x40;
    tap_master(9100);
    chk("a playing deck goes before a paused master, without a gap", pm_peer == 3 && mt[m_sel].p);
    player(2, 0xFFFF);
    tap_master(5000);
    chk("nothing loaded over there: empty row", !mt[m_sel].p && !pm_peer);
    (void)two;
    printf("RESULT: %s\n", bad ? "FAIL" : "PASS");
    return bad != 0;
}
