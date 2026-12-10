/*
 * Fight mode (the engine's src/mode_fight.c): a one-on-one side-view duel. Thorn (chapter 9,
 * bare-handed) and The Headsman (chapter 15, swords). Fighters are paper dolls (doll.c) whose
 * every animation and attack is a keyframed move; the .fight file names the arena, the music,
 * the fighters, their stats and the opponent's AI personality.
 *
 * Pad: left/right walk (holding away from the opponent blocks, with down a low block), up jumps,
 * down crouches; A = high attack, A+down low, A+towards thrust/kick, A+away parry, A+up
 * overhead, A in the air a jump attack; B = special.
 *
 * The rules are the engine's, step for step, in 16.16 fixed point. The arena is drawn at 240/270
 * of the engine's size so that its 270 lines fill the 3DO's 240: the screen shows 360 of the
 * arena's pixels across instead of 480, so the two fighters may stand at most 290 apart (the
 * engine: 410) to stay on it together. With the autopilot (L+R on the title) the AI fights for
 * Ash too, as the engine's --autoplay does.
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "doll.h"

#define GRAVITY FIX(980)
#define BLEND_RATE FIX(14.285714)                   /* 1 / BLEND_TIME (0.07 s) */
#define MAX_PARTS 160
#define ZOOM FIX(0.8888889)                         /* 240 / 270 */
#define VIEW_W FIX(360)                             /* arena pixels across the screen */
#define PI_F FIX(3.1415927)
/* The duel runs in the engine's steps of 1/60 s (six for every five of the 3DO's 1/50 s frames):
 * how often an attack's active window is sampled decides who wins an exchange, and at 1/50 s
 * the bouts come out differently. The step is rounded up: 1/60 s in 16.16 is 1092.27, and
 * truncated to 1092 a move's clock falls just short of every keyframe time on a whole step (an
 * impulse at 0.1 s, a window from 0.15 s, the end of a 0.5 s move), so each would come a step
 * late; the engine's float clock lands on them. tools/fightcheck.c holds the result against the
 * engine's own AI-against-AI numbers. */
#define STEP (FIX(1.0 / 60) + 1)

enum { A_IDLE, A_WALK, A_CROUCH, A_JUMP, A_BLOCK, A_BLOCK_LOW, A_HURT, A_HURT_LOW, A_STAGGER, A_FALL,
       A_GETUP, A_KO, A_VICTORY, A_INTRO, A_LAND, A_COUNT };
static const char *const anim_names[A_COUNT] = {"idle", "walk", "crouch", "jump", "block", "block_low", "hurt",
                                                "hurt_low", "stagger", "fall", "getup", "ko", "victory", "intro", "land"};

enum { ST_FREE, ST_AIR, ST_MOVE, ST_HIT, ST_BLOCKSTUN, ST_STAGGER, ST_FALL, ST_GETUP, ST_LAND, ST_KO, ST_WIN, ST_INTRO };
enum { PH_INTRO, PH_FIGHT, PH_KO, PH_MATCH_WON, PH_MATCH_LOST };

typedef struct {
    int l, r, u, d, fire, bomb;
    int fire_p, bomb_p, up_p;
} Ctl;

typedef struct {
    fix think, plan_t;
    int plan;                       /* 0 idle, 1 approach, 2 retreat, 3 crouch, 4 jump-in */
    int seen_serial, defend;        /* defend: 0 none, 1 high block, 2 low block, 3 parry */
} AI;

typedef struct {
    const FFighter *def;
    const FMoveSet *set;
    FRig rig;
    int anim_id[A_COUNT];
    fix reach[FM_MAXMOVES];
    fix x, y, vx, vy;
    int face, state, move;
    fix t, rate, timer;
    fix from[FV_COUNT], blend, pose[FV_COUNT];
    FKin kin;
    FSkel sk;
    fix hp, shown_hp;
    int hit_mask, imp_done, serial, air_used, buffered;
    fix buffer_t, flash;
    int wins, is_ai, blocking;
    AI ai;
    int prev_down[6];
    int headless;
    fix hx, hy, hvx, hvy, hrot, hrotv, neck_t;
} Fighter;

typedef struct { fix x, y, vx, vy, life, max; NCPix c; short kind; } Particle;

static FFight ff;
static FMoveSet *sets[2];
static Fighter F[2];
static Spr layer_img[4], portrait[2];
static Particle parts[MAX_PARTS];
static int nparts;
static int phase, round_no, sword, autoplay, result, ko_winner;
static fix phase_t, clock_t_, hitstop, slowmo, shake, cam_x, time_;
static char banner_s[48];
static int sub_acc;                 /* fifths of a 1/60 s step owed */
fix fight_test_skill = -1;          /* tools/fightcheck.c: the player AI's skill (-1: Ash's own numbers) */

/* ---- helpers ---- */

static fix fmax2(fix a, fix b) { return a > b ? a : b; }
static fix fmin2(fix a, fix b) { return a < b ? a : b; }
static fix lerp(fix a, fix b, fix t) { return a + fmul(b - a, t); }
static int diff(void) { return (int)clampl(g_session.difficulty, 0, 2); }
static const FMove *cur_move(const Fighter *f) { return &f->set->move[f->move]; }

/* |(dx, dy)| for distances up to ~180 pixels */
static fix fhypot(fix dx, fix dy)
{
    unsigned long a = (unsigned long)(fabsx(dx) >> 8), b = (unsigned long)(fabsx(dy) >> 8);
    return (fix)isqrt(a * a + b * b) << 8;
}

static void sfx_at(int id, fix vol)
{
    if (id >= 0) sfx_play(id, (int)(fmul(vol, FIX(64)) >> 16));
}

static void spawn(fix x, fix y, fix vx, fix vy, fix life, NCPix c, int kind)
{
    Particle *p;
    if (nparts >= MAX_PARTS) return;
    p = &parts[nparts++];
    p->x = x; p->y = y; p->vx = vx; p->vy = vy; p->life = p->max = life; p->c = c; p->kind = (short)kind;
}

static void burst(fix x, fix y, int n, fix speed, int dir, NCPix c1, NCPix c2)
{
    int i;
    for (i = 0; i < n; ++i) {
        fix a = rng_range(FIX(-1.2), FIX(1.2)) + (dir < 0 ? PI_F : 0), s;
        if (!dir) a = rng_range(0, 2 * PI_F);
        s = fmul(speed, rng_range(FIX(0.35), FONE));
        spawn(x, y, fmul(fcos(a), s), fmul(fsin(a), s) + rng_range(0, FIX(80)), rng_range(FIX(0.15), FIX(0.45)), (i & 1) ? c1 : c2, 0);
    }
}

static void dust(fix x, fix y, int n)
{
    int i;
    for (i = 0; i < n; ++i)
        spawn(x + rng_range(FIX(-10), FIX(10)), y + FIX(2), rng_range(FIX(-40), FIX(40)), rng_range(FIX(5), FIX(30)),
              rng_range(FIX(0.3), FIX(0.6)), rgb15(170, 160, 130), 1);
}

static void set_anim(Fighter *f, int id, int restart)
{
    if (id < 0) id = 0;
    if (f->move == id && !restart) return;
    memcpy(f->from, f->pose, sizeof f->from);
    f->blend = 0;
    f->move = id;
    f->t = 0;
}

static int anim(const Fighter *f, int a) { return f->anim_id[a] >= 0 ? f->anim_id[a] : f->anim_id[A_IDLE]; }

