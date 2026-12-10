/*
 * Paper-doll fighters (the engine's src/doll.c): rigs, move sets, fight files, the skeleton
 * solver and the kinetics over it, in 16.16 fixed point. See doll.h.
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "doll.h"

static const char *const fp_names[FP_COUNT] = {
    "pelvis", "torso", "head", "arm_b", "fore_b", "thigh_b", "shin_b",
    "arm_f", "fore_f", "thigh_f", "shin_f", "weapon", "shield", "offhand", "tail"};
static const char *const fv_names[FV_COUNT] = {
    "rx", "ry", "rot", "pelvis", "torso", "head", "arm_b", "fore_b", "thigh_b", "shin_b",
    "arm_f", "fore_f", "thigh_f", "shin_f", "weapon", "shield", "offhand", "tail"};
const int fp_parent[FP_COUNT] = {-1, FP_PELVIS, FP_TORSO, FP_TORSO, FP_ARM_B, FP_PELVIS, FP_THIGH_B,
                                 FP_TORSO, FP_ARM_F, FP_PELVIS, FP_THIGH_F, FP_FORE_F,
                                 FP_FORE_B, FP_FORE_B, FP_PELVIS};
/* back limbs behind the body; each forearm and shin behind its upper arm or thigh */
const int fp_draw_order[FP_COUNT] = {FP_TAIL, FP_OFFHAND, FP_FORE_B, FP_ARM_B, FP_SHIN_B, FP_THIGH_B, FP_PELVIS,
                                     FP_SHIN_F, FP_THIGH_F, FP_TORSO, FP_HEAD, FP_SHIELD, FP_WEAPON, FP_FORE_F, FP_ARM_F};
static const char *const fin_names[FIN_COUNT] = {"none", "fire", "fire_down", "fire_fwd", "fire_back", "fire_up", "bomb", "air_fire"};
static const char *const fh_names[FH_COUNT] = {"none", "high", "mid", "low", "overhead", "parry"};

#define DEG FIX(0.01745329)
#define PI_F FIX(3.1415927)

/* ---- helpers ---- */

