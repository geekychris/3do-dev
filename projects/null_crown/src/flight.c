/*
 * Flight (the engine's src/mode_flight.c, level.c and flight_render.c): the Kestrel flies along
 * a level (+y) while the camera scrolls, in one of three views: isometric, plan (top-down, flying
 * to the right of the screen) and first person. The rules follow mode_flight.c line by line in
 * 16.16 fixed point, at 50 steps a second.
 *
 * Drawing. The engine rasterises the level as textured 3D quads with a z-buffer; here each map
 * cell is one pre-drawn block (tools/convert.py) placed at whole pixels:
 *   iso   screen x = 10 (x + y),  screen y = 5 (x - y) - 12 z   (a 2:1 view of the engine's camera)
 *   plan  screen x = 11 y,        screen y = 11 x
 *   fpv   the engine's chase camera, its deck cells mapped onto quads by the cel engine
 * In the iso view the flat deck goes first; then, far rows to near, the raised blocks, barrier
 * curtains and everything that flies, so a wall in front hides what is behind it, and anything
 * above the walls in front of it is drawn after them.
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "amiga3do.h"
#include "nc.h"

#define MAX_ENTS 320
#define MAX_SHOTS 96
#define MAX_FX 64
#define MAX_EVENTS 64
#define SHIP_R FIX(0.32)
#define SHIP_HH FIX(0.16)
#define PLAN_ALT FIX(2.75)
#define WORLD_CEILING FIX(5.0)

#define ISO_X 10
#define ISO_Y 5
#define ISO_Z 12
#define PLAN_S 11
#define FPV_F FIX(166.7)                    /* 250 * 2/3 */

enum { VIEW_ISO, VIEW_PLAN, VIEW_FPV };
enum { EV_VIEW, EV_TEXT, EV_SPEED, EV_CHECKPOINT };
enum { FE_TURRET, FE_FUEL, FE_RADAR, FE_SILO, FE_MISSILE, FE_PARKED, FE_FIGHTER, FE_ASTEROID, FE_POD, FE_BOSS };
enum { SHOT_GUN, SHOT_BOMB, SHOT_MISSILE };

typedef struct { char tile, h, ent, param; } Cell;
typedef struct { int row, type, arg; char text[48]; } LevelEvent;

static struct {
    char name[48], music[24], intro[24], sky[16];
    int width, length, view;
    fix speed;
    Cell *cells;
    LevelEvent ev[MAX_EVENTS];
    int nev;
} L;

typedef struct {
    int type, alive, hp, state, param;
    fix x, y, z, vx, vy, vz;
    fix t, fire_t, flash, base_x;
    fix w, h, d;
} FEnt;

typedef struct { int alive, enemy, kind, target; fix x, y, z, vx, vy, vz, life; } FShot;
typedef struct { int alive; fix x, y, z, t, size; } FFx;

static FEnt ent[MAX_ENTS];
static int nent;
static FShot shot[MAX_SHOTS];
static FFx fx[MAX_FX];

static struct {
    fix cam_y, speed, time;
    fix sx, sy, sz;                         /* the ship */
    fix plan_off;
    fix fuel, invuln, shield, fire_cd, dead_t, view_flash, clear_t, intro_t, shake;
    int view, dead, cleared, boss_lock, next_event, has_fuel, checkpoint;
    fix roll, pitch, ship_vx, ship_vz;
    fix bomb_cd, missile_cd, lock_t;
    int lock, lock_cand;
    fix bomb_k, lock_time, shield_time, fuel_max;
    int max_missiles;
} S;

static Pak spr, blocks;
static Spr **blk_iso, **blk_plan;           /* per cell, worked out when the level loads */
static Spr *lava_iso[4], *lava_plan[4], *curtain[10][4];
static Spr intro_img;
static char stage_id[24];
static int prepare_blocks(void);

/* ---- the level ---------------------------------------------------------------------------- */

static const Cell *cell(int x, int row)
{
    if (x < 0 || x >= L.width || row < 0 || row >= L.length) return 0;
    return &L.cells[row * L.width + x];
}

static fix cell_top(const Cell *c)
{
    if (!c) return -FIX(100);
    switch (c->tile) {
    case '.': return -FIX(100);
    case 'l': case 'e': return 0;
    default: return c->h >= 9 ? FIX(8) : c->h * FIX(0.5);
    }
}

static fix cell_floor(const Cell *c) { fix t = cell_top(c); return t < 0 ? 0 : t; }
static fix top_at(int x, int row) { return cell_top(cell(x, row)); }

static int view_from_name(const char *s)
{
    if (strncmp(s, "plan", 4) == 0) return VIEW_PLAN;
    if (strncmp(s, "fpv", 3) == 0) return VIEW_FPV;
    return VIEW_ISO;
}

static int level_view_at(int row)
{
    int v = L.view, i;
    for (i = 0; i < L.nev; i++)
        if (L.ev[i].type == EV_VIEW && L.ev[i].row <= row) v = L.ev[i].arg;
    return v;
}

static fix parse_fix(const char *s)
{
    long ip = 0, fp = 0, div = 1;
    int neg = 0;
    while (*s == ' ') s++;
    if (*s == '-') { neg = 1; s++; }
    while (*s >= '0' && *s <= '9') ip = ip * 10 + (*s++ - '0');
    if (*s == '.') {
        s++;
        while (*s >= '0' && *s <= '9' && div < 100000) { fp = fp * 10 + (*s++ - '0'); div *= 10; }
    }
    ip = (ip << 16) + fp * 65536 / div;
    return neg ? -ip : ip;
}

static char *trim(char *s)
{
    char *e;
    while (*s == ' ' || *s == '\t') s++;
    e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\t')) *--e = 0;
    return s;
}

static int level_load(const char *content)
{
    char path[64], line[256];
    long len;
    const char *cur, *end;
    char *buf;
    int in_map = 0, row = 0, i, j;
    sprintf(path, "data/%s", content);
    buf = (char *)load_file(path, &len);
    if (!buf) return 0;
    if (L.cells) FreeVec(L.cells);
    memset(&L, 0, sizeof L);
    L.width = 12;
    L.length = 200;
    L.speed = FIX(3);
    /* the header first, to size the map */
    cur = buf; end = buf + len;
    while (next_line(&cur, end, line, sizeof line)) {
        char *s = trim(line), *colon;
        if (!*s || *s == '#') continue;
        if (strcmp(s, "map:") == 0) break;
        if (strncmp(s, "event ", 6) == 0) {
            char kind[16], rest[64], num[12];
            const char *q = read_word(s + 6, num, sizeof num);
            int r = atoi(num);
            q = read_word(q, kind, sizeof kind);
            strncpy(rest, q, sizeof rest - 1);
            rest[sizeof rest - 1] = 0;
            if (num[0] && kind[0] && L.nev < MAX_EVENTS) {
                LevelEvent *e = &L.ev[L.nev];
                memset(e, 0, sizeof *e);
                e->row = r;
                e->type = -1;
                if (strcmp(kind, "view") == 0) { e->type = EV_VIEW; e->arg = view_from_name(trim(rest)); }
                else if (strcmp(kind, "text") == 0) { e->type = EV_TEXT; strncpy(e->text, trim(rest), sizeof e->text - 1); }
                else if (strcmp(kind, "speed") == 0) { e->type = EV_SPEED; e->arg = (int)(fmul(parse_fix(rest), FIX(100)) >> 16); }
                else if (strcmp(kind, "checkpoint") == 0) e->type = EV_CHECKPOINT;
                if (e->type >= 0) L.nev++;
            }
            continue;
        }
        if (!(colon = strchr(s, ':'))) continue;
        *colon = 0;
        {
            char *key = trim(s), *val = trim(colon + 1);
            if (!strcmp(key, "name")) strncpy(L.name, val, sizeof L.name - 1);
            else if (!strcmp(key, "music")) strncpy(L.music, val, sizeof L.music - 1);
            else if (!strcmp(key, "intro")) strncpy(L.intro, val, sizeof L.intro - 1);
            else if (!strcmp(key, "sky")) strncpy(L.sky, val, sizeof L.sky - 1);
            else if (!strcmp(key, "width")) L.width = (int)clampl(atoi(val), 4, 24);
            else if (!strcmp(key, "length")) L.length = (int)clampl(atoi(val), 16, 1500);
            else if (!strcmp(key, "speed")) L.speed = parse_fix(val);
            else if (!strcmp(key, "view")) L.view = view_from_name(val);
        }
    }
    L.cells = (Cell *)AllocVec((ULONG)(L.width * L.length * sizeof(Cell)), MEMF_ANY | MEMF_CLEAR);
    if (!L.cells) { free_file(buf); return 0; }
    for (i = 0; i < L.width * L.length; i++) { L.cells[i].tile = 'f'; L.cells[i].ent = '.'; }
    cur = buf;
    while (next_line(&cur, end, line, sizeof line)) {
        char *s = trim(line);
        if (!*s || *s == '#') continue;
        if (!in_map) { if (strcmp(s, "map:") == 0) in_map = 1; continue; }
        if (row >= L.length) break;
        for (i = 0; i < L.width && *s; i++) {
            Cell *c = &L.cells[row * L.width + i];
            char tok[8];
            int n = 0;
            while (*s == ' ' || *s == '\t') s++;
            while (*s && *s != ' ' && *s != '\t' && n < 7) tok[n++] = *s++;
            tok[n] = 0;
            if (!n) break;
            c->tile = strchr(".fdgsphlwce", tok[0]) ? tok[0] : 'f';
            c->h = (char)(n > 1 && tok[1] >= '0' && tok[1] <= '9' ? tok[1] - '0' : 0);
            c->ent = (char)(n > 2 && strchr(".TFRMPEASB", tok[2]) ? tok[2] : '.');
            c->param = (char)(n > 3 && tok[3] >= '0' && tok[3] <= '9' ? tok[3] - '0' : 0);
        }
        row++;
    }
    free_file(buf);
    if (row > 0 && row < L.length) L.length = row < 16 ? 16 : row;
    /* events in row order */
    for (i = 1; i < L.nev; i++)
        for (j = i; j > 0 && L.ev[j - 1].row > L.ev[j].row; j--) {
            LevelEvent t = L.ev[j]; L.ev[j] = L.ev[j - 1]; L.ev[j - 1] = t;
        }
    return 1;
}

/* ---- set-up ----------------------------------------------------------------------------- */