static FPt world(const Fighter *f, FPt p)
{
    FPt r;
    r.x = f->x + f->face * p.x;
    r.y = f->y + p.y;
    return r;
}

static void compute_reach(Fighter *f)
{
    fix pose[FV_COUNT];
    static FSkel sk;
    int i, w, k;
    for (i = 0; i < f->set->nmoves; ++i) {
        const FMove *m = &f->set->move[i];
        fix best = 0;
        f->reach[i] = 0;
        if (m->hitpart < 0 || !m->nwin) continue;
        for (w = 0; w < m->nwin; ++w) {
            fix rr;
            int part = fmove_hitpart(m, w, &rr);
            if (part < 0) continue;
            for (k = 0; k <= 4; ++k) {
                fix x;
                fmove_sample(m, m->win0[w] + (m->win1[w] - m->win0[w]) * k / 4, pose);
                fskel_solve(&f->rig, pose, !m->noground, &sk);
                x = sk.tip[part].x + rr;
                if (x > best) best = x;
            }
        }
        if (m->has_imp) best += fmul(m->imp_vx, m->imp_vy > 0 ? FIX(0.35) : FIX(0.12));
        f->reach[i] = best;
    }
}

/* ---- loading ---- */

static void stem_img(const char *rel, char *out)
{
    const char *s = strrchr(rel, '/'), *dot;
    int n;
    s = s ? s + 1 : rel;
    dot = strrchr(s, '.');
    n = dot ? (int)(dot - s) : (int)strlen(s);
    if (n > 40) n = 40;
    strcpy(out, "fight/");
    memcpy(out + 6, s, n);
    strcpy(out + 6 + n, ".img");
}

static void free_assets(void)
{
    int i;
    for (i = 0; i < 2; ++i) { frig_free(&F[i].rig); img_free(&portrait[i]); }
    for (i = 0; i < 4; ++i) img_free(&layer_img[i]);
    for (i = 0; i < 2; ++i) if (sets[i]) { free(sets[i]); sets[i] = 0; }
}

static void reset_fighter(Fighter *f, int side)
{
    f->x = ff.arena_w / 2 + (side ? FIX(70) : FIX(-70));
    f->y = 0; f->vx = f->vy = 0;
    f->face = side ? -1 : 1;
    f->hp = f->shown_hp = f->def->hp;
    f->state = ST_INTRO;
    f->rate = f->def->speed > FIX(0.1) ? f->def->speed : FONE;
    f->flash = 0;
    f->headless = 0;
    f->hit_mask = f->imp_done = f->air_used = f->buffered = 0;
    memset(&f->ai, 0, sizeof f->ai);
    f->ai.seen_serial = -1;
    f->move = anim(f, A_INTRO);
    f->t = 0;
    fmove_sample(cur_move(f), 0, f->pose);
    f->blend = FONE;
    fkin_reset(&f->kin);
}

static void start_round(void)
{
    int i;
    phase = PH_INTRO;
    phase_t = 0;
    clock_t_ = ff.round_time;
    hitstop = slowmo = shake = 0;
    nparts = 0;
    for (i = 0; i < 2; ++i) reset_fighter(&F[i], i);
    cam_x = (ff.arena_w - VIEW_W) / 2;
}

static void start_match(void)
{
    round_no = 1;
    F[0].wins = F[1].wins = 0;
    start_round();
}

static int fight_enter(const char *content)
{
    static unsigned long attempt;   /* every attempt at a duel plays out differently */
    char path[64];
    int i, a;
    memset(F, 0, sizeof F);
    if (!ffight_load(&ff, content)) return 0;
    for (i = 0; i < 2; ++i) {
        if (i == 1 && !strcmp(ff.f[1].moves, ff.f[0].moves)) { sets[1] = 0; break; }
        sets[i] = (FMoveSet *)malloc(sizeof(FMoveSet));
        if (!sets[i] || !fmoves_load(sets[i], ff.f[i].moves)) { free_assets(); return 0; }
    }
    sword = !strcmp(ff.style, "sword");
    for (i = 0; i < 2; ++i) {
        Fighter *f = &F[i];
        f->def = &ff.f[i];
        f->set = sets[i] ? sets[i] : sets[0];
        if (!frig_load(&f->rig, f->def->rig)) { free_assets(); return 0; }
        if (!sword) { f->rig.part[FP_WEAPON].hidden = 1; f->rig.spr[FP_WEAPON] = 0; }
        for (a = 0; a < A_COUNT; ++a) f->anim_id[a] = fmoves_find(f->set, anim_names[a]);
        if (f->anim_id[A_IDLE] < 0) f->anim_id[A_IDLE] = 0;
        compute_reach(f);
        if (f->def->portrait[0]) { stem_img(f->def->portrait, path); img_load(&portrait[i], path); }
    }
    for (i = 0; i < ff.nlayers; ++i) { stem_img(ff.layer[i].img, path); img_load(&layer_img[i], path); }
    autoplay = g_session.autoplay;
    F[0].is_ai = autoplay;
    F[1].is_ai = 1;
    time_ = 0;
    result = MODE_RUNNING;
    sub_acc = 0;
    rng_seed(0xF16A7UL + (unsigned long)g_session.chapter * 77UL + attempt++ * 104729UL);
    start_match();
    music_play(ff.music[0] ? ff.music : "duel");
    nc_log("fight %s %s vs %s", ff.title, ff.f[0].name, ff.f[1].name);
    return 1;
}

static void fight_leave(void) { free_assets(); }

/* ---- controls ---- */

static void player_ctl(Fighter *f, const Input *in, Ctl *c)
{
    static const int keys[6] = {K_LEFT, K_RIGHT, K_UP, K_DOWN, K_FIRE, K_BOMB};
    int now[6], i;
    memset(c, 0, sizeof *c);
    for (i = 0; i < 6; ++i) now[i] = in->down[keys[i]];
    c->l = now[0]; c->r = now[1]; c->u = now[2]; c->d = now[3]; c->fire = now[4]; c->bomb = now[5];
    c->up_p = in->pressed[K_UP] || (now[2] && !f->prev_down[2]);
    c->fire_p = in->pressed[K_FIRE] || (now[4] && !f->prev_down[4]);
    c->bomb_p = in->pressed[K_BOMB] || (now[5] && !f->prev_down[5]);
    memcpy(f->prev_down, now, sizeof now);
}

static int threatened(const Fighter *me, const Fighter *op)
{
    const FMove *m;
    if (op->state != ST_MOVE) return 0;
    m = cur_move(op);
    if (m->hitpart < 0 || !m->nwin) return 0;
    if (op->t > m->win1[m->nwin - 1]) return 0;
    return fabsx(op->x - me->x) < op->reach[op->move] + me->rig.body + FIX(40);
}

static int pick_attack(const Fighter *me, fix dist, int air)
{
    fix w[FM_MAXMOVES], tot = 0, r;
    int i;
    for (i = 0; i < me->set->nmoves; ++i) {
        const FMove *m = &me->set->move[i];
        int fits;
        w[i] = 0;
        if (m->input == FIN_NONE || m->input == FIN_FIRE_BACK) continue;
        if ((m->input == FIN_AIR_FIRE) != air) continue;
        fits = me->reach[i] + fmul(me->rig.body, FIX(0.6)) >= dist;
        if (m->input == FIN_BOMB && dist > FIX(60)) fits = me->reach[i] >= dist;
        w[i] = fits ? me->def->prefer[m->input] : 0;
        tot += w[i];
    }
    if (tot <= 0) return -1;
    r = fmul(rng_unit(), tot);
    for (i = 0; i < me->set->nmoves; ++i) {
        r -= w[i];
        if (w[i] > 0 && r <= 0) return i;
    }
    return -1;
}