/* whitespace tokens, '#' starts a comment (the line is cut up in place) */
static int fsplit(char *p, char **tok, int max)
{
    int n = 0;
    while (*p && n < max) {
        while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') ++p;
        if (!*p || *p == '#') break;
        tok[n++] = p;
        while (*p && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n') ++p;
        if (*p) *p++ = 0;
    }
    return n;
}

static int name_index(const char *const *names, int n, const char *s)
{
    int i;
    for (i = 0; i < n; ++i)
        if (!strcmp(names[i], s)) return i;
    return -1;
}

static void copy_str(char *dst, int n, const char *src)
{
    strncpy(dst, src, n - 1);
    dst[n - 1] = 0;
}

/* the rest of a line after the keyword (names may contain spaces) */
static void rest_of(char *dst, int n, char **tok, int ntok, int from)
{
    int i;
    dst[0] = 0;
    for (i = from; i < ntok; ++i) {
        if ((int)(strlen(dst) + strlen(tok[i]) + 2) >= n) break;
        if (i > from) strcat(dst, " ");
        strcat(dst, tok[i]);
    }
}

static const struct { const char *name; int id; } sfx_names[] = {
    {"punch", SFX_PUNCH}, {"kick", SFX_KICK}, {"block", SFX_BLOCK}, {"swing", SFX_SWORD_SWING},
    {"clash", SFX_SWORD_CLASH}, {"hurt", SFX_HURT}, {"die", SFX_DIE}, {"whoosh", SFX_WHOOSH},
    {"jump", SFX_JUMP}, {"land", SFX_LAND}, {"hit", SFX_HIT}, {"explode", SFX_EXPLODE},
};

static int sfx_by_name(const char *s)
{
    unsigned i;
    for (i = 0; i < sizeof sfx_names / sizeof sfx_names[0]; ++i)
        if (!strcmp(sfx_names[i].name, s)) return sfx_names[i].id;
    return -1;
}

static char *load_text(const char *rel, long *len)
{
    char path[96];
    sprintf(path, "data/%s", rel);
    return (char *)load_file(path, len);
}

/* ---- rigs ---- */

static void rig_compute_rest(FRig *rig)
{
    int i;
    for (i = 0; i < FP_COUNT; ++i) {
        FPart *p = &rig->part[i];
        fix dx = p->tx - p->px, dy = -(p->ty - p->py);
        fix img = (fabsx(dx) > 8 || fabsx(dy) > 8) ? fatan2(dy, dx) : -PI_F / 2;
        fix canon = (i == FP_PELVIS || i == FP_TORSO || i == FP_HEAD) ? PI_F / 2 : -PI_F / 2;
        if (i == FP_TAIL) canon = PI_F;
        p->rest = canon - img;
    }
}

int frig_load(FRig *rig, const char *rel)
{
    char line[256], *tok[24], pak[64], stem[32];
    const char *cur, *end, *slash, *dot;
    char *buf;
    long len;
    int i, n;
    memset(rig, 0, sizeof *rig);
    rig->scale = FONE;
    rig->foot = FIX(4);
    rig->body = FIX(16);
    for (i = 0; i < FP_COUNT; ++i) rig->part[i].hidden = 1;
    buf = load_text(rel, &len);
    if (!buf) { nc_log("fight: rig %s missing", rel); return 0; }
    cur = buf;
    end = buf + len;
    while (next_line(&cur, end, line, sizeof line)) {
        n = fsplit(line, tok, 24);
        if (!n) continue;
        if (!strcmp(tok[0], "scale") && n >= 2) rig->scale = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "foot") && n >= 2) rig->foot = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "body") && n >= 2) rig->body = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "part") && n >= 8) {
            int id = name_index(fp_names, FP_COUNT, tok[1]), k;
            FPart *p;
            if (id < 0) continue;
            p = &rig->part[id];
            p->px = parse_fix(tok[4]); p->py = parse_fix(tok[5]);
            p->tx = parse_fix(tok[6]); p->ty = parse_fix(tok[7]);
            p->hidden = 0;
            for (k = 8; k < n; ++k) {
                if (!strcmp(tok[k], "span") && k + 2 < n) k += 2;
                else if (!strcmp(tok[k], "aux") && k + 2 < n) { p->ax = parse_fix(tok[k + 1]); p->ay = parse_fix(tok[k + 2]); p->has_aux = 1; k += 2; }
                else if (!strcmp(tok[k], "hurt") && k + 1 < n) p->hurt = parse_fix(tok[++k]);
                else if (!strcmp(tok[k], "shade") && k + 1 < n) ++k;     /* baked into the cel */
                else if (!strcmp(tok[k], "hidden")) p->hidden = 1;
            }
        }
    }
    free_file(buf);
    rig_compute_rest(rig);
    /* the cels: fight/<rig name>.pak */
    slash = strrchr(rel, '/');
    slash = slash ? slash + 1 : rel;
    dot = strrchr(slash, '.');
    n = dot ? (int)(dot - slash) : (int)strlen(slash);
    if (n > 31) n = 31;
    memcpy(stem, slash, n);
    stem[n] = 0;
    sprintf(pak, "fight/%s.pak", stem);
    if (!pak_load(&rig->pak, pak)) { nc_log("fight: %s missing", pak); return 0; }
    for (i = 0; i < FP_COUNT; ++i) rig->spr[i] = rig->part[i].hidden ? 0 : pak_get(&rig->pak, fp_names[i]);
    return 1;
}

void frig_free(FRig *rig)
{
    pak_free(&rig->pak);
    memset(rig->spr, 0, sizeof rig->spr);
}

/* ---- skeleton ---- */

static FPt xform(const FPart *p, FPt pw, fix co, fix si, fix scale, fix lx, fix ly)
{
    fix x = fmul(lx - p->px, scale), y = -fmul(ly - p->py, scale);
    FPt r;
    r.x = pw.x + fmul(x, co) - fmul(y, si);
    r.y = pw.y + fmul(x, si) + fmul(y, co);
    return r;
}

