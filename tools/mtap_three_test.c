/* mtap_three_test.c -- the upper beat row with three or four decks linked
 * (2026-12-23, three real decks: right only while one of them was master).
 * This deck is player `me`; every other one plays its own tempo, the master
 * goes round. As in the firmware: status packets 5 a second into the record
 * per player, beat packets into the byte per player (0x08D40C20).
 *   cc -O2 -o /tmp/mtap3 tools/mtap_three_test.c -lm && /tmp/mtap3 */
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
static int bad;
static void chk(const char *what, int ok) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); bad += !ok; }

int main(void)
{
    static const int BPM[5] = {0, 12400, 12800, 12600, 13100};
    double worst = 0, slow = 0, sum = 0; int n = 0, wrong = 0, shown = 0, hid = 0, gone = 0;
    for (int decks = 2; decks <= 4; decks++) for (int me = 1; me <= decks; me++) {
        double ph[5] = {0, .1, .45, .7, .9}, st[5] = {0, 0, 40, 90, 130}, scr = 0, since = 0;
        int master = 1;
        memset(ram, 0, sizeof ram); memset(mt, 0, sizeof mt); pm_peer = m_sel = 0; srand(decks * 8 + me);
        R32(UNCACHED(LINK_ME)) = me;
        for (int p = 1; p <= decks; p++) {
            u32 r = LINK_ST(p);
            *(u16 *)UNCACHED(r + 0x90) = (u16)BPM[p]; *(u16 *)UNCACHED(r + 0x92) = 0x8000;
            R32(UNCACHED(r + 0x8C)) = 0x100000;
        }
        for (double t = 0; t < 240000; t++) {
            if (t && fmod(t, 20000) == 0) { master = master % decks + 1; since = t; }
            for (int p = 1; p <= decks; p++) {
                ph[p] += BPM[p] / 6e6;
                /* a deck's own packets do not come back to it; its own live status is slot 0 */
                if (p != me) R8(UNCACHED(0x0A8BE660u + p)) = (u8)((int)ph[p] % 4 + 1);
                if (t < st[p]) continue;
                st[p] += 200 + rand() % 10 - 5;
                for (int s = p; s >= 0; s -= p) {
                    if (s != p && p != me) break;
                    R8(UNCACHED(LINK_ST(s) + ST_BAR)) = (u8)((int)ph[p] % 4 + 1);
                    R8(UNCACHED(LINK_ST(s) + ST_FLAGS)) = 0x40 | (p == master ? 0x20 : 0);
                }
            }
            R32(UNCACHED(LINK_MINE)) = master == me;
            if (t < scr) continue;
            scr += 33 + rand() % 17;
            u32 ms = (u32)t + 100000;
            tap_master(ms);
            const mtap *m = &mt[m_sel];
            if (t - since < 1000) continue;             /* the change has got round */
            if (master == me) { hid += !m->p; shown += !!m->p; continue; }
            if (!m->p) { gone++; continue; }
            double e = fmod(((double)ms - (int)m->a) / m->p + (m->bar - 1) - ph[master], 4);
            if (e > 2) e -= 4;
            if (e < -2) e += 4;
            e = fabs(e * 6e6 / BPM[master]); n++; sum += e;
            if (e > 60) wrong++;
            if (e > worst) worst = e;
            if (e > 60 && t - since > slow) slow = t - since;
        }
    }
    printf("mean error %.1f ms, worst %.0f ms, off the beat on %.1f%% of the screens, for up to %.1f s after a change\n",
           sum / n, worst, 100. * wrong / n, slow / 1000);
    chk("the row is on the master's beat, whoever is master", wrong == 0);
    chk("the row never goes away while another deck is master", gone == 0);
    chk("this deck is the master: no upper row", shown == 0 && hid > 0);
    printf(bad ? "RESULT: FAIL\n" : "RESULT: PASS\n");
    return bad != 0;
}