static void press_input(const Fighter *me, int input, Ctl *c)
{
    int fwd_right = me->face > 0;
    switch (input) {
    case FIN_FIRE: c->fire_p = 1; break;
    case FIN_FIRE_DOWN: c->fire_p = 1; c->d = 1; break;
    case FIN_FIRE_FWD: c->fire_p = 1; if (fwd_right) c->r = 1; else c->l = 1; break;
    case FIN_FIRE_BACK: c->fire_p = 1; if (fwd_right) c->l = 1; else c->r = 1; break;
    case FIN_FIRE_UP: c->fire_p = 1; c->u = 1; break;
    case FIN_BOMB: c->bomb_p = 1; break;
    case FIN_AIR_FIRE: c->fire_p = 1; break;
    default: break;
    }
}

static void ai_ctl(Fighter *me, const Fighter *op, fix dt, Ctl *c)
{
    static const fix k_react[3] = {FIX(1.5), FONE, FIX(0.65)}, k_block[3] = {FIX(0.5), FONE, FIX(1.3)};
    static const fix k_aggr[3] = {FIX(0.7), FONE, FIX(1.15)}, k_parry[3] = {FIX(0.35), FONE, FIX(1.5)};
    AI *ai = &me->ai;
    int d = me->is_ai && me == &F[0] ? 1 : diff();
    fix react = fmul(me->def->reaction, k_react[d]);
    fix block = fmul(me->def->block, k_block[d]), parry = fmul(me->def->parry, k_parry[d]);
    fix aggr = fclamp(fmul(me->def->aggression, k_aggr[d]), FIX(0.05), FONE);
    fix dist = fabsx(op->x - me->x);
    int fwd_right = op->x > me->x, open;
    if (me == &F[0] && fight_test_skill >= 0) {         /* the check's player: a set skill */
        fix k = fight_test_skill;
        react = FIX(0.5) - fmul(FIX(0.3), k); block = FIX(0.15) + fmul(FIX(0.55), k);
        parry = FIX(0.03) + fmul(FIX(0.2), k); aggr = FIX(0.4) + fmul(FIX(0.35), k);
    }
    memset(c, 0, sizeof *c);

    /* defence: one roll per opponent attack, once it has been "seen" */
    if (threatened(me, op) && op->serial != ai->seen_serial && op->t >= react) {
        fix r = rng_unit();
        int h = cur_move(op)->height;
        ai->seen_serial = op->serial;
        if (r < parry) ai->defend = 3;
        else if (r < parry + block) ai->defend = h == FH_LOW ? 2 : 1;
        else ai->defend = 0;
        if (ai->defend == 3 && me->state != ST_FREE) ai->defend = 1;
    }
    if (op->state == ST_AIR && op->vy < 0 && dist < FIX(110) && op->serial != ai->seen_serial) {
        ai->seen_serial = op->serial;
        ai->defend = rng_unit() < block ? 1 : 0;
    }
    if (ai->defend && (threatened(me, op) || op->state == ST_AIR)) {
        if (ai->defend == 3) { press_input(me, FIN_FIRE_BACK, c); ai->defend = 1; return; }
        if (fwd_right) c->l = 1; else c->r = 1;
        if (ai->defend == 2) c->d = 1;
        return;
    }
    if (op->state != ST_MOVE && op->state != ST_AIR) ai->defend = 0;

    if (me->state == ST_AIR) {
        if (!me->air_used && dist < FIX(90) && me->vy < FIX(120)) {
            if (pick_attack(me, dist, 1) >= 0) press_input(me, FIN_AIR_FIRE, c);
        }
        return;
    }
    if (me->state != ST_FREE) return;

    /* punish an opponent who is open */
    open = op->state == ST_STAGGER || (op->state == ST_MOVE && cur_move(op)->nwin &&
                                       op->t > cur_move(op)->win1[cur_move(op)->nwin - 1]) || op->state == ST_LAND;
    if (open && ai->think > fmul(react, FIX(0.6))) ai->think = fmul(react, FIX(0.6));
    if (op->state == ST_FALL || op->state == ST_GETUP || op->state == ST_KO) { ai->plan = dist < FIX(90) ? 2 : 0; ai->think = FIX(0.3); }

    ai->think -= dt;
    ai->plan_t -= dt;
    if (ai->think <= 0) {
        fix pref = 0, r;
        int i, mv;
        for (i = 0; i < me->set->nmoves; ++i)
            if (me->set->move[i].input == FIN_FIRE && me->reach[i] > pref) pref = me->reach[i];
        pref = fmul(pref, me->def->range);
        mv = pick_attack(me, dist, 0);
        r = rng_unit();
        if (mv >= 0 && r < fmul(aggr, open ? FIX(1.6) : FIX(0.95)) && op->state != ST_FALL && op->state != ST_GETUP) {
            press_input(me, me->set->move[mv].input, c);
            ai->plan = 0;
        } else if (dist > pref + FIX(10) && rng_unit() < aggr + FIX(0.3)) {
            if (dist > FIX(110) && dist < FIX(210) && rng_unit() < me->def->jumpiness) { ai->plan = 4; ai->plan_t = FIX(0.1); }
            else { ai->plan = 1; ai->plan_t = rng_range(FIX(0.2), FIX(0.55)); }
        } else if (me->def->range > FIX(1.1) && dist < pref / 2 && rng_unit() < FIX(0.6)) {
            ai->plan = 2; ai->plan_t = rng_range(FIX(0.2), FIX(0.45));
        } else if (r < fmul(FIX(0.35), FIX(1.1) - aggr) + FIX(0.08)) {
            ai->plan = 2; ai->plan_t = rng_range(FIX(0.15), FIX(0.4));
        } else if (r < FIX(0.5) && op->state == ST_FREE) {
            ai->plan = 3; ai->plan_t = rng_range(FIX(0.15), FIX(0.35));
        } else {
            ai->plan = 0; ai->plan_t = rng_range(FIX(0.1), FIX(0.3));
        }
        ai->think = fmul(react, FIX(0.55)) + fmul(rng_unit(), fmul(FIX(0.4), FIX(1.25) - aggr));
    }
    if (ai->plan_t <= 0 && ai->plan != 4) ai->plan = 0;
    switch (ai->plan) {
    case 1: if (fwd_right) c->r = 1; else c->l = 1; break;
    case 2: if (fwd_right) c->l = 1; else c->r = 1; break;
    case 3: c->d = 1; break;
    case 4: c->up_p = c->u = 1; if (fwd_right) c->r = 1; else c->l = 1; ai->plan = 0; break;
    default: break;
    }
}

/* ---- fighters ---- */

static void start_move(Fighter *f, int idx)
{
    const FMove *m;
    int sw;
    if (idx < 0) return;
    set_anim(f, idx, 1);
    f->state = ST_MOVE;
    f->hit_mask = f->imp_done = 0;
    f->serial++;
    f->buffered = 0;
    m = cur_move(f);
    sw = m->sfx_swing >= 0 ? m->sfx_swing : (sword ? SFX_SWORD_SWING : SFX_WHOOSH);
    if (m->hitpart >= 0) sfx_at(sw, FIX(0.5));
    if (f->y <= 0) f->vx = 0;
}

static int move_for(const Fighter *f, int input)
{
    int i;
    for (i = 0; i < f->set->nmoves; ++i)
        if (f->set->move[i].input == input) return i;
    return -1;
}

