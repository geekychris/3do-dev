/*
 * ISO BLASTER: THE NULL CROWN - 3DO version of the first game of geekychris/iso_blaster.
 *
 * The engine's application loop (src/main.c): the title, chapter select, the campaign of
 * data/campaign.txt chapter by chapter, game over and the victory screen. A chapter runs one
 * mode (story.c, flight.c); the game types that aren't on the 3DO yet show a card that says so
 * and move on.
 *
 * Pad: D-pad moves; A fires (and chooses on menus); B is the view's second weapon (bombs from
 * above, missiles in first person); P is Enter (turns story pages, starts); C skips a story;
 * X quits to the arcade menu. On the title, L+R switches the autopilot on (the engine's
 * --autoplay: the stages fly themselves, which is how the disc's test plays them).
 */
#include <exec/types.h>
#include <graphics/rastport.h>
#include <string.h>
#include <stdio.h>
#include "amiga3do.h"
#include "bridge_client.h"
#include "nc.h"

/* ---- the campaign ---- */

typedef struct { char mode[16], content[64], title[48]; } Chapter;
#define MAX_CHAPTERS 32
static Chapter chapters[MAX_CHAPTERS];
static int nchapters;

static const Mode *mode_by_name(const char *name)
{
    if (strcmp(name, "story") == 0) return &MODE_STORY;
    if (strcmp(name, "flight") == 0) return &MODE_FLIGHT;
    if (strcmp(name, "fight") == 0) return &MODE_FIGHT;
    return &MODE_SOON;
}

static void load_campaign(void)
{
    long len;
    char *buf = (char *)load_file("data/campaign.txt", &len), line[200];
    const char *cur, *end;
    nchapters = 0;
    if (!buf) return;
    cur = buf; end = buf + len;
    while (next_line(&cur, end, line, sizeof line) && nchapters < MAX_CHAPTERS) {
        Chapter *c = &chapters[nchapters];
        if (line[0] == '#' || !line[0]) continue;
        c->title[0] = 0;
        {
            const char *q = read_word(line, c->mode, sizeof c->mode);
            q = read_word(q, c->content, sizeof c->content);
            strncpy(c->title, q, sizeof c->title - 1);
            c->title[sizeof c->title - 1] = 0;
        }
        if (c->mode[0] && c->content[0]) {
            if (!c->title[0]) strcpy(c->title, c->content);
            nchapters++;
        }
    }
    free_file(buf);
}

/* ---- "not on the 3DO yet" ---- */

static char soon_title[48], soon_mode[16];
static fix soon_t;

static int soon_enter(const char *content)
{
    (void)content;
    soon_t = 0;
    return 1;
}

static int soon_update(const Input *in)
{
    soon_t += DT;
    if (soon_t > FIX(0.5) && (in->pressed[K_FIRE] || in->pressed[K_ENTER] || in->pressed[K_ESC])) return MODE_WON;
    if (g_session.autoplay && soon_t > FIX(1.5)) return MODE_WON;
    return MODE_RUNNING;
}

static void soon_draw(void)
{
    char buf[48];
    cel_rect(0, 0, SCREEN_W, SCREEN_H, rgb15(8, 10, 24), PX_OPAQUE);
    sprintf(buf, "CHAPTER %ld", (long)g_session.chapter + 1);
    hud_text_center(70, buf, rgb15(140, 220, 255));
    hud_text_big_center(86, soon_title, rgb15(255, 200, 60), 2);
    sprintf(buf, "A %s CHAPTER", soon_mode);
    hud_text_center(122, buf, rgb15(190, 200, 220));
    hud_text_center(138, "NOT ON THE 3DO YET", rgb15(255, 120, 90));
    if ((FINT(soon_t * 2) & 1) == 0) hud_text_center(176, "PRESS A TO CARRY ON", rgb15(255, 220, 90));
}

static void soon_leave(void) {}

const Mode MODE_SOON = { "soon", soon_enter, soon_update, soon_draw, soon_leave };

/* ---- toasts ---- */

static char toast[64];
static fix toast_t;

void hud_toast(const char *s, fix seconds)
{
    strncpy(toast, s, sizeof toast - 1);
    toast[sizeof toast - 1] = 0;
    toast_t = seconds;
}

void toast_step(void) { if (toast_t > 0) toast_t -= DT; }

void toast_draw(void)
{
    long w;
    if (toast_t <= 0) return;
    w = text_width(toast) + 12;
    cel_rect((SCREEN_W - w) / 2, SCREEN_H - 38, w, 14, 1, PX_DARK(3));
    hud_text_center(SCREEN_H - 35, toast, rgb15(255, 240, 160));
}

/* ---- the application ---- */

enum { S_TITLE, S_CHAPTERS, S_PLAY, S_GAMEOVER, S_VICTORY };
static int state = S_TITLE, menu, chap_menu, chap_top;
static const Mode *mode;
static fix timer;
static Spr screen_img;
static char screen_id[24];

