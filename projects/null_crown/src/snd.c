/*
 * Sound, as on the classic Amiga build of Iso Blaster (platform/amiga68k/audio_paula.c): the
 * pack's ProTracker modules play through ptplayer on the Amiga layer's Paula (the 3DO's DSP),
 * and the engine's effects (sfx/NN.raw: src/sfx_synth.c at 11025 Hz, 8-bit) borrow channels
 * 2 and 3 while they play.
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include "amiga3do.h"
#include "ptplayer.h"
#include "nc.h"

#define FX_PERIOD 322                      /* 3546895 / 11025 Hz, PAL */
#define CUSTOM_BASE ((void *)0)            /* ignored by the 3DO's ptplayer */

static void *fx_data[SFX_COUNT];
static long fx_len[SFX_COUNT];
static void *mod_data;
static char mod_id[24];
static int ok;

int snd_init(void)
{
    int i;
    mt_install_cia(CUSTOM_BASE, NULL, 1);  /* starts the Paula emulation */
    ok = mt_sound_ok() == 0;
    if (!ok) return 0;
    for (i = 0; i < SFX_COUNT; i++) {
        char path[24];
        sprintf(path, "sfx/%02d.raw", i);
        fx_data[i] = load_file(path, &fx_len[i]);
    }
    return 1;
}

void music_stop(void)
{
    if (!ok) return;
    if (mod_data) {
        mt_Enable = 0;
        mt_end(CUSTOM_BASE);
        free_file(mod_data);
        mod_data = 0;
    }
    mod_id[0] = 0;
}

void music_play(const char *id)
{
    char path[48];
    long len;
    if (!ok || !id || !*id) { music_stop(); return; }
    if (strcmp(mod_id, id) == 0) return;
    music_stop();
    sprintf(path, "music/%s.mod", id);
    mod_data = load_file(path, &len);
    if (!mod_data) return;
    mt_init(CUSTOM_BASE, mod_data, NULL, 0);
    mt_MusicChannels = 2;                  /* channels 2 and 3 are free for the effects */
    mt_Enable = 1;
    strncpy(mod_id, id, sizeof mod_id - 1);
    mod_id[sizeof mod_id - 1] = 0;
}

void sfx_play(int id, int vol64)
{
    SfxStructure s;
    if (!ok || id < 0 || id >= SFX_COUNT || !fx_data[id] || fx_len[id] < 4) return;
    s.sfx_ptr = fx_data[id];
    s.sfx_len = (WORD)(fx_len[id] / 2);
    s.sfx_per = FX_PERIOD;
    s.sfx_vol = (WORD)clampl(vol64, 0, 64);
    s.sfx_cha = -1;
    s.sfx_pri = 1;
    mt_playfx(CUSTOM_BASE, &s);
}