static int input_of(const Fighter *f, const Ctl *c)
{
    int fwd = f->face > 0 ? c->r : c->l, back = f->face > 0 ? c->l : c->r;
    if (c->d) return FIN_FIRE_DOWN;
    if (c->u) return FIN_FIRE_UP;
    if (fwd) return FIN_FIRE_FWD;
    if (back) return FIN_FIRE_BACK;
    return FIN_FIRE;
}

static void land(Fighter *f)
{
    fkin_land(&f->kin, fdiv(-f->vy, FIX(700)));
    f->y = 0;
    f->vy = 0;
    sfx_at(SFX_LAND, FIX(0.45));
    dust(f->x, 0, 6);
}

static void fighter_think(Fighter *f, Fighter *op, const Ctl *c, fix dt)
{
    int fwd = f->face > 0 ? c->r : c->l, back = f->face > 0 ? c->l : c->r;
    if (c->fire_p || c->bomb_p) { f->buffered = c->bomb_p ? FIN_BOMB : input_of(f, c); f->buffer_t = FIX(0.14); }
    else if ((f->buffer_t -= dt) <= 0) f->buffered = 0;
    f->blocking = 0;

    switch (f->state) {
    case ST_FREE: {
        int threat;
        f->face = op->x > f->x ? 1 : -1;
        fwd = f->face > 0 ? c->r : c->l;
        back = f->face > 0 ? c->l : c->r;
        if (f->buffered) {
            int idx = move_for(f, f->buffered);
            if (idx >= 0) { start_move(f, idx); break; }
            f->buffered = 0;
        }
        if (c->up_p || (c->u && !c->fire)) {
            f->state = ST_AIR;
            f->vy = f->def->jump;
            f->vx = fwd ? fmul(f->def->walk, FIX(1.25)) * f->face : back ? -fmul(f->def->walk, FIX(1.1)) * f->face : 0;
            f->air_used = 0;
            f->serial++;
            set_anim(f, anim(f, A_JUMP), 1);
            sfx_at(SFX_JUMP, FIX(0.4));
            break;
        }
        threat = threatened(f, op) || (op->state == ST_AIR && fabsx(op->x - f->x) < FIX(120));
        if (c->d) {
            f->vx = 0;
            if (back && threat) { f->blocking = 2; set_anim(f, anim(f, A_BLOCK_LOW), 0); }
            else set_anim(f, anim(f, A_CROUCH), 0);
        } else if (back && threat) {
            f->vx = 0;
            f->blocking = 1;
            set_anim(f, anim(f, A_BLOCK), 0);
        } else if (fwd || back) {
            f->vx = (fwd ? f->def->walk : -fmul(f->def->walk, FIX(0.75))) * f->face;
            if (back) f->blocking = 1;
            set_anim(f, anim(f, A_WALK), 0);
        } else {
            f->vx = 0;
            set_anim(f, anim(f, A_IDLE), 0);
        }
        break;
    }
    case ST_AIR:
        if (f->buffered && !f->air_used) {
            int idx = move_for(f, FIN_AIR_FIRE);
            if (idx >= 0) { fix vx = f->vx; start_move(f, idx); f->vx = vx; f->air_used = 1; }
            f->buffered = 0;
        }
        break;
    case ST_MOVE: {
        const FMove *m = cur_move(f);
        if (m->has_imp && !f->imp_done && f->t >= m->imp_t) {
            f->imp_done = 1;
            f->vx = m->imp_vx * f->face;
            if (m->imp_vy > 0) { f->vy = m->imp_vy; f->y = FIX(0.5); sfx_at(SFX_JUMP, FIX(0.4)); }
        }
        if (f->t >= fmove_length(m)) {
            if (f->y > 0) break;                        /* hold the last pose until landing */
            f->state = ST_FREE;
            if (c->d) set_anim(f, anim(f, A_CROUCH), 0);
        }
        break;
    }
    case ST_HIT: case ST_BLOCKSTUN: case ST_STAGGER: case ST_LAND:
        f->timer -= dt;
        if (f->state == ST_BLOCKSTUN) f->blocking = c->d ? 2 : 1;
        if (f->timer <= 0 && f->y <= 0) f->state = ST_FREE;
        break;
    case ST_FALL:
        f->timer -= dt;
        if (f->timer <= 0 && f->y <= 0) { f->state = ST_GETUP; set_anim(f, anim(f, A_GETUP), 1); }
        break;
    case ST_GETUP:
        if (f->t >= fmove_length(cur_move(f))) f->state = ST_FREE;
        break;
    default: break;
    }
}

static void fighter_physics(Fighter *f, fix dt)
{
    int airborne = f->y > 0 || f->vy > 0;
    fix lo, hi;
    f->x += fmul(f->vx, dt);
    if (airborne) {
        f->y += fmul(f->vy, dt);
        f->vy -= fmul(GRAVITY, dt);
        if (f->y <= 0) {
            land(f);
            if (f->state == ST_AIR || f->state == ST_MOVE) {
                f->timer = f->state == ST_MOVE ? FIX(0.2) : FIX(0.08);
                f->state = ST_LAND;
                set_anim(f, anim(f, A_LAND), 1);
                f->vx = 0;
            } else if (f->state == ST_FALL || f->state == ST_KO) {
                f->vx = fmul(f->vx, FIX(0.4));
                dust(f->x, 0, 10);
                shake = fmax2(shake, FIX(2));
            }
        }
    } else if (f->state != ST_FREE) {
        f->vx = fapproach(f->vx, 0, fmul(f->state == ST_MOVE ? FIX(500) : FIX(700), dt));
    }
    lo = f->rig.body + FIX(18);
    hi = ff.arena_w - f->rig.body - FIX(18);
    if (f->x < lo) { f->x = lo; f->vx = 0; }
    if (f->x > hi) { f->x = hi; f->vx = 0; }
}

/* both fighters must stay on screen */
static void keep_together(void)
{
    fix maxd = VIEW_W - FIX(70);
    int i;
    for (i = 0; i < 2; ++i) {
        Fighter *f = &F[i], *o = &F[1 - i];
        fix d = f->x - o->x;
        if (d > maxd) { f->x = o->x + maxd; if (f->vx > 0) f->vx = 0; }
        if (d < -maxd) { f->x = o->x - maxd; if (f->vx < 0) f->vx = 0; }
    }
}

static void fighter_animate(Fighter *f, fix dt)
{
    const FMove *m = cur_move(f);
    fix rate = f->rate, p[FV_COUNT], kp[FV_COUNT];
    int i;
    if (f->move == anim(f, A_WALK))
        rate = fmul(rate, fmul(f->vx * f->face >= 0 ? FONE : FIX(-0.8), fdiv(fabsx(f->vx), fmax2(FONE, f->def->walk))));
    f->t += fmul(dt, rate);
    f->blend = fmin2(FONE, f->blend + fmul(dt, BLEND_RATE));
    fmove_sample(m, f->t, p);
    if (f->blend < FONE) {
        fix s = fmul(fmul(f->blend, f->blend), FIX(3) - 2 * f->blend);
        for (i = 0; i < FV_COUNT; ++i) f->pose[i] = lerp(f->from[i], p[i], s);
    } else memcpy(f->pose, p, sizeof p);
    fkin_apply(&f->kin, f->pose, f->vx * f->face, dt, kp);
    fskel_solve(&f->rig, kp, !m->noground, &f->sk);
    f->flash = fmax2(0, f->flash - dt * 6);
    f->shown_hp = fapproach(f->shown_hp, f->hp, fmul(fmul(f->def->hp, FIX(0.6)), dt));
}

