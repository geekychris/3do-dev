/*
 * The duels' rules on the host: plays each fight AI against AI over many seeds, as the engine's
 * FIGHT_AUTOTEST does (the player AI at skill 0.6), so the 3DO's fixed-point port can be held
 * against the engine's numbers. `long` is 32 bits here as on the 3DO.
 *
 *   cc -O1 -Itools/host -Isrc -o build/fightcheck tools/fightcheck.c
 *   build/fightcheck takeme/null_crown [runs]
 *
 * The engine:  FIGHT_AUTOTEST=1 FIGHT_AUTOTEST_RUNS=16 isoblaster-cli --game null_crown \
 *                  --check fight fights/thorn.fight
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
int fight_verbose;
#define long int
#include "../src/data.c"
#include "../src/doll.c"
#include "../src/fight.c"
#undef long

static const char *root;

void *amiga_load_file(CONST_STRPTR path, LONG *len)
{
    char full[512];
    FILE *f;
    long n;
    char *p;
    snprintf(full, sizeof full, "%s/%s", root, path + 8);     /* "PROGDIR:" */
    f = fopen(full, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    p = malloc(n + 1);
    fread(p, 1, n, f);
    p[n] = 0;
    fclose(f);
    *len = (LONG)n;
    return p;
}

/* the drawing and the sound: nothing on the host */
int pak_load(Pak *p, const char *path) { memset(p, 0, sizeof *p); (void)path; return 1; }
void pak_free(Pak *p) { (void)p; }
Spr *pak_get(Pak *p, const char *name) { (void)p; (void)name; return 0; }
int img_load(Spr *s, const char *path) { memset(s, 0, sizeof *s); (void)path; return 0; }
void img_free(Spr *s) { (void)s; }
void cel_spr(Spr *s, int x, int y, unsigned int pixc) { (void)s; (void)x; (void)y; (void)pixc; }
void cel_spr_axes(Spr *s, fix x, fix y, fix a, fix b, fix c, fix d, unsigned int pixc) { (void)s; (void)x; (void)y; (void)a; (void)b; (void)c; (void)d; (void)pixc; }
void cel_rect(int x, int y, int w, int h, NCPix c, unsigned int pixc) { (void)x; (void)y; (void)w; (void)h; (void)c; (void)pixc; }
NCPix rgb15(int r, int g, int b) { return (NCPix)(((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)); }
void hud_text(int x, int y, const char *s, NCPix c) { (void)x; (void)y; (void)s; (void)c; }
void hud_text_center(int y, const char *s, NCPix c) { (void)y; (void)s; (void)c; }
void hud_text_big(int x, int y, const char *s, NCPix c, int k) { (void)x; (void)y; (void)s; (void)c; (void)k; }
void hud_text_big_center(int y, const char *s, NCPix c, int k) { (void)y; (void)s; (void)c; (void)k; }
int text_width(const char *s) { return (int)strlen(s) * 8; }
void sfx_play(int id, int vol) { (void)id; (void)vol; }
void music_play(const char *id) { (void)id; }

int main(int argc, char **argv)
{
    static const char *fights[] = {"fights/thorn.fight", "fights/headsman.fight"};
    int runs = argc > 2 ? atoi(argv[2]) : 16, i, r;
    root = argc > 1 ? argv[1] : "takeme/null_crown";
    fight_verbose = getenv("FIGHT_VERBOSE") != 0;
    fight_test_skill = FIX(0.6);
    for (i = 0; i < 2; ++i) {
        int wins = 0;
        double secs = 0;
        for (r = 0; r < runs; ++r) {
            Input none;
            int res = MODE_RUNNING, steps = 0;
            memset(&none, 0, sizeof none);
            memset(&g_session, 0, sizeof g_session);
            g_session.difficulty = 1;
            g_session.lives = 1;
            g_session.autoplay = 1;
            g_session.chapter = i ? 15 : 9;
            if (!MODE_FIGHT.enter(fights[i])) { fprintf(stderr, "%s: did not load\n", fights[i]); return 1; }
            while (res == MODE_RUNNING && steps < 50 * 60 * 8) { res = MODE_FIGHT.update(&none); ++steps; }
            MODE_FIGHT.leave();
            wins += res == MODE_WON;
            secs += steps / 50.0;
        }
        printf("fightcheck: %s: ASH VEY wins %d of %d (skill 0.60, %.0f s a match)\n", ff.title, wins, runs, secs / runs);
    }
    return 0;
}
