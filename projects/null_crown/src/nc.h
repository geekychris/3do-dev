/*
 * ISO BLASTER: THE NULL CROWN - 3DO version. Shared declarations.
 *
 * The game's data comes from the Iso Blaster pack, converted by tools/convert.py into
 * takeme/null_crown/ (on the disc as $boot/null_crown/). Logic is C89 with 16.16 fixed point;
 * everything on screen is a cel (gfx.c), with text on the Amiga layer's frame above it.
 */
#ifndef NC_H
#define NC_H


/* ---- fixed point (16.16) ---- */
typedef long fix;
typedef unsigned short NCPix;                /* 0RRRRRGGGGGBBBBB */
#define FONE      65536L
#define FIX(f)    ((fix)((f) * 65536.0))
#define FINT(a)   ((a) >> 16)                       /* floor */
#define FROUND(a) (((a) + 32768L) >> 16)
fix  fmul(fix a, fix b);
fix  fdiv(fix a, fix b);
fix  fsin(fix rad);
fix  fcos(fix rad);
fix  fsin_fine(fix rad);                           /* interpolated */
fix  fcos_fine(fix rad);
fix  fatan2(fix y, fix x);
fix  parse_fix(const char *s);                     /* "-0.35" */
fix  fabsx(fix a);
fix  fclamp(fix v, fix lo, fix hi);
fix  fapproach(fix v, fix target, fix step);
long isqrt(unsigned long v);
/* (dx, dy, dz) scaled to length `len` */
void fdir(fix dx, fix dy, fix dz, fix len, fix *ox, fix *oy, fix *oz);
long clampl(long v, long lo, long hi);

/* ---- random (the engine's rng_* with the same seeding) ---- */
void rng_seed(unsigned long s);
fix  rng_unit(void);                                /* 0..1 */
fix  rng_range(fix lo, fix hi);

/* ---- sprites and cels (gfx.c) ---- */
typedef struct {
    short w, h, ax, ay;                             /* size; anchor pixel */
    NCPix *pix;
    void *ccb;                                      /* template CCB, made on first use */
} Spr;

typedef struct {
    long n;
    char *names;                                    /* n x 24 bytes */
    Spr *spr;
    void *data;
} Pak;

int   pak_load(Pak *p, const char *path);           /* "flight/stage1.pak": 1 = ok */
void  pak_free(Pak *p);
Spr  *pak_get(Pak *p, const char *name);            /* NULL if missing */
int   img_load(Spr *s, const char *path);           /* "ui/title.img" */
void  img_free(Spr *s);

/* PIXC words */
#define PX_OPAQUE   0x1F001F00UL
#define PX_ADD      0x1F801F80UL                  /* pixel + frame buffer */
#define PX_HALF     0x1F811F81UL                  /* (pixel + frame buffer) / 2 */
#define PX_DOUBLE   0x1E001E00UL                  /* pixel * 2: hit flash */
#define PX_DARK(k)  ((0x8000UL | ((unsigned long)((k) - 1) << 10) | 0x300UL) * 0x10001UL)   /* fb * k/8 */
#define PX_ADDK(k)  (((((unsigned long)((k) - 1)) << 10) | 0x380UL) * 0x10001UL)              /* pixel * k/8 + fb */
#define PX_BRIGHT(k) ((((unsigned long)((k) - 1) << 10) | 0x300UL) * 0x10001UL)          /* pixel * k/8 */

void  cels_begin(void);
void *cels_end(void);                               /* the list for gfx_set_underlay() */
int   cels_count(void);
void  cel_spr(Spr *s, long x, long y, unsigned long pixc);        /* anchor at pixel (x, y) */
/* anchor at (x, y) in 16.16 pixels, scaled by (kx, ky) about the anchor */
void  cel_spr_scaled(Spr *s, fix x, fix y, fix kx, fix ky, unsigned long pixc);
/* centred on (cx, cy), scaled by (kx, ky) along its own axes, then turned clockwise by `rad` */
void  cel_spr_xform(Spr *s, fix cx, fix cy, fix rad, fix kx, fix ky, unsigned long pixc);
/* mapped onto a quadrilateral: xy = 4 corners (x, y) for the image's top-left, top-right,
 * bottom-right and bottom-left, in whole pixels */