/* ---- combat ---- */

static int hit_test(const Fighter *a, const Fighter *d, int part, fix reach, FPt *where, int *zone)
{
    FPt pts[8];
    int n = 0, i, k;
    if (part == FP_WEAPON || part == FP_OFFHAND || part == FP_SHIELD) {
        /* points along the blade: its outer 60% (a long weapon's shaft from 15%) */
        fix len = fhypot(a->sk.tip[part].x - a->sk.pivot[part].x, a->sk.tip[part].y - a->sk.pivot[part].y);
        int np = (int)clampl(FINT(len) / 20, 4, 8);
        fix s0 = len > FIX(100) ? FIX(0.15) : FIX(0.4);
        for (k = 0; k < np; ++k) {
            fix s = s0 + (FONE - s0) * (fix)k / (fix)(np - 1);
            FPt q;
            q.x = lerp(a->sk.pivot[part].x, a->sk.tip[part].x, s);
            q.y = lerp(a->sk.pivot[part].y, a->sk.tip[part].y, s);
            pts[n++] = world(a, q);
        }
    } else pts[n++] = world(a, a->sk.tip[part]);
    for (i = 0; i < FP_WEAPON; ++i) {
        const FPart *p = &d->rig.part[i];
        FPt c;
        fix rr;
        if (p->hidden || p->hurt <= 0) continue;
        if (i == FP_HEAD && d->headless) continue;
        c.x = (d->sk.pivot[i].x + d->sk.tip[i].x) / 2;
        c.y = (d->sk.pivot[i].y + d->sk.tip[i].y) / 2;
        c = world(d, c);
        rr = reach + fmul(p->hurt, d->rig.scale);
        for (k = 0; k < n; ++k) {
            fix dx = pts[k].x - c.x, dy = pts[k].y - c.y;
            if (fabsx(dx) >= rr || fabsx(dy) >= rr) continue;
            if (fmul(dx, dx) + fmul(dy, dy) < fmul(rr, rr)) {
                where->x = (pts[k].x + c.x) / 2;
                where->y = (pts[k].y + c.y) / 2;
                *zone = (i == FP_HEAD || i == FP_TORSO) ? FH_HIGH : i == FP_PELVIS ? FH_MID : FH_LOW;
                return 1;
            }
        }
    }
    return 0;
}

static void end_round(int winner);

static void behead(Fighter *d, int dir)
{
    FPt h = world(d, d->sk.pivot[FP_HEAD]);
    d->headless = 1;
    d->hx = h.x; d->hy = h.y;
    d->hvx = dir * rng_range(FIX(110), FIX(160));
    d->hvy = FIX(300);
    d->hrot = d->sk.rot[FP_HEAD];
    d->hrotv = -dir * FIX(11);
    d->neck_t = FIX(2.2);
    burst(h.x, h.y, 30, FIX(260), 0, rgb15(255, 230, 120), rgb15(160, 255, 80));
    sfx_at(SFX_EXPLODE, FIX(0.6));
}

static void resolve_hit(Fighter *a, Fighter *d, const FMove *m, FPt at, int zone)
{
    static const fix k_dmg_to_player[3] = {FIX(0.65), FONE, FIX(1.2)};
    int dir = a->x < d->x ? 1 : -1;
    int is_player_def = d == &F[0] && !autoplay;
    int standing_block, low_block;
    fix dmg;
    NCPix c2;
    /* parry */
    if (d->state == ST_MOVE && cur_move(d)->height == FH_PARRY && cur_move(d)->nwin &&
        d->t >= cur_move(d)->win0[0] && d->t <= cur_move(d)->win1[0]) {
        a->state = ST_STAGGER;
        a->timer = FIX(0.65);
        a->vx = -dir * FIX(90);
        set_anim(a, anim(a, A_STAGGER), 1);
        fkin_recoil(&a->kin, FIX(20));
        d->state = ST_FREE;
        hitstop = FIX(0.13);
        shake = fmax2(shake, FIX(2.5));
        burst(at.x, at.y, 22, FIX(240), -dir, rgb15(255, 255, 220), sword ? rgb15(255, 190, 60) : rgb15(160, 220, 255));
        sfx_at(sword ? SFX_SWORD_CLASH : SFX_BLOCK, FIX(0.9));
        if (d == &F[0]) g_session.score += 150;
        return;
    }
    /* block */
    standing_block = d->blocking == 1 && (m->height == FH_HIGH || m->height == FH_MID || m->height == FH_OVERHEAD);
    low_block = d->blocking == 2 && (m->height == FH_LOW || m->height == FH_MID);
    if ((d->state == ST_FREE || d->state == ST_BLOCKSTUN) && d->y <= 0 && (standing_block || low_block)) {
        d->state = ST_BLOCKSTUN;
        d->timer = fmul(m->stun, FIX(0.55));
        d->vx = dir * fmul(m->push, FIX(0.8));
        set_anim(d, anim(d, low_block ? A_BLOCK_LOW : A_BLOCK), 0);
        fkin_hit(&d->kin, fmul(m->damage, FIX(0.35)), low_block);
        fkin_recoil(&a->kin, m->damage);
        if (ff.chip > 0) d->hp = fmax2(FONE, d->hp - fmul(fmul(m->damage, a->def->power), ff.chip));
        hitstop = FIX(0.05);
        burst(at.x, at.y, sword ? 12 : 6, FIX(160), -dir, rgb15(255, 240, 200), sword ? rgb15(255, 170, 60) : rgb15(200, 220, 255));
        sfx_at(sword ? SFX_SWORD_CLASH : SFX_BLOCK, FIX(0.7));
        if (d->x <= d->rig.body + FIX(20) || d->x >= ff.arena_w - d->rig.body - FIX(20)) a->vx = -dir * fmul(m->push, FIX(0.6));
        return;
    }
    /* clean hit */
    dmg = fmul(m->damage, a->def->power);
    if (is_player_def) dmg = fmul(dmg, k_dmg_to_player[diff()]);
    d->hp -= dmg;
    d->flash = FONE;
    fkin_hit(&d->kin, dmg, zone == FH_LOW || m->height == FH_LOW);
    fkin_recoil(&a->kin, fmul(dmg, FIX(0.6)));
    hitstop = FIX(0.06) + fmul(dmg, FIX(0.004));
    shake = fmax2(shake, FIX(1.5) + dmg / 4);
    c2 = sword ? rgb15(255, 150, 40) : rgb15(255, 255, 255);
    if (d->def->behead) c2 = rgb15(150, 255, 70);
    burst(at.x, at.y, 10 + (int)FINT(dmg), FIX(200) + dmg * 8, dir, rgb15(255, 230, 140), c2);
    sfx_at(m->sfx_hit >= 0 ? m->sfx_hit : (sword ? SFX_SWORD_CLASH : SFX_PUNCH), FIX(0.9));
    if (dmg >= FIX(10)) sfx_at(SFX_HURT, FIX(0.6));
    if (a == &F[0]) g_session.score += FINT(dmg * 10);
    if (d->hp <= 0) {
        int decisive = a->wins + 1 >= ff.rounds;
        d->hp = 0;
        d->state = ST_KO;
        d->vx = dir * (m->push + FIX(60));
        d->vy = FIX(160);
        d->y = fmax2(d->y, FIX(0.5));
        set_anim(d, anim(d, A_KO), 1);
        sfx_at(SFX_DIE, FIX(0.9));
        slowmo = FIX(0.9);
        if (d->def->behead && decisive && m->height != FH_LOW) behead(d, dir);
        end_round(a == &F[0] ? 0 : 1);
        return;
    }
    if (m->knockdown || d->y > 0 || d->state == ST_AIR) {
        d->state = ST_FALL;
        d->timer = FIX(0.9);
        d->vx = dir * m->push;
        d->vy = FIX(200);
        d->y = fmax2(d->y, FIX(0.5));
        set_anim(d, anim(d, A_FALL), 1);
        return;
    }
    d->state = ST_HIT;
    d->timer = m->stun;
    d->vx = dir * m->push;
    set_anim(d, anim(d, zone == FH_LOW || m->height == FH_LOW ? A_HURT_LOW : A_HURT), 1);
}