void fskel_solve(const FRig *rig, const fix *pose, int ground, FSkel *s)
{
    fix sc = rig->scale, co[FP_COUNT], si[FP_COUNT], shift, low;
    int i;
    for (i = 0; i < FP_COUNT; ++i) {
        const FPart *p = &rig->part[i];
        int par = fp_parent[i];
        fix rel = fmul(pose[FV_PART0 + i], DEG);
        if (par < 0) {
            s->pivot[i].x = pose[FV_RX];
            s->pivot[i].y = FIX(200);
            s->ang[i] = fmul(pose[FV_ROT], DEG) + rel;
        } else {
            const FPart *pp = &rig->part[par];
            if (i == FP_TAIL)
                s->pivot[i] = s->pivot[par];
            else if (i == FP_TORSO || i == FP_HEAD || i == FP_FORE_B || i == FP_FORE_F || i == FP_SHIN_B || i == FP_SHIN_F ||
                     i == FP_WEAPON || i == FP_SHIELD || i == FP_OFFHAND)
                s->pivot[i] = xform(pp, s->pivot[par], co[par], si[par], sc, pp->tx, pp->ty);
            else if (pp->has_aux)
                s->pivot[i] = xform(pp, s->pivot[par], co[par], si[par], sc, pp->ax, pp->ay);     /* shoulders, hips */
            else
                s->pivot[i] = s->pivot[par];
            s->ang[i] = s->ang[par] + rel;
        }
        s->rot[i] = s->ang[i] + p->rest;
        co[i] = fcos_fine(s->rot[i]);
        si[i] = fsin_fine(s->rot[i]);
        s->tip[i] = xform(p, s->pivot[i], co[i], si[i], sc, p->tx, p->ty);
    }
    shift = pose[FV_RY];
    if (ground) {
        low = FIX(30000);
        for (i = 0; i < FP_WEAPON; ++i) {
            const FPart *p = &rig->part[i];
            fix m;
            if (p->hidden) continue;
            m = s->pivot[i].y < s->tip[i].y ? s->pivot[i].y : s->tip[i].y;
            m -= (i == FP_SHIN_B || i == FP_SHIN_F) ? fmul(rig->foot, sc) : fmul(fmul(p->hurt, sc), FIX(0.6));
            if (m < low) low = m;
        }
        shift -= low;
    } else {
        shift -= FIX(200) - 70 * sc;
    }
    for (i = 0; i < FP_COUNT; ++i) { s->pivot[i].y += shift; s->tip[i].y += shift; }
}

/* ---- moves ---- */

static void move_defaults(FMove *m)
{
    memset(m, 0, sizeof *m);
    m->hitpart = m->hitpart2 = -1;
    m->reach = m->reach2 = FIX(6);
    m->stun = FIX(0.3);
    m->push = FIX(60);
    m->sfx_swing = m->sfx_hit = -1;
}