static void add_ent(int type, fix x, fix y, fix z, int param)
{
    FEnt *e;
    if (nent >= MAX_ENTS) return;
    e = &ent[nent++];
    memset(e, 0, sizeof *e);
    e->type = type;
    e->alive = 1;
    e->x = e->base_x = x;
    e->y = y;
    e->z = z;
    e->param = param;
    e->fire_t = FONE + fmul(rng_unit(), FIX(1.5));
    switch (type) {
    case FE_TURRET: e->hp = 2; e->w = FIX(0.8); e->h = FIX(0.9); e->d = FIX(0.8); break;
    case FE_FUEL: e->hp = 1; e->w = FIX(0.8); e->h = FONE; e->d = FIX(0.8); break;
    case FE_RADAR: e->hp = 2; e->w = FIX(0.8); e->h = FIX(1.3); e->d = FIX(0.8); break;
    case FE_SILO: e->hp = 2; e->w = FIX(0.9); e->h = FIX(0.5); e->d = FIX(0.9); break;
    case FE_MISSILE: e->hp = 1; e->w = FIX(0.35); e->h = FIX(0.9); e->d = FIX(0.35); break;
    case FE_PARKED: case FE_FIGHTER: e->hp = 1; e->w = FIX(0.9); e->h = FIX(0.5); e->d = FIX(0.9); break;
    case FE_ASTEROID: e->hp = 3; e->w = FONE; e->h = FONE; e->d = FONE; break;
    case FE_POD: e->hp = 1; e->w = FIX(0.6); e->h = FIX(0.6); e->d = FIX(0.6); break;
    case FE_BOSS: e->hp = 36 + (int)g_session.difficulty * 12; e->w = FIX(3); e->h = FIX(2.8); e->d = FIX(1.6); break;
    }
}

static void spawn_entities(void)
{
    int r, x;
    nent = 0;
    S.has_fuel = 0;
    for (r = 0; r < L.length; r++)
        for (x = 0; x < L.width; x++) {
            const Cell *c = cell(x, r);
            fix floor_, cx, cy, alt;
            if (c->ent == '.') continue;
            floor_ = cell_floor(c);
            cx = (x << 16) + FIX(0.5);
            cy = (r << 16) + FIX(0.5);
            alt = FIX(0.4) + c->param * FIX(0.5);
            switch (c->ent) {
            case 'T': add_ent(FE_TURRET, cx, cy, floor_, c->param); break;
            case 'F': add_ent(FE_FUEL, cx, cy, floor_, c->param); S.has_fuel = 1; break;
            case 'R': add_ent(FE_RADAR, cx, cy, floor_, c->param); break;
            case 'M': add_ent(FE_SILO, cx, cy, floor_, c->param); break;
            case 'P': add_ent(FE_PARKED, cx, cy, floor_ + FIX(0.1), c->param); break;
            case 'E': add_ent(FE_FIGHTER, cx, cy, alt < floor_ + FIX(0.5) ? floor_ + FIX(0.5) : alt, c->param); break;
            case 'A': add_ent(FE_ASTEROID, cx, cy, alt, c->param); break;
            case 'S': add_ent(FE_POD, cx, cy, alt, c->param); break;
            case 'B': add_ent(FE_BOSS, cx, cy, floor_ + (level_view_at(r) == VIEW_FPV ? FONE : 0), c->param); break;
            }
        }
}

static void place_ship(int row)
{
    S.cam_y = (fix)row << 16;
    S.view = level_view_at(row);
    S.sx = (fix)L.width << 15;
    S.sy = S.cam_y;
    S.sz = S.view == VIEW_PLAN ? PLAN_ALT : FIX(2);
    S.plan_off = FIX(2);
    if (S.view == VIEW_PLAN) S.sy = S.cam_y + S.plan_off;
    S.fuel = S.fuel_max;
    S.invuln = FIX(2);
    S.dead = 0;
    S.ship_vx = S.ship_vz = 0;
    S.lock = S.lock_cand = -1;
    S.lock_t = 0;
    memset(shot, 0, sizeof shot);
    S.next_event = 0;
    S.speed = L.speed;
    while (S.next_event < L.nev && L.ev[S.next_event].row <= row) {
        if (L.ev[S.next_event].type == EV_SPEED) S.speed = (fix)L.ev[S.next_event].arg * FONE / 100;
        S.next_event++;
    }
}

static int flight_enter(const char *content)
{
    char path[48];
    const char *base;
    int start = 0;
    if (!level_load(content)) return 0;
    /* data/levels/stage1.lvl -> flight/stage1.pak */
    base = strrchr(content, '/');
    base = base ? base + 1 : content;
    if (strcmp(stage_id, base) != 0) {
        char stem[24];
        int n = 0;
        pak_free(&blocks);
        while (base[n] && base[n] != '.' && n < 23) { stem[n] = base[n]; n++; }
        stem[n] = 0;
        sprintf(path, "flight/%s.pak", stem);
        if (!pak_load(&blocks, path)) return 0;
        strcpy(stage_id, base);
    }
    if (!spr.n && !pak_load(&spr, "flight/spr.pak")) return 0;
    if (!prepare_blocks()) return 0;
    memset(&S, 0, sizeof S);
    S.bomb_k = FONE;                        /* no hangar upgrades yet on the 3DO */
    S.max_missiles = 2;
    S.lock_time = FIX(0.35);
    S.shield_time = FIX(6);
    S.fuel_max = FIX(100);
    memset(fx, 0, sizeof fx);
    rng_seed(0xC0FFEEUL + (unsigned long)L.length);
    spawn_entities();
    S.checkpoint = start;
    place_ship(start);
    S.intro_t = FIX(2.2);
    music_play(L.music);
    img_free(&intro_img);
    sprintf(path, "ui/%s.img", L.intro);
    if (L.intro[0]) img_load(&intro_img, path);
    nc_log("flight %s rows=%ld view=%ld ents=%ld", L.name, (long)L.length, (long)S.view, (long)nent);
    return 1;
}

static void flight_leave(void)
{
    img_free(&intro_img);
}

/* ---- effects, shots ---------------------------------------------------------------------- */

static void explode(fix x, fix y, fix z, fix size)
{
    int i;
    for (i = 0; i < MAX_FX; i++)
        if (!fx[i].alive) {
            fx[i].alive = 1; fx[i].x = x; fx[i].y = y; fx[i].z = z; fx[i].t = 0; fx[i].size = size;
            return;
        }
}

static FShot *fire_shot(int enemy, fix x, fix y, fix z, fix vx, fix vy, fix vz)
{
    int i;
    for (i = 0; i < MAX_SHOTS; i++)
        if (!shot[i].alive) {
            FShot *s = &shot[i];
            s->alive = 1; s->enemy = enemy;
            s->x = x; s->y = y; s->z = z; s->vx = vx; s->vy = vy; s->vz = vz;
            s->life = enemy ? FIX(4) : FONE;
            s->kind = SHOT_GUN;
            s->target = -1;
            return s;
        }
    return 0;
}

static void aim(int enemy, fix fx_, fix fy, fix fz, fix tx, fix ty, fix tz, fix speed)
{
    fix vx, vy, vz;
    fdir(tx - fx_, ty - fy, tz - fz, speed, &vx, &vy, &vz);
    fire_shot(enemy, fx_, fy, fz, vx, vy, vz);
}

static int is_ground(const FEnt *e)
{
    return e->type == FE_TURRET || e->type == FE_FUEL || e->type == FE_RADAR || e->type == FE_SILO ||
           (e->type == FE_PARKED && !e->state);
}

static int lockable(const FEnt *e) { return e->alive && e->type != FE_POD && e->type != FE_MISSILE; }

/* stereo isn't panned on the Amiga layer's effects channels, as on the Amiga build */
static void sfx(int id, fix vol) { sfx_play(id, (int)(fmul(vol, FIX(64)) >> 16)); }

/* ---- collisions ---------------------------------------------------------------------------- */

static int ship_hits_terrain(void)
{
    int dx, dy;
    for (dy = -1; dy <= 1; dy++)
        for (dx = -1; dx <= 1; dx++) {
            int cx = FINT(S.sx + dx * SHIP_R), cy = FINT(S.sy + dy * SHIP_R);
            const Cell *c = cell(cx, cy);
            if (!c) continue;
            if (S.sz - SHIP_HH < cell_top(c)) return 1;
            if (c->tile == 'e' && fabsx(S.sy - (((fix)cy << 16) + FIX(0.5))) < SHIP_R && S.sz + SHIP_HH > c->h * FIX(0.5)) return 2;
        }
    return 0;
}

static int point_in_terrain(fix x, fix y, fix z)
{
    const Cell *c = cell(FINT(x), FINT(y));
    if (!c) return 0;
    if (z < cell_top(c)) return 1;
    if (c->tile == 'e' && fabsx(y - ((y & ~0xFFFFL) + FIX(0.5))) < FIX(0.3) && z > c->h * FIX(0.5)) return 1;
    return 0;
}

static int box_hit(const FEnt *e, fix x, fix y, fix z, fix r, int ignore_z)
{
    if (fabsx(x - e->x) > (e->w >> 1) + r) return 0;
    if (fabsx(y - e->y) > (e->d >> 1) + r) return 0;
    if (ignore_z) return 1;
    return z > e->z - r && z < e->z + e->h + r;
}

static void kill_ship(void)
{
    if (S.dead || S.invuln > 0 || S.shield > 0 || S.cleared) return;
    S.dead = 1;
    S.dead_t = 0;
    S.shake = FIX(0.6);
    explode(S.sx, S.sy, S.sz, FIX(1.6));
    sfx(SFX_BIG_EXPLODE, FONE);
    g_session.lives--;
    nc_log("flight death row=%ld lives=%ld", (long)FINT(S.sy), (long)g_session.lives);
}

static void score(long pts) { g_session.score += pts; }

static void damage(FEnt *e, int dmg)
{
    fix zc;
    int i;
    e->hp -= dmg;
    e->flash = FIX(0.08);
    if (e->hp > 0) { sfx(SFX_HIT, FIX(0.5)); return; }
    e->alive = 0;
    zc = e->z + (e->h >> 1);
    switch (e->type) {
    case FE_FUEL:
        score(300);
        S.fuel = S.fuel + FIX(30) > S.fuel_max ? S.fuel_max : S.fuel + FIX(30);
        sfx(SFX_FUEL, FIX(0.7));
        hud_toast(T("flight.toast.fuel", "FUEL +30"), FONE);
        break;
    case FE_RADAR: score(1000); break;
    case FE_TURRET: score(300); break;
    case FE_SILO: score(200); break;
    case FE_MISSILE: score(150); break;
    case FE_ASTEROID: score(100); break;
    case FE_BOSS:
        score(10000);
        S.boss_lock = 0;
        S.shake = FIX(1.2);
        for (i = 0; i < 8; i++)
            explode(e->x + rng_range(-FIX(1.5), FIX(1.5)), e->y + rng_range(-FIX(0.8), FIX(0.8)),
                    zc + rng_range(-FONE, FONE), FIX(1.5) + rng_unit());
        sfx(SFX_BIG_EXPLODE, FONE);
        music_play(L.music);
        hud_toast(T("flight.boss.down", "BOSS DESTROYED"), FIX(2.5));
        nc_log("flight boss down");
        return;
    default: score(500); break;
    }
    explode(e->x, e->y, zc, e->type == FE_FUEL ? FIX(1.4) : FONE);
    sfx(SFX_EXPLODE, FIX(0.8));
}

