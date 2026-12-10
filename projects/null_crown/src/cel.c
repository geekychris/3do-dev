/*
 * Pictures as cels (3DO headers only; the text above them is gfx.c's).
 *
 * Images come from tools/convert.py's .img files and .pak bundles (16-bit uncoded pixels,
 * 0 transparent). A frame is one linked list of CCBs copied from per-sprite templates, which
 * main_3do.c hands to the Amiga layer as its underlay.
 */
#include <string.h>
#include <stdlib.h>
#include "graphics.h"
#include "celutils.h"
#include "nc.h"

/* ---- images ---- */

static long be16(const unsigned char *p) { return (long)(short)((p[0] << 8) | p[1]); }
static unsigned long be32(const unsigned char *p)
{
    return ((unsigned long)p[0] << 24) | ((unsigned long)p[1] << 16) | ((unsigned long)p[2] << 8) | p[3];
}

static int parse_img(Spr *s, unsigned char *p)
{
    if (memcmp(p, "NCI1", 4) != 0) return 0;
    s->w = (short)be16(p + 4);
    s->h = (short)be16(p + 6);
    s->ax = (short)be16(p + 8);
    s->ay = (short)be16(p + 10);
    s->pix = (NCPix *)(p + 16);
    s->ccb = 0;
    return 1;
}

int img_load(Spr *s, const char *path)
{
    long len;
    unsigned char *p = (unsigned char *)load_file(path, &len);
    memset(s, 0, sizeof *s);
    if (!p) return 0;
    if (!parse_img(s, p)) { free_file(p); return 0; }
    return 1;
}

void img_free(Spr *s)
{
    if (!s->pix) return;
    if (s->ccb) DeleteCel((CCB *)s->ccb);
    free_file((unsigned char *)s->pix - 16);
    memset(s, 0, sizeof *s);
}

int pak_load(Pak *pk, const char *path)
{
    long len, i;
    unsigned char *p = (unsigned char *)load_file(path, &len);
    memset(pk, 0, sizeof *pk);
    if (!p) return 0;
    if (memcmp(p, "NCP1", 4) != 0) { free_file(p); return 0; }
    pk->n = (long)be32(p + 4);
    pk->data = p;
    pk->names = (char *)malloc((size_t)(pk->n * 24));
    pk->spr = (Spr *)calloc((size_t)pk->n, sizeof(Spr));
    if (!pk->names || !pk->spr) { pak_free(pk); return 0; }
    for (i = 0; i < pk->n; i++) {
        const unsigned char *e = p + 8 + 28 * i;
        memcpy(pk->names + 24 * i, e, 24);
        parse_img(&pk->spr[i], p + be32(e + 24));
    }
    return 1;
}

void pak_free(Pak *pk)
{
    long i;
    if (pk->spr)
        for (i = 0; i < pk->n; i++)
            if (pk->spr[i].ccb) DeleteCel((CCB *)pk->spr[i].ccb);
    if (pk->spr) free(pk->spr);
    if (pk->names) free(pk->names);
    if (pk->data) free_file(pk->data);
    memset(pk, 0, sizeof *pk);
}

Spr *pak_get(Pak *pk, const char *name)
{
    long i;
    for (i = 0; i < pk->n; i++)
        if (strcmp(pk->names + 24 * i, name) == 0) return &pk->spr[i];
    return 0;
}

/* ---- the frame's cel list ---- */

#define MAXCELS 700
static CCB pool[MAXCELS];
static long npool;
#define MAXRECT 64
static uint32 rect_pix[MAXRECT];
static CCB *rect_tpl;

static CCB *tpl(Spr *s)
{
    CCB *c;
    if (!s || !s->pix || s->w <= 0 || s->h <= 0) return 0;
    if (s->ccb) return (CCB *)s->ccb;
    c = CreateCel(s->w, s->h, 16, CREATECEL_UNCODED, s->pix);
    if (!c) return 0;
    c->ccb_Flags = (c->ccb_Flags | CCB_NPABS | CCB_SPABS) & ~(CCB_BGND | CCB_LAST);
    s->ccb = c;
    return c;
}

void cels_begin(void) { npool = 0; }
int  cels_count(void) { return (int)npool; }

void *cels_end(void)
{
    if (!npool) return 0;
    pool[npool - 1].ccb_NextPtr = 0;
    pool[npool - 1].ccb_Flags |= CCB_LAST;
    return &pool[0];
}

static CCB *next_cel(CCB *t)
{
    CCB *c;
    if (!t || npool >= MAXCELS) return 0;
    c = &pool[npool];
    *c = *t;
    c->ccb_Flags &= ~CCB_LAST;
    c->ccb_NextPtr = &pool[npool + 1];
    npool++;
    return c;
}