int fmoves_load(FMoveSet *set, const char *rel)
{
    char line[512], *tok[48];
    const char *cur, *end;
    char *buf;
    long len;
    FMove *m = 0;
    int n, i;
    memset(set, 0, sizeof *set);
    buf = load_text(rel, &len);
    if (!buf) { nc_log("fight: moves %s missing", rel); return 0; }
    cur = buf;
    end = buf + len;
    while (next_line(&cur, end, line, sizeof line)) {
        n = fsplit(line, tok, 48);
        if (!n) continue;
        if (!strcmp(tok[0], "move") && n >= 2) {
            if (set->nmoves >= FM_MAXMOVES) { m = 0; continue; }
            m = &set->move[set->nmoves++];
            move_defaults(m);
            copy_str(m->name, sizeof m->name, tok[1]);
            continue;
        }
        if (!m) continue;
        if (!strcmp(tok[0], "end")) { m = 0; continue; }
        if (!strcmp(tok[0], "input") && n >= 2) { i = name_index(fin_names, FIN_COUNT, tok[1]); m->input = i < 0 ? 0 : i; }
        else if (!strcmp(tok[0], "height") && n >= 2) { i = name_index(fh_names, FH_COUNT, tok[1]); m->height = i < 0 ? 0 : i; }
        else if (!strcmp(tok[0], "hit") && n >= 2) {
            m->hitpart = name_index(fp_names, FP_COUNT, tok[1]);
            if (n >= 3) m->reach = parse_fix(tok[2]);
        }
        else if (!strcmp(tok[0], "hit2") && n >= 2) {
            m->hitpart2 = name_index(fp_names, FP_COUNT, tok[1]);
            if (n >= 3) m->reach2 = parse_fix(tok[2]);
        }
        else if (!strcmp(tok[0], "damage") && n >= 2) m->damage = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "push") && n >= 2) m->push = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "stun") && n >= 2) m->stun = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "active") && n >= 3 && m->nwin < FM_MAXWIN) {
            m->win0[m->nwin] = parse_fix(tok[1]);
            m->win1[m->nwin] = parse_fix(tok[2]);
            m->nwin++;
        }
        else if (!strcmp(tok[0], "impulse") && n >= 4) {
            m->has_imp = 1;
            m->imp_t = parse_fix(tok[1]); m->imp_vx = parse_fix(tok[2]); m->imp_vy = parse_fix(tok[3]);
        }
        else if (!strcmp(tok[0], "loop")) m->loop = n >= 2 ? atoi(tok[1]) : 1;
        else if (!strcmp(tok[0], "knockdown")) m->knockdown = n >= 2 ? atoi(tok[1]) : 1;
        else if (!strcmp(tok[0], "noground")) m->noground = n >= 2 ? atoi(tok[1]) : 1;
        else if (!strcmp(tok[0], "sfx") && n >= 3) { m->sfx_swing = sfx_by_name(tok[1]); m->sfx_hit = sfx_by_name(tok[2]); }
        else if (!strcmp(tok[0], "key") && n >= 2 && m->nkeys < FM_MAXKEYS) {
            FKey *k = &m->key[m->nkeys];
            if (m->nkeys) memcpy(k->v, m->key[m->nkeys - 1].v, sizeof k->v);
            else memset(k->v, 0, sizeof k->v);
            k->t = parse_fix(tok[1]);
            for (i = 2; i + 1 < n; i += 2) {
                int id = name_index(fv_names, FV_COUNT, tok[i]);
                if (id >= 0) k->v[id] = parse_fix(tok[i + 1]);
            }
            m->nkeys++;
        }
    }
    free_file(buf);
    return set->nmoves > 0;
}

int fmoves_find(const FMoveSet *set, const char *name)
{
    int i;
    for (i = 0; i < set->nmoves; ++i)
        if (!strcmp(set->move[i].name, name)) return i;
    return -1;
}

int fmove_hitpart(const FMove *m, int win, fix *reach)
{
    if (win == 1 && m->hitpart2 >= 0) { if (reach) *reach = m->reach2; return m->hitpart2; }
    if (reach) *reach = m->reach;
    return m->hitpart;
}

fix fmove_length(const FMove *m) { return m->nkeys ? m->key[m->nkeys - 1].t : 0; }