/* ---- update -------------------------------------------------------------------------------- */

static void update_entities(void)
{
    fix shx = S.sx, shy = S.sy, shz = S.sz;
    int plan = S.view == VIEW_PLAN, i;
    long diff = g_session.difficulty;
    for (i = 0; i < nent; i++) {
        FEnt *e = &ent[i];
        fix ahead;
        if (!e->alive) continue;
        ahead = e->y - shy;
        if (ahead > FIX(40) || ahead < -FIX(12)) continue;      /* asleep */
        e->t += DT;
        if (e->flash > 0) e->flash -= DT;
        switch (e->type) {
        case FE_TURRET:
            if (ahead > FONE && ahead < FIX(16) && !S.dead) {
                e->fire_t -= DT;
                if (e->fire_t <= 0) {
                    e->fire_t = FIX(2.2) - diff * FIX(0.4) + rng_unit();
                    aim(1, e->x, e->y, e->z + fmul(e->h, FIX(0.8)), shx, shy + fmul(S.speed, FIX(0.6)), shz, FIX(6.5));
                    sfx(SFX_ENEMY_SHOT, FIX(0.35));
                }
            }
            break;
        case FE_SILO:
            if (ahead > FIX(2) && ahead < FIX(10) && e->state == 0) {
                fix ex = e->x, ey = e->y, ez = e->z;
                e->state = 1;
                add_ent(FE_MISSILE, ex, ey, ez + FIX(0.2), 0);
                ent[nent - 1].vz = FIX(2.2) + diff * FIX(0.4);
                sfx(SFX_MISSILE, FIX(0.6));
                e = &ent[i];
            }
            break;
        case FE_MISSILE:
            e->z += fmul(e->vz, DT);
            if (e->z > WORLD_CEILING + FIX(2)) e->alive = 0;
            break;
        case FE_PARKED:
            if (ahead < FIX(11) && !e->state) { e->state = 1; sfx(SFX_WHOOSH, FIX(0.5)); }
            if (e->state) {
                e->z = fapproach(e->z, plan ? PLAN_ALT : shz, fmul(FIX(2.5), DT));
                e->y -= fmul(FIX(1.5), DT);
                e->x = fapproach(e->x, shx, fmul(FIX(1.2), DT));
                if (e->z > FONE) { e->type = FE_FIGHTER; e->fire_t = FIX(1.2); }
            }
            break;
        case FE_FIGHTER: {
            fix target_z = plan ? PLAN_ALT : (e->param ? FIX(0.4) + e->param * FIX(0.5) : shz);
            e->z = fapproach(e->z, target_z, fmul(FIX(1.5), DT));
            if (ahead < FIX(26)) {
                e->y -= fmul(FIX(2.0) + diff * FIX(0.5), DT);
                e->x = e->base_x + fmul(fsin(fmul(e->t, FIX(1.7))), FIX(1.5));
                e->base_x = fapproach(e->base_x, shx, fmul(FIX(0.8), DT));
                e->fire_t -= DT;
                if (e->fire_t <= 0 && ahead > FIX(2) && !S.dead) {
                    e->fire_t = FIX(1.8) + fmul(rng_unit(), FIX(1.5)) - diff * FIX(0.3);
                    aim(1, e->x, e->y - FIX(0.4), e->z, shx, shy, shz, FIX(7.5));
                    sfx(SFX_ENEMY_SHOT, FIX(0.3));
                }
            }
            e->x = fclamp(e->x, FIX(0.5), ((fix)L.width << 16) - FIX(0.5));
            break;
        }
        case FE_ASTEROID:
            e->x = e->base_x + fmul(fsin(fmul(e->t, FIX(0.6)) + e->y), FIX(0.8));
            e->z += fmul(fmul(fsin(fmul(e->t, FIX(0.8)) + e->x), FIX(0.2)), DT);
            break;
        case FE_POD:
            e->z += fmul(fmul(fsin(e->t * 3), FIX(0.3)), DT);
            break;
        case FE_BOSS:
            if (ahead < (S.view == VIEW_ISO ? FIX(9.5) : FIX(14)) && !S.boss_lock && e->state == 0) {
                e->state = 1;
                S.boss_lock = 1;
                music_play("boss");
                sfx(SFX_ALARM, FIX(0.8));
                hud_toast(T("flight.boss.warning", "WARNING: BOSS AHEAD"), FIX(2.5));
                nc_log("flight boss");
            }
            if (e->state) {
                e->x = ((fix)L.width << 15) + fmul(fsin(fmul(e->t, FIX(0.7))), ((fix)L.width << 15) - FIX(2.2));
                e->fire_t -= DT;
                if (e->fire_t <= 0 && !S.dead) {
                    int phase = (int)((FINT(e->t) / 6) % 3), k;
                    fix fx_ = e->x, fy = e->y - FONE, fz = e->z + fmul(e->h, FIX(0.6));
                    e->fire_t = phase == 2 ? FIX(0.25) : FIX(1.4) - diff * FIX(0.2);
                    if (phase == 0) {
                        for (k = -2; k <= 2; k++) aim(1, fx_, fy, fz, shx + k * FIX(1.2), shy, shz, FIX(6));
                    } else if (phase == 1) {
                        add_ent(FE_MISSILE, fclamp(shx + rng_range(-FIX(1.5), FIX(1.5)), FIX(0.5), ((fix)L.width << 16) - FIX(0.5)),
                                shy + FIX(5), 0, 0);
                        ent[nent - 1].vz = FIX(3);
                        e = &ent[i];
                    } else {
                        aim(1, fx_, fy, fz, shx, shy, shz, FIX(8));
                    }
                    sfx(SFX_ENEMY_SHOT, FIX(0.5));
                }
            }
            break;
        }
        /* the ship flying into it */
        if (!S.dead && e->alive && box_hit(e, shx, shy, shz, fmul(SHIP_R, FIX(0.8)), 0)) {
            if (e->type == FE_POD) {
                e->alive = 0;
                score(1000);
                if (e->param == 9) { g_session.lives++; hud_toast(T("flight.toast.extra_life", "EXTRA LIFE"), FIX(1.5)); }
                else { S.shield = S.shield_time; hud_toast(T("flight.toast.shield", "SHIELD"), FIX(1.5)); }
                sfx(SFX_POWERUP, FIX(0.8));
            } else {
                if (e->type != FE_BOSS) damage(e, 99);
                if (!(S.shield > 0 || S.invuln > 0)) kill_ship();
            }
        }
    }
}

static fix bomb_range(void)
{
    /* sqrt(2 * PLAN_ALT / 7) = 0.8864 s of fall */
    return fmul(S.speed + FIX(2), FIX(0.8864));
}

static void update_shots(void)
{
    int plan = S.view == VIEW_PLAN, i, k;
    for (i = 0; i < MAX_SHOTS; i++) {
        FShot *s = &shot[i];
        if (!s->alive) continue;
        s->x += fmul(s->vx, DT);
        s->y += fmul(s->vy, DT);
        s->z += fmul(s->vz, DT);
        s->life -= DT;
        if (s->kind == SHOT_BOMB) {
            const Cell *c;
            fix ground;
            s->vz -= fmul(FIX(7), DT);
            c = cell(FINT(s->x), FINT(s->y));
            ground = c && c->tile != '.' ? cell_floor(c) : -FIX(0.6);
            if (s->z <= ground + FIX(0.05)) {
                s->alive = 0;
                explode(s->x, s->y, ground + FIX(0.3), fmul(FIX(1.3), S.bomb_k));
                sfx(SFX_EXPLODE, FIX(0.6));
                for (k = 0; k < nent; k++) {
                    FEnt *e = &ent[k];
                    fix dx, dy, reach;
                    if (!e->alive || e->type == FE_POD) continue;
                    dx = e->x - s->x; dy = e->y - s->y;
                    reach = fmul(FIX(0.95), S.bomb_k) + (e->w >> 1);
                    if (fabsx(dx) < reach && fabsx(dy) < reach &&
                        fmul(dx, dx) + fmul(dy, dy) < fmul(reach, reach) && e->z < ground + FIX(1.2)) {
                        damage(e, 3);
                        nc_log("flight bomb hit type=%ld", (long)e->type);
                    }
                }
            }
            continue;
        }
        if (s->kind == SHOT_MISSILE) {
            if (s->target >= 0 && ent[s->target].alive) {
                const FEnt *t = &ent[s->target];
                fix wx, wy, wz;
                fdir(t->x - s->x, t->y - s->y, t->z + (t->h >> 1) - s->z, FIX(16) + S.speed, &wx, &wy, &wz);
                /* k = dt * 5 = 0.1 */
                s->vx += (wx - s->vx) / 10; s->vy += (wy - s->vy) / 10; s->vz += (wz - s->vz) / 10;
            }
            if ((g_frame & 1) == 0) explode(s->x - s->vx / 50, s->y - s->vy / 50, s->z, FIX(0.25));
        }
        if (s->life <= 0 || s->x < -FONE || s->x > ((fix)L.width << 16) + FONE || s->z < -FONE || s->z > WORLD_CEILING + FIX(3)) {
            s->alive = 0;
            continue;
        }
        if (!plan && point_in_terrain(s->x, s->y, s->z)) {
            s->alive = 0;
            if (!s->enemy) { explode(s->x, s->y, s->z, FIX(0.35)); sfx(SFX_HIT, FIX(0.25)); }
            continue;
        }
        if (s->enemy) {
            fix dx = s->x - S.sx, dy = s->y - S.sy, dz = plan ? 0 : s->z - S.sz;
            if (!S.dead && fabsx(dx) < FIX(0.42) && fabsx(dy) < FIX(0.42) && fabsx(dz) < FIX(0.42) &&
                fmul(dx, dx) + fmul(dy, dy) + fmul(dz, dz) < FIX(0.42 * 0.42)) {
                s->alive = 0;
                if (S.shield <= 0) kill_ship();
            }
            continue;
        }
        for (k = 0; k < nent; k++) {
            FEnt *e = &ent[k];
            if (!e->alive || e->type == FE_POD) continue;
            if (e->y - s->y > FIX(2.5) || s->y - e->y > FIX(2.5)) continue;
            if (plan && is_ground(e)) continue;      /* guns fly over the deck: bomb it */
            if (box_hit(e, s->x, s->y, s->z, s->kind == SHOT_MISSILE ? FIX(0.35) : FIX(0.12), plan)) {
                s->alive = 0;
                damage(e, s->kind == SHOT_MISSILE ? 4 : 1);
                if (s->kind == SHOT_MISSILE) explode(s->x, s->y, s->z, FIX(1.1));
                break;
            }
        }
    }
}

