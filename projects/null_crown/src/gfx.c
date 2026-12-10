/*
 * Text on the Amiga layer's 320 x 240 frame, which lies over the cels (cel.c) and is
 * transparent except where text is. Like Spectral Keep's HUD, each frame only lists its text;
 * hud_end() erases what went away and draws what is new.
 */
#include <exec/types.h>
#include <graphics/rastport.h>
#include <string.h>
#include <stdio.h>
#include "amiga3do.h"
#include "nc.h"

/* ---- text on the frame ---- */

static unsigned char *font;        /* 96 glyphs x 8 rows, bit 0 = leftmost */
static NCPix clear16;              /* the frame's transparent colour */
#define PEN_CLEAR 255

int font_load(void)
{
    long len;
    font = (unsigned char *)load_file("font.bin", &len);
    return font != 0 && len >= 96 * 8;
}

int text_width(const char *s) { return 8 * (int)strlen(s); }

enum { HI_TEXT, HI_BIG, HI_FILL };
typedef struct {
    short type, scale;
    short x0, y0, x1, y1;           /* covered rectangle, clipped */
    short x, y;
    NCPix color;
    char  s[48];
} HudItem;
#define MAXHUD 64
static HudItem hud[2][MAXHUD];
static int nhud[2], cur;

int gfx_setup(void)
{
    gfx_set_rgb24(PEN_CLEAR, 0xFF00FF);
    gfx_set_transparent_pen(PEN_CLEAR);
    clear16 = gfx_pen_rgb16(PEN_CLEAR);      /* 0 once the pen is transparent */
    hud_clear_all();
    return font_load();
}

static void fill16(long x0, long y0, long x1, long y1, NCPix v)
{
    NCPix *px = gfx_pixels16();
    long y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > SCREEN_W - 1) x1 = SCREEN_W - 1;
    if (y1 > SCREEN_H - 1) y1 = SCREEN_H - 1;
    for (y = y0; y <= y1; y++) {
        NCPix *p = px + y * SCREEN_W + x0, *e = px + y * SCREEN_W + x1;
        while (p <= e) *p++ = v;
    }
}

void hud_clear_all(void)
{
    fill16(0, 0, SCREEN_W - 1, SCREEN_H - 1, clear16);
    nhud[0] = nhud[1] = 0;
}

static void glyphs(long x, long y, const char *s, NCPix v, int scale)
{
    NCPix *px = gfx_pixels16();
    if (!font) return;
    for (; *s; s++, x += 8 * scale) {
        int c = (unsigned char)*s, r, k, i, j;
        const unsigned char *g = font + 8 * ((c >= 32 && c < 128) ? c - 32 : 0);
        for (r = 0; r < 8; r++) {
            if (!g[r]) continue;
            for (k = 0; k < 8; k++) {
                if (!((g[r] >> k) & 1)) continue;
                for (j = 0; j < scale; j++)
                    for (i = 0; i < scale; i++) {
                        long X = x + k * scale + i, Y = y + r * scale + j;
                        if (X >= 0 && X < SCREEN_W && Y >= 0 && Y < SCREEN_H) px[Y * SCREEN_W + X] = v;
                    }
            }
        }
    }
}

static HudItem *add(int type, long x, long y, long w, long h, NCPix color, const char *s)
{
    HudItem *it;
    if (nhud[cur] >= MAXHUD) return 0;
    it = &hud[cur][nhud[cur]++];
    it->type = (short)type;
    it->x = (short)x; it->y = (short)y;
    it->color = color;
    it->scale = 1;
    it->s[0] = 0;
    if (s) { strncpy(it->s, s, sizeof it->s - 1); it->s[sizeof it->s - 1] = 0; }
    it->x0 = (short)clampl(x, 0, SCREEN_W - 1);
    it->y0 = (short)clampl(y, 0, SCREEN_H - 1);
    it->x1 = (short)clampl(x + w - 1, 0, SCREEN_W - 1);
    it->y1 = (short)clampl(y + h - 1, 0, SCREEN_H - 1);
    return it;
}

void hud_text(long x, long y, const char *s, NCPix color)
{
    add(HI_TEXT, x, y, text_width(s), 8, color, s);
}

void hud_text_center(long y, const char *s, NCPix color) { hud_text((SCREEN_W - text_width(s)) / 2, y, s, color); }