/* a Catmull-Rom spline through the keys (non-uniform times), as the engine samples them */
void fmove_sample(const FMove *m, fix t, fix *pose)
{
    const FKey *a, *b, *pa, *nb;
    fix len, span, s, s2, s3, h00, h10, h01, h11, dta, dtb, ka = 0, kb = 0;
    int k, i;
    if (!m->nkeys) { memset(pose, 0, sizeof(fix) * FV_COUNT); return; }
    len = fmove_length(m);
    if (m->loop && len > 0) { t %= len; if (t < 0) t += len; }
    if (t <= m->key[0].t || m->nkeys == 1) { memcpy(pose, m->key[0].v, sizeof(fix) * FV_COUNT); return; }
    if (t >= len) { memcpy(pose, m->key[m->nkeys - 1].v, sizeof(fix) * FV_COUNT); return; }
    k = 0;
    while (k + 1 < m->nkeys && m->key[k + 1].t < t) ++k;
    a = &m->key[k];
    b = &m->key[k + 1];
    span = b->t - a->t;
    s = span > 0 ? fdiv(t - a->t, span) : FONE;
    pa = k > 0 ? &m->key[k - 1] : (m->loop && m->nkeys > 2 ? &m->key[m->nkeys - 2] : 0);
    nb = k + 2 < m->nkeys ? &m->key[k + 2] : (m->loop && m->nkeys > 2 ? &m->key[1] : 0);
    dta = pa ? (k > 0 ? a->t - pa->t : len - pa->t) : 0;
    dtb = nb ? (k + 2 < m->nkeys ? nb->t - b->t : nb->t) : 0;
    if (pa && dta > 0) ka = fdiv(span, span + dta);
    if (nb && dtb > 0) kb = fdiv(span, span + dtb);
    s2 = fmul(s, s);
    s3 = fmul(s2, s);
    h00 = 2 * s3 - 3 * s2 + FONE;
    h10 = s3 - 2 * s2 + s;
    h01 = -2 * s3 + 3 * s2;
    h11 = s3 - s2;
    for (i = 0; i < FV_COUNT; ++i) {
        fix va = a->v[i], vb = b->v[i];
        fix ma = ka ? fmul(vb - pa->v[i], ka) : 0;
        fix mb = kb ? fmul(nb->v[i] - va, kb) : 0;
        pose[i] = fmul(h00, va) + fmul(h10, ma) + fmul(h01, vb) + fmul(h11, mb);
    }
}

/* ---- kinetics: a damped spring per joint over the sampled pose ---- */

static const fix KIN_LAG[FV_COUNT] = {
    0, 0, 0, 0,
    FIX(0.10), FIX(0.38),
    FIX(0.22), FIX(0.34), FIX(0.06), FIX(0.16),
    FIX(0.14), FIX(0.26), FIX(0.06), FIX(0.16),
    FIX(0.30),
    FIX(0.12), FIX(0.30), FIX(0.50)};
static const short KIN_W[FV_COUNT] = {30, 30, 30, 30, 18, 20, 22, 24, 28, 28, 22, 24, 28, 28, 26, 24, 26, 11};
static const fix KIN_Z[FV_COUNT] = {FONE, FONE, FONE, FONE, FIX(0.42), FIX(0.34), FIX(0.4), FIX(0.36), FIX(0.6), FIX(0.5),
                                    FIX(0.4), FIX(0.36), FIX(0.6), FIX(0.5), FIX(0.32), FIX(0.55), FIX(0.32), FIX(0.28)};
#define KIN_MAXOFF FIX(40)

void fkin_reset(FKin *k) { memset(k, 0, sizeof *k); }

static void kick(FKin *k, int ch, fix v) { k->vel[ch] += v; }

void fkin_apply(FKin *k, const fix *target, fix vx, fix dt, fix *out)
{
    fix dw[FP_COUNT], h;
    int p, ch, sub, i;
    if (!k->init || dt <= 0) {
        memcpy(k->prev, target, sizeof k->prev);
        k->prev_vx = vx;
        k->init = 1;
        if (dt <= 0) { for (i = 0; i < FV_COUNT; ++i) out[i] = target[i] + k->off[i]; return; }
    }
    for (p = 0; p < FP_COUNT; ++p) {
        fix d = target[FV_PART0 + p] - k->prev[FV_PART0 + p];
        if (d > FIX(180)) d -= FIX(360); else if (d < FIX(-180)) d += FIX(360);
        dw[p] = d + (fp_parent[p] < 0 ? target[FV_ROT] - k->prev[FV_ROT] : dw[fp_parent[p]]);
    }
    for (p = 0; p < FP_COUNT; ++p) {
        int par = fp_parent[p];
        if (par < 0) continue;
        k->off[FV_PART0 + p] -= fmul(fclamp(dw[par], FIX(-30), FIX(30)), KIN_LAG[FV_PART0 + p]);
    }
    /* lean into acceleration: (vx - prev) / dt * 0.012 */
    kick(k, FV_PART0 + FP_TORSO, fclamp(-fmul(vx - k->prev_vx, fdiv(FIX(0.012), dt)), FIX(-60), FIX(60)));
    k->prev_vx = vx;
    h = dt / 2;
    for (sub = 0; sub < 2; ++sub) {
        for (ch = FV_PART0; ch < FV_COUNT; ++ch) {
            long w = KIN_W[ch];
            fix a = w * w * h, b = fmul(2 * w * KIN_Z[ch], h);   /* w^2 h and 2 z w h: the products stay small */
            k->vel[ch] += -fmul(a, k->off[ch]) - fmul(b, k->vel[ch]);
            k->off[ch] += fmul(k->vel[ch], h);
            k->off[ch] = fclamp(k->off[ch], -KIN_MAXOFF, KIN_MAXOFF);
        }
    }
    memcpy(k->prev, target, sizeof k->prev);
    for (i = 0; i < FV_COUNT; ++i) out[i] = target[i] + (i >= FV_PART0 ? k->off[i] : 0);
}

