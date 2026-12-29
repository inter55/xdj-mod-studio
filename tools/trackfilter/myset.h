/* myset.h -- MY SET: what was played since the deck was switched on (tfs.c
 * notes the tracks and draws the screen, tf.c looks the names up in the DB
 * task). The rows sit behind the list module (tools/listinfo, ends below). */
struct setrow { u32 id, t; u16 bpm; u8 key, st, pl, pad[3]; char title[48], artist[24]; };   /* 88 B; st 0 = not looked up, 1 ok, 2 not in the library */
#define SET ((struct setrow *)0x09966000u)
#define SET_MAX 250                         /* .. 0x0996B5F0 */
extern u32 set_n;
static inline int set_has(u32 id)
{
    u32 i;
    for (i = 0; i < set_n && i < SET_MAX; i++) if (SET[i].id == id) return 1;
    return 0;
}
char fold(u32 c);                           /* a letter with an accent -> without */