static const char *view_toast(int v)
{
    return v == VIEW_PLAN ? T("flight.view.plan.3do", "TOP-DOWN: B DROPS BOMBS")
         : v == VIEW_FPV ? T("flight.view.fpv.3do", "FIRST PERSON: B FIRES MISSILES")
         : T("flight.view.iso", "ISOMETRIC: WATCH YOUR ALTITUDE");
}

static void run_events(void)
{
    while (S.next_event < L.nev && L.ev[S.next_event].row <= FINT(S.cam_y)) {
        const LevelEvent *e = &L.ev[S.next_event++];
        switch (e->type) {
        case EV_VIEW:
            if (e->arg != S.view) {
                S.view = e->arg;
                S.view_flash = FIX(0.6);
                sfx(SFX_WHOOSH, FIX(0.8));
                if (S.view == VIEW_PLAN) { S.plan_off = FIX(2); S.sy = S.cam_y + S.plan_off; }
                else S.sy = S.cam_y;
                hud_toast(view_toast(S.view), FIX(3));
                nc_log("flight view=%ld row=%ld", (long)S.view, (long)FINT(S.cam_y));
            }
            break;
        case EV_TEXT: hud_toast(e->text, FIX(3)); break;
        case EV_SPEED: S.speed = (fix)e->arg * FONE / 100; break;
        case EV_CHECKPOINT: S.checkpoint = e->row; break;
        }
    }
}

/* ---- autopilot (the engine's --autoplay; the disc's test drives the game with it) ---------- */

typedef struct { fix floor_, ceil_; } Corridor;

static Corridor lane_corridor(int lane, fix y0, fix y1)
{
    Corridor c;
    int r;
    c.floor_ = 0;
    c.ceil_ = WORLD_CEILING;
    for (r = FINT(y0); r <= FINT(y1); r++) {
        const Cell *cl = cell(lane, r);
        fix top;
        if (!cl) continue;
        top = cell_top(cl);
        if (top > c.floor_) c.floor_ = top;
        if (cl->tile == 'e' && cl->h * FIX(0.5) < c.ceil_) c.ceil_ = cl->h * FIX(0.5);
    }
    return c;
}

static void autopilot(Input *ai)
{
    int plan = S.view == VIEW_PLAN, best = -1, lane, i;
    fix y = S.sy, look = plan ? FIX(7) : FIX(6) + (S.speed >> 1);
    fix best_score = -FIX(30000), best_z = S.sz;
    static short near[64];
    int nnear = 0, n;
    memset(ai, 0, sizeof *ai);
    ai->down[K_FIRE] = 1;
    if (S.dead || S.cleared || S.intro_t > 0) return;
    /* the autopilot only looks between 0.6 behind and 14 ahead */
    for (i = 0; i < nent && nnear < 64; i++)
        if (ent[i].alive && ent[i].y - y > -FIX(0.6) && ent[i].y - y < FIX(14)) near[nnear++] = (short)i;
    for (lane = 0; lane < L.width; lane++) {
        fix cx = ((fix)lane << 16) + FIX(0.5), lo, hi, sc, want_z;
        Corridor nr = lane_corridor(lane, y + FIX(0.2), y + look);
        lo = nr.floor_ + FIX(0.45);
        hi = nr.ceil_ - FIX(0.45);
        if (plan) { lo = PLAN_ALT; hi = nr.floor_ < PLAN_ALT - FIX(0.3) ? PLAN_ALT : -FONE; }
        if (hi > WORLD_CEILING - FIX(0.25)) hi = WORLD_CEILING - FIX(0.25);
        sc = -fmul(fabsx(cx - S.sx), plan ? FIX(0.6) : FIX(0.35));
        if (lo > hi) sc -= FIX(1000);
        for (n = 0; n < nnear && !plan; n++) {
            const FEnt *e = &ent[near[n]];
            fix ahead;
            int air;
            if (!e->alive || e->type == FE_POD || e->type == FE_BOSS) continue;
            ahead = e->y - y;
            if (ahead < -FIX(0.6) || ahead > FIX(2.2) || fabsx(e->x - cx) > (e->w >> 1) + FIX(0.45)) continue;
            air = e->type == FE_FIGHTER || e->type == FE_ASTEROID || (e->type == FE_PARKED && e->state);
            if (air) sc -= FIX(5);
            else if (e->z + e->h + FIX(0.4) > lo) lo = e->z + e->h + FIX(0.4);
        }
        if (lo > hi && !plan) sc -= FIX(1000);
        want_z = lo + FIX(0.15);
        for (n = 0; n < nnear; n++) {
            const FEnt *e = &ent[near[n]];
            fix ahead, value;
            if (!e->alive || e->type == FE_MISSILE || e->type == FE_BOSS) continue;
            ahead = e->y - y;
            if (ahead < FONE || ahead > FIX(14) || fabsx(e->x - cx) > FIX(0.6)) continue;
            value = e->type == FE_FUEL ? (S.fuel < FIX(60) ? FIX(6) : FIX(2.5)) : e->type == FE_POD ? FIX(4) : FIX(2);
            sc += fdiv(value, FONE + fmul(ahead, FIX(0.15)));
            if (e->type == FE_FIGHTER || e->type == FE_ASTEROID || e->type == FE_POD) want_z = e->z;
            else if (ahead < FIX(9)) want_z = lo;
        }
        for (i = 0; i < MAX_SHOTS; i++) {
            const FShot *sh = &shot[i];
            if (sh->alive && sh->enemy && fabsx(sh->x - cx) < FIX(0.8) && sh->y > y - FIX(0.5) && sh->y < y + FIX(4)) sc -= FIX(3);
        }
        for (n = 0; n < nnear; n++) {
            const FEnt *e = &ent[near[n]];
            if (!e->alive || (e->type != FE_MISSILE && e->type != FE_BOSS)) continue;
            if (fabsx(e->x - cx) < (e->w >> 1) + FIX(0.6) && e->y - y > -FIX(0.5) && e->y - y < FIX(4))
                sc -= e->type == FE_BOSS ? FIX(6) : FIX(12);
        }
        if (sc > best_score) { best_score = sc; best = lane; best_z = fclamp(want_z, lo, hi > lo ? hi : lo); }
    }
    if (plan) {
        fix land = S.sy + bomb_range();
        for (i = 0; i < nent; i++) {
            const FEnt *e = &ent[i];
            if (e->alive && is_ground(e) && fabsx(e->x - S.sx) < FIX(0.7) && fabsx(e->y - land) < FIX(0.8)) ai->pressed[K_BOMB] = 1;
        }
    } else if (S.view == VIEW_FPV && S.lock >= 0 && S.missile_cd <= 0) {
        ai->pressed[K_BOMB] = 1;
    }
    if (best < 0) return;
    {
        fix dx = ((fix)best << 16) + FIX(0.5) - S.sx, dz = best_z - S.sz;
        if (plan) {
            if (dx < -FIX(0.15)) ai->down[K_UP] = 1;
            else if (dx > FIX(0.15)) ai->down[K_DOWN] = 1;
            if (S.plan_off < FIX(3)) ai->down[K_RIGHT] = 1;
            else if (S.plan_off > FIX(4)) ai->down[K_LEFT] = 1;
        } else {
            if (dx < -FIX(0.15)) ai->down[K_LEFT] = 1;
            else if (dx > FIX(0.15)) ai->down[K_RIGHT] = 1;
            if (dz > FIX(0.12)) ai->down[K_UP] = 1;
            else if (dz < -FIX(0.12)) ai->down[K_DOWN] = 1;
        }
    }
}

/* ---- views ------------------------------------------------------------------------------- */

static long iso_ox, iso_oy;                 /* screen position of the world origin */
static fix fpv_ex, fpv_ey, fpv_ez;          /* first-person eye */

static void set_camera(fix cam_y, fix ship_x)
{
    fix mid = (fix)L.width << 15;
    if (S.view == VIEW_ISO) {
        /* the engine's target (mid + (ship.x - mid) / 4, cam_y + 4.5, 1) at the screen's centre */
        fix tx = mid + ((ship_x - mid) >> 2), ty = cam_y + FIX(4.5), tz = FONE;
        iso_ox = 160 - FROUND(ISO_X * (tx + ty));
        iso_oy = 124 - FROUND(ISO_Y * (tx - ty) - ISO_Z * tz);
    } else if (S.view == VIEW_PLAN) {
        /* target (mid, cam_y + 9.5) at the centre */
        iso_ox = 160 - FROUND(PLAN_S * (cam_y + FIX(9.5)));
        iso_oy = 124 - FROUND(PLAN_S * mid);
    } else {
        fpv_ex = mid + fmul(ship_x - mid, FIX(0.8));
        fpv_ey = S.sy - FIX(3.6);
        fpv_ez = S.sz + FIX(1.25);
    }
}

/* screen position (16.16 pixels) of a world point; depth for fpv. 0 = behind the camera. */
static int project(fix x, fix y, fix z, fix *sx, fix *sy, fix *depth)
{
    if (S.view == VIEW_ISO) {
        *sx = ((fix)iso_ox << 16) + ISO_X * (x + y);
        *sy = ((fix)iso_oy << 16) + ISO_Y * (x - y) - ISO_Z * z;
        *depth = y - x;
        return 1;
    }
    if (S.view == VIEW_PLAN) {
        *sx = ((fix)iso_ox << 16) + PLAN_S * y;
        *sy = ((fix)iso_oy << 16) + PLAN_S * x;
        *depth = 0;
        return 1;
    }
    {
        /* forward (0, 0.9923, -0.1240), up (0, 0.1240, 0.9923) */
        fix dx = x - fpv_ex, dy = y - fpv_ey, dz = z - fpv_ez, d, vy, inv;
        d = fmul(dy, FIX(0.9923)) - fmul(dz, FIX(0.1240));
        if (d < FIX(0.15)) return 0;
        vy = fmul(dy, FIX(0.1240)) + fmul(dz, FIX(0.9923));
        inv = fdiv(FPV_F, d);
        *sx = FIX(160) + fmul(dx, inv);
        *sy = FIX(108) - fmul(vy, inv);
        *depth = d;
        return 1;
    }
}

/* ---- view weapons ----------------------------------------------------------------------------- */