static void check_hits(Fighter *a, Fighter *d)
{
    const FMove *m;
    int w;
    if (a->state != ST_MOVE) return;
    m = cur_move(a);
    if (m->hitpart < 0) return;
    if (d->state == ST_FALL || d->state == ST_GETUP || d->state == ST_KO) return;
    for (w = 0; w < m->nwin; ++w) {
        FPt at;
        int zone, part;
        fix rr;
        if (a->hit_mask & (1 << w)) continue;
        if (a->t < m->win0[w] || a->t > m->win1[w]) continue;
        part = fmove_hitpart(m, w, &rr);
        if (part < 0) continue;
        if (hit_test(a, d, part, fmul(rr, a->rig.scale), &at, &zone)) {
            a->hit_mask |= 1 << w;
            resolve_hit(a, d, m, at, zone);
        }
    }
}

/* attacks that meet in mid-swing clash (swords) */
static void check_clash(void)
{
    Fighter *a = &F[0], *b = &F[1];
    const FMove *ma, *mb;
    FPt ta, tb, pa, pb, m1, m2, c;
    fix dx, dy;
    int i;
    if (!sword || a->state != ST_MOVE || b->state != ST_MOVE) return;
    ma = cur_move(a); mb = cur_move(b);
    if (ma->hitpart != FP_WEAPON || mb->hitpart != FP_WEAPON || !ma->nwin || !mb->nwin) return;
    if (a->t < ma->win0[0] || a->t > ma->win1[ma->nwin - 1] || b->t < mb->win0[0] || b->t > mb->win1[mb->nwin - 1]) return;
    ta = world(a, a->sk.tip[FP_WEAPON]); tb = world(b, b->sk.tip[FP_WEAPON]);
    pa = world(a, a->sk.pivot[FP_WEAPON]); pb = world(b, b->sk.pivot[FP_WEAPON]);
    m1.x = (ta.x + pa.x) / 2; m1.y = (ta.y + pa.y) / 2;
    m2.x = (tb.x + pb.x) / 2; m2.y = (tb.y + pb.y) / 2;
    dx = m1.x - m2.x; dy = m1.y - m2.y;
    if (fabsx(dx) > FIX(30) || fabsx(dy) > FIX(30) || fmul(dx, dx) + fmul(dy, dy) > FIX(900)) return;
    for (i = 0; i < 2; ++i) {
        Fighter *f = &F[i];
        f->state = ST_STAGGER;
        f->timer = FIX(0.3);
        f->vx = (f->x < F[1 - i].x ? -1 : 1) * FIX(110);
        set_anim(f, anim(f, A_STAGGER), 1);
    }
    c.x = (m1.x + m2.x) / 2; c.y = (m1.y + m2.y) / 2;
    burst(c.x, c.y, 26, FIX(280), 0, rgb15(255, 255, 230), rgb15(255, 180, 60));
    sfx_at(SFX_SWORD_CLASH, FONE);
    hitstop = FIX(0.1);
    shake = FIX(3);
}

static void push_apart(void)
{
    Fighter *a = &F[0], *b = &F[1];
    fix need, dx, over, lo_a, hi_a, lo_b, hi_b;
    int s;
    if (a->state == ST_KO || b->state == ST_KO) return;
    if (fabsx(a->y - b->y) > FIX(60)) return;
    need = a->rig.body + b->rig.body;
    dx = b->x - a->x;
    if (fabsx(dx) >= need) return;
    s = dx >= 0 ? 1 : -1;
    over = need - fabsx(dx);
    lo_a = a->rig.body + FIX(18); hi_a = ff.arena_w - a->rig.body - FIX(18);
    lo_b = b->rig.body + FIX(18); hi_b = ff.arena_w - b->rig.body - FIX(18);
    a->x -= s * over / 2;
    b->x += s * over / 2;
    if (a->x < lo_a) { b->x += lo_a - a->x; a->x = lo_a; }
    if (a->x > hi_a) { b->x -= a->x - hi_a; a->x = hi_a; }
    if (b->x < lo_b) { a->x += lo_b - b->x; b->x = lo_b; }
    if (b->x > hi_b) { a->x -= b->x - hi_b; b->x = hi_b; }
}

/* ---- rounds ---- */

static void end_round(int winner)
{
    phase = PH_KO;
    phase_t = 0;
    ko_winner = winner;
    if (winner >= 0) F[winner].wins++;
    strcpy(banner_s, winner < 0 ? T("fight.draw", "DRAW") : ff.ko_text[0] ? ff.ko_text : T("fight.ko", "K.O."));
    nc_log("fight round %ld -> %s (hp %ld / %ld, %lds left)", (long)round_no, winner < 0 ? "draw" : F[winner].def->name,
           (long)FINT(F[0].hp), (long)FINT(F[1].hp), (long)FINT(clock_t_));
}

static void time_over(void)
{
    fix a = fdiv(F[0].hp, F[0].def->hp), b = fdiv(F[1].hp, F[1].def->hp);
    end_round(fabsx(a - b) < FIX(0.005) ? -1 : (a > b ? 0 : 1));
    strcpy(banner_s, T("fight.time", "TIME"));
}

static void update_head(Fighter *f, fix dt)
{
    if (!f->headless) return;
    f->hx += fmul(f->hvx, dt);
    f->hy += fmul(f->hvy, dt);
    f->hvy -= fmul(GRAVITY, dt);
    f->hrot += fmul(f->hrotv, dt);
    if (f->hy < FIX(10) && f->hvy < 0) {
        f->hy = FIX(10);
        if (f->hvy < FIX(-60)) {
            f->hvy = fmul(-f->hvy, FIX(0.55));
            sfx_at(SFX_HIT, FIX(0.6));
            burst(f->hx, FIX(4), 6, FIX(120), 0, rgb15(255, 220, 120), rgb15(160, 255, 80));
        } else f->hvy = 0;
        f->hvx = fmul(f->hvx, FIX(0.7));
        f->hrotv = fmul(f->hrotv, FIX(0.6));
    }
    if (f->hx < FIX(10) || f->hx > ff.arena_w - FIX(10)) f->hvx = fmul(-f->hvx, FIX(0.6));
    if (f->hvy == 0) f->hrotv = fapproach(f->hrotv, 0, dt * 6);
    if (f->neck_t > 0) {
        FPt n = world(f, f->sk.pivot[FP_HEAD]);
        f->neck_t -= dt;
        if (rng_unit() < FIX(0.7))
            spawn(n.x, n.y, rng_range(FIX(-60), FIX(60)), rng_range(FIX(60), FIX(220)), rng_range(FIX(0.2), FIX(0.5)),
                  rng_unit() < FIX(0.5) ? rgb15(255, 230, 120) : rgb15(150, 255, 70), 0);
        if (rng_unit() < FIX(0.15))
            spawn(n.x, n.y + FIX(4), rng_range(FIX(-15), FIX(15)), rng_range(FIX(20), FIX(50)), FONE, rgb15(60, 64, 70), 1);
    }
}