void cel_spr(Spr *s, long x, long y, unsigned long pixc)
{
    CCB *c;
    if (!s) return;
    if (x - s->ax >= SCREEN_W || y - s->ay >= SCREEN_H || x - s->ax + s->w <= 0 || y - s->ay + s->h <= 0) return;
    c = next_cel(tpl(s));
    if (!c) return;
    c->ccb_XPos = (x - s->ax) << 16;
    c->ccb_YPos = (y - s->ay) << 16;
    c->ccb_PIXC = pixc;
}

void cel_spr_scaled(Spr *s, fix x, fix y, fix kx, fix ky, unsigned long pixc)
{
    CCB *c;
    if (!s || kx <= 0 || ky <= 0) return;
    c = next_cel(tpl(s));
    if (!c) return;
    c->ccb_XPos = x - s->ax * kx;
    c->ccb_YPos = y - s->ay * ky;
    c->ccb_HDX = kx << 4;           /* 12.20 */
    c->ccb_HDY = 0;
    c->ccb_VDX = 0;
    c->ccb_VDY = ky;                /* 16.16 */
    c->ccb_PIXC = pixc;
}

void cel_spr_xform(Spr *s, fix cx, fix cy, fix rad, fix kx, fix ky, unsigned long pixc)
{
    CCB *c;
    fix co, si, hx, hy;
    if (!s || kx <= 0 || ky <= 0) return;
    c = next_cel(tpl(s));
    if (!c) return;
    co = fcos(rad);
    si = fsin(rad);
    /* the cel's x axis is (cos, sin) * kx, its y axis (-sin, cos) * ky (clockwise on screen) */
    c->ccb_HDX = fmul(co, kx) << 4;
    c->ccb_HDY = fmul(si, kx) << 4;
    c->ccb_VDX = -fmul(si, ky);
    c->ccb_VDY = fmul(co, ky);
    /* the corner is the centre minus half of each axis */
    hx = (long)s->w * fmul(co, kx) / 2 - (long)s->h * fmul(si, ky) / 2;
    hy = (long)s->w * fmul(si, kx) / 2 + (long)s->h * fmul(co, ky) / 2;
    c->ccb_XPos = cx - hx;
    c->ccb_YPos = cy - hy;
    c->ccb_PIXC = pixc;
}

void cel_spr_axes(Spr *s, fix x, fix y, fix hdx, fix hdy, fix vdx, fix vdy, unsigned long pixc)
{
    CCB *c;
    if (!s) return;
    c = next_cel(tpl(s));
    if (!c) return;
    c->ccb_HDX = hdx << 4;          /* 12.20 */
    c->ccb_HDY = hdy << 4;
    c->ccb_VDX = vdx;               /* 16.16 */
    c->ccb_VDY = vdy;
    c->ccb_XPos = x - s->ax * hdx - s->ay * vdx;
    c->ccb_YPos = y - s->ax * hdy - s->ay * vdy;
    c->ccb_PIXC = pixc;
}

void cel_spr_quad(Spr *s, const long *xy, unsigned long pixc)
{
    CCB *c;
    Point q[4];
    int i;
    if (!s) return;
    c = next_cel(tpl(s));
    if (!c) return;
    for (i = 0; i < 4; i++) { q[i].pt_X = xy[2 * i]; q[i].pt_Y = xy[2 * i + 1]; }
    MapCel(c, q);
    c->ccb_PIXC = pixc;
}

NCPix rgb15(int r, int g, int b)
{
    NCPix v = (NCPix)(((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3));
    return v ? v : 1;
}

void cel_rect(long x, long y, long w, long h, NCPix rgb, unsigned long pixc)
{
    CCB *c;
    long k;
    if (w <= 0 || h <= 0) return;
    if (!rect_tpl) {
        rect_tpl = CreateCel(1, 1, 16, CREATECEL_UNCODED, rect_pix);
        if (!rect_tpl) return;
        rect_tpl->ccb_Flags = (rect_tpl->ccb_Flags | CCB_NPABS | CCB_SPABS | CCB_BGND) & ~CCB_LAST;
    }
    /* each rectangle needs its own pixel word until the frame is drawn */
    for (k = 0; k < MAXRECT; k++)
        if (rect_pix[k] == ((uint32)rgb << 16 | rgb)) break;
    if (k == MAXRECT) {
        static long next;
        k = next++ % MAXRECT;
        rect_pix[k] = (uint32)rgb << 16 | rgb;
    }
    c = next_cel(rect_tpl);
    if (!c) return;
    c->ccb_SourcePtr = (CelData *)&rect_pix[k];
    c->ccb_XPos = x << 16;
    c->ccb_YPos = y << 16;
    c->ccb_HDX = w << 20;
    c->ccb_VDY = h << 16;
    c->ccb_PIXC = pixc;
}

