/*
 * Story cards (the engine's src/mode_story.c): a painting, an optional portrait and typewriter
 * text, page by page, from the pack's data/story/<name>.txt.
 *
 * The painting is 320 x 180 at the top of the screen; the text box sits over its lower edge
 * and below it, 37 columns of the 8x8 font (the engine's box is 55 columns at 480 x 270).
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include "nc.h"

#define MAX_PAGES 24

typedef struct {
    char image[32], portrait[32], speaker[32];
    char text[640];
} Page;

static Page pages[MAX_PAGES];
static int npages, page;
static fix chars, shown_t, time_t_;
static Spr img, portrait;
static char img_id[32], portrait_id[32];

static void load_page_images(void)
{
    Page *p = &pages[page];
    char path[64];
    if (strcmp(p->image, img_id) != 0) {
        img_free(&img);
        strcpy(img_id, p->image);
        if (p->image[0]) {
            sprintf(path, "ui/%s.img", p->image);
            img_load(&img, path);
        }
    }
    if (strcmp(p->portrait, portrait_id) != 0) {
        img_free(&portrait);
        strcpy(portrait_id, p->portrait);
        if (p->portrait[0]) {
            sprintf(path, "ui/portrait_%s.img", p->portrait);
            img_load(&portrait, path);
        }
    }
}

static void word(const char *s, char *out, int size)
{
    read_word(s, out, size);
}

static int story_enter(const char *content)
{
    char path[64], line[256], music[32], image[32];
    long len;
    const char *cur, *end;
    char *buf;
    Page *pg = 0;
    sprintf(path, "data/%s", content);
    buf = (char *)load_file(path, &len);
    if (!buf) return 0;
    strcpy(music, "story");
    image[0] = 0;
    npages = 0;
    cur = buf;
    end = buf + len;
    while (next_line(&cur, end, line, sizeof line)) {
        if (line[0] == '#') continue;
        if (strcmp(line, "page") == 0) {
            if (npages >= MAX_PAGES) break;
            pg = &pages[npages++];
            memset(pg, 0, sizeof *pg);
            strcpy(pg->image, image);
            continue;
        }
        if (strncmp(line, "music:", 6) == 0) { word(line + 6, music, sizeof music); continue; }
        if (strncmp(line, "image:", 6) == 0) {
            word(line + 6, image, sizeof image);
            if (pg) strcpy(pg->image, image);
            continue;
        }
        if (!pg) continue;
        if (strncmp(line, "portrait:", 9) == 0) { word(line + 9, pg->portrait, sizeof pg->portrait); continue; }
        if (strncmp(line, "speaker:", 8) == 0) {
            strncpy(pg->speaker, line + (line[8] == ' ' ? 9 : 8), sizeof pg->speaker - 1);
            continue;
        }
        {
            size_t n = strlen(pg->text);
            if (n + strlen(line) + 2 < sizeof pg->text) {
                if (n) strcat(pg->text, line[0] ? " " : "\n");
                strcat(pg->text, line[0] ? line : "\n");
            }
        }
    }
    free_file(buf);
    if (!npages) return 0;
    page = 0;
    chars = shown_t = time_t_ = 0;
    img_id[0] = portrait_id[0] = 0;
    load_page_images();
    music_play(music);
    nc_log("story %s pages=%ld", content, (long)npages);
    return 1;
}

static int story_update(const Input *in)
{
    long len = (long)strlen(pages[page].text);
    long before = FINT(chars);
    int next;
    time_t_ += DT;
    chars += 45 * DT;
    if (FINT(chars) != before && FINT(chars) < len && (FINT(chars) % 3) == 0) sfx_play(SFX_TALK, 16);
    if (in->pressed[K_ESC]) return MODE_WON;
    shown_t = FINT(chars) >= len ? shown_t + DT : 0;
    next = g_session.autoplay && shown_t > FIX(2.0) + len * FIX(1.0 / 60);
    if (next || in->pressed[K_ENTER] || in->pressed[K_FIRE]) {
        if (FINT(chars) < len) chars = len << 16;
        else if (++page >= npages) return MODE_WON;
        else {
            chars = 0;
            load_page_images();
            sfx_play(SFX_BLIP, 26);
            nc_log("story page %ld/%ld", (long)page + 1, (long)npages);
        }
    }
    return MODE_RUNNING;
}

#define BOX_Y 152
#define BOX_H 84

static void story_draw(void)
{
    Page *p = &pages[page];
    NCPix border = rgb15(90, 140, 200), gold = rgb15(255, 210, 100);
    char pg[16];
    cel_rect(0, 0, SCREEN_W, SCREEN_H, rgb15(8, 10, 24), PX_OPAQUE);
    if (img.pix) cel_spr(&img, 0, 0, PX_OPAQUE);
    /* the text box: the painting darkened to a quarter, with a border */
    cel_rect(6, BOX_Y, SCREEN_W - 12, BOX_H, 1, PX_DARK(2));
    cel_rect(6, BOX_Y, SCREEN_W - 12, 1, border, PX_OPAQUE);
    cel_rect(6, BOX_Y + BOX_H - 1, SCREEN_W - 12, 1, border, PX_OPAQUE);
    cel_rect(6, BOX_Y, 1, BOX_H, border, PX_OPAQUE);
    cel_rect(SCREEN_W - 7, BOX_Y, 1, BOX_H, border, PX_OPAQUE);
    if (portrait.pix) {
        cel_rect(9, BOX_Y - 39, 52, 52, border, PX_OPAQUE);
        cel_rect(10, BOX_Y - 38, 50, 50, 1, PX_OPAQUE);
        cel_spr(&portrait, 11, BOX_Y - 37, PX_OPAQUE);
    }
    if (p->speaker[0]) hud_text(portrait.pix ? 66 : 12, BOX_Y - 11, p->speaker, gold);
    hud_wrapped(12, BOX_Y + 7, SCREEN_W - 28, p->text, FINT(chars), rgb15(225, 230, 240), 10);
    if (FINT(chars) >= (long)strlen(p->text) && (FINT(time_t_ * 2) & 1))
        hud_text(SCREEN_W - 28, BOX_Y + BOX_H - 11, T("story.more", ">>"), gold);
    sprintf(pg, "%ld/%ld", (long)page + 1, (long)npages);
    hud_text(SCREEN_W - 8 - text_width(pg), 6, pg, rgb15(200, 200, 200));
}

static void story_leave(void)
{
    img_free(&img);
    img_free(&portrait);
    img_id[0] = portrait_id[0] = 0;
}

const Mode MODE_STORY = { "story", story_enter, story_update, story_draw, story_leave };
