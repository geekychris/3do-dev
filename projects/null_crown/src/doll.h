/*
 * Paper-doll fighters (the engine's src/doll.h): rigs, moves, the skeleton and its kinetics, and
 * the .fight file, in 16.16 fixed point. A fighter is a set of body-part cels turned round their
 * joints; every animation and attack is a move of keyframed poses. The parts themselves are cut
 * from the sheets by tools/convert.py (fight/<rig>.pak, anchored at each part's pivot).
 *
 * What The Null Crown's duels don't use is left out: shields, second weapons, nets and lassos,
 * armour, kits, beasts that flee (docs/MODE_FIGHT.md in Iso Blaster, "Arms and armour").
 */
#ifndef DOLL_H
#define DOLL_H

#include "nc.h"

enum {
    FP_PELVIS, FP_TORSO, FP_HEAD, FP_ARM_B, FP_FORE_B, FP_THIGH_B, FP_SHIN_B,
    FP_ARM_F, FP_FORE_F, FP_THIGH_F, FP_SHIN_F, FP_WEAPON,
    FP_SHIELD, FP_OFFHAND, FP_TAIL, FP_COUNT
};
enum { FV_RX, FV_RY, FV_ROT, FV_PART0, FV_COUNT = FV_PART0 + FP_COUNT };

extern const int fp_parent[FP_COUNT];
extern const int fp_draw_order[FP_COUNT];

typedef struct {
    fix px, py, tx, ty, ax, ay;     /* pivot, tip, aux anchor: cell-local sheet pixels */
    int has_aux, hidden;
    fix hurt;                       /* hurt-circle radius (0: not hittable) */
    fix rest;                       /* image rotation offset, radians */
} FPart;

typedef struct {
    fix scale, foot, body;
    FPart part[FP_COUNT];
    Pak pak;
    Spr *spr[FP_COUNT];             /* each part's cel (pivot = anchor) */
} FRig;

typedef struct { fix x, y; } FPt;
typedef struct {
    FPt pivot[FP_COUNT], tip[FP_COUNT];
    fix rot[FP_COUNT];              /* image rotation (radians) */
    fix ang[FP_COUNT];
} FSkel;

int  frig_load(FRig *rig, const char *rel);         /* "art/fight/ash.rig" */
void frig_free(FRig *rig);
void fskel_solve(const FRig *rig, const fix *pose, int ground, FSkel *out);

enum { FIN_NONE, FIN_FIRE, FIN_FIRE_DOWN, FIN_FIRE_FWD, FIN_FIRE_BACK, FIN_FIRE_UP, FIN_BOMB, FIN_AIR_FIRE, FIN_COUNT };
enum { FH_NONE, FH_HIGH, FH_MID, FH_LOW, FH_OVERHEAD, FH_PARRY, FH_COUNT };

#define FM_MAXKEYS 16
#define FM_MAXMOVES 32
#define FM_MAXWIN 2

typedef struct { fix t; fix v[FV_COUNT]; } FKey;

typedef struct {
    char name[24];
    int input, height, hitpart, hitpart2;
    fix reach, reach2, damage, push, stun;
    int nwin;
    fix win0[FM_MAXWIN], win1[FM_MAXWIN];
    int has_imp;
    fix imp_t, imp_vx, imp_vy;
    int loop, knockdown, noground;
    int sfx_swing, sfx_hit;         /* -1 = default */
    int nkeys;
    FKey key[FM_MAXKEYS];
} FMove;

typedef struct { int nmoves; FMove move[FM_MAXMOVES]; } FMoveSet;

int  fmoves_load(FMoveSet *set, const char *rel);
int  fmoves_find(const FMoveSet *set, const char *name);
int  fmove_hitpart(const FMove *m, int win, fix *reach);
fix  fmove_length(const FMove *m);
void fmove_sample(const FMove *m, fix t, fix *pose);

typedef struct {
    fix off[FV_COUNT], vel[FV_COUNT], prev[FV_COUNT];
    fix prev_vx;
    int init;
} FKin;

void fkin_reset(FKin *k);
void fkin_apply(FKin *k, const fix *target, fix vx, fix dt, fix *out);
void fkin_hit(FKin *k, fix strength, int low);
void fkin_land(FKin *k, fix strength);
void fkin_recoil(FKin *k, fix strength);

typedef struct {
    char name[24];
    char rig[64], moves[64], portrait[64];
    fix hp, walk, jump, power, speed;
    fix aggression, block, parry, reaction, jumpiness, range;
    fix prefer[FIN_COUNT];
    int behead;
} FFighter;

typedef struct { char img[64]; fix factor, y; } FLayer;

typedef struct {
    char title[32], style[16], music[24], flag[24];
    int rounds;
    fix round_time, arena_w, floor_h, chip;
    int nlayers;
    FLayer layer[4];
    char ko_text[24];
    FFighter f[2];
} FFight;

int ffight_load(FFight *ff, const char *rel);         /* "fights/thorn.fight" */

/* fight.c: the player AI's skill when tools/fightcheck.c plays the duels (-1: Ash's own numbers) */
extern fix fight_test_skill;

#endif