void hud_text_big(long x, long y, const char *s, NCPix color, int scale)
{
    HudItem *it = add(HI_BIG, x, y, text_width(s) * scale + 2, 8 * scale + 2, color, s);
    if (it) it->scale = (short)scale;
}

void hud_text_big_center(long y, const char *s, NCPix color, int scale)
{
    hud_text_big((SCREEN_W - text_width(s) * scale) / 2, y, s, color, scale);
}

void hud_fill(long x, long y, long w, long h, NCPix color)
{
    add(HI_FILL, x, y, w, h, color, 0);
}

int hud_wrapped(long x, long y, long w, const char *s, long limit, NCPix color, long line_h)
{
    int cols = (int)(w / 8), col = 0, row = 0;
    long shown = 0;
    char line[48];
    int len = 0;
    line[0] = 0;
    while (*s && shown < limit) {
        int n = 0, take;
        if (*s == '\n') {
            if (len) hud_text(x, y + row * line_h, line, color);
            len = 0; line[0] = 0; col = 0; row++; s++; shown++;
            continue;
        }
        if (*s == ' ') {
            if (col) { if (len < 46) { line[len++] = ' '; line[len] = 0; } col++; }
            s++; shown++;
            continue;
        }
        while (s[n] && s[n] != ' ' && s[n] != '\n' && n < 40) n++;
        if (col + n > cols && col) {
            while (len && line[len - 1] == ' ') line[--len] = 0;
            if (len) hud_text(x, y + row * line_h, line, color);
            len = 0; line[0] = 0; col = 0; row++;
        }
        take = n;
        if (shown + take > limit) take = (int)(limit - shown);
        if (len + take < 47) { memcpy(line + len, s, take); len += take; line[len] = 0; }
        col += n; s += n; shown += n;
    }
    if (len) hud_text(x, y + row * line_h, line, color);
    return row + 1;
}

void hud_begin(void)
{
    cur ^= 1;
    nhud[cur] = 0;
}

static int same(const HudItem *a, const HudItem *b)
{
    return a->type == b->type && a->x == b->x && a->y == b->y && a->color == b->color &&
           a->scale == b->scale && a->x1 == b->x1 && a->y1 == b->y1 && strcmp(a->s, b->s) == 0;
}

static int overlap(const HudItem *a, const HudItem *b)
{
    return a->x0 <= b->x1 && b->x0 <= a->x1 && a->y0 <= b->y1 && b->y0 <= a->y1;
}

static void draw_item(const HudItem *h)
{
    switch (h->type) {
    case HI_TEXT: glyphs(h->x, h->y, h->s, h->color, 1); break;
    case HI_BIG:
        glyphs(h->x + 2, h->y + 2, h->s, 0x0001, h->scale);
        glyphs(h->x, h->y, h->s, h->color, h->scale);
        break;
    case HI_FILL: fill16(h->x0, h->y0, h->x1, h->y1, h->color); break;
    }
}

void hud_end(void)
{
    int prev = cur ^ 1, i, j;
    static unsigned char keep[MAXHUD], redraw[MAXHUD];
    for (i = 0; i < nhud[prev]; i++) {
        keep[i] = 0;
        for (j = 0; j < nhud[cur]; j++)
            if (same(&hud[prev][i], &hud[cur][j])) { keep[i] = 1; break; }
    }
    for (j = 0; j < nhud[cur]; j++) {
        redraw[j] = 1;
        for (i = 0; i < nhud[prev]; i++)
            if (keep[i] && same(&hud[prev][i], &hud[cur][j])) { redraw[j] = 0; break; }
    }
    for (i = 0; i < nhud[prev]; i++)
        if (!keep[i]) {
            HudItem *o = &hud[prev][i];
            fill16(o->x0, o->y0, o->x1, o->y1, clear16);
            for (j = 0; j < nhud[cur]; j++)
                if (!redraw[j] && overlap(o, &hud[cur][j])) redraw[j] = 1;
        }
    for (j = 0; j < nhud[cur]; j++)
        if (redraw[j]) {
            int k;
            for (k = j + 1; k < nhud[cur]; k++)
                if (!redraw[k] && overlap(&hud[cur][j], &hud[cur][k])) redraw[k] = 1;
        }
    for (j = 0; j < nhud[cur]; j++)
        if (redraw[j]) draw_item(&hud[cur][j]);
}