static void update_lock(void)
{
    int best = -1, i;
    fix best_d = FIX(31), ax, ay, ad;      /* pixels from the aim marker (46 at 480 wide) */
    if (!project(S.sx, S.sy + FIX(12), S.sz, &ax, &ay, &ad)) { S.lock = -1; return; }
    for (i = 0; i < nent; i++) {
        const FEnt *e = &ent[i];
        fix ahead = e->y - S.sy, sx, sy, d, dist;
        if (!lockable(e) || ahead < FIX(3) || ahead > FIX(30)) continue;
        if (!project(e->x, e->y, e->z + (e->h >> 1), &sx, &sy, &d)) continue;
        if (fabsx(sx - ax) > FIX(120) || fabsx(sy - ay) > FIX(120)) continue;
        dist = (fix)isqrt((unsigned long)((FINT(sx - ax)) * (FINT(sx - ax)) + (FINT(sy - ay)) * (FINT(sy - ay)))) << 16;
        if (e->type == FE_FIGHTER) dist -= FIX(7);
        if (dist < best_d) { best_d = dist; best = i; }
    }
    if (best < 0) {
        S.lock_cand = -1; S.lock_t = 0;
        if (S.lock >= 0 && !ent[S.lock].alive) S.lock = -1;
        return;
    }
    if (best != S.lock_cand) { S.lock_cand = best; S.lock_t = 0; }
    S.lock_t += DT;
    if (S.lock_t > S.lock_time && S.lock != best) { S.lock = best; sfx(SFX_BLIP, FIX(0.5)); }
}

static void update_weapons(const Input *in)
{
    S.bomb_cd -= DT;
    S.missile_cd -= DT;
    if (S.view == VIEW_PLAN) {
        S.lock = -1;
        if ((in->pressed[K_BOMB] || in->down[K_BOMB]) && S.bomb_cd <= 0) {
            FShot *b = fire_shot(0, S.sx, S.sy, S.sz - FIX(0.2), 0, S.speed + FIX(2), 0);
            if (b) { b->kind = SHOT_BOMB; b->life = FIX(4); }
            S.bomb_cd = FIX(0.45);
            sfx(SFX_WHOOSH, FIX(0.35));
        }
    } else if (S.view == VIEW_FPV) {
        update_lock();
        if (S.lock >= 0 && (!ent[S.lock].alive || ent[S.lock].y < S.sy + FONE)) S.lock = -1;
        if (in->pressed[K_BOMB] && S.missile_cd <= 0) {
            int flying = 0, i;
            for (i = 0; i < MAX_SHOTS; i++) flying += shot[i].alive && shot[i].kind == SHOT_MISSILE;
            if (flying < S.max_missiles) {
                FShot *m = fire_shot(0, S.sx, S.sy + FIX(0.4), S.sz - FIX(0.15), 0, S.speed + FIX(9), FIX(0.6));
                if (m) { m->kind = SHOT_MISSILE; m->target = S.lock; m->life = FIX(3.5); }
                S.missile_cd = FIX(0.6);
                sfx(SFX_MISSILE, FIX(0.6));
            }
        }
    } else {
        S.lock = -1;
    }
}

static int flight_update(const Input *in0)
{
    static Input ai;
    const Input *in = in0;
    fix lat = 0, vert = 0, roll_t, pitch_t;
    int i;
    if (g_session.autoplay) { autopilot(&ai); in = &ai; }
    S.time += DT;
    if (S.shake > 0) S.shake -= DT;
    if (S.view_flash > 0) S.view_flash -= DT;
    for (i = 0; i < MAX_FX; i++)
        if (fx[i].alive && (fx[i].t += DT) > FIX(0.6)) fx[i].alive = 0;
    if (S.intro_t > 0) { S.intro_t -= DT; return MODE_RUNNING; }

    if (S.cleared) {
        S.clear_t += DT;
        S.sy += fmul(S.speed * 2, DT);
        S.sz += DT;
        if (S.clear_t > FIX(4) || (S.clear_t > FIX(1.5) && in0->pressed[K_ENTER])) return MODE_WON;
        return MODE_RUNNING;
    }
    if (S.dead) {
        S.dead_t += DT;
        update_shots();
        if (S.dead_t > FIX(2.2)) {
            int row;
            if (g_session.lives <= 0) return MODE_LOST;
            row = S.checkpoint;
            if (FINT(S.cam_y) - 30 > row) row = FINT(S.cam_y) - 12;
            place_ship(row);
            for (i = 0; i < nent; i++) if (ent[i].type == FE_BOSS && ent[i].alive) ent[i].state = 0;
            S.boss_lock = 0;
            music_play(L.music);
        }
        return MODE_RUNNING;
    }

    if (!S.boss_lock) S.cam_y += fmul(S.speed, DT);
    run_events();

    if (in->down[K_LEFT]) lat -= FONE;
    if (in->down[K_RIGHT]) lat += FONE;
    if (in->down[K_UP]) vert += FONE;
    if (in->down[K_DOWN]) vert -= FONE;
#define LAT_SPEED FIX(5.5)
#define ALT_SPEED FIX(3.2)
    if (S.view == VIEW_PLAN) {
        S.ship_vx = fapproach(S.ship_vx, -fmul(vert, LAT_SPEED), fmul(FIX(30), DT));
        S.sx += fmul(S.ship_vx, DT);
        S.plan_off = fclamp(S.plan_off + fmul(lat * 5, DT), -FONE, FIX(12));
        S.sy = S.cam_y + S.plan_off;
        S.sz = fapproach(S.sz, PLAN_ALT, fmul(FIX(2), DT));
    } else {
        S.ship_vx = fapproach(S.ship_vx, fmul(lat, LAT_SPEED), fmul(FIX(30), DT));
        S.ship_vz = fapproach(S.ship_vz, fmul(vert, ALT_SPEED), fmul(FIX(20), DT));
        S.sx += fmul(S.ship_vx, DT);
        S.sz += fmul(S.ship_vz, DT);
        S.sy = S.cam_y;
    }
    roll_t = fdiv(S.ship_vx, LAT_SPEED);
    pitch_t = S.view == VIEW_PLAN ? lat >> 1 : fdiv(S.ship_vz, ALT_SPEED);
    if ((S.sx <= FIX(0.41) && roll_t < 0) || (S.sx >= ((fix)L.width << 16) - FIX(0.41) && roll_t > 0)) roll_t = 0;
    /* k = dt * 9 = 0.18 */
    S.roll += fmul(fclamp(roll_t, -FONE, FONE) - S.roll, FIX(0.18));
    S.pitch += fmul(fclamp(pitch_t, -FONE, FONE) - S.pitch, FIX(0.18));
    S.sx = fclamp(S.sx, FIX(0.4), ((fix)L.width << 16) - FIX(0.4));
    S.sz = fclamp(S.sz, FIX(0.3), WORLD_CEILING - FIX(0.2));

    if (S.has_fuel) {
        fix before = S.fuel;
        S.fuel -= fmul(S.view == VIEW_FPV ? FIX(0.8) : FIX(1.6), DT);
        if (S.fuel < FIX(20) && (FINT(S.time * 2) & 1) && FINT((S.time - DT) * 2) != FINT(S.time * 2)) sfx(SFX_ALARM, FIX(0.3));
        if (S.fuel <= 0) { S.fuel = 0; S.sz -= fmul(FIX(1.5), DT); }
        (void)before;
    }
    if (S.invuln > 0) S.invuln -= DT;
    if (S.shield > 0) S.shield -= DT;

    S.fire_cd -= DT;
    if (in->down[K_FIRE] && S.fire_cd <= 0) {
        S.fire_cd = FIX(0.15);
        fire_shot(0, S.sx - FIX(0.18), S.sy + FIX(0.5), S.sz, 0, FIX(24) + S.speed, 0);
        fire_shot(0, S.sx + FIX(0.18), S.sy + FIX(0.5), S.sz, 0, FIX(24) + S.speed, 0);
        sfx(SFX_LASER, FIX(0.35));
    }
    update_weapons(in);
    update_entities();
    update_shots();
    if (ship_hits_terrain()) kill_ship();
    if (S.fuel <= 0 && S.sz <= FIX(0.35)) { S.invuln = 0; kill_ship(); }

    if (!S.dead && S.sy >= ((fix)(L.length - 1) << 16)) {
        S.cleared = 1;
        S.clear_t = 0;
        score(2000);
        music_play("clear");
        nc_log("flight cleared score=%ld lives=%ld", (long)g_session.score, (long)g_session.lives);
    }
    if ((g_frame % 250) == 0)
        nc_log("flight row=%ld view=%ld x=%ld z=%ld fuel=%ld score=%ld", (long)FINT(S.cam_y), (long)S.view,
               (long)(S.sx * 10 >> 16), (long)(S.sz * 10 >> 16), (long)FINT(S.fuel), (long)g_session.score);
    return MODE_RUNNING;
}

/* ---- drawing ------------------------------------------------------------------------------- */

static int shadow_class(int x, int r, fix top)
{
    /* flight_render.c: a top lies in shadow next to anything 0.75 taller; -x and +y neighbours
     * darken by 0.5, +x and -y by 0.72 (light from the top-left) */
    static const int SX[4] = { -1, 0, 1, 0 }, SY[4] = { 0, 1, 0, -1 };
    int k, half = 0, most = 0;
    for (k = 0; k < 4; k++)
        if (top_at(x + SX[k], r + SY[k]) >= top + FIX(0.75)) { if (k < 2) half++; else most++; }
    if (half) return 3;
    return most >= 2 ? 2 : most;
}

static Spr *find_block(char view, const Cell *c, int x, int r, int frame)
{
    char key[12];
    if (c->tile == 'l') sprintf(key, "%c%c%c0f%ld", view, c->tile, '0' + c->h, (long)frame);
    else sprintf(key, "%c%c%c%ld", view, c->tile, '0' + c->h, (long)shadow_class(x, r, cell_top(c)));
    return pak_get(&blocks, key);
}

static int prepare_blocks(void)
{
    int x, r, k, n = L.width * L.length;
    if (blk_iso) FreeVec(blk_iso);
    if (blk_plan) FreeVec(blk_plan);
    blk_iso = (Spr **)AllocVec((ULONG)(n * sizeof(Spr *)), MEMF_ANY | MEMF_CLEAR);
    blk_plan = (Spr **)AllocVec((ULONG)(n * sizeof(Spr *)), MEMF_ANY | MEMF_CLEAR);
    if (!blk_iso || !blk_plan) return 0;
    memset(lava_iso, 0, sizeof lava_iso);
    memset(lava_plan, 0, sizeof lava_plan);
    memset(curtain, 0, sizeof curtain);
    for (r = 0; r < L.length; r++)
        for (x = 0; x < L.width; x++) {
            const Cell *c = cell(x, r);
            if (c->tile == '.') continue;
            if (c->tile == 'l') {
                if (!lava_iso[0])
                    for (k = 0; k < 4; k++) { lava_iso[k] = find_block('i', c, x, r, k); lava_plan[k] = find_block('p', c, x, r, k); }
                continue;
            }
            blk_iso[r * L.width + x] = find_block('i', c, x, r, 0);
            blk_plan[r * L.width + x] = find_block('p', c, x, r, 0);
            if (c->tile == 'e' && !curtain[(int)c->h][0])
                for (k = 0; k < 4; k++) {
                    char key[8];
                    sprintf(key, "c%cf%ld", '0' + c->h, (long)k);
                    curtain[(int)c->h][k] = pak_get(&blocks, key);
                }
        }
    return 1;
}