void fkin_hit(FKin *k, fix strength, int low)
{
    fix s = (strength < 0 ? -1 : 1) * fclamp(fabsx(strength), FIX(2), FIX(30));
    kick(k, FV_PART0 + FP_TORSO, s * (low ? 16 : 30));
    kick(k, FV_PART0 + FP_HEAD, s * (low ? 14 : 44));
    kick(k, FV_PART0 + FP_ARM_F, -s * 24);
    kick(k, FV_PART0 + FP_ARM_B, -s * 18);
    kick(k, FV_PART0 + FP_FORE_F, s * 20);
    kick(k, FV_PART0 + FP_WEAPON, s * 18);
    kick(k, FV_PART0 + FP_OFFHAND, s * 16);
    kick(k, FV_PART0 + FP_SHIELD, s * 8);
    kick(k, FV_PART0 + FP_TAIL, -s * 30);
    if (low) { kick(k, FV_PART0 + FP_THIGH_F, s * 22); kick(k, FV_PART0 + FP_SHIN_F, -s * 26); }
}

void fkin_land(FKin *k, fix strength)
{
    fix s = fclamp(strength, 0, FONE);
    kick(k, FV_PART0 + FP_THIGH_F, s * 260); kick(k, FV_PART0 + FP_SHIN_F, -s * 380);
    kick(k, FV_PART0 + FP_THIGH_B, s * 200); kick(k, FV_PART0 + FP_SHIN_B, -s * 320);
    kick(k, FV_PART0 + FP_TORSO, -s * 160); kick(k, FV_PART0 + FP_HEAD, s * 120);
    kick(k, FV_PART0 + FP_ARM_F, s * 120); kick(k, FV_PART0 + FP_ARM_B, s * 120);
}

void fkin_recoil(FKin *k, fix strength)
{
    fix s = fclamp(strength, FONE, FIX(20));
    kick(k, FV_PART0 + FP_FORE_F, -s * 14);
    kick(k, FV_PART0 + FP_WEAPON, -s * 18);
    kick(k, FV_PART0 + FP_TORSO, s * 4);
}

/* ---- fight files ---- */

static void fighter_defaults(FFighter *f)
{
    int i;
    memset(f, 0, sizeof *f);
    copy_str(f->name, sizeof f->name, "FIGHTER");
    f->hp = FIX(100); f->walk = FIX(95); f->jump = FIX(340); f->power = FONE; f->speed = FONE;
    f->aggression = FIX(0.5); f->block = FIX(0.4); f->parry = FIX(0.1); f->reaction = FIX(0.3);
    f->jumpiness = FIX(0.15); f->range = FONE;
    for (i = 1; i < FIN_COUNT; ++i) f->prefer[i] = FONE;
}