static void show_image(const char *id)
{
    char path[48];
    if (strcmp(screen_id, id) == 0) return;
    img_free(&screen_img);
    strcpy(screen_id, id);
    sprintf(path, "ui/%s.img", id);
    img_load(&screen_img, path);
}

static void to_title(void)
{
    state = S_TITLE;
    menu = 0;
    show_image("title");
    music_play("title");
    nc_log("title");
}

static void new_game(void)
{
    g_session.score = 0;
    g_session.lives = 5;
    g_session.difficulty = 1;
}

static void start_chapter(int idx)
{
    if (idx >= nchapters) {
        state = S_VICTORY;
        timer = 0;
        show_image("victory");
        music_play("ending");
        nc_log("victory score=%ld", (long)g_session.score);
        return;
    }
    g_session.chapter = idx;
    mode = mode_by_name(chapters[idx].mode);
    strcpy(soon_title, chapters[idx].title);
    strcpy(soon_mode, chapters[idx].mode);
    { char *p; for (p = soon_mode; *p; p++) if (*p >= 'a' && *p <= 'z') *p -= 32; }
    nc_log("chapter %ld %s %s (score %ld, lives %ld)", (long)idx, chapters[idx].mode, chapters[idx].content,
           (long)g_session.score, (long)g_session.lives);
    if (!mode->enter(chapters[idx].content)) {
        nc_log("chapter %ld failed to start", (long)idx);
        mode = &MODE_SOON;
        mode->enter(chapters[idx].content);
    }
    state = S_PLAY;
}

static void read_pad(Input *in, ULONG held, ULONG pressed)
{
    memset(in, 0, sizeof *in);
    in->down[K_UP] = (held & PAD_UP) != 0;
    in->down[K_DOWN] = (held & PAD_DOWN) != 0;
    in->down[K_LEFT] = (held & PAD_LEFT) != 0;
    in->down[K_RIGHT] = (held & PAD_RIGHT) != 0;
    in->down[K_FIRE] = (held & PAD_A) != 0;
    in->down[K_BOMB] = (held & PAD_B) != 0;
    in->down[K_ENTER] = (held & PAD_P) != 0;
    in->down[K_ESC] = (held & PAD_C) != 0;
    in->pressed[K_UP] = (pressed & PAD_UP) != 0;
    in->pressed[K_DOWN] = (pressed & PAD_DOWN) != 0;
    in->pressed[K_LEFT] = (pressed & PAD_LEFT) != 0;
    in->pressed[K_RIGHT] = (pressed & PAD_RIGHT) != 0;
    in->pressed[K_FIRE] = (pressed & PAD_A) != 0;
    in->pressed[K_BOMB] = (pressed & PAD_B) != 0;
    in->pressed[K_ENTER] = (pressed & PAD_P) != 0;
    in->pressed[K_ESC] = (pressed & PAD_C) != 0;
}

static void step(const Input *in, ULONG held, ULONG pressed)
{
    int r;
    timer += DT;
    toast_step();
    switch (state) {
    case S_TITLE:
        if ((held & (PAD_L | PAD_R)) == (PAD_L | PAD_R) && (pressed & (PAD_L | PAD_R))) {
            g_session.autoplay = !g_session.autoplay;
            nc_log("autoplay=%ld", (long)g_session.autoplay);
            sfx_play(SFX_SELECT, 40);
        }
        if (in->pressed[K_UP] || in->pressed[K_DOWN]) { menu ^= 1; sfx_play(SFX_BLIP, 30); }
        if (in->pressed[K_FIRE] || in->pressed[K_ENTER]) {
            sfx_play(SFX_SELECT, 40);
            if (menu == 0) { new_game(); start_chapter(0); }
            else { state = S_CHAPTERS; chap_menu = 0; chap_top = 0; }
        }
        break;
    case S_CHAPTERS:
        if (in->pressed[K_UP] && chap_menu > 0) { chap_menu--; sfx_play(SFX_BLIP, 30); }
        if (in->pressed[K_DOWN] && chap_menu < nchapters - 1) { chap_menu++; sfx_play(SFX_BLIP, 30); }
        if (chap_menu < chap_top) chap_top = chap_menu;
        if (chap_menu >= chap_top + 14) chap_top = chap_menu - 13;
        if (in->pressed[K_ESC] || in->pressed[K_BOMB]) to_title();
        else if (in->pressed[K_FIRE] || in->pressed[K_ENTER]) { new_game(); start_chapter(chap_menu); }
        break;
    case S_PLAY:
        r = mode->update(in);
        if (r == MODE_WON) { mode->leave(); start_chapter((int)g_session.chapter + 1); }
        else if (r == MODE_LOST) {
            mode->leave();
            state = S_GAMEOVER;
            timer = 0;
            show_image("gameover");
            music_play("gameover");
            nc_log("game over score=%ld", (long)g_session.score);
        } else if (r == MODE_QUIT) { mode->leave(); to_title(); }
        break;
    case S_GAMEOVER:
    case S_VICTORY:
        if (timer > FIX(1.5) && (in->pressed[K_FIRE] || in->pressed[K_ENTER])) to_title();
        if (g_session.autoplay && timer > FIX(6)) to_title();
        break;
    }
}