static Spr *block(char view, const Cell *c, int x, int r)
{
    if (c->tile == 'l') return (view == 'i' ? lava_iso : lava_plan)[(g_frame / 8) & 3];
    return (view == 'i' ? blk_iso : blk_plan)[r * L.width + x];
}

static Spr *sprite(const char *base, int view)
{
    /* a small cache: (base, view) -> sprite */
    static const char *cb[32];
    static int cv[32], nc;
    static Spr *cs[32];
    char key[24];
    int i, v = view;
    for (i = 0; i < nc; i++) if (cb[i] == base && cv[i] == v) return cs[i];
    sprintf(key, "%s_%c", base, v == VIEW_PLAN ? 'p' : v == VIEW_FPV ? 'f' : 'i');
    if (nc < 32) { cb[nc] = base; cv[nc] = v; cs[nc] = pak_get(&spr, key); return cs[nc++]; }
    return pak_get(&spr, key);
}

static Spr *named(const char *name)
{
    static const char *cn[24];
    static Spr *cs[24];
    static int nc;
    int i;
    for (i = 0; i < nc; i++) if (cn[i] == name) return cs[i];
    if (nc < 24) { cn[nc] = name; cs[nc] = pak_get(&spr, name); return cs[nc++]; }
    return pak_get(&spr, name);
}

static const char *sprite_base(int type)
{
    static const char *names[] = { "turret", "fuel", "radar", "silo", "missile", "fighter", "fighter", "asteroid", "pod", "boss" };
    return names[type];
}

static int is_air(const FEnt *e)
{
    return e->type == FE_FIGHTER || e->type == FE_ASTEROID || e->type == FE_POD || (e->type == FE_PARKED && e->state);
}

/* --- what flies or stands, sorted into the iso view's rows --- */
enum { D_ENT, D_SHIP, D_SHOT, D_FX, D_SHADOW };
typedef struct { short kind, idx, cx, row; fix z; } DItem;
#define MAXDRAW 240
static DItem dl[MAXDRAW];
static int ndl;

static void add_draw(int kind, int idx, fix x, fix y, fix z)
{
    DItem *d;
    int cx = FINT(x), row = FINT(y), k;
    if (ndl >= MAXDRAW) return;
    if (kind != D_SHADOW && S.view == VIEW_ISO) {
        /* in front of whatever is below it: move forward (towards the camera: -y, +x) while
         * the cells there are lower than its bottom */
        for (k = 0; k < 6; k++) {
            if (top_at(cx, row - 1) >= z - FIX(0.05) || top_at(cx + 1, row - 1) >= z - FIX(0.05) ||
                top_at(cx + 1, row) >= z - FIX(0.05)) break;
            row--;
        }
    }
    d = &dl[ndl++];
    d->kind = (short)kind; d->idx = (short)idx; d->cx = (short)cx; d->row = (short)row; d->z = z;
}

static void draw_shadow_at(fix x, fix y, fix size)
{
    const Cell *c = cell(FINT(x), FINT(y));
    fix sx, sy, d;
    if (!c || c->tile == '.') return;
    if (!project(x, y, cell_top(c) + FIX(0.02), &sx, &sy, &d)) return;
    if (S.view == VIEW_PLAN) cel_spr_scaled(named("shadow_p"), sx, sy, size, size, PX_DARK(4));
    else if (S.view == VIEW_ISO) cel_spr_scaled(named("shadow_i"), sx, sy, size, size, PX_DARK(4));
}

/* a craft banked by roll and pitched by pitch (-1..1): mode_flight.c draw_craft() */
static void draw_craft(Spr *s, fix x, fix y, fix z, fix k, fix roll, fix pitch, int facing, unsigned long pixc)
{
    fix sx, sy, d, angle, kx = FONE, ky = FONE;
    if (!s || !project(x, y, z, &sx, &sy, &d)) return;
    if (S.view == VIEW_FPV) {
        angle = fmul(roll, FIX(0.55)) * facing;
        kx = FONE - fmul(FIX(0.15), fabsx(roll));
        ky = FONE - fmul(FIX(0.25), pitch) * facing;
    } else if (S.view == VIEW_ISO) {
        angle = fmul(roll, FIX(0.32)) - fmul(pitch, FIX(0.22));
        ky = FONE - fmul(FIX(0.22), fabsx(roll));
        kx = FONE + fmul(FIX(0.06), pitch);
    } else {
        angle = fmul(roll, FIX(0.10));
        ky = FONE - fmul(FIX(0.40), fabsx(roll));
        kx = FONE + fmul(FIX(0.08), pitch);
    }
    cel_spr_xform(s, sx, sy, angle, fmul(kx, k), fmul(ky, k), pixc);
}

/* first-person sprites are drawn as seen 4 units away (tools/convert.py), scaled by 4 / depth */
static fix fpv_k(fix d) { return fdiv(FIX(4.0), d); }

static void draw_entity(const FEnt *e)
{
    Spr *s = sprite(sprite_base(e->type), S.view);
    unsigned long pixc = e->flash > 0 ? PX_DOUBLE : PX_OPAQUE;
    fix sx, sy, d, k = FONE;
    int air = is_air(e);
    if (!s) return;
    if (S.view == VIEW_PLAN) {
        if (e->type == FE_FIGHTER) {
            fix vx = fmul(fmul(fcos(fmul(e->t, FIX(1.7))), FIX(1.5)), FIX(1.7));
            draw_craft(s, e->x, e->y, e->z + (e->h >> 1), FONE, fclamp(fdiv(vx, FIX(2.6)), -FONE, FONE), 0, -1, pixc);
            return;
        }
        if (project(e->x, e->y, e->z, &sx, &sy, &d)) cel_spr_scaled(s, sx, sy, FONE, FONE, pixc);
        return;
    }
    if (!project(e->x, e->y, e->z, &sx, &sy, &d)) return;
    if (S.view == VIEW_FPV) k = fpv_k(d);
    if (e->type == FE_FIGHTER) {
        fix vx = fmul(fmul(fcos(fmul(e->t, FIX(1.7))), FIX(1.5)), FIX(1.7));
        draw_craft(s, e->x, e->y, e->z, k, fclamp(fdiv(vx, FIX(2.6)), -FONE, FONE), 0, -1, pixc);
        return;
    }
    (void)air;
    cel_spr_scaled(s, sx, sy, k, k, pixc);
}

static void draw_ship(void)
{
    Spr *s;
    fix k = FONE;
    if (S.dead) return;
    if (S.invuln > 0 && (FINT(S.time * 16) & 1)) return;
    s = sprite("player", S.view);
    if (S.view == VIEW_FPV) {
        fix sx, sy, d;
        if (!project(S.sx, S.sy, S.sz, &sx, &sy, &d)) return;
        k = fpv_k(d);
    }
    draw_craft(s, S.sx, S.sy, S.sz, k, S.roll, S.pitch, 1, S.shield > 0 ? PX_DOUBLE : PX_OPAQUE);
    if (S.shield > 0) {
        fix sx, sy, d;
        if (project(S.sx, S.sy, S.sz, &sx, &sy, &d))
            cel_spr_scaled(sprite("pod", S.view), sx, sy, fmul(k, FIX(2.2)), fmul(k, FIX(2.2)), PX_ADDK(4));
    }
}

static void draw_shot(const FShot *s)
{
    fix sx, sy, d, k = FONE;
    if (!project(s->x, s->y, s->z, &sx, &sy, &d)) return;
    if (S.view == VIEW_FPV) k = fmul(fpv_k(d), FIX(2.25));
    if (s->kind == SHOT_BOMB) {
        cel_spr_scaled(sprite("pod", S.view), sx, sy, fmul(k, FIX(0.6)), fmul(k, FIX(0.6)), PX_BRIGHT(5));
        return;
    }
    if (s->kind == SHOT_MISSILE) {
        cel_spr_scaled(named("bullet_player"), sx, sy, fmul(k, FIX(0.7)), fmul(k, FIX(0.7)), PX_ADD);
        cel_spr_scaled(sprite("missile", S.view), sx, sy, fmul(k, FIX(0.4)), fmul(k, FIX(0.4)), PX_OPAQUE);
        return;
    }
    cel_spr_scaled(named(s->enemy ? "bullet_enemy" : "bullet_player"), sx, sy,
                   fmul(k, s->enemy ? FIX(0.55) : FIX(0.45)), fmul(k, s->enemy ? FIX(0.55) : FIX(0.45)), PX_ADD);
}

static void draw_fx(const FFx *f)
{
    static const char *const frames[8] = { "explode0", "explode1", "explode2", "explode3", "explode4", "explode5", "explode6", "explode7" };
    fix sx, sy, d, k;
    int frame = (int)clampl(FINT(f->t * 8 * 5 / 3), 0, 7);   /* t / 0.6 * 8 */
    if (!project(f->x, f->y, f->z, &sx, &sy, &d)) return;
    /* size (0.8 + t) world units; the frames are 32 pixels for ~2.2 units */
    k = fmul(fmul(f->size, FIX(0.8) + f->t), FIX(0.45));
    if (S.view == VIEW_FPV) k = fmul(k, fmul(fpv_k(d), FIX(2.25)));
    cel_spr_scaled(named(frames[frame]), sx, sy, k, k, PX_ADD);
}

static void draw_item(const DItem *d)
{
    switch (d->kind) {
    case D_ENT: draw_entity(&ent[d->idx]); break;
    case D_SHIP: draw_ship(); break;
    case D_SHOT: draw_shot(&shot[d->idx]); break;
    case D_FX: draw_fx(&fx[d->idx]); break;
    }
}

static void collect(int r0, int r1)
{
    int i;
    ndl = 0;
    for (i = 0; i < nent; i++) {
        const FEnt *e = &ent[i];
        if (!e->alive || e->y < ((fix)r0 << 16) - FONE || e->y > ((fix)r1 << 16) + FONE) continue;
        add_draw(D_ENT, i, e->x, e->y, e->z);
        if (is_air(e) && S.view != VIEW_PLAN) add_draw(D_SHADOW, i, e->x, e->y, 0);
    }
    if (!S.dead) {
        add_draw(D_SHIP, 0, S.sx, S.sy, S.sz - SHIP_HH);
        add_draw(D_SHADOW, -1, S.view == VIEW_PLAN ? S.sx + FIX(0.6) : S.sx, S.view == VIEW_PLAN ? S.sy - FIX(0.6) : S.sy, 0);
    }
    for (i = 0; i < MAX_SHOTS; i++)
        if (shot[i].alive) add_draw(D_SHOT, i, shot[i].x, shot[i].y, shot[i].z);
    for (i = 0; i < MAX_FX; i++)
        if (fx[i].alive) add_draw(D_FX, i, fx[i].x, fx[i].y, fx[i].z);
}