void  cel_spr_quad(Spr *s, const long *xy, unsigned long pixc);
/* anchor at (x, y) in 16.16 pixels; the image's x axis runs along (hdx, hdy) and its y axis
 * along (vdx, vdy), per image pixel, in 16.16 */
void  cel_spr_axes(Spr *s, fix x, fix y, fix hdx, fix hdy, fix vdx, fix vdy, unsigned long pixc);
void  cel_rect(long x, long y, long w, long h, NCPix rgb15, unsigned long pixc);
NCPix rgb15(int r, int g, int b);

/* ---- text on the frame (gfx.c): listed every frame, redrawn only where it changed ---- */
#define SCREEN_W 320
#define SCREEN_H 240
void  hud_begin(void);
void  hud_end(void);
void  hud_text(long x, long y, const char *s, NCPix color);
void  hud_text_center(long y, const char *s, NCPix color);
void  hud_text_big(long x, long y, const char *s, NCPix color, int scale);   /* with a shadow */
void  hud_text_big_center(long y, const char *s, NCPix color, int scale);
void  hud_fill(long x, long y, long w, long h, NCPix color);
void  hud_clear_all(void);                          /* forget and erase everything */
int   text_width(const char *s);
int   font_load(void);
int   gfx_setup(void);                              /* after gfx_init_mode */
/* a word-wrapped block of text: the first `limit` characters; returns the number of lines */
int   hud_wrapped(long x, long y, long w, const char *s, long limit, NCPix color, long line_h);

/* ---- files and text (data.c) ---- */
void *load_file(const char *path, long *len);       /* relative to $boot/null_crown/ */
void  free_file(void *p);
const char *T(const char *key, const char *fallback); /* data/strings.txt */
void  strings_load(void);
/* reads the next line of a text buffer into `line` (no newline); returns 0 at the end */
int   next_line(const char **cur, const char *end, char *line, int size);
/* the next blank-separated word of s into out; returns where the rest starts (blanks skipped) */
const char *read_word(const char *s, char *out, int size);

/* ---- sound (snd.c) ---- */
enum {
    SFX_LASER, SFX_EXPLODE, SFX_BIG_EXPLODE, SFX_HIT, SFX_PICKUP, SFX_FUEL, SFX_ALARM,
    SFX_MISSILE, SFX_ENEMY_SHOT, SFX_JUMP, SFX_LAND, SFX_PUNCH, SFX_KICK, SFX_BLOCK,
    SFX_SWORD_SWING, SFX_SWORD_CLASH, SFX_HURT, SFX_DIE, SFX_VINE, SFX_SPLASH, SFX_DOOR,
    SFX_BLIP, SFX_SELECT, SFX_TALK, SFX_WHOOSH, SFX_POWERUP, SFX_STEP,
    SFX_COUNT
};
int   snd_init(void);
void  music_play(const char *id);                   /* music/<id>.mod; same id: keeps playing */
void  music_stop(void);
void  sfx_play(int id, int vol64);

/* ---- input: the engine's keys on the pad ---- */
enum { K_UP, K_DOWN, K_LEFT, K_RIGHT, K_FIRE, K_BOMB, K_ENTER, K_ESC, K_TAB, K_COUNT };
typedef struct { char down[K_COUNT], pressed[K_COUNT]; } Input;

/* ---- the session (game.h) ---- */
typedef struct {
    long score, lives, difficulty, chapter;
    int  autoplay;                                  /* the engine's --autoplay: the test drives */
} Session;
extern Session g_session;
extern unsigned long g_frame;                       /* frames since boot */
void nc_log(const char *fmt, ...);                  /* "NC: ..." on the debug console */

/* ---- modes ---- */
enum { MODE_RUNNING, MODE_WON, MODE_LOST, MODE_QUIT };
typedef struct {
    const char *name;
    int  (*enter)(const char *content);             /* 1 = ok */
    int  (*update)(const Input *in);                /* one 1/50 s step; MODE_* */
    void (*draw)(void);                             /* cels_begin/end and hud_* are around it */
    void (*leave)(void);
} Mode;
extern const Mode MODE_STORY, MODE_FLIGHT, MODE_FIGHT, MODE_SOON;
#define DT FIX(0.02)                                /* one step */

/* the text toast every mode shows at the bottom (game.c hud_toast) */
void hud_toast(const char *s, fix seconds);
void toast_step(void);
void toast_draw(void);

#endif