int ffight_load(FFight *ff, const char *rel)
{
    char line[256], *tok[32];
    const char *cur, *end;
    char *buf;
    long len;
    FFighter *f = 0;
    int n, i;
    memset(ff, 0, sizeof *ff);
    copy_str(ff->title, sizeof ff->title, "DUEL");
    copy_str(ff->style, sizeof ff->style, "unarmed");
    copy_str(ff->music, sizeof ff->music, "duel");
    ff->rounds = 2;
    ff->round_time = FIX(60);
    ff->arena_w = FIX(720);
    ff->floor_h = FIX(34);
    fighter_defaults(&ff->f[0]);
    fighter_defaults(&ff->f[1]);
    buf = load_text(rel, &len);
    if (!buf) { nc_log("fight: %s missing", rel); return 0; }
    cur = buf;
    end = buf + len;
    while (next_line(&cur, end, line, sizeof line)) {
        n = fsplit(line, tok, 32);
        if (!n) continue;
        if (!strcmp(tok[0], "fighter") && n >= 2) { f = &ff->f[!strcmp(tok[1], "enemy") || !strcmp(tok[1], "opponent") ? 1 : 0]; fighter_defaults(f); continue; }
        if (!strcmp(tok[0], "end")) { f = 0; continue; }
        if (f) {
            if (!strcmp(tok[0], "name")) rest_of(f->name, sizeof f->name, tok, n, 1);
            else if (!strcmp(tok[0], "rig") && n >= 2) copy_str(f->rig, sizeof f->rig, tok[1]);
            else if (!strcmp(tok[0], "moves") && n >= 2) copy_str(f->moves, sizeof f->moves, tok[1]);
            else if (!strcmp(tok[0], "portrait") && n >= 2) copy_str(f->portrait, sizeof f->portrait, tok[1]);
            else if (!strcmp(tok[0], "hp") && n >= 2) f->hp = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "walk") && n >= 2) f->walk = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "jump") && n >= 2) f->jump = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "power") && n >= 2) f->power = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "speed") && n >= 2) f->speed = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "aggression") && n >= 2) f->aggression = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "block") && n >= 2) f->block = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "parry") && n >= 2) f->parry = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "reaction") && n >= 2) f->reaction = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "jumpiness") && n >= 2) f->jumpiness = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "range") && n >= 2) f->range = parse_fix(tok[1]);
            else if (!strcmp(tok[0], "behead")) f->behead = n >= 2 ? atoi(tok[1]) : 1;
            else if (!strcmp(tok[0], "prefer")) {
                for (i = 1; i + 1 < n; i += 2) {
                    int id = name_index(fin_names, FIN_COUNT, tok[i]);
                    if (id > 0) f->prefer[id] = parse_fix(tok[i + 1]);
                }
            }
            continue;
        }
        if (!strcmp(tok[0], "title")) rest_of(ff->title, sizeof ff->title, tok, n, 1);
        else if (!strcmp(tok[0], "style") && n >= 2) copy_str(ff->style, sizeof ff->style, tok[1]);
        else if (!strcmp(tok[0], "music") && n >= 2) copy_str(ff->music, sizeof ff->music, tok[1]);
        else if (!strcmp(tok[0], "flag") && n >= 2) copy_str(ff->flag, sizeof ff->flag, tok[1]);
        else if (!strcmp(tok[0], "rounds") && n >= 2) ff->rounds = (int)clampl(atoi(tok[1]), 1, 5);
        else if (!strcmp(tok[0], "time") && n >= 2) ff->round_time = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "chip") && n >= 2) ff->chip = parse_fix(tok[1]);
        else if (!strcmp(tok[0], "ko_text") && n >= 2) rest_of(ff->ko_text, sizeof ff->ko_text, tok, n, 1);
        else if (!strcmp(tok[0], "arena") && n >= 3) { ff->arena_w = parse_fix(tok[1]); ff->floor_h = parse_fix(tok[2]); }
        else if (!strcmp(tok[0], "layer") && n >= 2 && ff->nlayers < 4) {
            FLayer *l = &ff->layer[ff->nlayers++];
            copy_str(l->img, sizeof l->img, tok[1]);
            l->factor = n >= 3 ? parse_fix(tok[2]) : FONE;
            l->y = n >= 4 ? parse_fix(tok[3]) : 0;
        }
    }
    free_file(buf);
    if (ff->rounds < 1) ff->rounds = 1;
    return 1;
}