static void update_particles(fix dt)
{
    int i, j = 0;
    for (i = 0; i < nparts; ++i) {
        Particle *p = &parts[i];
        p->life -= dt;
        if (p->life <= 0) continue;
        p->x += fmul(p->vx, dt);
        p->y += fmul(p->vy, dt);
        if (p->kind == 0) {
            p->vy -= fmul(fmul(GRAVITY, FIX(0.6)), dt);
            if (p->y < 0) { p->y = 0; p->vy = fmul(-p->vy, FIX(0.4)); p->vx = fmul(p->vx, FIX(0.6)); }
        } else p->vx = fmul(p->vx, FIX(0.96));
        parts[j++] = *p;
    }
    nparts = j;
}

static int fight_step(const Input *in)
{
    fix dt = STEP, sdt = STEP, mid, target;
    Ctl ctl[2];
    int i;
    if (in->pressed[K_ESC]) return MODE_QUIT;
    if (result != MODE_RUNNING) return result;
    time_ += dt;
    phase_t += dt;
    if (slowmo > 0) { slowmo -= dt; sdt = fmul(dt, FIX(0.3)); }
    shake = fmax2(0, shake - dt * 14);

    for (i = 0; i < 2; ++i) {
        Fighter *f = &F[i];
        if (f->is_ai) ai_ctl(f, &F[1 - i], sdt, &ctl[i]);
        else player_ctl(f, in, &ctl[i]);
        if (phase != PH_FIGHT) memset(&ctl[i], 0, sizeof ctl[i]);
    }

    switch (phase) {
    case PH_INTRO:
        if (phase_t > (round_no == 1 ? FIX(2.2) : FIX(1.6))) {
            phase = PH_FIGHT;
            phase_t = 0;
            for (i = 0; i < 2; ++i) F[i].state = ST_FREE;
        }
        break;
    case PH_FIGHT:
        clock_t_ -= dt;
        if (clock_t_ <= 0) { clock_t_ = 0; time_over(); }
        break;
    case PH_KO:
        if (phase_t > FIX(1.3) && ko_winner >= 0) {
            Fighter *w = &F[ko_winner];
            if (w->state != ST_WIN && w->y <= 0 && (w->state == ST_FREE || w->state == ST_LAND || w->state == ST_MOVE ||
                                                    w->state == ST_HIT || w->state == ST_BLOCKSTUN || w->state == ST_STAGGER)) {
                w->state = ST_WIN;
                w->vx = 0;
                set_anim(w, anim(w, A_VICTORY), 1);
            }
        }
        if (phase_t > FIX(3.4)) {
            if (F[0].wins >= ff.rounds) {
                phase = PH_MATCH_WON; phase_t = 0;
                g_session.score += 1000;
                sprintf(banner_s, "%s %s", F[0].def->name, T("fight.wins", "WINS"));
            } else if (F[1].wins >= ff.rounds) {
                phase = PH_MATCH_LOST; phase_t = 0;
                g_session.lives--;
                strcpy(banner_s, g_session.lives > 0 ? T("fight.defeated", "DEFEATED") : T("fight.lost", "THE DUEL IS LOST"));
            } else {
                round_no++;
                start_round();
            }
        }
        break;
    case PH_MATCH_WON:
        if (phase_t > FIX(2.6)) {
            if (ff.flag[0]) nc_log("fight flag %s", ff.flag);
            nc_log("fight match won by %s", F[0].def->name);
            return result = MODE_WON;
        }
        break;
    case PH_MATCH_LOST:
        if (phase_t > FIX(2.6)) {
            nc_log("fight match won by %s", F[1].def->name);
            if (g_session.lives <= 0) return result = MODE_LOST;
            start_match();
        }
        break;
    }

    if (hitstop > 0) {
        hitstop -= dt;
    } else {
        for (i = 0; i < 2; ++i) fighter_think(&F[i], &F[1 - i], &ctl[i], sdt);
        for (i = 0; i < 2; ++i) fighter_physics(&F[i], sdt);
        push_apart();
        keep_together();
        for (i = 0; i < 2; ++i) fighter_animate(&F[i], sdt);
        if (phase == PH_FIGHT) {
            check_clash();
            check_hits(&F[0], &F[1]);
            if (phase == PH_FIGHT) check_hits(&F[1], &F[0]);
        }
        for (i = 0; i < 2; ++i) update_head(&F[i], sdt);
    }
    update_particles(sdt);
    mid = (F[0].x + F[1].x) / 2;
    target = fclamp(mid - VIEW_W / 2, 0, fmax2(0, ff.arena_w - VIEW_W));
    cam_x = fapproach(cam_x, target, fmul(fmax2(FIX(60), fabsx(target - cam_x) * 6), dt));
    return MODE_RUNNING;
}

/* one 1/50 s frame: one or two of the duel's 1/60 s steps (a press counts in the first) */
static int fight_update(const Input *in)
{
    Input quiet;
    int r = MODE_RUNNING, first = 1;
    sub_acc += 6;
    while (sub_acc >= 5 && r == MODE_RUNNING) {
        sub_acc -= 5;
        if (first) r = fight_step(in);
        else {
            quiet = *in;
            memset(quiet.pressed, 0, sizeof quiet.pressed);
            r = fight_step(&quiet);
        }
        first = 0;
    }
    return r;
}

/* ---- drawing ---- */

static fix floor_sy(void) { return FIX(SCREEN_H) - fmul(ff.floor_h, ZOOM); }

static void draw_shadow(fix sx, fix sy, fix w)
{
    static const fix row[7] = {FIX(0.6614), FIX(0.8660), FIX(0.9682), FONE, FIX(0.9682), FIX(0.8660), FIX(0.6614)};
    int k;
    for (k = 0; k < 7; ++k) {
        long hw = FINT(fmul(w, row[k]));
        if (hw > 0) cel_rect(FINT(sx) - hw, FINT(sy) + k - 3, hw * 2, 1, 1, PX_DARK(6));
    }
}

static void draw_part(Spr *s, fix px, fix py, fix rot, int face, unsigned long pixc)
{
    fix co = fcos_fine(rot), si = fsin_fine(rot);
    cel_spr_axes(s, px, py, face * co, -si, face * si, co, pixc);
}

static void draw_fighter(const Fighter *f, fix camx, fix fy, fix shx, fix shy)
{
    fix ox = fmul(f->x - camx, ZOOM) + shx, oy = fy - fmul(f->y, ZOOM) + shy;
    unsigned long pixc = PX_OPAQUE;
    int k;
    if (f->flash > FIX(0.25) || (f->state == ST_STAGGER && (FINT(time_ * 20) & 1))) pixc = PX_DOUBLE;
    for (k = 0; k < FP_COUNT; ++k) {
        int i = fp_draw_order[k];
        Spr *s = f->rig.spr[i];
        if (!s || f->rig.part[i].hidden || (f->headless && i == FP_HEAD)) continue;
        draw_part(s, ox + f->face * fmul(f->sk.pivot[i].x, ZOOM), oy - fmul(f->sk.pivot[i].y, ZOOM), f->sk.rot[i], f->face, pixc);
    }
    if (f->headless && f->rig.spr[FP_HEAD])
        draw_part(f->rig.spr[FP_HEAD], fmul(f->hx - camx, ZOOM) + shx, fy - fmul(f->hy, ZOOM) + shy, f->hrot, f->face, PX_OPAQUE);
}