static void draw_shadow_item(const DItem *d)
{
    if (d->idx < 0) {
        fix size = FONE - fmul(FIX(0.3), fabsx(S.roll));
        if (S.view == VIEW_PLAN) draw_shadow_at(S.sx + FIX(0.6), S.sy - FIX(0.6), fmul(size, FIX(0.9)));
        else draw_shadow_at(S.sx, S.sy, size);
    } else {
        draw_shadow_at(ent[d->idx].x, ent[d->idx].y, FIX(0.9));
    }
}

static short star_x[80], star_y[80];
static NCPix star_c[3];

static long wrap(long v, long m)
{
    while (v < 0) v += m;
    while (v >= m) v -= m;
    return v;
}

static void draw_sky(fix scroll, fix lateral)
{
    static const unsigned char space[2][3] = { { 2, 2, 10 }, { 10, 14, 36 } };
    static const unsigned char planet[2][3] = { { 30, 20, 40 }, { 130, 75, 60 } };
    static const unsigned char haze[2][3] = { { 10, 5, 25 }, { 70, 40, 90 } };
    const unsigned char (*c)[3] = !strcmp(L.sky, "planet") ? planet : !strcmp(L.sky, "haze") ? haze : space;
    static NCPix band[8];
    static const unsigned char (*band_of)[3];
    int b, i;
    long sc = FINT(scroll), lat = FINT(lateral * 3);
    if (band_of != c) {
        for (b = 0; b < 8; b++)
            band[b] = rgb15(c[0][0] + (c[1][0] - c[0][0]) * b / 7, c[0][1] + (c[1][1] - c[0][1]) * b / 7,
                            c[0][2] + (c[1][2] - c[0][2]) * b / 7);
        band_of = c;
    }
    for (b = 0; b < 8; b++) cel_rect(0, b * 30, SCREEN_W, 30, band[b], PX_OPAQUE);
    if (!strcmp(L.sky, "planet")) return;
    if (!star_c[0]) {
        /* the engine's fixed pattern (flight_render.c), worked out once */
        unsigned long s = 12345;
        for (i = 0; i < 80; i++) {
            s = s * 1103515245UL + 12345UL; star_x[i] = (short)((long)((s >> 8) % 4096) * SCREEN_W / 4096);
            s = s * 1103515245UL + 12345UL; star_y[i] = (short)((long)((s >> 8) % 4096) * SCREEN_H / 4096);
        }
        for (i = 0; i < 3; i++) { int br = 140 + i * 50; star_c[i] = rgb15(br, br, br + 20 > 255 ? 255 : br + 20); }
    }
    for (i = 0; i < 80; i++) {
        long depth = 1 + i % 3, x, y;
        /* scroll * depth * 1.2 and 0.6 (iso), * 1.5 (plan): in 1/1024ths, no division */
        if (S.view == VIEW_ISO) { x = star_x[i] - ((sc * depth * 1229) >> 10); y = star_y[i] + ((sc * depth * 614) >> 10); }
        else if (S.view == VIEW_PLAN) { x = star_x[i] - ((sc * depth * 3) >> 1); y = star_y[i]; }
        else { x = star_x[i] - lat * depth; y = (star_y[i] * 819) >> 10; }
        cel_rect(wrap(x, SCREEN_W), wrap(y, SCREEN_H), 1, 1, star_c[depth - 1], PX_OPAQUE);
    }
}

/* dl[] sorted far to near for the iso view: rows down, then lanes up (insertion sort: few items) */
static void sort_draws(void)
{
    int i, j;
    for (i = 1; i < ndl; i++) {
        DItem t = dl[i];
        for (j = i; j > 0 && (dl[j - 1].row < t.row || (dl[j - 1].row == t.row && dl[j - 1].cx > t.cx)); j--)
            dl[j] = dl[j - 1];
        dl[j] = t;
    }
}

static void draw_iso(int r0, int r1)
{
    int r, x, i, k;
    long ox = iso_ox, oy = iso_oy;
    sort_draws();
    /* the flat deck and its void edges, far to near */
    for (r = r1; r >= r0; r--) {
        const Cell *row = cell(0, r);
        for (x = 0; x < L.width; x++) {
            const Cell *c = row + x;
            if (c->tile == '.' || (c->h && c->tile != 'l' && c->tile != 'e')) continue;
            cel_spr(block('i', c, x, r), ox + ISO_X * (x + r), oy + ISO_Y * (x - r), PX_OPAQUE);
        }
    }
    for (i = 0; i < ndl; i++)
        if (dl[i].kind == D_SHADOW && top_at(dl[i].cx, dl[i].row) <= 0) draw_shadow_item(&dl[i]);
    /* raised blocks, curtains and what flies, far rows to near; k walks the sorted list */
    k = 0;
    while (k < ndl && dl[k].row > r1) { if (dl[k].kind != D_SHADOW) draw_item(&dl[k]); k++; }
    for (r = r1; r >= r0; r--) {
        const Cell *row = cell(0, r);
        int span = k, end = k;
        while (end < ndl && dl[end].row == r) end++;
        /* things off the near side of the map's first lane go first */
        while (span < end && dl[span].cx < 0) { if (dl[span].kind != D_SHADOW) draw_item(&dl[span]); span++; }
        for (x = 0; x < L.width; x++) {
            const Cell *c = row + x;
            long sx = ox + ISO_X * (x + r), sy = oy + ISO_Y * (x - r);
            if (c->tile != '.' && c->h && c->tile != 'l' && c->tile != 'e') {
                cel_spr(block('i', c, x, r), sx, sy, PX_OPAQUE);
                for (i = span; i < end && dl[i].cx <= x; i++)
                    if (dl[i].kind == D_SHADOW && dl[i].cx == x) draw_shadow_item(&dl[i]);
            }
            while (span < end && dl[span].cx <= x) { if (dl[span].kind != D_SHADOW) draw_item(&dl[span]); span++; }
            if (c->tile == 'e') cel_spr(curtain[(int)c->h][(g_frame / 4) & 3], sx, sy, PX_ADDK(5));
        }
        while (span < end) { if (dl[span].kind != D_SHADOW) draw_item(&dl[span]); span++; }
        k = end;
    }
    for (; k < ndl; k++) if (dl[k].kind != D_SHADOW) draw_item(&dl[k]);
}

static void draw_plan(int r0, int r1)
{
    int r, x, i;
    for (r = r0; r <= r1; r++)
        for (x = 0; x < L.width; x++) {
            const Cell *c = cell(x, r);
            fix sx, sy, d;
            if (!c || c->tile == '.') continue;
            project((fix)x << 16, (fix)r << 16, 0, &sx, &sy, &d);
            cel_spr(block('p', c, x, r), FINT(sx), FINT(sy), PX_OPAQUE);
        }
    for (i = 0; i < ndl; i++) if (dl[i].kind == D_SHADOW) draw_shadow_item(&dl[i]);
    for (i = 0; i < ndl; i++) if (dl[i].kind == D_ENT && !is_air(&ent[dl[i].idx])) draw_item(&dl[i]);
    for (i = 0; i < ndl; i++) if (dl[i].kind == D_ENT && is_air(&ent[dl[i].idx])) draw_item(&dl[i]);
    for (i = 0; i < ndl; i++) if (dl[i].kind == D_SHIP || dl[i].kind == D_SHOT || dl[i].kind == D_FX) draw_item(&dl[i]);
}

/* first person: deck tops as quads, nearest rows last; fog darkens far rows */
static void quad_at(Spr *s, fix x0, fix y0, fix z0, fix x1, fix y1, fix z1, fix x2, fix y2, fix z2,
                    fix x3, fix y3, fix z3, unsigned long pixc)
{
    long xy[8];
    fix sx, sy, d;
    if (!s) return;
    if (!project(x0, y0, z0, &sx, &sy, &d)) return;
    xy[0] = FINT(sx); xy[1] = FINT(sy);
    if (!project(x1, y1, z1, &sx, &sy, &d)) return;
    xy[2] = FINT(sx); xy[3] = FINT(sy);
    if (!project(x2, y2, z2, &sx, &sy, &d)) return;
    xy[4] = FINT(sx); xy[5] = FINT(sy);
    if (!project(x3, y3, z3, &sx, &sy, &d)) return;
    xy[6] = FINT(sx); xy[7] = FINT(sy);
    if (xy[0] < -400 || xy[0] > 720 || xy[1] < -300 || xy[1] > 540) return;
    cel_spr_quad(s, xy, pixc);
}

static unsigned long fog(int r)
{
    fix d = ((fix)r << 16) - fpv_ey;
    int k;
    if (d < FIX(16)) return PX_OPAQUE;
    k = 8 - (int)FINT((d - FIX(16)) * 8 / 18);
    return k >= 8 ? PX_OPAQUE : PX_BRIGHT(k < 1 ? 1 : k);
}

static void draw_fpv(int r0, int r1)
{
    int r, x, i, side;
    int ex = FINT(fpv_ex);
    for (r = r1; r >= r0; r--) {
        unsigned long pixc = fog(r);
        fix fy = (fix)r << 16, fy1 = fy + FONE;
        if (fy1 < fpv_ey + FIX(0.3)) continue;
        /* outside lanes first, towards the eye */
        for (side = 0; side < 2; side++)
            for (i = 0; i < L.width; i++) {
                const Cell *c;
                fix top, fx0, fx1;
                x = side == 0 ? i : L.width - 1 - i;
                if (side == 0 && x > ex) continue;
                if (side == 1 && x <= ex) continue;
                c = cell(x, r);
                if (!c || c->tile == '.') continue;
                top = cell_top(c);
                fx0 = (fix)x << 16; fx1 = fx0 + FONE;
                if (top > 0) {
                    /* the face towards us, and the side towards the middle */
                    fix nb = top_at(x, r - 1);
                    if (nb < 0) nb = 0;
                    if (nb < top) quad_at(block('p', c, x, r), fx0, fy, top, fx1, fy, top, fx1, fy, nb, fx0, fy, nb, PX_BRIGHT(5));
                    if (side == 0 && top_at(x + 1, r) < top)
                        quad_at(block('p', c, x, r), fx1, fy, top, fx1, fy1, top, fx1, fy1, 0, fx1, fy, 0, PX_BRIGHT(4));
                    if (side == 1 && top_at(x - 1, r) < top)
                        quad_at(block('p', c, x, r), fx0, fy1, top, fx0, fy, top, fx0, fy, 0, fx0, fy1, 0, PX_BRIGHT(4));
                }
                quad_at(block('p', c, x, r), fx0, fy1, top, fx1, fy1, top, fx1, fy, top, fx0, fy, top, pixc);
            }
        for (i = 0; i < ndl; i++)
            if (dl[i].kind != D_SHADOW && dl[i].row == r) draw_item(&dl[i]);
    }
    for (i = 0; i < ndl; i++)
        if (dl[i].kind != D_SHADOW && (dl[i].row < r0 || dl[i].row > r1)) draw_item(&dl[i]);
}