static void draw_painting(void)
{
    cel_rect(0, 0, SCREEN_W, SCREEN_H, 1, PX_OPAQUE);
    if (screen_img.pix) cel_spr(&screen_img, 0, 30, PX_OPAQUE);
}

static void draw(void)
{
    char buf[64];
    int i;
    switch (state) {
    case S_TITLE:
        draw_painting();
        hud_text_big_center(20, "ISO BLASTER", rgb15(255, 200, 60), 3);
        hud_text_center(50, "THE NULL CROWN", rgb15(140, 220, 255));
        cel_rect(96, 138, 128, 32, 1, PX_DARK(3));
        hud_text_center(144, "START GAME", menu == 0 ? rgb15(255, 220, 90) : rgb15(190, 200, 220));
        hud_text_center(156, "CHAPTER SELECT", menu == 1 ? rgb15(255, 220, 90) : rgb15(190, 200, 220));
        cel_rect(0, 214, SCREEN_W, 26, 1, PX_DARK(3));
        hud_text_center(218, "D-PAD MOVE  A FIRE  B BOMB/MISSILE", rgb15(150, 160, 180));
        hud_text_center(229, g_session.autoplay ? "AUTOPILOT ON (L+R)" : "P START  X MENU", rgb15(150, 160, 180));
        break;
    case S_CHAPTERS:
        cel_rect(0, 0, SCREEN_W, SCREEN_H, rgb15(8, 12, 30), PX_OPAQUE);
        hud_text_big_center(10, "CHAPTERS", rgb15(255, 200, 60), 2);
        for (i = chap_top; i < nchapters && i < chap_top + 14; i++) {
            const Chapter *c = &chapters[i];
            int ported = mode_by_name(c->mode) != &MODE_SOON;
            NCPix col = i == chap_menu ? rgb15(255, 220, 90) : ported ? rgb15(200, 210, 230) : rgb15(110, 115, 130);
            sprintf(buf, "%2ld %-22.22s %s", (long)i + 1, c->title, c->mode);
            if (i == chap_menu) cel_rect(10, 38 + (i - chap_top) * 12 - 2, 300, 11, rgb15(20, 40, 90), PX_OPAQUE);
            hud_text(16, 38 + (i - chap_top) * 12, buf, col);
        }
        hud_text_center(SCREEN_H - 12, "A START   B BACK   GREY: NOT ON 3DO YET", rgb15(120, 130, 150));
        break;
    case S_PLAY:
        mode->draw();
        toast_draw();
        break;
    case S_GAMEOVER:
        draw_painting();
        hud_text_big_center(100, "GAME OVER", rgb15(255, 80, 60), 3);
        sprintf(buf, "SCORE %07ld", (long)g_session.score);
        hud_text_center(140, buf, rgb15(255, 255, 255));
        break;
    case S_VICTORY:
        draw_painting();
        hud_text_big_center(16, T("victory.title", "VICTORY"), rgb15(255, 220, 120), 2);
        sprintf(buf, "FINAL SCORE %07ld", (long)g_session.score);
        hud_text_center(216, buf, rgb15(255, 255, 255));
        break;
    }
}

int main(void)
{
    ULONG frames = 0;
    struct RastPort *rp;
    int last = -1;
    ab_init("NC");
    amiga_set_progdir("null_crown");
    if (!gfx_init_mode(GFX_RGB16, 240, 0, 0)) return 1;
    if (!gfx_setup()) { AB_E("no font"); return 1; }
    rp = gfx_back();
    (void)rp;
    gfx_set_max_steps(4);
    strings_load();
    load_campaign();
    if (!snd_init()) AB_W("no sound");
    to_title();
    AB_I("ready chapters=%ld", (long)nchapters);
    while (!amiga_quit_requested()) {
        int steps = gfx_steps();
        ULONG held = pad_held(0), pressed = pad_pressed(0);
        Input in;
        while (steps-- > 0) {
            read_pad(&in, held, pressed);
            step(&in, held, pressed);
            pressed = 0;                   /* an edge counts once */
            g_frame++;
        }
        if (state != last) { hud_clear_all(); last = state; }
        cels_begin();
        hud_begin();
        draw();
        hud_end();
        gfx_set_underlay(cels_end());
        gfx_swap();
        if ((++frames % 250) == 0)
            AB_I("stats frame=%ld steps=%ld cels=%ld state=%ld", (long)frames, (long)g_frame, (long)cels_count(), (long)state);
    }
    gfx_set_underlay(0);
    gfx_exit();
    return 0;
}