static void draw_bar(long x, long y, long w, fix frac, fix shown, int right)
{
    long fw = FINT(w * fclamp(frac, 0, FONE)), sw = FINT(w * fclamp(shown, 0, FONE));
    NCPix c = frac > FIX(0.5) ? rgb15(250, 210, 60) : frac > FIX(0.25) ? rgb15(250, 140, 40) : rgb15(235, 60, 40);
    cel_rect(x - 1, y - 1, w + 2, 8, rgb15(220, 220, 230), PX_OPAQUE);
    cel_rect(x, y, w, 6, rgb15(10, 10, 16), PX_OPAQUE);
    if (right) {
        cel_rect(x + w - sw, y, sw, 6, rgb15(200, 40, 30), PX_OPAQUE);
        cel_rect(x + w - fw, y, fw, 6, c, PX_OPAQUE);
        cel_rect(x + w - fw, y, fw, 2, rgb15(255, 255, 255), PX_HALF);
    } else {
        cel_rect(x, y, sw, 6, rgb15(200, 40, 30), PX_OPAQUE);
        cel_rect(x, y, fw, 6, c, PX_OPAQUE);
        cel_rect(x, y, fw, 2, rgb15(255, 255, 255), PX_HALF);
    }
}

#define BAR_W 104

static void draw_hud(void)
{
    char t[8];
    int i, k;
    for (i = 0; i < 2; ++i) {
        const Fighter *f = &F[i];
        int right = i == 1;
        long px = right ? SCREEN_W - 32 : 4, bx = right ? SCREEN_W - 36 - BAR_W : 36, tw;
        if (portrait[i].pix) {
            cel_rect(px - 1, 3, portrait[i].w + 2, portrait[i].h + 2, rgb15(10, 10, 16), PX_OPAQUE);
            cel_spr(&portrait[i], px, 4, PX_OPAQUE);
        }
        draw_bar(bx, 8, BAR_W, fdiv(f->hp, f->def->hp), fdiv(f->shown_hp, f->def->hp), right);
        tw = text_width(f->def->name);
        hud_text(right ? bx + BAR_W - tw : bx, 17, f->def->name, rgb15(240, 240, 250));
        for (k = 0; k < ff.rounds; ++k) {
            long cx = right ? bx + BAR_W - 7 - k * 10 : bx + k * 10;
            cel_rect(cx, 27, 7, 5, rgb15(10, 10, 16), PX_OPAQUE);
            cel_rect(cx + 1, 28, 5, 3, k < f->wins ? rgb15(255, 200, 60) : rgb15(50, 50, 60), PX_OPAQUE);
        }
    }
    sprintf(t, "%ld", (long)FINT(clock_t_ + FONE - 1));
    cel_rect(SCREEN_W / 2 - 18, 4, 36, 21, 1, PX_DARK(4));
    hud_text_big(SCREEN_W / 2 - text_width(t), 7, t, clock_t_ < FIX(10) ? rgb15(255, 90, 60) : rgb15(255, 240, 200), 2);
}

static void banner(long y, const char *s, int scale, NCPix c)
{
    while (scale > 1 && text_width(s) * scale > SCREEN_W - 8) scale--;
    hud_text_big_center(y, s, c, scale);
}

static void fight_draw(void)
{
    fix shx = 0, shy = 0, camx = cam_x, fy = floor_sy();
    int i, top, drawn = 0;
    if (shake > 0) { shx = rng_range(-shake, shake); shy = fmul(rng_range(-shake, shake), FIX(0.6)); }
    if (!layer_img[0].pix) cel_rect(0, 0, SCREEN_W, SCREEN_H, rgb15(20, 24, 22), PX_OPAQUE);
    for (i = 0; i < ff.nlayers; ++i) {
        Spr *img = &layer_img[i];
        long sx, dy;
        if (!img->pix) continue;
        sx = FINT(fmul(fmul(camx, ff.layer[i].factor), ZOOM) - shx);
        dy = SCREEN_H - FINT(fmul(ff.layer[i].y, ZOOM) + shy) - img->h;
        cel_spr(img, -sx, dy, PX_OPAQUE);
    }
    for (i = 0; i < 2; ++i) {
        const Fighter *f = &F[i];
        fix w = fmul(fmul(fmul(f->rig.body, FIX(1.3)), fclamp(FONE - f->y / 260, FIX(0.4), FONE)), ZOOM);
        draw_shadow(fmul(f->x - camx, ZOOM) + shx, fy + shy, w);
        if (f->headless) draw_shadow(fmul(f->hx - camx, ZOOM) + shx, fy + shy, FIX(7));
    }
    top = F[1].state == ST_MOVE && F[0].state != ST_MOVE ? 1 : 0;     /* the attacker on top */
    draw_fighter(&F[1 - top], camx, fy, shx, shy);
    draw_fighter(&F[top], camx, fy, shx, shy);
    for (i = 0; i < nparts && drawn < 120; ++i) {
        const Particle *p = &parts[i];
        long sx = FINT(fmul(p->x - camx, ZOOM) + shx), sy = FINT(fy - fmul(p->y, ZOOM) + shy);
        if (sx < -8 || sx > SCREEN_W + 8 || sy < -8 || sy > SCREEN_H) continue;
        if (p->kind == 0) cel_rect(sx - 1, sy - 1, 2, 2, p->c, p->life * 3 > p->max ? PX_OPAQUE : PX_HALF);
        else {
            long r = 3 + FINT(fdiv(p->max - p->life, p->max) * 6);
            cel_rect(sx - r, sy - r / 2, r * 2, r, p->c, PX_HALF);
        }
        drawn++;
    }
    draw_hud();
    if (phase == PH_INTRO) {
        fix t1 = round_no == 1 ? FIX(1.5) : FONE;
        if (phase_t > FIX(0.3) && phase_t < t1) {
            char s[24];
            sprintf(s, "%s %ld", T("fight.round", "ROUND"), (long)round_no);
            banner(55, s, 3, rgb15(255, 230, 160));
            if (round_no == 1) {
                hud_text_center(85, ff.title, rgb15(220, 220, 230));
                hud_text_center(SCREEN_H - 34, T("fight.pad_hint", "A STRIKE  B SPECIAL  AWAY: BLOCK"), rgb15(255, 210, 100));
            }
        } else if (phase_t >= t1) banner(55, T("fight.fight", "FIGHT!"), 4, rgb15(255, 120, 60));
    } else if (phase == PH_FIGHT && phase_t < FIX(0.5)) {
        banner(55, T("fight.fight", "FIGHT!"), 4, rgb15(255, 120, 60));
    } else if (phase == PH_KO && phase_t > FIX(0.2)) {
        banner(55, banner_s, 4, rgb15(255, 80, 50));
        if (phase_t > FIX(1.4) && ko_winner >= 0) {
            char s[64];
            sprintf(s, "%s %s", F[ko_winner].def->name, T("fight.takes_round", "TAKES THE ROUND"));
            hud_text_center(89, s, rgb15(240, 240, 250));
        }
    } else if (phase == PH_MATCH_WON) {
        banner(55, banner_s, 3, rgb15(255, 220, 90));
    } else if (phase == PH_MATCH_LOST) {
        banner(55, banner_s, 3, rgb15(255, 80, 60));
        if (g_session.lives > 0) hud_text_center(89, T("fight.again", "THE DUEL BEGINS AGAIN"), rgb15(230, 230, 240));
    }
}

const Mode MODE_FIGHT = { "fight", fight_enter, fight_update, fight_draw, fight_leave };