static void line_rect(long x, long y, long w, long h, NCPix c)
{
    cel_rect(x, y, w, 1, c, PX_OPAQUE);
    cel_rect(x, y + h - 1, w, 1, c, PX_OPAQUE);
    cel_rect(x, y, 1, h, c, PX_OPAQUE);
    cel_rect(x + w - 1, y, 1, h, c, PX_OPAQUE);
}

static void center_text(long y, const char *s, NCPix color)
{
    /* two lines if it doesn't fit */
    char a[64];
    int n = (int)strlen(s), cut;
    if (text_width(s) <= SCREEN_W - 8 || n >= 63) { hud_text_center(y, s, color); return; }
    for (cut = n / 2; cut > 0 && s[cut] != ' '; cut--) ;
    if (!cut) { hud_text_center(y, s, color); return; }
    memcpy(a, s, cut); a[cut] = 0;
    hud_text_center(y, a, color);
    hud_text_center(y + 10, s + cut + 1, color);
}

static void draw_hud(void)
{
    char buf[48];
    int i;
    NCPix white = rgb15(255, 255, 255);
    /* weapon markers */
    if (!S.dead && !S.cleared && S.intro_t <= 0) {
        if (S.view == VIEW_PLAN) {
            fix sx, sy, d;
            if (project(S.sx, S.sy + bomb_range(), 0, &sx, &sy, &d)) {
                NCPix c = S.bomb_cd <= 0 ? rgb15(255, 90, 60) : rgb15(130, 50, 40);
                long x = FINT(sx), y = FINT(sy);
                line_rect(x - 4, y - 4, 9, 9, c);
                cel_rect(x - 7, y, 4, 1, c, PX_OPAQUE); cel_rect(x + 4, y, 4, 1, c, PX_OPAQUE);
                cel_rect(x, y - 7, 1, 4, c, PX_OPAQUE); cel_rect(x, y + 4, 1, 4, c, PX_OPAQUE);
            }
            hud_text(4, SCREEN_H - 11, T("flight.hud.bombs.3do", "B: BOMBS  (GUNS HIT ONLY WHAT FLIES)"), rgb15(255, 170, 120));
        } else if (S.view == VIEW_FPV) {
            int target = S.lock >= 0 ? S.lock : S.lock_cand;
            fix sx, sy, d;
            if (target >= 0 && ent[target].alive &&
                project(ent[target].x, ent[target].y, ent[target].z + (ent[target].h >> 1), &sx, &sy, &d)) {
                int locked = S.lock == target;
                long rr = locked ? 7 : 7 + FINT(fmul(S.lock_time - S.lock_t, FIX(27)));
                NCPix c = locked ? rgb15(255, 70, 50) : rgb15(255, 220, 80);
                long x = FINT(sx), y = FINT(sy);
                cel_rect(x - rr, y - rr, 4, 1, c, PX_OPAQUE); cel_rect(x - rr, y - rr, 1, 4, c, PX_OPAQUE);
                cel_rect(x + rr - 3, y - rr, 4, 1, c, PX_OPAQUE); cel_rect(x + rr, y - rr, 1, 4, c, PX_OPAQUE);
                cel_rect(x - rr, y + rr, 4, 1, c, PX_OPAQUE); cel_rect(x - rr, y + rr - 3, 1, 4, c, PX_OPAQUE);
                cel_rect(x + rr - 3, y + rr, 4, 1, c, PX_OPAQUE); cel_rect(x + rr, y + rr - 3, 1, 4, c, PX_OPAQUE);
                if (locked) hud_text(x + rr + 3, y - 4, T("flight.hud.lock", "LOCK"), c);
            }
            hud_text(4, SCREEN_H - 11, S.lock >= 0 ? T("flight.hud.missile_locked.3do", "B: FIRE MISSILE - LOCKED")
                                                   : T("flight.hud.missile.3do", "B: MISSILE  (AIM AT A TARGET)"),
                     S.lock >= 0 ? rgb15(255, 90, 70) : rgb15(255, 220, 120));
            if (!S.dead && project(S.sx, S.sy + FIX(12), S.sz, &sx, &sy, &d)) {
                long x = FINT(sx), y = FINT(sy);
                NCPix c = rgb15(120, 255, 160);
                cel_rect(x - 6, y, 4, 1, c, PX_OPAQUE); cel_rect(x + 3, y, 4, 1, c, PX_OPAQUE);
                cel_rect(x, y - 6, 1, 4, c, PX_OPAQUE); cel_rect(x, y + 3, 1, 4, c, PX_OPAQUE);
            }
        }
    }
    /* the top bar */
    cel_rect(0, 0, SCREEN_W, 22, 1, PX_DARK(4));
    sprintf(buf, "%s %07ld", T("flight.hud.score", "SCORE"), (long)g_session.score);
    hud_text(4, 2, buf, white);
    sprintf(buf, "%s %ld", T("flight.hud.ships", "SHIPS"), (long)g_session.lives);
    hud_text(116, 2, buf, rgb15(140, 220, 255));
    hud_text(SCREEN_W - 4 - text_width(L.name), 12, L.name, rgb15(255, 200, 80));
    if (S.has_fuel) {
        long w = FINT(S.fuel * 48 / FINT(S.fuel_max));
        hud_text(184, 2, T("flight.hud.fuel", "FUEL"), S.fuel < FIX(20) && (FINT(S.time * 4) & 1) ? rgb15(255, 60, 60) : rgb15(200, 200, 200));
        cel_rect(220, 3, 48, 6, rgb15(40, 40, 40), PX_OPAQUE);
        cel_rect(220, 3, w, 6, S.fuel < FIX(20) ? rgb15(255, 60, 40) : rgb15(80, 230, 90), PX_OPAQUE);
    }
    if (S.view == VIEW_ISO || S.view == VIEW_FPV) {   /* altimeter */
        long x = 5, y0 = 32, h = 100, sy = y0 + h - FINT(fdiv(S.sz, WORLD_CEILING) * h);
        cel_rect(x, y0, 7, h, 1, PX_DARK(4));
        line_rect(x - 1, y0 - 1, 9, h + 2, rgb15(120, 160, 200));
        cel_rect(x, sy - 2, 7, 4, rgb15(255, 220, 60), PX_OPAQUE);
        hud_text(x - 3, y0 + h + 4, T("flight.hud.alt", "ALT"), rgb15(200, 200, 200));
    }
    for (i = 0; i < nent; i++)
        if (ent[i].type == FE_BOSS && ent[i].alive && ent[i].state) {
            long maxhp = 36 + g_session.difficulty * 12;
            hud_text_center(SCREEN_H - 34, T("flight.boss.name", "BOSS"), rgb15(255, 120, 90));
            cel_rect(60, SCREEN_H - 24, 200, 5, rgb15(70, 0, 0), PX_OPAQUE);
            cel_rect(60, SCREEN_H - 24, 200 * ent[i].hp / maxhp, 5, rgb15(255, 80, 40), PX_OPAQUE);
        }
}

static void flight_draw(void)
{
    fix cam_y = S.cam_y, ship_x = S.sx;
    int r0, r1;
    if (S.shake > 0) {
        cam_y += fmul(rng_range(-FIX(0.08), FIX(0.08)), S.shake * 3);
        ship_x += fmul(rng_range(-FIX(0.05), FIX(0.05)), S.shake * 3);
    }
    draw_sky(cam_y * 8, ship_x);
    set_camera(cam_y, ship_x);
    if (S.view == VIEW_ISO) { r0 = FINT(cam_y) - 14; r1 = FINT(cam_y) + 30; }
    else if (S.view == VIEW_PLAN) { r0 = FINT(cam_y) - 6; r1 = FINT(cam_y) + 25; }
    else { r0 = FINT(cam_y) - 4; r1 = FINT(cam_y) + 34; }
    if (r0 < 0) r0 = 0;
    if (r1 > L.length - 1) r1 = L.length - 1;
    collect(r0, r1);
    if (S.view == VIEW_ISO) draw_iso(r0, r1);
    else if (S.view == VIEW_PLAN) draw_plan(r0, r1);
    else draw_fpv(r0, r1);
    if (S.view_flash > 0) {
        int k = (int)clampl(FINT(S.view_flash * 8 * 5 / 3), 1, 8);
        cel_rect(0, 0, SCREEN_W, SCREEN_H, rgb15(255, 255, 255), PX_ADDK(k));
    }
    draw_hud();
    if (S.intro_t > 0) {
        if (intro_img.pix) {
            /* the stage painting, fading into the game */
            unsigned long p = S.intro_t > FIX(1.2) ? PX_OPAQUE : S.intro_t > FIX(0.8) ? PX_HALF : 0;
            if (p) {
                cel_rect(0, 0, SCREEN_W, SCREEN_H, 1, p == PX_OPAQUE ? PX_OPAQUE : PX_DARK(4));
                cel_spr(&intro_img, 0, 30, p);
            }
        }
        cel_rect(0, 92, SCREEN_W, 56, 1, PX_DARK(3));
        hud_text_big_center(98, L.name, rgb15(255, 210, 90), 2);
        center_text(122, S.view == VIEW_ISO ? T("flight.intro.iso.3do", "GET READY - WATCH YOUR SHADOW AND ALTITUDE")
                         : S.view == VIEW_PLAN ? T("flight.intro.plan.3do", "GET READY - A GUNS FOR THE AIR, B BOMBS")
                         : T("flight.intro.fpv.3do", "GET READY - B FIRES LOCK-ON MISSILES"), rgb15(200, 220, 255));
    }
    if (S.cleared) {
        hud_text_big_center(100, T("flight.clear", "STAGE CLEAR"), rgb15(120, 255, 160), 3);
        hud_text_center(134, "+2000", rgb15(255, 255, 255));
    }
    if (S.dead && S.dead_t > FONE && g_session.lives <= 0)
        hud_text_big_center(108, T("flight.lost", "OUT OF SHIPS"), rgb15(255, 80, 60), 3);
}

const Mode MODE_FLIGHT = { "flight", flight_enter, flight_update, flight_draw, flight_leave };
